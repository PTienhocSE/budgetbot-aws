"""
Vietnamese temporal and category normalizer for BudgetBot.
Implements ADR 0005: Converts conversational Vietnamese expressions and slang
into structured ISO date boundaries, categories, and analysis intents.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import re
from typing import Dict, List, Optional, Tuple

from pfm_rag.schema import NormalizedQuery, TemporalScope

# Standardized canonical expense categories
CANONICAL_CATEGORIES = [
    "Ăn uống",
    "Di chuyển",
    "Hóa đơn & Nhà ở",
    "Mua sắm",
    "Giải trí",
    "Y tế & Sức khỏe",
    "Giáo dục",
    "Khác",
]

# Aliases and colloquial terms mapped to canonical categories
CATEGORY_ALIASES: Dict[str, str] = {
    # Ăn uống
    "ăn uống": "Ăn uống",
    "tiền ăn": "Ăn uống",
    "ăn trưa": "Ăn uống",
    "ăn tối": "Ăn uống",
    "ăn sáng": "Ăn uống",
    "cơm": "Ăn uống",
    "bún": "Ăn uống",
    "phở": "Ăn uống",
    "trà sữa": "Ăn uống",
    "cf": "Ăn uống",
    "cà phê": "Ăn uống",
    "cafe": "Ăn uống",
    "nhà hàng": "Ăn uống",
    "đồ ăn": "Ăn uống",
    "ăn vặt": "Ăn uống",
    "nhậu": "Ăn uống",
    # Di chuyển
    "di chuyển": "Di chuyển",
    "xăng": "Di chuyển",
    "đổ xăng": "Di chuyển",
    "grab": "Di chuyển",
    "be": "Di chuyển",
    "xanh sm": "Di chuyển",
    "gửi xe": "Di chuyển",
    "sửa xe": "Di chuyển",
    "rửa xe": "Di chuyển",
    "xe bus": "Di chuyển",
    "vé xe": "Di chuyển",
    # Hóa đơn & Nhà ở
    "hóa đơn": "Hóa đơn & Nhà ở",
    "tiền nhà": "Hóa đơn & Nhà ở",
    "tiền trọ": "Hóa đơn & Nhà ở",
    "tiền phòng": "Hóa đơn & Nhà ở",
    "điện nước": "Hóa đơn & Nhà ở",
    "tiền điện": "Hóa đơn & Nhà ở",
    "tiền nước": "Hóa đơn & Nhà ở",
    "internet": "Hóa đơn & Nhà ở",
    "wifi": "Hóa đơn & Nhà ở",
    # Mua sắm
    "mua sắm": "Mua sắm",
    "shopee": "Mua sắm",
    "lazada": "Mua sắm",
    "tiki": "Mua sắm",
    "quần áo": "Mua sắm",
    "giày dép": "Mua sắm",
    "mỹ phẩm": "Mua sắm",
    "siêu thị": "Mua sắm",
    # Giải trí
    "giải trí": "Giải trí",
    "xem phim": "Giải trí",
    "cgv": "Giải trí",
    "netflix": "Giải trí",
    "spotify": "Giải trí",
    "du lịch": "Giải trí",
    "karaoke": "Giải trí",
    "game": "Giải trí",
    "nạp game": "Giải trí",
    # Y tế
    "y tế": "Y tế & Sức khỏe",
    "sức khỏe": "Y tế & Sức khỏe",
    "thuốc": "Y tế & Sức khỏe",
    "nhà thuốc": "Y tế & Sức khỏe",
    "bệnh viện": "Y tế & Sức khỏe",
    "khám bệnh": "Y tế & Sức khỏe",
    "gym": "Giải trí",
    # Giáo dục
    "giáo dục": "Giáo dục",
    "học phí": "Giáo dục",
    "sách": "Giáo dục",
    "khóa học": "Giáo dục",
}

# BudgetBot standardized 10 PascalCase categories (docs/local/01_checklist_thong_nhat_nlp_rag.md)
BUDGETBOT_CANONICAL_CATEGORIES = [
    "Food",
    "Transport",
    "Shopping",
    "Utilities",
    "Entertainment",
    "Health",
    "Subscriptions",
    "Income",
    "Transfer",
    "Other",
]

BUDGETBOT_CATEGORY_ALIASES: Dict[str, str] = {
    # Food
    "food": "Food",
    "ăn uống": "Food",
    "an uong": "Food",
    "tiền ăn": "Food",
    "tien an": "Food",
    "ăn sáng": "Food",
    "an sang": "Food",
    "ăn trưa": "Food",
    "an trua": "Food",
    "ăn tối": "Food",
    "an toi": "Food",
    "cơm": "Food",
    "bún": "Food",
    "phở": "Food",
    "trà sữa": "Food",
    "cf": "Food",
    "cà phê": "Food",
    "ca phe": "Food",
    "cafe": "Food",
    "coffee": "Food",
    "nhà hàng": "Food",
    "đồ ăn": "Food",
    "ăn vặt": "Food",
    "nhậu": "Food",
    "highlands": "Food",
    "starbucks": "Food",
    "grabfood": "Food",
    "shopeefood": "Food",
    "thực phẩm": "Food",
    "rau củ": "Food",
    "thịt cá": "Food",
    "bách hóa xanh": "Food",
    "đi chợ": "Food",
    # Transport
    "transport": "Transport",
    "transportation": "Transport",
    "di chuyển": "Transport",
    "di chuyen": "Transport",
    "đi lại": "Transport",
    "di lai": "Transport",
    "xăng": "Transport",
    "đổ xăng": "Transport",
    "grab": "Transport",
    "grabcar": "Transport",
    "grabbike": "Transport",
    "đặt be": "Transport",
    "đi be": "Transport",
    "xe be": "Transport",
    "bebike": "Transport",
    "be bike": "Transport",
    "be car": "Transport",
    "xanh sm": "Transport",
    "taxi": "Transport",
    "gửi xe": "Transport",
    "sửa xe": "Transport",
    "rửa xe": "Transport",
    "xe bus": "Transport",
    "vé xe": "Transport",
    "petrolimex": "Transport",
    "petrol": "Transport",
    # Shopping
    "shopping": "Shopping",
    "mua sắm": "Shopping",
    "mua sam": "Shopping",
    "shopee": "Shopping",
    "lazada": "Shopping",
    "tiki": "Shopping",
    "quần áo": "Shopping",
    "giày dép": "Shopping",
    "mỹ phẩm": "Shopping",
    "siêu thị": "Shopping",
    "winmart": "Shopping",
    "vincom": "Shopping",
    "mua đồ": "Shopping",
    "sách": "Shopping",
    "quà tặng": "Shopping",
    "tặng quà": "Shopping",
    "mua quà": "Shopping",
    "mừng cưới": "Shopping",
    "tiền mừng": "Shopping",
    # Utilities
    "utilities": "Utilities",
    "utility": "Utilities",
    "hóa đơn": "Utilities",
    "hoa don": "Utilities",
    "tiện ích": "Utilities",
    "tien ich": "Utilities",
    "điện nước": "Utilities",
    "tiền điện": "Utilities",
    "tiền nước": "Utilities",
    "internet": "Utilities",
    "wifi": "Utilities",
    "evn": "Utilities",
    "fpt": "Utilities",
    "viettel": "Utilities",
    "vnpt": "Utilities",
    "sawaco": "Utilities",
    "tiền nhà": "Utilities",
    "tiền trọ": "Utilities",
    "tiền phòng": "Utilities",
    "phòng trọ": "Utilities",
    "thuê nhà": "Utilities",
    "chung cư": "Utilities",
    # Entertainment
    "entertainment": "Entertainment",
    "giải trí": "Entertainment",
    "giai tri": "Entertainment",
    "xem phim": "Entertainment",
    "cgv": "Entertainment",
    "lotte cinema": "Entertainment",
    "du lịch": "Entertainment",
    "karaoke": "Entertainment",
    "game": "Entertainment",
    "nạp game": "Entertainment",
    "concert": "Entertainment",
    "steam": "Entertainment",
    "gym": "Entertainment",
    # Health
    "health": "Health",
    "y tế": "Health",
    "y te": "Health",
    "sức khỏe": "Health",
    "suc khoe": "Health",
    "thuốc": "Health",
    "nhà thuốc": "Health",
    "bệnh viện": "Health",
    "khám bệnh": "Health",
    "pharmacity": "Health",
    "long châu": "Health",
    "long chau": "Health",
    # Subscriptions
    "subscriptions": "Subscriptions",
    "subscription": "Subscriptions",
    "dịch vụ định kỳ": "Subscriptions",
    "dich vu dinh ky": "Subscriptions",
    "định kỳ": "Subscriptions",
    "netflix": "Subscriptions",
    "spotify": "Subscriptions",
    "icloud": "Subscriptions",
    "chatgpt": "Subscriptions",
    "github": "Subscriptions",
    "youtube premium": "Subscriptions",
    "thuê bao": "Subscriptions",
    "gia hạn": "Subscriptions",
    # Transfer
    "transfer": "Transfer",
    "chuyển khoản": "Transfer",
    "chuyen khoan": "Transfer",
    "chuyển tiền": "Transfer",
    "chuyen tien": "Transfer",
    "gửi tiết kiệm": "Transfer",
    "gui tiet kiem": "Transfer",
    "chuyển tiền tiết kiệm": "Transfer",
    "chuyen tien tiet kiem": "Transfer",
    "quỹ tiết kiệm": "Transfer",
    "trả nợ": "Transfer",
    "tra no": "Transfer",
    "nạp ví": "Transfer",
    # Income
    "income": "Income",
    "thu nhập": "Income",
    "thu nhap": "Income",
    "lương": "Income",
    "luong": "Income",
    "salary": "Income",
    "tiền thưởng": "Income",
    "thưởng": "Income",
    "hoàn tiền": "Income",
    "lì xì": "Income",
    "doanh thu": "Income",
    # Other
    "other category": "Other",
    "danh mục khác": "Other",
    "danh muc khac": "Other",
    "mục khác": "Other",
    "nhóm khác": "Other",
    "chi phí khác": "Other",
}

_COMPARATIVE_KEYWORDS = [
    "so với",
    "so sánh",
    "hơn",
    "tăng",
    "giảm",
    "chênh lệch",
    "thay đổi",
    "xu hướng",
    "từng tháng",
    "qua các tháng",
    "compare",
    "comparison",
    "trend",
    "higher",
    "lower",
    "increase",
    "decrease",
    "change",
]

# Explicit comparison markers always win, even over anomaly vocabulary
# ("tăng đột biến so với tháng trước" is a comparison question).
_EXPLICIT_COMPARISON_KEYWORDS = ["so với", "so sánh", "chênh lệch", "compare", "comparison", "versus", "difference"]

# Strong anomaly vocabulary beats generic comparative words such as "tăng"/"giảm"
# ("khoản chi bất thường hoặc tăng đột biến trong tháng 5" is an anomaly question).
_STRONG_ANOMALY_KEYWORDS = ["bất thường", "đột biến", "kỷ lục", "anomaly", "anomalies", "unusual", "outlier", "spike"]

# Superlatives only signal an anomaly/outlier lookup when nothing comparative is present.
_SUPERLATIVE_KEYWORDS = ["lớn nhất", "cao nhất", "nhiều nhất", "đắt nhất", "highest", "largest", "biggest", "most expensive"]

_METRIC_KEYWORDS = [
    "bao nhiêu",
    "tổng",
    "hết",
    "mất",
    "chi bao nhiêu",
    "tốn bao nhiêu",
    "thống kê",
    "hạn mức",
    "ngân sách",
    "how much",
    "total",
    "summary",
    "spending",
    "spent",
    "income",
    "budget",
    "cap",
    "limit",
]

_ENGLISH_MONTH_MAP: Dict[str, int] = {
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sept": 9,
    "sep": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}


def get_month_range(year: int, month: int) -> Tuple[datetime, datetime]:
    start_date = datetime(year, month, 1, 0, 0, 0)
    if month == 12:
        end_date = datetime(year + 1, 1, 1, 0, 0, 0) - timedelta(microseconds=1)
    else:
        end_date = datetime(year, month + 1, 1, 0, 0, 0) - timedelta(microseconds=1)
    return start_date, end_date


def _shift_months(year: int, month: int, delta_months: int) -> Tuple[int, int]:
    total = (year * 12 + (month - 1)) + delta_months
    return total // 12, (total % 12) + 1


def get_quarter_range(year: int, quarter: int) -> Tuple[datetime, datetime]:
    start_month = (quarter - 1) * 3 + 1
    end_month = start_month + 2
    start_date, _ = get_month_range(year, start_month)
    _, end_date = get_month_range(year, end_month)
    return start_date, end_date


def get_year_range(year: int) -> Tuple[datetime, datetime]:
    return (
        datetime(year, 1, 1, 0, 0, 0),
        datetime(year + 1, 1, 1, 0, 0, 0) - timedelta(microseconds=1),
    )


# Backward-compatible alias
_get_month_range = get_month_range


class VietnameseNormalizer:
    """
    Parses conversational Vietnamese (and bilingual English) queries to extract temporal bounds,
    spending categories, and analysis intents.
    """

    def __init__(
        self,
        reference_time: Optional[datetime] = None,
        taxonomy: str = "vietnamese",
        category_aliases: Optional[Dict[str, str]] = None,
    ):
        self._fixed_reference_time = reference_time
        self.taxonomy = taxonomy
        if category_aliases is not None:
            self.category_aliases = dict(category_aliases)
        elif taxonomy == "budgetbot":
            self.category_aliases = dict(BUDGETBOT_CATEGORY_ALIASES)
        elif taxonomy == "vietnamese":
            self.category_aliases = dict(CATEGORY_ALIASES)
        else:
            raise ValueError(f"Unknown taxonomy '{taxonomy}'. Expected 'vietnamese' or 'budgetbot'.")

    @property
    def reference_time(self) -> datetime:
        """Returns the fixed reference time if configured, otherwise the live current time."""
        return self._fixed_reference_time or datetime.now()

    def parse_temporal_scopes(
        self,
        query: str,
        now: Optional[datetime] = None,
    ) -> List[TemporalScope]:
        q = query.lower()
        ref = now or self.reference_time
        scopes: List[TemporalScope] = []

        def _add_scope(scope: TemporalScope) -> None:
            if not any(sc.period_key == scope.period_key for sc in scopes):
                scopes.append(scope)

        # 1. Multi-month rolling windows: "3 tháng gần nhất", "last 3 months", "past 2 months"
        multi_month_match = re.search(
            r"\b(\d{1,2})\s*tháng\s*(?:gần nhất|gần đây|vừa qua|qua)\b", q
        )
        en_multi_month_match = re.search(r"\b(?:last|past)\s+(\d{1,2})\s+months?\b", q)
        active_multi_match = multi_month_match or en_multi_month_match
        matched_multi_month = False
        if active_multi_match:
            n_months = int(active_multi_match.group(1))
            if 2 <= n_months <= 24:
                matched_multi_month = True
                wants_breakdown = any(
                    kw in q
                    for kw in [
                        "so sánh",
                        "xu hướng",
                        "từng tháng",
                        "qua các tháng",
                        "compare",
                        "trend",
                        "monthly",
                        "by month",
                    ]
                )
                if wants_breakdown:
                    # Emit newest-to-oldest discrete monthly scopes for multi-period comparison
                    for offset in range(n_months):
                        y, m = _shift_months(ref.year, ref.month, -offset)
                        s, e = get_month_range(y, m)
                        _add_scope(
                            TemporalScope(
                                start_date=s,
                                end_date=e,
                                label=f"Tháng {m:02d}/{y}",
                                period_key=f"{y}-{m:02d}",
                            )
                        )
                else:
                    start_y, start_m = _shift_months(ref.year, ref.month, -(n_months - 1))
                    s, _ = get_month_range(start_y, start_m)
                    _, e = get_month_range(ref.year, ref.month)
                    _add_scope(
                        TemporalScope(
                            start_date=s,
                            end_date=e,
                            label=f"{n_months} tháng gần nhất ({start_m:02d}/{start_y} - {ref.month:02d}/{ref.year})",
                            period_key=f"LAST-{n_months}M",
                        )
                    )

        # 2. Explicit quarters: "quý 2/2026", "quý 1", "q2/2026"
        quarter_matches = re.findall(r"\b(?:quý|q)\s*([1-4])(?:[\/\-](\d{4}))?\b", q)
        for q_str, y_str in quarter_matches:
            q_num = int(q_str)
            year = int(y_str) if y_str else ref.year
            s, e = get_quarter_range(year, q_num)
            _add_scope(
                TemporalScope(
                    start_date=s,
                    end_date=e,
                    label=f"Quý {q_num}/{year}",
                    period_key=f"{year}-Q{q_num}",
                )
            )

        # Relative quarters: "quý này", "quý trước"
        curr_q = (ref.month - 1) // 3 + 1
        if "quý này" in q or "quý hiện tại" in q or "this quarter" in q:
            s, e = get_quarter_range(ref.year, curr_q)
            _add_scope(
                TemporalScope(
                    start_date=s,
                    end_date=e,
                    label=f"Quý {curr_q}/{ref.year}",
                    period_key=f"{ref.year}-Q{curr_q}",
                )
            )
        if "quý trước" in q or "quý vừa rồi" in q or "last quarter" in q or "previous quarter" in q:
            prev_q = 4 if curr_q == 1 else curr_q - 1
            prev_q_y = ref.year - 1 if curr_q == 1 else ref.year
            s, e = get_quarter_range(prev_q_y, prev_q)
            _add_scope(
                TemporalScope(
                    start_date=s,
                    end_date=e,
                    label=f"Quý {prev_q}/{prev_q_y}",
                    period_key=f"{prev_q_y}-Q{prev_q}",
                )
            )

        # 3. Explicit months: "tháng 5/2026", "t4", bare "2026-05", bare "05/2026", English month names
        pattern_month_year = re.findall(r"\b(?:tháng|t)\s*(\d{1,2})(?:[\/\-](\d{4}))?\b", q)
        if pattern_month_year:
            for m_str, y_str in pattern_month_year:
                month = int(m_str)
                if 1 <= month <= 12:
                    year = int(y_str) if y_str else ref.year
                    if f"tháng {m_str}" in q or f"tháng {month}" in q or f"t{m_str}" in q:
                        s, e = get_month_range(year, month)
                        _add_scope(
                            TemporalScope(
                                start_date=s,
                                end_date=e,
                                label=f"Tháng {month:02d}/{year}",
                                period_key=f"{year}-{month:02d}",
                            )
                        )

        # Mask full dates and quarter strings before matching bare YYYY-MM / MM/YYYY
        q_bare = re.sub(r"\b(?:quý|q)\s*[1-4](?:[\/\-]\d{4})?\b", " ", q)
        q_bare = re.sub(r"\b\d{1,2}[\/\-]\d{1,2}[\/\-]\d{4}\b", " ", q_bare)
        q_bare = re.sub(r"\b\d{4}[\/\-]\d{1,2}[\/\-]\d{1,2}\b", " ", q_bare)

        for y_str, m_str in re.findall(r"(?<!\d[\/\-])\b(\d{4})[\/\-](0?[1-9]|1[0-2])\b(?![\/\-]\d)", q_bare):
            yr, mo = int(y_str), int(m_str)
            if 1990 <= yr <= 2100:
                s, e = get_month_range(yr, mo)
                _add_scope(
                    TemporalScope(
                        start_date=s,
                        end_date=e,
                        label=f"Tháng {mo:02d}/{yr}",
                        period_key=f"{yr}-{mo:02d}",
                    )
                )

        for m_str, y_str in re.findall(r"(?<!\d[\/\-])\b(0?[1-9]|1[0-2])[\/\-](\d{4})\b(?![\/\-]\d)", q_bare):
            mo, yr = int(m_str), int(y_str)
            if 1990 <= yr <= 2100:
                s, e = get_month_range(yr, mo)
                _add_scope(
                    TemporalScope(
                        start_date=s,
                        end_date=e,
                        label=f"Tháng {mo:02d}/{yr}",
                        period_key=f"{yr}-{mo:02d}",
                    )
                )

        # English month names ("March 2026", "in April", "May 2026")
        # Require explicit preposition, year, or capitalized 'May' to avoid colliding with Vietnamese "may".
        en_month_pattern = (
            r"\b(?:(?P<prep>in|for|of|during|on|vs|versus|from|to)\s+)?"
            r"(?P<month>january|february|march|april|may|june|july|august|september|sept|october|november|december|"
            r"jan|feb|mar|apr|jun|jul|aug|sep|oct|nov|dec)"
            r"(?:\s+(?P<year>\d{4}))?\b"
        )
        for m_obj in re.finditer(en_month_pattern, query, flags=re.IGNORECASE):
            raw_month = m_obj.group("month")
            prep = m_obj.group("prep")
            y_str = m_obj.group("year")
            if raw_month.lower() == "may" and not prep and not y_str and raw_month[0] != "M":
                continue
            if len(raw_month) == 3 and raw_month.lower() != "may" and not prep and not y_str:
                continue
            mo = _ENGLISH_MONTH_MAP[raw_month.lower()]
            yr = int(y_str) if y_str else ref.year
            s, e = get_month_range(yr, mo)
            _add_scope(
                TemporalScope(
                    start_date=s,
                    end_date=e,
                    label=f"Tháng {mo:02d}/{yr}",
                    period_key=f"{yr}-{mo:02d}",
                )
            )

        # 4. Relative month terms (skip "tháng qua" if already consumed by "N tháng qua")
        if (
            "tháng này" in q
            or "tháng hiện tại" in q
            or "this month" in q
            or "current month" in q
        ):
            s, e = get_month_range(ref.year, ref.month)
            _add_scope(
                TemporalScope(
                    start_date=s,
                    end_date=e,
                    label=f"Tháng {ref.month:02d}/{ref.year}",
                    period_key=f"{ref.year}-{ref.month:02d}",
                )
            )

        has_prev_month = (
            "tháng trước" in q
            or "tháng vừa rồi" in q
            or ("tháng qua" in q and not matched_multi_month)
            or "last month" in q
            or "previous month" in q
        )
        if has_prev_month:
            prev_y, prev_m = _shift_months(ref.year, ref.month, -1)
            s, e = get_month_range(prev_y, prev_m)
            _add_scope(
                TemporalScope(
                    start_date=s,
                    end_date=e,
                    label=f"Tháng {prev_m:02d}/{prev_y}",
                    period_key=f"{prev_y}-{prev_m:02d}",
                )
            )

        # 5. Relative week terms
        if "tuần này" in q or "this week" in q or "current week" in q:
            start_of_week = ref - timedelta(days=ref.weekday())
            start_of_week = datetime(start_of_week.year, start_of_week.month, start_of_week.day, 0, 0, 0)
            end_of_week = start_of_week + timedelta(days=7) - timedelta(microseconds=1)
            _add_scope(
                TemporalScope(
                    start_date=start_of_week,
                    end_date=end_of_week,
                    label="Tuần này",
                    period_key=f"W-{ref.isocalendar()[1]}",
                )
            )

        if "tuần trước" in q or "tuần rồi" in q or "last week" in q or "previous week" in q:
            start_of_week = ref - timedelta(days=ref.weekday() + 7)
            start_of_week = datetime(start_of_week.year, start_of_week.month, start_of_week.day, 0, 0, 0)
            end_of_week = start_of_week + timedelta(days=7) - timedelta(microseconds=1)
            _add_scope(
                TemporalScope(
                    start_date=start_of_week,
                    end_date=end_of_week,
                    label="Tuần trước",
                    period_key="W-prev",
                )
            )

        # 6. Relative day terms: "hôm nay", "hôm qua", "today", "yesterday"
        if "hôm nay" in q or re.search(r"\btoday\b", q):
            day_start = datetime(ref.year, ref.month, ref.day, 0, 0, 0)
            day_end = day_start + timedelta(days=1) - timedelta(microseconds=1)
            _add_scope(
                TemporalScope(
                    start_date=day_start,
                    end_date=day_end,
                    label=f"Hôm nay ({ref.strftime('%d/%m/%Y')})",
                    period_key=ref.strftime("%Y-%m-%d"),
                )
            )

        if "hôm qua" in q or re.search(r"\byesterday\b", q):
            yest = ref - timedelta(days=1)
            day_start = datetime(yest.year, yest.month, yest.day, 0, 0, 0)
            day_end = day_start + timedelta(days=1) - timedelta(microseconds=1)
            _add_scope(
                TemporalScope(
                    start_date=day_start,
                    end_date=day_end,
                    label=f"Hôm qua ({yest.strftime('%d/%m/%Y')})",
                    period_key=yest.strftime("%Y-%m-%d"),
                )
            )

        # 7. Yearly scopes (only if no narrower month/quarter/day scope already matched)
        if not scopes:
            if "năm nay" in q or "năm hiện tại" in q or "this year" in q:
                s, e = get_year_range(ref.year)
                _add_scope(
                    TemporalScope(
                        start_date=s,
                        end_date=e,
                        label=f"Năm {ref.year}",
                        period_key=str(ref.year),
                    )
                )
            if "năm ngoái" in q or "năm trước" in q or "last year" in q or "previous year" in q:
                s, e = get_year_range(ref.year - 1)
                _add_scope(
                    TemporalScope(
                        start_date=s,
                        end_date=e,
                        label=f"Năm {ref.year - 1}",
                        period_key=str(ref.year - 1),
                    )
                )
            for y_str in re.findall(r"\b(?:năm|in)\s+(\d{4})\b", q):
                yr = int(y_str)
                if 1990 <= yr <= 2100:
                    s, e = get_year_range(yr)
                    _add_scope(
                        TemporalScope(
                            start_date=s,
                            end_date=e,
                            label=f"Năm {yr}",
                            period_key=str(yr),
                        )
                    )

        # 8. Explicit all-time scope when no narrower scope matched
        if not scopes and any(
            kw in q
            for kw in (
                "all time",
                "all-time",
                "toàn bộ",
                "toan bo",
                "tất cả các tháng",
                "tat ca cac thang",
                "từ trước đến nay",
                "tu truoc den nay",
            )
        ):
            _add_scope(
                TemporalScope(
                    start_date=datetime(2000, 1, 1, 0, 0, 0),
                    end_date=datetime(2100, 12, 31, 23, 59, 59),
                    label="Toàn bộ thời gian",
                    period_key="ALL",
                )
            )

        # Default fallback to current month if no temporal scope mentioned
        if not scopes:
            s, e = get_month_range(ref.year, ref.month)
            _add_scope(
                TemporalScope(
                    start_date=s,
                    end_date=e,
                    label=f"Tháng {ref.month:02d}/{ref.year}",
                    period_key=f"{ref.year}-{ref.month:02d}",
                )
            )

        return scopes

    def extract_categories(self, query: str) -> List[str]:
        q = query.lower()
        matched: List[str] = []
        for alias, canonical in self.category_aliases.items():
            if re.search(r"\b" + re.escape(alias) + r"\b", q):
                if canonical not in matched:
                    matched.append(canonical)
        return matched

    @staticmethod
    def _has_keyword(q: str, keywords: List[str]) -> bool:
        for kw in keywords:
            if " " in kw or any(ord(ch) > 127 for ch in kw):
                if kw in q:
                    return True
            else:
                if re.search(r"\b" + re.escape(kw) + r"\b", q):
                    return True
        return False

    def detect_intent(self, query: str, scopes: List[TemporalScope]) -> Tuple[str, bool]:
        """
        Intent precedence (first match wins):
        1. Two or more explicit periods, or an explicit comparison marker -> comparison
        2. Strong anomaly vocabulary ("bất thường", "đột biến", ...)       -> anomaly_check
        3. Any other comparative word ("tăng", "giảm", "hơn", ...)         -> comparison
        4. Superlatives ("lớn nhất", "cao nhất", ...)                      -> anomaly_check
        5. Metric vocabulary ("bao nhiêu", "tổng", ...)                    -> metric_lookup
        6. Otherwise                                                       -> semantic_search
        """
        q = query.lower()
        # Do not treat budget-cap comparisons ("so với hạn mức", "vs budget") as multi-period comparisons
        q_cmp = re.sub(
            r"\b(?:so\s+với|so|với|hơn|compared?\s+to|vs\.?|versus)\s+(?:hạn\s+mức|ngân\s+sách|cap|budget|limit)\b",
            " ",
            q,
        )

        if len(scopes) > 1 or self._has_keyword(q_cmp, _EXPLICIT_COMPARISON_KEYWORDS) or re.search(r"\bvs\.?\b", q_cmp):
            return "comparison", True

        if self._has_keyword(q, _STRONG_ANOMALY_KEYWORDS):
            return "anomaly_check", False

        if self._has_keyword(q_cmp, _COMPARATIVE_KEYWORDS):
            return "comparison", True

        if self._has_keyword(q, _SUPERLATIVE_KEYWORDS):
            return "anomaly_check", False

        if self._has_keyword(q, _METRIC_KEYWORDS):
            return "metric_lookup", False

        return "semantic_search", False

    def normalize(self, query: str) -> NormalizedQuery:
        now = self.reference_time
        scopes = self.parse_temporal_scopes(query, now=now)
        categories = self.extract_categories(query)
        intent, is_comparative = self.detect_intent(query, scopes)

        # If comparative but only 1 scope parsed (e.g. "so với tháng trước" when current month is implied)
        if is_comparative and len(scopes) == 1:
            curr_s, curr_e = get_month_range(now.year, now.month)
            curr_scope = TemporalScope(
                start_date=curr_s,
                end_date=curr_e,
                label=f"Tháng {now.month:02d}/{now.year}",
                period_key=f"{now.year}-{now.month:02d}",
            )
            if scopes[0].period_key != curr_scope.period_key:
                scopes.insert(0, curr_scope)
            else:
                prev_y, prev_m = _shift_months(now.year, now.month, -1)
                prev_s, prev_e = get_month_range(prev_y, prev_m)
                scopes.append(
                    TemporalScope(
                        start_date=prev_s,
                        end_date=prev_e,
                        label=f"Tháng {prev_m:02d}/{prev_y}",
                        period_key=f"{prev_y}-{prev_m:02d}",
                    )
                )

        return NormalizedQuery(
            original_query=query,
            intent=intent,  # type: ignore
            is_comparative=is_comparative,
            temporal_scopes=scopes,
            target_categories=categories,
        )
