"""
Automated Evaluation Suite for BudgetBot PFM RAG.
Implements ADR 0011: Quantitative validation of Faithfulness, Context Precision, and Context Recall,
optional native RAGAS integration, and thesis-ready Markdown/LaTeX table exporters.
"""

from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from pfm_rag.engine import BudgetRAGEngine
from pfm_rag.schema import Transaction
from pfm_rag.verification import FaithfulnessVerifier


def load_benchmark_transactions(user_id: str = "eval_user_01") -> List[Transaction]:
    """
    Synthesizes a realistic 2-month Vietnamese personal expense history for evaluation.
    """
    txs: List[Transaction] = []

    # === THÁNG 04/2026 ===
    txs.append(Transaction(id="t04_inc", user_id=user_id, date=datetime(2026, 4, 1, 9, 0), amount=15000000.0, category="Lương", description="Lương công ty tháng 4", is_income=True))
    txs.append(Transaction(id="t04_rent", user_id=user_id, date=datetime(2026, 4, 2, 10, 0), amount=3000000.0, category="Hóa đơn & Nhà ở", description="Tiền trọ tháng 4", is_income=False))
    txs.append(Transaction(id="t04_trans", user_id=user_id, date=datetime(2026, 4, 5, 8, 30), amount=850000.0, category="Di chuyển", description="Đổ xăng và grab di chuyển", is_income=False))
    txs.append(Transaction(id="t04_shop", user_id=user_id, date=datetime(2026, 4, 12, 14, 0), amount=1200000.0, category="Mua sắm", description="Mua sắm quần áo Shopee", is_income=False))
    txs.append(Transaction(id="t04_food", user_id=user_id, date=datetime(2026, 4, 20, 19, 0), amount=3800000.0, category="Ăn uống", description="Tổng tiền ăn uống tháng 4", is_income=False))
    txs.append(Transaction(id="t04_ent", user_id=user_id, date=datetime(2026, 4, 28, 20, 0), amount=350000.0, category="Giải trí", description="Xem phim CGV", is_income=False))

    # === THÁNG 05/2026 ===
    txs.append(Transaction(id="t05_inc", user_id=user_id, date=datetime(2026, 5, 1, 9, 0), amount=15000000.0, category="Lương", description="Lương công ty tháng 5", is_income=True))
    txs.append(Transaction(id="t05_rent", user_id=user_id, date=datetime(2026, 5, 2, 10, 0), amount=3000000.0, category="Hóa đơn & Nhà ở", description="Tiền thuê nhà tháng 5", is_income=False))
    txs.append(Transaction(id="t05_bill", user_id=user_id, date=datetime(2026, 5, 3, 11, 0), amount=500000.0, category="Hóa đơn & Nhà ở", description="Tiền điện nước internet", is_income=False))
    txs.append(Transaction(id="t05_trans1", user_id=user_id, date=datetime(2026, 5, 4, 7, 30), amount=500000.0, category="Di chuyển", description="Đổ xăng xe máy", is_income=False))
    txs.append(Transaction(id="t05_trans2", user_id=user_id, date=datetime(2026, 5, 10, 18, 0), amount=450000.0, category="Di chuyển", description="Grab đi làm", is_income=False))
    txs.append(Transaction(id="t05_food_max", user_id=user_id, date=datetime(2026, 5, 15, 19, 30), amount=850000.0, category="Ăn uống", description="Nhà hàng Hải sản", is_income=False))
    for i in range(1, 18):
        txs.append(
            Transaction(
                id=f"t05_food_{i}",
                user_id=user_id,
                date=datetime(2026, 5, min(28, i * 2), 12, 0),
                amount=200000.0,
                category="Ăn uống",
                description=f"Ăn trưa cơm văn phòng ngày {i*2}",
                is_income=False,
            )
        )
    txs.append(Transaction(id="t05_ent1", user_id=user_id, date=datetime(2026, 5, 8, 20, 0), amount=400000.0, category="Giải trí", description="Xem phim CGV cuối tuần", is_income=False))
    txs.append(Transaction(id="t05_ent2", user_id=user_id, date=datetime(2026, 5, 22, 21, 0), amount=200000.0, category="Giải trí", description="Cafe Highland", is_income=False))
    txs.append(Transaction(id="t05_med", user_id=user_id, date=datetime(2026, 5, 18, 16, 0), amount=200000.0, category="Y tế & Sức khỏe", description="Mua thuốc tại nhà thuốc Long Châu", is_income=False))
    txs.append(Transaction(id="t05_misc", user_id=user_id, date=datetime(2026, 5, 25, 15, 0), amount=1000000.0, category="Khác", description="Chi phí đám cưới bạn", is_income=False))

    return txs


def _escape_latex(text: str) -> str:
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
    }
    out = text
    for k, v in replacements.items():
        out = out.replace(k, v)
    return out


class EvaluationRunner:
    """
    Executes benchmark evaluation against the dataset and compiles quantitative thesis reports
    (supporting both deterministic verification and optional native RAGAS LLM-as-judge scoring).
    """

    def __init__(self, dataset_path: Optional[str] = None):
        if not dataset_path:
            dataset_path = str(Path(__file__).parent / "dataset.json")
        with open(dataset_path, "r", encoding="utf-8") as f:
            self.dataset = json.load(f)

    @staticmethod
    def _run_ragas_scoring(records: List[Dict[str, Any]]) -> Dict[str, float]:
        """
        Integrates the open-source RAGAS framework when `use_ragas=True`.
        Install optional dependencies via: pip install 'pfm-rag[eval]'
        """
        try:
            from datasets import Dataset
            from ragas import evaluate
            from ragas.metrics import context_precision, context_recall, faithfulness
        except ImportError as exc:
            raise ImportError(
                "Native RAGAS evaluation requires 'ragas' and 'datasets'. "
                "Install with: pip install 'pfm-rag[eval]'"
            ) from exc

        hf_dataset = Dataset.from_dict(
            {
                "question": [r["question"] for r in records],
                "answer": [r["answer"] for r in records],
                "contexts": [r["contexts"] for r in records],
                "ground_truth": [r["ground_truth"] for r in records],
            }
        )
        ragas_result = evaluate(
            dataset=hf_dataset,
            metrics=[faithfulness, context_precision, context_recall],
        )
        df = ragas_result.to_pandas()
        return {
            "ragas_faithfulness": round(float(df["faithfulness"].mean()), 4),
            "ragas_context_precision": round(float(df["context_precision"].mean()), 4),
            "ragas_context_recall": round(float(df["context_recall"].mean()), 4),
        }

    def run_benchmark(
        self,
        engine: BudgetRAGEngine,
        user_id: str = "eval_user_01",
        use_ragas: bool = False,
    ) -> Dict[str, Any]:
        results = []
        ragas_records = []
        faithfulness_scores = []
        precision_scores = []
        recall_scores = []

        for item in self.dataset:
            qid = item["id"]
            question = item["question"]
            exp_period = item.get("expected_period")
            exp_category = item.get("expected_category")
            gt_metric = item.get("ground_truth_metric")
            gt_answer = item.get("ground_truth_answer", "")

            resp = engine.ask(user_id, question)

            # 1. Faithfulness score directly from verification gate
            faithfulness = resp.faithfulness_score
            faithfulness_scores.append(faithfulness)

            # 2. Context Precision: strict match against expected period & category
            matched_context = 0
            total_checks = 0
            if exp_period:
                total_checks += 1
                trace_periods = [
                    s.get("period_key")
                    for s in resp.execution_trace.get("temporal_scopes", [])
                ]
                if exp_period in trace_periods:
                    matched_context += 1

            if exp_category:
                total_checks += 1
                trace_cats = resp.execution_trace.get("target_categories", [])
                if exp_category in trace_cats:
                    matched_context += 1

            ctx_precision = (matched_context / total_checks) if total_checks > 0 else 1.0
            precision_scores.append(ctx_precision)

            # 3. Context Recall: check whether ground-truth metric exists in verified facts
            known_facts = FaithfulnessVerifier.collect_known_facts(
                resp.metrics, resp.evidence_transactions
            )
            if gt_metric is None:
                ctx_recall = 1.0
            else:
                gt_val = float(gt_metric)
                found = any(
                    abs(gt_val - fact) <= max(1.0, 0.01 * abs(fact)) for fact in known_facts
                )
                ctx_recall = 1.0 if found else 0.0
            recall_scores.append(ctx_recall)

            # Collect contexts for optional RAGAS LLM-as-judge evaluation
            contexts = [json.dumps(resp.metrics, ensure_ascii=False)] + [
                f"{t.date.strftime('%d/%m/%Y')} | {t.category} | {t.description} | {t.amount}"
                for t in resp.evidence_transactions
            ]
            ragas_records.append(
                {
                    "question": question,
                    "answer": resp.answer,
                    "contexts": contexts,
                    "ground_truth": gt_answer,
                }
            )

            results.append(
                {
                    "id": qid,
                    "question": question,
                    "answer": resp.answer,
                    "faithfulness": faithfulness,
                    "context_precision": round(ctx_precision, 2),
                    "context_recall": round(ctx_recall, 2),
                    "verification_status": resp.verification_status,
                }
            )

        avg_faithfulness = sum(faithfulness_scores) / len(faithfulness_scores) if faithfulness_scores else 0.0
        avg_precision = sum(precision_scores) / len(precision_scores) if precision_scores else 0.0
        avg_recall = sum(recall_scores) / len(recall_scores) if recall_scores else 0.0

        summary: Dict[str, Any] = {
            "total_questions": len(self.dataset),
            "llm_mode": "mock" if engine.is_using_mock_llm else "live",
            "evaluation_backend": "ragas" if use_ragas else "deterministic",
            "mean_faithfulness": round(avg_faithfulness, 4),
            "mean_context_precision": round(avg_precision, 4),
            "mean_context_recall": round(avg_recall, 4),
            "target_faithfulness_met": avg_faithfulness >= 0.80,
            "detailed_results": results,
        }

        if use_ragas:
            ragas_scores = self._run_ragas_scoring(ragas_records)
            summary["ragas_scores"] = ragas_scores
            summary["mean_faithfulness"] = ragas_scores["ragas_faithfulness"]
            summary["mean_context_precision"] = ragas_scores["ragas_context_precision"]
            summary["mean_context_recall"] = ragas_scores["ragas_context_recall"]
            summary["target_faithfulness_met"] = summary["mean_faithfulness"] >= 0.80

        return summary

    @staticmethod
    def to_markdown_table(summary: Dict[str, Any], include_details: bool = False) -> str:
        """
        Formats evaluation summary (and optionally per-question breakdown) as thesis-ready Markdown.
        """
        lines = [
            "### Kết quả đánh giá định lượng BudgetBot PFM RAG",
            "",
            "| Chỉ số đánh giá (Metric) | Kết quả | Mục tiêu | Trạng thái |",
            "| :--- | :---: | :---: | :---: |",
            f"| **Faithfulness** | {summary['mean_faithfulness'] * 100:.2f}% | >= 80.00% | {'ĐẠT' if summary['target_faithfulness_met'] else 'CHƯA ĐẠT'} |",
            f"| **Context Precision** | {summary['mean_context_precision'] * 100:.2f}% | >= 80.00% | {'ĐẠT' if summary['mean_context_precision'] >= 0.80 else 'CHƯA ĐẠT'} |",
            f"| **Context Recall** | {summary['mean_context_recall'] * 100:.2f}% | >= 80.00% | {'ĐẠT' if summary['mean_context_recall'] >= 0.80 else 'CHƯA ĐẠT'} |",
            "",
            f"*Tổng số câu hỏi: {summary['total_questions']} | Chế độ LLM: `{summary['llm_mode']}` | Backend: `{summary['evaluation_backend']}`*",
        ]
        if include_details and summary.get("detailed_results"):
            lines.extend(
                [
                    "",
                    "| ID | Câu hỏi | Faithfulness | Precision | Recall | Gate |",
                    "| :--- | :--- | :---: | :---: | :---: | :---: |",
                ]
            )
            for r in summary["detailed_results"]:
                q_short = r["question"].replace("|", "\\|")
                lines.append(
                    f"| {r['id']} | {q_short} | {r['faithfulness']:.2f} | "
                    f"{r['context_precision']:.2f} | {r['context_recall']:.2f} | {r['verification_status']} |"
                )
        return "\n".join(lines)

    @staticmethod
    def to_latex_table(summary: Dict[str, Any]) -> str:
        """
        Formats evaluation summary as a thesis-ready LaTeX table (booktabs style).
        """
        faith_pct = f"{summary['mean_faithfulness'] * 100:.2f}\\%"
        prec_pct = f"{summary['mean_context_precision'] * 100:.2f}\\%"
        rec_pct = f"{summary['mean_context_recall'] * 100:.2f}\\%"
        backend = _escape_latex(str(summary["evaluation_backend"]))
        llm_mode = _escape_latex(str(summary["llm_mode"]))

        return "\n".join(
            [
                r"\begin{table}[htbp]",
                r"\centering",
                rf"\caption{{Kết quả đánh giá hệ thống BudgetBot PFM RAG ({summary['total_questions']} kịch bản, chế độ {llm_mode}, backend {backend})}}",
                r"\label{tab:pfm-rag-evaluation}",
                r"\begin{tabular}{lcc}",
                r"\toprule",
                r"\textbf{Chỉ số (Metric)} & \textbf{Kết quả} & \textbf{Ngưỡng mục tiêu} \\",
                r"\midrule",
                rf"Faithfulness & {faith_pct} & $\ge 80.00\%$ \\",
                rf"Context Precision & {prec_pct} & $\ge 80.00\%$ \\",
                rf"Context Recall & {rec_pct} & $\ge 80.00\%$ \\",
                r"\bottomrule",
                r"\end{tabular}",
                r"\end{table}",
            ]
        )


def run_standalone_evaluation(
    use_ragas: bool = False,
    markdown_out: Optional[str] = None,
    latex_out: Optional[str] = None,
) -> Dict[str, Any]:
    print("=== ĐANG KHỞI CHẠY BENCHMARK ĐÁNH GIÁ HỆ THỐNG RAG CHO KHÓA LUẬN TỐT NGHIỆP ===")
    ref_time = datetime(2026, 5, 31, 23, 59, 59)
    engine = BudgetRAGEngine(reference_time=ref_time)

    txs = load_benchmark_transactions("eval_user_01")
    engine.sync_transactions("eval_user_01", txs)
    print(f"-> Đã đồng bộ {len(txs)} giao dịch mẫu tháng 04/2026 và 05/2026 vào SQLite và ChromaDB.")
    if engine.is_using_mock_llm:
        print("-> CẢNH BÁO: Đang chạy bằng MockLLMProvider (chưa đặt OPENAI_API_KEY). Điểm Faithfulness không phản ánh LLM thực tế.")

    runner = EvaluationRunner()
    summary = runner.run_benchmark(engine, "eval_user_01", use_ragas=use_ragas)

    md_table = runner.to_markdown_table(summary)
    print("\n" + md_table)

    if markdown_out:
        Path(markdown_out).write_text(
            runner.to_markdown_table(summary, include_details=True), encoding="utf-8"
        )
        print(f"\n-> Đã xuất bảng Markdown ra: {markdown_out}")

    if latex_out:
        Path(latex_out).write_text(runner.to_latex_table(summary), encoding="utf-8")
        print(f"-> Đã xuất bảng LaTeX ra: {latex_out}")

    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="BudgetBot PFM RAG Evaluation Harness")
    parser.add_argument("--ragas", action="store_true", help="Use native RAGAS LLM-as-judge evaluation")
    parser.add_argument("--markdown", type=str, default=None, help="Output path for Markdown report table")
    parser.add_argument("--latex", type=str, default=None, help="Output path for LaTeX report table")
    args = parser.parse_args()
    run_standalone_evaluation(
        use_ragas=args.ragas,
        markdown_out=args.markdown,
        latex_out=args.latex,
    )
