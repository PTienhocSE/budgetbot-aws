"""
Vietnamese Bank Statement CSV Importer.
Implements ADR 0013: Normalizes exports from Vietcombank, MB Bank, TPBank, or generic CSVs.
"""

from __future__ import annotations

import csv
from datetime import datetime
import io
import re
from typing import List
import uuid

from pfm_rag.schema import Transaction

# Mapping candidate column names to standard keys
DATE_COLUMNS = ["ngày giao dịch", "ngày", "date", "transaction date", "thời gian", "ngay_gd"]
AMOUNT_COLUMNS = ["số tiền", "số tiền ghi nợ", "amount", "debit", "ghi nợ", "so_tien"]
INCOME_COLUMNS = ["số tiền ghi có", "credit", "ghi có", "thu nhập"]
DESC_COLUMNS = ["nội dung", "nội dung giao dịch", "diễn giải", "description", "details", "noi_dung"]
CAT_COLUMNS = ["danh mục", "category", "loại chi tiêu", "danh_muc"]


class BankCSVImporter:
    """
    Parses and normalizes varied CSV personal bank statements into canonical Transaction objects.
    """

    @staticmethod
    def _parse_date(date_str: str) -> datetime:
        date_str = date_str.strip()
        formats = [
            "%d/%m/%Y %H:%M:%S",
            "%d/%m/%Y %H:%M",
            "%d/%m/%Y",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d",
            "%d-%m-%Y",
            "%d.%m.%Y",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(date_str, fmt)
            except ValueError:
                continue
        return datetime.now()

    @staticmethod
    def _clean_amount(val_str: str) -> float:
        if not val_str:
            return 0.0
        cleaned = re.sub(r"[^\d,\.\-]", "", val_str)
        if "." in cleaned and "," in cleaned:
            if cleaned.rfind(",") > cleaned.rfind("."):
                # 1.000,50
                cleaned = cleaned.replace(".", "").replace(",", ".")
            else:
                # 1,000.50
                cleaned = cleaned.replace(",", "")
        elif "." in cleaned:
            parts = cleaned.split(".")
            if len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
                cleaned = cleaned.replace(".", "")
        elif "," in cleaned:
            parts = cleaned.split(",")
            if len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
                cleaned = cleaned.replace(",", "")
            else:
                cleaned = cleaned.replace(",", ".")

        try:
            return abs(float(cleaned))
        except ValueError:
            return 0.0

    @classmethod
    def parse_csv(
        cls,
        csv_content: str,
        user_id: str,
        default_wallet: str = "Tài khoản ngân hàng",
    ) -> List[Transaction]:
        # Strip UTF-8 BOM commonly present in Vietnamese bank / Excel CSV exports
        normalized_csv = csv_content.lstrip("\ufeff")
        reader = csv.DictReader(io.StringIO(normalized_csv))
        if not reader.fieldnames:
            return []

        field_map = {}
        for col in reader.fieldnames:
            if not col:
                continue
            col_lower = col.strip().lower()
            if col_lower in DATE_COLUMNS and "date" not in field_map:
                field_map["date"] = col
            elif col_lower in AMOUNT_COLUMNS and "amount" not in field_map:
                field_map["amount"] = col
            elif col_lower in INCOME_COLUMNS and "income" not in field_map:
                field_map["income"] = col
            elif col_lower in DESC_COLUMNS and "desc" not in field_map:
                field_map["desc"] = col
            elif col_lower in CAT_COLUMNS and "cat" not in field_map:
                field_map["cat"] = col

        transactions: List[Transaction] = []
        for row in reader:
            raw_date = (row.get(field_map.get("date", "")) or "").strip()
            date_val = cls._parse_date(raw_date)
            desc = (row.get(field_map.get("desc", "")) or "").strip()
            cat = (row.get(field_map.get("cat", "")) or "Khác").strip() or "Khác"

            exp_amt = cls._clean_amount(row.get(field_map.get("amount", "")) or "")
            inc_amt = cls._clean_amount(row.get(field_map.get("income", "")) or "")

            is_income = False
            amount = exp_amt
            if inc_amt > 0 and exp_amt == 0:
                is_income = True
                amount = inc_amt
            elif exp_amt == 0 and inc_amt == 0:
                continue

            tx = Transaction(
                id=f"tx_{uuid.uuid4().hex[:12]}",
                user_id=user_id,
                date=date_val,
                amount=amount,
                category=cat,
                description=desc,
                wallet_type=default_wallet,
                is_income=is_income,
            )
            transactions.append(tx)

        return transactions
