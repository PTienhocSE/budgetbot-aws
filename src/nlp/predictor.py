"""Transaction Categorization Predictor module for BudgetBot.

Implements the contract specified in docs/local/01_checklist_thong_nhat_nlp_rag.md:
    def predict_transaction(description: str, amount: float = None) -> dict
    Returns: {"category": str, "confidence": float, "confidence_level": str}
"""
import logging
import re
from pathlib import Path
from typing import Any, Dict, Optional, Union

import numpy as np

from src.nlp.preprocessor import preprocess, remove_vietnamese_accents
from src.nlp.vectorizer import load_vectorizer, DEFAULT_MODEL_PATH
from src.nlp.classifier import load_classifier, DEFAULT_CLASSIFIER_PATH

logger = logging.getLogger(__name__)

# Module-level singletons for cached model loading
_CACHED_VECTORIZER = None
_CACHED_CLASSIFIER = None

CONFIDENCE_HIGH_THRESHOLD = 0.70
CONFIDENCE_MEDIUM_THRESHOLD = 0.45

# Food intent pattern to disambiguate street food, meals, and grocery food purchases
FOOD_INTENT_PATTERN = re.compile(
    r"\b(xôi|xoi|bánh mì|banh mi|bún chả|bun cha|cơm tấm|com tam|phở|pho\s+bo|pho\s+ga|quan\s+pho|an\s+pho|hủ tiếu|hu tieu|bánh cuốn|banh cuon|trà sữa|tra sua|trà đá|tra da|cà phê|ca phe|cafe|coffee|cf|caphe|ăn sáng|an sang|ăn trưa|an trua|ăn tối|an toi|tiền ăn|tien an|bún bò|bun bo|cơm trưa|com trua|bữa lẩu|bua lau|tiền lẩu|tien lau|đi nhậu|di nhau|tiền nhậu|tien nhau|bữa nhậu|bua nhau|nhậu|ăn vặt|an vat|thực phẩm|thuc pham|rau củ|rau cu|thịt cá|thit ca|bách hóa xanh|bach hoa xanh|đi chợ|di cho|mua đồ ăn|mua do an)\b",
    re.I,
)


# Shopping intent pattern to disambiguate retail and gift purchases (all gifting expenses -> Shopping)
SHOPPING_INTENT_PATTERN = re.compile(
    r"\b(mua đồ|mua do|mua sắm|mua sam|mua áo|mua ao|mua quần|mua quan|mua giày|mua giay|mua sách|mua sach|mua hoa|bó hoa|bo hoa|hoa tươi|hoa tuoi|quà tặng|qua tang|tặng quà|tang qua|mua quà|mua qua|mừng cưới|mung cuoi|tiền mừng|tien mung|góp tiền sinh nhật|gop tien sinh nhat|quà sinh nhật|qua sinh nhat|biếu tặng|bieu tang|lì xì cho|li xi cho)\b",
    re.I,
)

# Utilities intent pattern for housing rent, utility bills, and telecom fees
UTILITIES_INTENT_PATTERN = re.compile(
    r"\b(phòng trọ|phong tro|tiền phòng|tien phong|thuê nhà|thue nha|tiền nhà|tien nha|tiền trọ|tien tro|tiền điện|tien dien|tiền nước|tien nuoc|tiền mạng|tien mang|chung cư|chung cu)\b",
    re.I,
)

# Gift-giving pattern (outgoing gifts) — checked AFTER incoming gift/repayment rules
GIFT_GIVING_PATTERN = re.compile(
    r"\b(lì xì cho|li xi cho|mừng cưới|mung cuoi|tặng quà|tang qua|mua quà|mua qua|quà tặng|qua tang|biếu|bieu)\b",
    re.I,
)

# Explicit incoming keywords & patterns (salary, bonus, refund, gift received, debt repayment received)
INCOME_EXPLICIT_PATTERN = re.compile(
    r"\b(salary|deposit credit|payroll|incoming transfer|bonus|refund|freelance|"
    r"lương|luong|thu nhập|thu nhap|tiền thưởng|tien thuong|thưởng|thuong|"
    r"nhận tiền|nhan tien|trả lương|tra luong|nhận chuyển khoản|nhan chuyen khoan|"
    r"nhận ck|nhan ck|hoàn tiền|hoan tien|lãi tiết kiệm|lai tiet kiem|cổ tức|co tuc|"
    r"nhận lì xì|nhan li xi|được lì xì|duoc li xi|tiền về|tien ve|"
    r"(?:được|duoc|dc)\s+(?:cho|tặng|tang|biếu|bieu|chuyển khoản|chuyen khoan|chuyển tiền|chuyen tien|ck)|"
    r"(?:được|duoc|dc|nhận|nhan|thu|đòi|doi)\s+(?:tiền\s+|tien\s+)?trả nợ|"
    r"(?:được|duoc|dc|nhận|nhan|thu|đòi|doi)\s+(?:tiền\s+|tien\s+)?tra no|"
    r"thu nợ|thu no|đòi nợ|doi no|hoàn nợ|hoan no|trả lại nợ|tra lai no|"
    r"trả nợ\s+(?:cho\s+)?(?:mình|minh|tôi|toi|em|con))\b",
    re.I,
)

# Family / person giving money to the user: e.g. "mẹ cho 500k", "bố ck cho 1tr", "bạn cho tiền"
GIVER_TO_USER_PATTERN = re.compile(
    r"^(?:(?:hôm nay|hom nay|hôm qua|hom qua|hôm kia|hom kia|mới|moi|vừa|vua)\s+)?"
    r"(?:bố|bo|mẹ|me|ba|má|ma|ông|ong|bà|ba|anh|chị|chi|cô|co|chú|chu|bác|bac|dì|di|cậu|cau|mợ|mo|"
    r"sếp|sep|người yêu|nguoi yeu|ny|gia đình|gia dinh|bạn|ban|cty|công ty|cong ty|khách|khach)"
    r"(?:\s+[a-zà-ỹ0-9_]+){0,2}\s+(?:(?:ck|chuyển khoản|chuyen khoan|chuyển tiền|chuyen tien)\s+)?cho"
    r"(?:\s+(?:tiền|tien|mình|minh|tôi|toi|con|em|cháu|chau))?(?:\s|$)",
    re.I,
)

_DEBT_FILLER_PREFIX_TOKENS = {
    "ck", "chuyển", "chuyen", "khoản", "khoan", "tiền", "tien", "giao", "dịch", "dich",
    "hôm", "hom", "nay", "qua", "kia", "ngày", "ngay", "mới", "moi", "vừa", "vua",
    "đi", "di", "tôi", "mình", "đã", "da", "cần", "can", "muốn", "muon",
}

# Lending out / loan repayment (outgoing Transfer -) vs Borrowing in (incoming Transfer +)
LENDING_OUT_PATTERN = re.compile(
    r"\b(?:cho\s+(?:[a-zà-ỹ0-9_]+\s+){0,2}(?:vay|mượn|muon)|"
    r"trả\s+(?:nợ|lãi|tiền)\s+vay|tra\s+(?:no|lai|tien)\s+vay|"
    r"đóng\s+(?:tiền\s+)?(?:vay|lãi)|dong\s+(?:tien\s+)?(?:vay|lai)|lãi\s+vay|lai\s+vay)\b",
    re.I,
)
BORROWING_IN_PATTERN = re.compile(
    r"\b(?:đi\s+)?(?:vay|mượn|muon)\b",
    re.I,
)
INTERNAL_TRANSFER_IN_PATTERN = re.compile(
    r"\b(?:rút\s+ví|rut\s+vi|rút\s+tiết\s+kiệm|rut\s+tiet\s+kiem|rút\s+tiền\s+từ\s+ví|rut\s+tien\s+tu\s+vi)\b",
    re.I,
)
INTERNAL_TRANSFER_OUT_PATTERN = re.compile(
    r"\b(?:tạm ứng|tam ung|tiết kiệm|tiet kiem|gửi tiết kiệm|gui tiet kiem|nạp ví|nap vi|chuyển khoản nội bộ|chuyen khoan noi bo)\b",
    re.I,
)
INCOMING_TRANSFER_FROM_PATTERN = re.compile(
    r"\b(?:ck|chuyển khoản|chuyen khoan|chuyển tiền|chuyen tien|transfer)\s+(?:từ|tu|của|cua)\s+\S+",
    re.I,
)

# Outgoing transfer / debt-payment patterns
TRANSFER_INTENT_PATTERN = re.compile(
    r"\b(cho vay|cho mượn|cho muon|tạm ứng|tam ung|tiết kiệm|tiet kiem|nạp ví|nap vi|rút ví|rut vi|chuyển khoản nội bộ|chuyen khoan noi bo)\b",
    re.I,
)
OUTGOING_TRANSFER_DIRECTION_PATTERN = re.compile(
    r"\b(?:ck|chuyển khoản|chuyen khoan|chuyển tiền|chuyen tien|chuyển|chuyen|gửi|gui)\s+(?:đến|den|cho|tới|toi|sang|vào|vao)\s+\S+",
    re.I,
)


# Fallback keywords for out-of-vocabulary terms (Transfer placed after consumption categories)
FALLBACK_KEYWORDS = {
    "Income": [
        "salary", "deposit credit", "payroll", "incoming transfer", "bonus", "refund",
        "lương", "luong", "thu nhập", "thu nhap", "tiền thưởng", "tien thuong",
        "nhận tiền", "nhan tien", "tra luong", "nhận chuyển khoản", "nhan chuyen khoan",
        "nhận ck", "nhan ck", "hoàn tiền", "hoan tien", "lì xì", "li xi",
        "được cho", "duoc cho", "dc cho", "được tặng", "duoc tang",
        "được trả nợ", "duoc tra no", "thu nợ", "thu no", "nhận trả nợ", "nhan tra no"
    ],
    "Subscriptions": [
        "subscription", "netflix", "spotify", "openai", "chatgpt", "anthropic",
        "claude", "github", "icloud", "google one", "cursor", "youtube premium",
        "microsoft 365", "thuê bao", "thue bao", "gia hạn"
    ],
    "Food": [
        "restaurant", "cafe", "coffee", "cf", "caphe", "starbucks", "highlands", "phở", "pho", "food",
        "grab food", "shopee food", "lunch", "dinner", "bakery", "cà phê", "ca phe",
        "cơm", "com", "bún", "bun", "ăn uống", "an uong", "quán ăn", "quan an",
        "nhà hàng", "nha hang", "trà sữa", "tra sua", "phúc long", "phuc long",
        "kfc", "lotteria", "mcdonald", "xôi", "xoi", "bánh mì", "banh mi",
        "nhậu", "tiền nhậu", "tien nhau", "bữa lẩu", "bua lau",
        "thực phẩm", "thuc pham", "rau củ", "rau cu", "thịt cá", "thit ca",
        "bách hóa xanh", "bach hoa xanh", "đi chợ", "di cho", "mua đồ ăn", "mua do an"
    ],
    "Transport": [
        "grab", "uber", " be ", "xanh sm", "taxi", "metro", "bus", "petrol", "shell",
        "vinfast", "fuel", "xăng", "xang", "gửi xe", "gui xe", "vé xe", "ve xe",
        "mai linh", "gojek"
    ],
    "Shopping": [
        "shopee", "lazada", "tiki", "amazon", "store", "mall", "vincom", "shop",
        "siêu thị", "sieu thi", "mua sắm", "mua sam", "winmart",
        "coopmart", "lotte mart", "aeon", "big c", "topmarket",
        "mua đồ", "mua do", "mua áo", "mua ao", "mua quần", "mua quan", "mua sách", "mua sach",
        "mua hoa", "bó hoa", "bo hoa", "quà tặng", "qua tang", "tặng quà", "tang qua", "mua quà",
        "mua qua", "mừng cưới", "mung cuoi", "tiền mừng", "tien mung",
        "quà sinh nhật", "qua sinh nhat", "biếu tặng", "bieu tang", "lì xì cho", "li xi cho"
    ],
    "Utilities": [
        "electric", "evn", "water", "internet", "viettel", "vnpt", "fpt", "utility",
        "tiền điện", "tien dien", "tiền nước", "tien nuoc", "tiền mạng", "tien mang",
        "sawaco", "mobifone", "vinaphone", "phòng trọ", "phong tro", "thuê nhà", "thue nha",
        "tiền nhà", "tien nha", "tiền trọ", "tien tro", "tiền phòng", "tien phong",
        "chung cư", "chung cu"
    ],
    "Entertainment": [
        "cinema", "cgv", "lotte cinema", "concert", "game", "steam", "nintendo",
        "rạp phim", "rap phim", "vé xem phim", "ve xem phim", "karaoke", "du lịch",
        "gym", "california fitness", "fit24"
    ],
    "Health": [
        "pharmacy", "hospital", "clinic", "guardian", "long chau", "medlatec",
        "thuốc", "thuoc", "khám bệnh", "kham benh", "bệnh viện", "benh vien",
        "nhà thuốc", "nha thuoc", "pharmacity", "an khang"
    ],
    "Transfer": [
        "transfer to", "transfer from", "moved to savings",
        "chuyển khoản", "chuyen khoan", "chuyển tiền", "chuyen tien", "chuyển sang",
        "nạp ví", "nap vi", "rút ví", "rut vi", "tiết kiệm", "tiet kiem",
        "trả nợ", "tra no", "cho vay"
    ],
}


def _strip_amount_and_date_noise(text: str) -> str:
    """Remove date/amount/punctuation tokens so cashflow-direction checks inspect core semantics."""
    s = remove_vietnamese_accents(str(text or "").strip().lower()).replace("đ", "d")
    s = re.sub(r"\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b|\b\d{1,2}[-/]\d{1,2}(?:[-/]\d{2,4})?\b", " ", s)
    s = re.sub(r"(?:^|\s)[+-]?\s*\d+(?:[.,]\d+)?\s*(?:k|nghin|ngan|lit|loet|cu|trieu|tr|chai|m|vnd|d)?\b", " ", s)
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def detect_cashflow_intent(
    description: str,
    amount: Optional[float] = None,
    explicit_sign: Optional[str] = None,
) -> dict:
    """Determine whether description has a clear Income, Transfer (+/-), or ambiguous direction.

    Returns dict with:
        - "intent": "income" | "transfer_in" | "transfer_out" | "ambiguous_direction" | None
        - "reason": short identifier explaining the match
    """
    raw_desc = str(description or "").strip()
    if not raw_desc:
        return {"intent": None, "reason": "empty"}

    lower_desc = raw_desc.lower()
    unacc_desc = remove_vietnamese_accents(lower_desc).replace("đ", "d")
    core_unacc = _strip_amount_and_date_noise(raw_desc)

    has_consumption_intent = bool(
        FOOD_INTENT_PATTERN.search(raw_desc)
        or FOOD_INTENT_PATTERN.search(unacc_desc)
        or SHOPPING_INTENT_PATTERN.search(raw_desc)
        or SHOPPING_INTENT_PATTERN.search(unacc_desc)
        or UTILITIES_INTENT_PATTERN.search(raw_desc)
        or UTILITIES_INTENT_PATTERN.search(unacc_desc)
    )
    if not has_consumption_intent:
        for cat in ("Subscriptions", "Transport", "Health", "Entertainment"):
            for kw in FALLBACK_KEYWORDS.get(cat, []):
                kw_u = remove_vietnamese_accents(kw.strip().lower()).replace("đ", "d")
                if re.search(rf"(?<!\w){re.escape(kw_u)}(?!\w)", core_unacc):
                    has_consumption_intent = True
                    break
            if has_consumption_intent:
                break

    if has_consumption_intent:
        return {"intent": None, "reason": "consumption_intent"}

    # Explicit gift giving (e.g. "lì xì cho cháu", "mừng cưới") unless clearly received
    if re.search(r"\b(?:nhan|duoc|dc)\s+(?:li xi|qua|tang|bieu)\b", core_unacc):
        if amount is None or amount >= 0:
            return {"intent": "income", "reason": "gift_received"}

    if GIFT_GIVING_PATTERN.search(raw_desc) or GIFT_GIVING_PATTERN.search(unacc_desc):
        return {"intent": None, "reason": "gift_giving"}

    # Internal wallet/savings transfers take precedence over external transfer->Income rule
    if INTERNAL_TRANSFER_IN_PATTERN.search(raw_desc) or INTERNAL_TRANSFER_IN_PATTERN.search(unacc_desc):
        if explicit_sign == "-" or (amount is not None and amount < 0):
            return {"intent": "transfer_out", "reason": "internal_transfer_out"}
        return {"intent": "transfer_in", "reason": "internal_transfer_in"}

    if INTERNAL_TRANSFER_OUT_PATTERN.search(raw_desc) or INTERNAL_TRANSFER_OUT_PATTERN.search(unacc_desc):
        if explicit_sign == "+" or (amount is not None and amount > 0):
            return {"intent": "transfer_in", "reason": "internal_transfer_in"}
        return {"intent": "transfer_out", "reason": "internal_transfer_out"}

    # Lending out ("cho vay", "cho Nghĩa vay", "trả nợ vay") vs Borrowing in ("vay Nghĩa 500k", "mượn bạn 1tr")
    if LENDING_OUT_PATTERN.search(raw_desc) or LENDING_OUT_PATTERN.search(unacc_desc):
        if explicit_sign == "+" or (amount is not None and amount > 0 and explicit_sign == "+"):
            return {"intent": "transfer_in", "reason": "explicit_plus_lending"}
        return {"intent": "transfer_out", "reason": "lending_or_loan_repay_out"}

    if BORROWING_IN_PATTERN.search(raw_desc) or BORROWING_IN_PATTERN.search(unacc_desc):
        if explicit_sign == "-" or (amount is not None and amount < 0):
            return {"intent": "transfer_out", "reason": "borrowing_negative_override"}
        return {"intent": "transfer_in", "reason": "borrowing_in"}

    # Check explicit income patterns (salary, refund, "được cho", "thu nợ", "mẹ cho", "CK từ ...", etc.)
    is_clear_income = bool(
        INCOME_EXPLICIT_PATTERN.search(raw_desc)
        or INCOME_EXPLICIT_PATTERN.search(unacc_desc)
        or GIVER_TO_USER_PATTERN.search(raw_desc)
        or GIVER_TO_USER_PATTERN.search(unacc_desc)
        or INCOMING_TRANSFER_FROM_PATTERN.search(raw_desc)
        or INCOMING_TRANSFER_FROM_PATTERN.search(unacc_desc)
    )

    # Check "<Subject> trả nợ" (someone repays user) vs "trả nợ <Target>" (user repays someone/bank)
    debt_match = re.search(r"\b(?:trả\s+nợ|tra\s+no)\b", lower_desc)
    if debt_match and not is_clear_income:
        prefix_raw = re.sub(r"[^\w\s]", " ", lower_desc[:debt_match.start()]).strip()
        suffix_raw = re.sub(r"[^\w\s]", " ", lower_desc[debt_match.end():]).strip()
        suffix_clean = _strip_amount_and_date_noise(suffix_raw)
        # Preserve original accented words where possible when checking self-pronouns like "mình" vs "Minh"
        prefix_words = [re.sub(r"[^\w]", "", w) for w in prefix_raw.split() if re.sub(r"[^\w]", "", w)]
        prefix_words = [w for w in prefix_words if not re.fullmatch(r"\d+(?:[.,]\d+)?(?:k|tr|m|nghin|ngan|trieu|vnd|d)?", w)]
        suffix_words = [tok for tok in suffix_clean.split() if tok not in _DEBT_FILLER_PREFIX_TOKENS]
        prefix_tokens = [tok for tok in prefix_words if tok not in _DEBT_FILLER_PREFIX_TOKENS]

        if prefix_tokens and not re.match(r"^(?:cho|đến|den|tới|toi)\b", suffix_raw):
            is_clear_income = True
        elif suffix_words:
            return {"intent": "transfer_out", "reason": "debt_repayment_out"}
        else:
            if explicit_sign == "+" or (amount is not None and amount > 0 and explicit_sign == "+"):
                return {"intent": "income", "reason": "explicit_plus_debt"}
            if explicit_sign == "-" or (amount is not None and amount < 0):
                return {"intent": "transfer_out", "reason": "explicit_minus_debt"}
            return {"intent": "ambiguous_direction", "reason": "ambiguous_debt"}

    # Standalone "li xi" without "cho" -> Income (consistent with taxonomy)
    if re.search(r"\bli\s*xi\b", core_unacc) and not re.search(r"\bli\s*xi\s+cho\b", core_unacc):
        is_clear_income = True

    if is_clear_income:
        if amount is not None and amount < 0:
            return {"intent": "transfer_out", "reason": "negative_amount_override"}
        return {"intent": "income", "reason": "income_keyword_or_pattern"}

    # Check clear outgoing transfer patterns ("ck cho Nam", "ck đến A", etc.)
    # Note: If amount is strictly positive (> 0), external transfer entries from statements map to Income (+).
    if (
        OUTGOING_TRANSFER_DIRECTION_PATTERN.search(raw_desc)
        or OUTGOING_TRANSFER_DIRECTION_PATTERN.search(unacc_desc)
    ):
        if amount is not None and amount > 0 and explicit_sign != "-":
            return {"intent": "income", "reason": "positive_external_transfer"}
        return {"intent": "transfer_out", "reason": "transfer_direction_out"}

    # Outgoing "cho <someone>" (not "cho tiền", not "được cho"): e.g. "cho bạn 200k", "cho em 100k"
    if re.match(r"^(?:ck\s+|chuyen\s+)?cho\s+(?!tien\b)\S+", core_unacc):
        return {"intent": "transfer_out", "reason": "give_to_recipient"}

    # External generic CK/transfer with strictly positive amount (e.g. bank statement credit "+500k CK Nguyen Van A")
    if (amount is not None and amount > 0 and explicit_sign != "-") and re.search(
        r"\b(?:ck|chuyen\s+khoan|chuyen\s+tien|transfer)\b",
        core_unacc,
    ):
        return {"intent": "income", "reason": "positive_external_transfer"}

    # Truly ambiguous generic phrases when no explicit +/- sign is present:
    # e.g. "cho", "cho tien", "ck", "chuyen khoan", "chuyen tien"
    bare_tokens = [tok for tok in core_unacc.split() if tok not in {"tien", "giao", "dich", "hom", "nay", "qua", "kia", "ngay", "moi", "vua"}]
    bare_phrase = " ".join(bare_tokens)
    if bare_phrase in {"cho", "ck", "chuyen khoan", "chuyen tien", "tra no"}:
        if explicit_sign == "+":
            return {"intent": "income", "reason": "explicit_plus_generic"}
        if explicit_sign == "-" or (amount is not None and amount < 0):
            return {"intent": "transfer_out", "reason": "explicit_minus_generic"}
        return {"intent": "ambiguous_direction", "reason": f"ambiguous_{bare_phrase.replace(' ', '_')}"}

    return {"intent": None, "reason": "neutral"}


def get_models(
    vectorizer_path: Union[str, Path] = DEFAULT_MODEL_PATH,
    classifier_path: Union[str, Path] = DEFAULT_CLASSIFIER_PATH,
) -> tuple:
    """Retrieve or lazily initialize the cached Vectorizer and Classifier models."""
    global _CACHED_VECTORIZER, _CACHED_CLASSIFIER

    if _CACHED_VECTORIZER is None:
        _CACHED_VECTORIZER = load_vectorizer(vectorizer_path)
    if _CACHED_CLASSIFIER is None:
        _CACHED_CLASSIFIER = load_classifier(classifier_path)

    return _CACHED_VECTORIZER, _CACHED_CLASSIFIER


def predict_transaction(
    description: str,
    amount: Optional[Union[float, int, str]] = None,
    vectorizer: Optional[Any] = None,
    classifier: Optional[Any] = None,
) -> Dict[str, Any]:
    """Predict transaction category with calibrated confidence score.

    Args:
        description: Raw transaction description text.
        amount: Optional transaction amount (VND). Positive indicates income, negative indicates expense.
        vectorizer: Optional pre-loaded TF-IDF vectorizer (if None, uses cached singleton).
        classifier: Optional pre-loaded classifier model (if None, uses cached singleton).

    Returns:
        Dictionary with:
            - "category": Predicted 10 PascalCase category string.
            - "confidence": Float probability in range [0.0, 1.0].
            - "confidence_level": "high" | "medium" | "low".
            - "engine": Identifier of the inference engine ("logistic_regression", "linear_svc", or "fallback").
    """
    if not description or not str(description).strip():
        return {
            "category": "Other",
            "confidence": 0.0,
            "confidence_level": "low",
            "engine": "fallback",
        }

    raw_desc = str(description).strip()
    lower_desc = raw_desc.lower()

    # Safely convert amount to float if provided
    amount_num: Optional[float] = None
    if amount is not None:
        try:
            amount_num = float(amount)
        except (ValueError, TypeError):
            amount_num = None

    # Preprocess text
    cleaned_desc = preprocess(raw_desc)
    cleaned_unaccented = remove_vietnamese_accents(cleaned_desc)

    # If text is empty after removing noise/codes (e.g. pure "FT2601029484910"), fallback to Other with low confidence
    if not cleaned_desc or not cleaned_desc.strip():
        return {
            "category": "Other",
            "confidence": 0.20,
            "confidence_level": "low",
            "engine": "fallback",
        }

    # Load cached models
    if vectorizer is None or classifier is None:
        v, c = get_models()
        vectorizer = vectorizer or v
        classifier = classifier or c

    # Vectorize with accent-insensitivity fallback
    X_vec = vectorizer.transform([cleaned_desc])
    X_vec_unacc = vectorizer.transform([cleaned_unaccented])
    if X_vec_unacc.nnz > X_vec.nnz:
        X_vec = X_vec_unacc

    is_gift_giving = bool(GIFT_GIVING_PATTERN.search(raw_desc) or GIFT_GIVING_PATTERN.search(cleaned_unaccented))
    cashflow = detect_cashflow_intent(raw_desc, amount=amount_num)
    is_income_keyword = (cashflow["intent"] == "income") or (
        (not is_gift_giving)
        and (amount_num is None or amount_num >= 0)
        and any(kw in lower_desc for kw in FALLBACK_KEYWORDS["Income"])
    )
    if cashflow["intent"] == "income" and (amount_num is None or amount_num >= 0):
        return {
            "category": "Income",
            "confidence": 0.95,
            "confidence_level": "high",
            "engine": "income_heuristic",
        }
    if cashflow["intent"] in ("transfer_in", "transfer_out"):
        return {
            "category": "Transfer",
            "confidence": 0.90,
            "confidence_level": "high",
            "engine": "transfer_intent_heuristic",
        }

    # Check if vocabulary match exists
    if X_vec.nnz == 0:
        # Check food intent pattern first (e.g. "ăn trưa", "bún chả", "mua xôi")
        if not is_income_keyword and (
            FOOD_INTENT_PATTERN.search(raw_desc) or FOOD_INTENT_PATTERN.search(cleaned_unaccented)
        ):
            return {
                "category": "Food",
                "confidence": 0.90,
                "confidence_level": "high",
                "engine": "food_intent_heuristic",
            }
        if not is_income_keyword and (amount_num is None or amount_num <= 0) and (
            SHOPPING_INTENT_PATTERN.search(raw_desc) or SHOPPING_INTENT_PATTERN.search(cleaned_unaccented)
        ):
            return {
                "category": "Shopping",
                "confidence": 0.88,
                "confidence_level": "high",
                "engine": "shopping_intent_heuristic",
            }
        if not is_income_keyword and (amount_num is None or amount_num <= 0) and (
            UTILITIES_INTENT_PATTERN.search(raw_desc) or UTILITIES_INTENT_PATTERN.search(cleaned_unaccented)
        ):
            return {
                "category": "Utilities",
                "confidence": 0.88,
                "confidence_level": "high",
                "engine": "utilities_intent_heuristic",
            }

        # Check rule heuristics / fallback keywords before returning generic Other
        if amount_num is not None and amount_num > 0:
            for kw in FALLBACK_KEYWORDS["Income"]:
                if kw in lower_desc:
                    return {
                        "category": "Income",
                        "confidence": 0.95,
                        "confidence_level": "high",
                        "engine": "rule_heuristic",
                    }

        for cat, kws in FALLBACK_KEYWORDS.items():
            for kw in kws:
                if kw in lower_desc:
                    return {
                        "category": cat,
                        "confidence": 0.85,
                        "confidence_level": "high",
                        "engine": "fallback_keyword",
                    }

        return {
            "category": "Other",
            "confidence": 0.25,
            "confidence_level": "low",
            "engine": "fallback",
        }

    # Predict probabilities via ML Classifier
    if hasattr(classifier, "predict_proba"):
        probs = classifier.predict_proba(X_vec)[0]
        classes = classifier.classes_
        top_idx = int(np.argmax(probs))
        predicted_category = str(classes[top_idx])
        confidence_val = float(probs[top_idx])
    else:
        predicted_category = str(classifier.predict(X_vec)[0])
        confidence_val = 0.80

    engine_name = (
        "logistic_regression"
        if "Logistic" in type(classifier).__name__
        else ("linear_svc" if "SVC" in type(classifier).__name__ or "Calibrated" in type(classifier).__name__ else "nlp_classifier")
    )

    # Disambiguation: Food / Shopping intent takes precedence over generic Transfer for purchases & meals
    if not is_income_keyword and (
        FOOD_INTENT_PATTERN.search(raw_desc) or FOOD_INTENT_PATTERN.search(cleaned_unaccented)
    ):
        predicted_category = "Food"
        confidence_val = max(confidence_val, 0.90)
        engine_name = "food_intent_heuristic"
    elif not is_income_keyword and (amount_num is None or amount_num <= 0) and (
        SHOPPING_INTENT_PATTERN.search(raw_desc) or SHOPPING_INTENT_PATTERN.search(cleaned_unaccented)
    ):
        predicted_category = "Shopping"
        confidence_val = max(confidence_val, 0.88)
        engine_name = "shopping_intent_heuristic"
    elif not is_income_keyword and (amount_num is None or amount_num <= 0) and (
        UTILITIES_INTENT_PATTERN.search(raw_desc) or UTILITIES_INTENT_PATTERN.search(cleaned_unaccented)
    ):
        predicted_category = "Utilities"
        confidence_val = max(confidence_val, 0.88)
        engine_name = "utilities_intent_heuristic"
    elif not is_income_keyword and (amount_num is None or amount_num <= 0) and (
        TRANSFER_INTENT_PATTERN.search(raw_desc) or TRANSFER_INTENT_PATTERN.search(cleaned_unaccented)
    ):
        predicted_category = "Transfer"
        confidence_val = max(confidence_val, 0.88)
        engine_name = "transfer_intent_heuristic"

    # Business heuristic: Amount sign check
    # If amount is strictly positive and description mentions income keywords
    if amount_num is not None and amount_num > 0:
        if is_income_keyword:
            predicted_category = "Income"
            confidence_val = max(confidence_val, 0.95)
            engine_name = "income_heuristic"

    # Determine confidence level string
    if confidence_val >= CONFIDENCE_HIGH_THRESHOLD:
        confidence_level = "high"
    elif confidence_val >= CONFIDENCE_MEDIUM_THRESHOLD:
        confidence_level = "medium"
    else:
        confidence_level = "low"

    return {
        "category": predicted_category,
        "confidence": round(confidence_val, 4),
        "confidence_level": confidence_level,
        "engine": engine_name,
    }

