"""AI adapters. BudgetBot uses direct InvokeModel — no KB / no RAG.

Interface:
    categorize(description, amount, date) -> {"category": str, "confidence": "high|medium|low"}
"""
import datetime
import json
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)


CATEGORIES = [
    "Food", "Transport", "Shopping", "Utilities", "Entertainment",
    "Health", "Subscriptions", "Income", "Transfer", "Other",
]


CATEGORIZE_PROMPT = """Categorize the following transaction into exactly one category.
Categories: {categories}

IMPORTANT GUIDELINES:
- If the transaction is about receiving money, salary, or incoming transfers (e.g., "nhận", "lương", "được chuyển", "thu", "lì xì"), you MUST categorize it as "Income".
- If a transfer explicitly mentions a consumption purpose (e.g., "chuyển khoản ăn xôi", "CK 50k tiền nhậu", "chuyển khoản mua đồ", "CK tiền điện"), categorize it into that expense category (Food, Shopping, Utilities, etc.), NOT "Transfer".
- Use "Transfer" ONLY for internal account transfers, e-wallet top-ups/withdrawals, savings, debt repayment/lending, rent, or P2P transfers with no clear consumption purpose (e.g., "CK den Nguyen Van A", "Nap vi MoMo", "Chuyen tien tra no").
- If the transaction is about spending or outgoing money (e.g., "mua", "trả", "chi", "ăn", "uống", "đóng"), categorize it into the most appropriate expense category (Food, Transport, etc.).
- IMPORTANT FOR CONFIDENCE: If the description looks like an opaque transaction code (e.g., 'FT0024...', 'TRX...', random alphanumeric strings with no obvious meaning) or is highly ambiguous, assign confidence "low". Otherwise, if it's somewhat ambiguous, assign "medium". Usually assign "high".

Transaction: "{description}"
Amount: {amount}
Date: {date}

Respond with JSON only. No explanation.
{{"category": "<category>", "confidence": "high|medium|low"}}"""


EXTRACT_TRANSACTIONS_PROMPT = """Extract all financial transactions from the following text (e.g. from a PDF bank statement).
Categories: {categories}

IMPORTANT GUIDELINES:
- If the transaction is about receiving money, salary, or incoming transfers (or positive amounts), categorize it as "Income".
- If a transfer explicitly mentions a consumption purpose (e.g., "chuyển khoản ăn xôi", "CK tiền nhậu", "CK mua đồ"), categorize it into that expense category (Food, Shopping, etc.), NOT "Transfer".
- Use "Transfer" ONLY for internal transfers, e-wallet top-ups/withdrawals, savings, debt repayment/lending, rent, or P2P transfers without a clear consumption purpose.
- If the transaction is about spending or outgoing money (or negative amounts), categorize it into the most appropriate expense category.
- Ensure dates are formatted as YYYY-MM-DD. If year is missing, assume current year.
- Ensure amounts are positive absolute numbers. The sign is determined by the category later.
- IMPORTANT FOR CONFIDENCE: If the description looks like an opaque transaction code (e.g., 'FT0024...', 'TRX...', random alphanumeric strings with no obvious meaning), assign confidence "low". Otherwise, if it's somewhat ambiguous, assign "medium". Usually assign "high".

Text:
{text}

Respond strictly with a JSON array of objects. No markdown formatting, no explanations.
[
  {{"date": "YYYY-MM-DD", "description": "...", "amount": 12345.67, "category": "...", "confidence": "high|medium|low"}}
]
"""


def _parse_json_response(text: str) -> dict:
    """Extract first JSON object from LLM response. Falls back to Other if invalid."""
    text = text.strip()
    # Strip markdown code fences if present
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\n?|```$", "", text, flags=re.MULTILINE).strip()
    match = re.search(r"\{[^}]+\}", text, re.DOTALL)
    if match:
        try:
            obj = json.loads(match.group())
            if obj.get("category") in CATEGORIES:
                return {
                    "category": obj.get("category", "Other"),
                    "confidence": obj.get("confidence", "medium"),
                    "engine": "bedrock"
                }
        except json.JSONDecodeError:
            pass
    return {"category": "Other", "confidence": "low", "engine": "bedrock"}


class BedrockAI:
    def __init__(self, region: str, model_id: str):
        import boto3
        self.runtime = boto3.client("bedrock-runtime", region_name=region)
        self.model_id = model_id

    def categorize(self, description: str, amount: float, date: str) -> dict:
        prompt = CATEGORIZE_PROMPT.format(
            categories=", ".join(CATEGORIES),
            description=description,
            amount=amount,
            date=date,
        )
        resp = self.runtime.converse(
            modelId=self.model_id,
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            inferenceConfig={"maxTokens": 100, "temperature": 0.0},
        )
        text = resp["output"]["message"]["content"][0]["text"]
        return _parse_json_response(text)

    def extract_transactions_from_text(self, text: str) -> list:
        prompt = EXTRACT_TRANSACTIONS_PROMPT.format(
            categories=", ".join(CATEGORIES),
            text=text,
        )
        resp = self.runtime.converse(
            modelId=self.model_id,
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            inferenceConfig={"maxTokens": 2000, "temperature": 0.0},
        )
        reply = resp["output"]["message"]["content"][0]["text"].strip()
        if "```" in reply:
            reply = re.sub(r"^```(?:json)?\n?|```$", "", reply, flags=re.MULTILINE).strip()
        try:
            arr = json.loads(reply)
            if isinstance(arr, list):
                valid_txns = []
                for item in arr:
                    if "date" in item and "description" in item and "amount" in item:
                        cat = item.get("category", "Other")
                        if cat not in CATEGORIES:
                            cat = "Other"
                        valid_txns.append({
                            "date": str(item["date"]),
                            "description": str(item["description"]),
                            "amount": float(item["amount"]),
                            "category": cat,
                            "confidence": item.get("confidence", "medium"),
                            "engine": "bedrock"
                        })
                return valid_txns
        except Exception:
            pass
        return []

    def chat(self, user_id: str, message: str, userstore, history: list[dict] = None) -> str:
        from datetime import datetime, timezone
        current_date = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        system_prompt = f"""You are BudgetBot, a helpful AI financial coach. Today is {current_date}.
    Always answer in the same language as the user.
    You can use tools to fetch the user's spending summary or specific transactions.
    Always use tools if the user asks about spending, income, last month's totals, category breakdowns, or trends.
    Answer the user's exact question, not a generic summary.
    If the user asks about a specific category such as food, transport, shopping, utilities, health, subscriptions, or entertainment:
    - call get_transactions with the matching category and month if present
    - sum the returned transaction amounts before answering
    - list out the detailed transaction line-items (date, description, amount formatted in VND) in a clear bulleted list
    - do not answer with the top category or the overall total unless the user asked for it
    If the user asks about trends across 3 months:
    - fetch each of the last 3 months separately using get_spending_summary
    - compare the monthly totals and mention whether the trend is up, down, or flat
    - include 3 brief savings ideas tied to the observed categories
    Give a concise, friendly, and actionable answer based on the data.
    Markdown is allowed when it helps readability, but keep it concise and practical."""
        
        tool_config = {
            "tools": [
                {
                    "toolSpec": {
                        "name": "get_spending_summary",
                        "description": "Fetch the user's spending summary (total and by category). If no month is provided, returns all-time summary.",
                        "inputSchema": {
                            "json": {
                                "type": "object",
                                "properties": {
                                    "month": {
                                        "type": "string",
                                        "description": "The month in YYYY-MM format. Leave empty for all-time summary."
                                    }
                                }
                            }
                        }
                    }
                },
                {
                    "toolSpec": {
                        "name": "get_transactions",
                        "description": "Fetch a list of specific transactions. Use this if the user asks for detailed line-items.",
                        "inputSchema": {
                            "json": {
                                "type": "object",
                                "properties": {
                                    "month": {
                                        "type": "string",
                                        "description": "The month in YYYY-MM format."
                                    },
                                    "category": {
                                        "type": "string",
                                        "description": "Filter by category (e.g. Food, Transport, Utilities)."
                                    }
                                }
                            }
                        }
                    }
                }
            ]
        }

        messages = []
        if history:
            for msg in history[-10:]:
                role = msg.get("role")
                content = msg.get("content")
                if role in ("user", "assistant") and content:
                    messages.append({
                        "role": role,
                        "content": [{"text": str(content)}]
                    })

        messages.append({
            "role": "user",
            "content": [{"text": message}]
        })
        
        max_loops = 3
        loops = 0
        while loops < max_loops:
            loops += 1
            resp = self.runtime.converse(
                modelId=self.model_id,
                messages=messages,
                system=[{"text": system_prompt}],
                toolConfig=tool_config,
                inferenceConfig={"maxTokens": 2000, "temperature": 0.7},
            )
            
            stop_reason = resp["stopReason"]
            output_message = resp["output"]["message"]
            messages.append(output_message)
            
            if stop_reason == "tool_use":
                tool_results = []
                for content_block in output_message.get("content", []):
                    if "toolUse" in content_block:
                        tool_use = content_block["toolUse"]
                        tool_name = tool_use["name"]
                        tool_input = tool_use["input"]
                        tool_id = tool_use["toolUseId"]
                        
                        try:
                            if tool_name == "get_spending_summary":
                                month = tool_input.get("month")
                                data = userstore.summary(user_id, month=month)
                            elif tool_name == "get_transactions":
                                month = tool_input.get("month")
                                category = tool_input.get("category")
                                data = userstore.list_transactions(user_id, month=month, category=category)
                            else:
                                data = {"error": f"Unknown tool: {tool_name}"}
                        except Exception as e:
                            data = {"error": str(e)}
                            
                        tool_results.append({
                            "toolResult": {
                                "toolUseId": tool_id,
                                "content": [{"json": data}]
                            }
                        })
                
                messages.append({"role": "user", "content": tool_results})
            else:
                for content_block in output_message.get("content", []):
                    if "text" in content_block:
                        return content_block["text"]
                return "No response generated."
                
        return "Sorry, I had to stop thinking to save time. Please ask again!"


class HybridAI:
    """Bedrock-first AI with LocalAI fallback for offline/dev runs."""

    def __init__(self, region: str, model_id: str):
        self.primary = BedrockAI(region=region, model_id=model_id)
        self.fallback = LocalAI()

    def categorize(self, description: str, amount: float, date: str) -> dict:
        try:
            local_res = self.fallback.categorize(description, amount, date)
            if local_res.get("category") != "Other":
                return local_res
        except Exception:
            pass

        try:
            return self.primary.categorize(description, amount, date)
        except Exception as e:
            logger.error(f"Primary AI failed: {e}. Falling back.")
            return {"category": "Other", "confidence": "low", "engine": "fallback"}

    def chat(self, user_id: str, message: str, userstore, history: list[dict] = None) -> str:
        try:
            return self.primary.chat(user_id, message, userstore, history=history)
        except Exception as e:
            logger.exception(f"Primary AI chat failed: {e}")
            return self.fallback.chat(user_id, message, userstore, history=history)

    def extract_transactions_from_text(self, text: str) -> list:
        try:
            return self.primary.extract_transactions_from_text(text)
        except Exception as e:
            logger.exception(f"Primary AI extract_transactions_from_text failed: {e}")
            return self.fallback.extract_transactions_from_text(text)


class LocalAI:
    """Rule-based categorizer. Keyword matching only. Use for development."""

    # Order matters: first match wins.
    # 1. Income comes first (incoming money / salary / refunds).
    # 2. Subscriptions BEFORE Entertainment ("Netflix monthly subscription" -> Subscriptions).
    # 3. Specific expense categories BEFORE Transfer so "chuyển khoản ăn xôi" / "chuyển khoản mua đồ"
    #    classify by consumption purpose (Food / Shopping) rather than payment method (Transfer).
    # Bilingual keywords: supports both English and Vietnamese bank statement descriptions
    KEYWORDS = {
        "Income": [
            "salary", "deposit credit", "payroll", "incoming transfer", "bonus",
            "lương", "luong", "thu nhập", "thu nhap", "tiền thưởng", "tien thuong",
            "nhận tiền", "nhan tien", "tra luong", "nhận chuyển khoản", "nhan chuyen khoan",
            "hoàn tiền", "hoan tien", "lì xì", "li xi"
        ],
        "Subscriptions": [
            "subscription", "netflix", "spotify", "openai", "chatgpt", "anthropic",
            "claude", "github", "icloud", "google one", "cursor", "youtube premium",
            "microsoft 365", "thuê bao", "thue bao", "gia hạn"
        ],
        "Food": [
            "restaurant", "cafe", "coffee", "cf", "caphe", "starbucks", "highlands", "phở", "pho", "food",
            "grab food", "grabfood", "shopee food", "shopeefood", "lunch", "dinner", "bakery",
            "cà phê", "ca phe", "cơm", "com", "bún", "bun", "ăn uống", "an uong",
            "quán ăn", "quan an", "nhà hàng", "nha hang", "trà sữa", "tra sua",
            "phúc long", "phuc long", "kfc", "lotteria", "mcdonald", "xôi", "xoi",
            "bánh mì", "banh mi", "ăn sáng", "an sang", "ăn trưa", "an trua",
            "ăn tối", "an toi", "tiền ăn", "tien an", "nhậu", "tiền nhậu", "tien nhau",
            "bữa lẩu", "bua lau"
        ],
        "Transport": [
            "grab", "uber", "be", "xanh sm", "taxi", "metro", "bus", "petrol", "shell",
            "vinfast", "fuel", "xăng", "xang", "gửi xe", "gui xe", "vé xe", "ve xe",
            "mai linh", "gojek"
        ],
        "Shopping": [
            "shopee", "lazada", "tiki", "amazon", "store", "mall", "vincom", "shop",
            "siêu thị", "sieu thi", "mua sắm", "mua sam", "bách hóa", "winmart",
            "coopmart", "lotte mart", "aeon", "big c", "topmarket",
            "mua đồ", "mua do", "mua áo", "mua ao", "mua quần", "mua quan", "mua sách", "mua sach",
            "mua hoa", "bó hoa", "bo hoa", "quà tặng", "qua tang", "tặng quà", "tang qua", "mua quà"
        ],
        "Utilities": [
            "electric", "evn", "water", "internet", "viettel", "vnpt", "fpt", "utility",
            "tiền điện", "tien dien", "tiền nước", "tien nuoc", "tiền mạng", "tien mang",
            "sawaco", "mobifone", "vinaphone"
        ],
        "Entertainment": [
            "cinema", "cgv", "lotte cinema", "concert", "game", "steam", "nintendo",
            "rạp phim", "rap phim", "vé xem phim", "ve xem phim", "karaoke", "du lịch"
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
            "trả nợ", "tra no", "cho vay", "phòng trọ", "phong tro", "thuê nhà", "thue nha"
        ],
    }

    @staticmethod
    def _keyword_matches(kw: str, text_lower: str) -> bool:
        """Match keyword on word boundaries so 'pho' does not match 'phong' or 'com' match 'vincom'."""
        return bool(re.search(rf"(?<!\w){re.escape(kw.strip())}(?!\w)", text_lower))

    def categorize(self, description: str, amount: float, date: str) -> dict:
        desc_lower = description.lower()
        for category, keywords in self.KEYWORDS.items():
            if category == "Income" and amount is not None and amount < 0:
                continue
            for kw in keywords:
                if self._keyword_matches(kw, desc_lower):
                    # Đã có trong từ khoá thì chắc chắn đúng, confidence = high
                    return {
                        "category": category,
                        "confidence": "high",
                        "confidence_level": "high",
                        "confidence_score": 0.95,
                        "engine": "local"
                    }
        # Fallback to trained NLP Machine Learning predictor
        try:
            from src.nlp.predictor import predict_transaction
            pred = predict_transaction(description, amount=amount)
            return {
                "category": pred["category"],
                "confidence": pred["confidence_level"],
                "confidence_score": pred["confidence"],
                "confidence_level": pred["confidence_level"],
                "engine": pred.get("engine", "nlp_ml"),
            }
        except Exception as e:
            logger.warning(f"Fallback to Other because NLP predictor failed: {e}")
            return {
                "category": "Other",
                "confidence": "low",
                "confidence_level": "low",
                "confidence_score": 0.20,
                "engine": "local"
            }

    def extract_transactions_from_text(self, text: str) -> list:
        # Fallback LocalAI cannot extract transactions from raw text reliably
        return []

    def chat(self, user_id: str, message: str, userstore, history: list[dict] = None) -> str:
        msg = message.lower()
        import re

        # Handle the /coach prompt which expects a JSON object with insights and suggested_caps
        if "financial data" in msg or "spending summary" in msg or msg.startswith("analyze"):
            from src.adapters import caps as caps_store
            from src import advisor

            caps = caps_store.get_caps(user_id)
            forecast = advisor.build_forecast(user_id=user_id, userstore=userstore, caps=caps)
            insights = []

            def _fmt(val: float) -> str:
                return f"{abs(val):,.0f}".replace(",", ".") + "đ"

            if forecast["current_income"] > 0:
                if forecast["projected_net"] >= 0:
                    insights.append({
                        "title": "Dự báo cuối tháng khả quan",
                        "description": f"Với tốc độ chi {_fmt(forecast['daily_burn_rate'])}/ngày, cuối tháng bạn dự kiến còn dư khoảng {_fmt(forecast['projected_net'])} từ thu nhập {_fmt(forecast['current_income'])}.",
                        "type": "positive",
                        "actionable_steps": ["Trích ngay khoản dư dự kiến vào mục tiêu tiết kiệm khi nhận lương."],
                    })
                else:
                    insights.append({
                        "title": "Cảnh báo thâm hụt cuối tháng",
                        "description": f"Dự kiến tổng chi cuối tháng đạt {_fmt(forecast['projected_expense'])}, vượt thu nhập {_fmt(forecast['current_income'])} khoảng {_fmt(abs(forecast['projected_net']))}.",
                        "type": "warning",
                        "actionable_steps": [
                            "Giảm ngay các khoản mua sắm và giải trí không thiết yếu trong những ngày còn lại.",
                            "Kiểm tra bảng dự báo hạn mức để giữ mức chi tối đa mỗi ngày.",
                        ],
                    })

            risk_caps = [c for c in forecast["cap_forecasts"] if c["status"] in ("exceeded", "at_risk")]
            if risk_caps:
                top_risk = risk_caps[0]
                insights.append({
                    "title": f"Nguy cơ vượt hạn mức {top_risk['category']}",
                    "description": f"Danh mục {top_risk['category']} đã chi {_fmt(top_risk['spent'])} / hạn mức {_fmt(top_risk['cap'])}, dự báo cuối tháng đạt {_fmt(top_risk['projected_spend'])}.",
                    "type": "warning",
                    "actionable_steps": [
                        f"Giới hạn chi tiêu {top_risk['category']} tối đa {_fmt(top_risk['safe_daily_allowance'])}/ngày từ nay đến cuối tháng."
                    ],
                })

            if forecast["recurring_leaks"]:
                leak = forecast["recurring_leaks"][0]
                insights.append({
                    "title": f"Phát hiện khoản chi lặp lại: {leak['pattern']}",
                    "description": f"Bạn đã chi {leak['count']} lần trong tháng này với tổng {_fmt(leak['total_amount'])} (~{_fmt(leak['annualized_impact'])}/năm).",
                    "type": "neutral",
                    "actionable_steps": [f"Rà soát lại tần suất chi cho '{leak['pattern']}' để cắt giảm 20-30%."],
                })

            if not insights:
                insights.append({
                    "title": "Sẵn sàng theo dõi tài chính",
                    "description": "Hãy thêm giao dịch hoặc nhập sao kê tháng này để cố vấn phân tích sâu hơn tốc độ chi và gợi ý hạn mức.",
                    "type": "neutral",
                    "actionable_steps": ["Thiết lập hạn mức cho Food và Shopping ở tab Hạn mức & Cảnh báo."],
                })

            suggested_caps = [
                {
                    "category": item["category"],
                    "suggested_cap": item["suggested_cap"],
                    "reason": f"Đã chi {_fmt(item['spent'])} (dự kiến {_fmt(item['projected_spend'])} cuối tháng) nhưng chưa đặt hạn mức.",
                }
                for item in forecast["uncapped_top_categories"]
            ]
            return json.dumps({"insights": insights, "suggested_caps": suggested_caps}, ensure_ascii=False)

        def _previous_month() -> str:
            today = datetime.date.today().replace(day=1)
            last_day_previous_month = today - datetime.timedelta(days=1)
            return last_day_previous_month.strftime("%Y-%m")

        def _current_month() -> str:
            return datetime.date.today().strftime("%Y-%m")

        if any(kw in msg for kw in ("tháng trước", "last month", "previous month")):
            month = _previous_month()
        elif any(kw in msg for kw in ("tháng này", "this month", "current month")):
            month = _current_month()
        else:
            month = None

        if month == _previous_month():
            period_text = "tháng trước"
        elif month == _current_month():
            period_text = "tháng này"
        else:
            period_text = "toàn bộ dữ liệu"

        expense_keywords = (
            "spending",
            "summary",
            "tổng",
            "chi tiêu",
            "thống kê",
            "chi bao nhiêu",
            "ăn uống",
            "ăn uong",
            "food",
            "spent",
        )
        income_keywords = (
            "income",
            "thu nhập",
            "doanh thu",
            "lương",
            "salary",
            "nhập",
        )

        def _extract_category() -> str | None:
            category_map = [
                ("Food", ("ăn uống", "an uong", "food", "ăn", "uong", "thực phẩm")),
                ("Transport", ("di chuyển", "transport", "xe", "grab", "taxi", "bus", "metro")),
                ("Shopping", ("mua sắm", "shopping", "shop", "shopee", "lazada", "tiki")),
                ("Utilities", ("hóa đơn", "utilities", "điện", "nước", "internet", "evn", "fpt", "vnpt")),
                ("Entertainment", ("giải trí", "entertainment", "movie", "cinema", "game", "concert")),
                ("Health", ("sức khỏe", "health", "bệnh viện", "pharmacy", "clinic", "thuốc")),
                ("Subscriptions", ("subscription", "gói", "đăng ký", "netflix", "spotify", "chatgpt")),
            ]
            for category, keywords in category_map:
                if any(keyword in msg for keyword in keywords):
                    return category
            return None

        if any(keyword in msg for keyword in income_keywords):
            summary = userstore.summary(user_id, month=month)
            if not summary:
                return "Bạn chưa có giao dịch nào được lưu trữ. Hãy tải sao kê hoặc thêm giao dịch trước nhé!"

            income_total = sum(v['total'] for v in summary.values() if v['total'] > 0)
            if income_total <= 0:
                return f"Mình chưa ghi nhận khoản thu nhập nào trong **{period_text}**."

            formatted_income = f"{income_total:,.0f}".replace(",", ".")
            return (
                f"### Tổng Thu Nhập ({period_text})\n\n"
                f"- **Tổng thu:** `+{formatted_income}đ`\n"
            )
            
        if any(keyword in msg for keyword in expense_keywords):
            summary = userstore.summary(user_id, month=month)
            if not summary:
                return "Bạn chưa có giao dịch nào được lưu trữ. Hãy tải sao kê hoặc thêm giao dịch trước nhé!"

            target_category = _extract_category()
            if target_category:
                category_total = float(summary.get(target_category, {}).get("total", 0.0))
                if category_total < 0:
                    all_txns = userstore.list_transactions(user_id, month=month)
                    txns = [t for t in all_txns if t.get("category", "").lower() == target_category.lower()]
                    rows = ["| Ngày | Nội dung | Số tiền |", "| :--- | :--- | ---: |"]
                    for t in txns[:15]:
                        amt = float(t.get("amount", 0))
                        formatted_amt = f"{abs(amt):,.0f}".replace(",", ".")
                        desc = str(t.get("description", "")).replace("|", "/")
                        rows.append(f"| {t.get('date')} | {desc} | **-{formatted_amt}đ** |")
                    if len(txns) > 15:
                        rows.append(f"| ... | *Và {len(txns) - 15} giao dịch khác* | |")

                    table_str = "\n".join(rows)
                    formatted_category_total = f"{-category_total:,.0f}".replace(",", ".")
                    return (
                        f"### Báo cáo chi tiêu: {target_category} ({period_text})\n\n"
                        f"- **Tổng chi:** `-{formatted_category_total}đ` ({len(txns)} giao dịch)\n\n"
                        f"{table_str}"
                    )
                return f"Trong **{period_text}**, chưa có khoản chi nào thuộc danh mục **{target_category}**."
            
            expenses = {k: v['total'] for k, v in summary.items() if v['total'] < 0}
            if not expenses:
                return "Bạn chưa có khoản chi tiêu nào trong kỳ này. Quản lý tài chính rất tốt!"
                
            top_cat = min(expenses, key=expenses.get)
            total_expense = sum(expenses.values())
            income_total = sum(v['total'] for v in summary.values() if v['total'] > 0)

            formatted_total_expense = f"{-total_expense:,.0f}".replace(",", ".")
            formatted_top_cat = f"{-expenses[top_cat]:,.0f}".replace(",", ".")
            period_text_expense = "toàn bộ dữ liệu" if period_text == "toàn bộ dữ liệu" else period_text

            sorted_cats = sorted(expenses.items(), key=lambda x: x[1])
            cat_rows = ["| Danh mục | Số tiền | Tỷ trọng |", "| :--- | ---: | ---: |"]
            abs_total = abs(total_expense) or 1.0
            for cat_name, cat_val in sorted_cats:
                amt_fmt = f"{-cat_val:,.0f}".replace(",", ".")
                pct = (-cat_val / abs_total) * 100
                cat_rows.append(f"| **{cat_name}** | -{amt_fmt}đ | {pct:.1f}% |")

            income_line = f" | **Thu nhập:** `+{f'{income_total:,.0f}'.replace(',', '.')}đ`" if income_total > 0 else ""
            return (
                f"### Tóm tắt chi tiêu ({period_text_expense})\n\n"
                f"- **Tổng chi tiêu:** `-{formatted_total_expense}đ`{income_line}\n"
                f"- **Chi nhiều nhất:** **{top_cat}** (`-{formatted_top_cat}đ`)\n\n"
                + "\n".join(cat_rows)
            )
            
        elif re.search(r"\b(hi|hello|chào|xin chào)\b", msg):
            return "Xin chào! Mình là BudgetBot AI 🤖. Mình có thể giúp bạn xem thống kê chi tiêu nhanh chóng. Bạn muốn hỏi gì nào?"
            
        else:
            return f"**LocalAI** chỉ hỗ trợ một số câu lệnh cơ bản. Bạn vừa hỏi: '{message}'. Để trò chuyện phức tạp hơn, tài khoản AWS của bạn cần được mở giới hạn (Quota) trên Bedrock."


class NLPAI:
    """Production NLP Machine Learning AI adapter for BudgetBot.

    Utilizes the trained TF-IDF vectorizer and classifier model (Logistic Regression / Linear SVC)
    via `src.nlp.predictor.predict_transaction` for offline, low-latency transaction categorization.
    """

    def __init__(self):
        from src.nlp.predictor import predict_transaction
        self._predict_fn = predict_transaction
        self._chat_fallback = LocalAI()

    def categorize(self, description: str, amount: float = 0.0, date: str = "") -> dict:
        pred = self._predict_fn(description, amount=amount)
        return {
            "category": pred["category"],
            "confidence": pred["confidence_level"],  # "high" | "medium" | "low"
            "confidence_score": pred["confidence"],  # float [0.0, 1.0]
            "confidence_level": pred["confidence_level"],
            "engine": pred.get("engine", "nlp_ml"),
        }

    def extract_transactions_from_text(self, text: str) -> list:
        return []

    def chat(self, user_id: str, message: str, userstore, history: list[dict] = None) -> str:
        return self._chat_fallback.chat(user_id, message, userstore, history=history)

