"""Quantitative RAG evaluation harness for BudgetBot integrated with pfm_rag."""

from __future__ import annotations

import argparse
from datetime import datetime
import gc
from pathlib import Path
import tempfile

from pfm_rag.adapters.providers import MockEmbeddingProvider, MockLLMProvider
from pfm_rag.adapters.vector import ChromaVectorAdapter
from pfm_rag.engine import BudgetRAGEngine
from pfm_rag.evaluation.runner import EvaluationRunner
from pfm_rag.normalizer import VietnameseNormalizer

from src.adapters.userstore import SQLiteUserStore
from src.rag.db_adapter import BudgetBotDatabaseAdapter
from src.rag.service import BudgetBotRAGService


def seed_budgetbot_eval_transactions(userstore: SQLiteUserStore, user_id: str) -> int:
    """Seeds deterministic 2-month data matching sample_data/eval_rag.json across all 10 categories."""
    rows = [
        # === 2026-04 ===
        {"date": "2026-04-01", "description": "Luong cong ty thang 4", "amount": 20000000.0, "category": "Income"},
        {"date": "2026-04-02", "description": "Chuyen khoan tien nha thang 4", "amount": -3500000.0, "category": "Transfer"},
        {"date": "2026-04-05", "description": "Do xang va Grab thang 4", "amount": -850000.0, "category": "Transport"},
        {"date": "2026-04-12", "description": "Mua sam Shopee thang 4", "amount": -1200000.0, "category": "Shopping"},
        {"date": "2026-04-20", "description": "An uong thang 4", "amount": -3600000.0, "category": "Food"},
        {"date": "2026-04-25", "description": "Netflix thang 4", "amount": -260000.0, "category": "Subscriptions"},
        {"date": "2026-04-28", "description": "Xem phim CGV thang 4", "amount": -350000.0, "category": "Entertainment"},
        # === 2026-05 ===
        {"date": "2026-05-01", "description": "Luong cong ty thang 5", "amount": 22000000.0, "category": "Income"},
        {"date": "2026-05-02", "description": "Chuyen khoan tien nha thang 5", "amount": -3500000.0, "category": "Transfer"},
        {"date": "2026-05-03", "description": "Tien dien nuoc internet FPT T5", "amount": -600000.0, "category": "Utilities"},
        {"date": "2026-05-04", "description": "Do xang Petrolimex", "amount": -500000.0, "category": "Transport"},
        {"date": "2026-05-10", "description": "Grab di lam", "amount": -450000.0, "category": "Transport"},
        {"date": "2026-05-15", "description": "Nha hang Hai san Be Man", "amount": -850000.0, "category": "Food"},
        {"date": "2026-05-12", "description": "Gia han Netflix & Spotify", "amount": -260000.0, "category": "Subscriptions"},
        {"date": "2026-05-16", "description": "Mua do Uniqlo & Shopee", "amount": -1500000.0, "category": "Shopping"},
        {"date": "2026-05-18", "description": "Mua thuoc nha thuoc Long Chau", "amount": -400000.0, "category": "Health"},
        {"date": "2026-05-22", "description": "Xem phim CGV cuoi tuan", "amount": -450000.0, "category": "Entertainment"},
        {"date": "2026-05-25", "description": "Chi phi dam cuoi ban", "amount": -1000000.0, "category": "Other"},
    ]
    for idx in range(1, 11):
        rows.append(
            {
                "date": f"2026-05-{idx * 2:02d}",
                "description": f"Com van phong ngay {idx * 2}",
                "amount": -200000.0,
                "category": "Food",
            }
        )
    for row in rows:
        userstore.add_transaction(user_id, row)
    return len(rows)


def run_eval(
    use_mock: bool = False,
    use_ragas: bool = False,
    markdown_out: str | None = None,
    latex_out: str | None = None,
) -> dict:
    user_id = "eval_budgetbot_01"
    ref_time = datetime(2026, 5, 31, 23, 59, 59)

    with tempfile.TemporaryDirectory(prefix="budgetbot-rag-eval-", ignore_cleanup_errors=True) as tmpdir:
        db_file = str(Path(tmpdir) / "eval.db")
        userstore = SQLiteUserStore(db_file)
        try:
            inserted = seed_budgetbot_eval_transactions(userstore, user_id)

            if use_mock:
                emb = MockEmbeddingProvider()
                llm = MockLLMProvider()
                vec = ChromaVectorAdapter(
                    embedding_provider=emb,
                    collection_name="budgetbot_eval_mock",
                )
                engine = BudgetRAGEngine(
                    db_adapter=BudgetBotDatabaseAdapter(userstore),
                    vector_adapter=vec,
                    llm_provider=llm,
                    embedding_provider=emb,
                    normalizer=VietnameseNormalizer(reference_time=ref_time, taxonomy="budgetbot"),
                    allow_mock_fallback=True,
                )
                rag_service = BudgetBotRAGService(userstore, engine=engine)
            else:
                rag_service = BudgetBotRAGService(
                    userstore,
                    chroma_dir=str(Path(tmpdir) / "chroma"),
                )
                rag_service.engine.normalizer = VietnameseNormalizer(
                    reference_time=ref_time, taxonomy="budgetbot"
                )

            chunks_indexed = rag_service.reindex_user(user_id)
            health = rag_service.health_info()
            llm_label = (
                "mock"
                if health["llm_mode"] == "mock"
                else f"live/{health['llm_framework']}"
            )
            print(
                f"Indexed {inserted} transactions into {chunks_indexed} chunks "
                f"(LLM={llm_label})."
            )

            dataset_path = str(Path(__file__).resolve().parent / "sample_data" / "eval_rag.json")
            runner = EvaluationRunner(dataset_path=dataset_path)
            summary = runner.run_benchmark(rag_service.engine, user_id=user_id, use_ragas=use_ragas)

            print("\n" + runner.to_markdown_table(summary, include_details=True))

            if markdown_out:
                Path(markdown_out).write_text(
                    runner.to_markdown_table(summary, include_details=True),
                    encoding="utf-8",
                )
            if latex_out:
                Path(latex_out).write_text(runner.to_latex_table(summary), encoding="utf-8")

            return summary
        finally:
            try:
                userstore.conn.close()
            except Exception:
                pass
            gc.collect()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="BudgetBot Integrated RAG Evaluation")
    parser.add_argument("--mock", action="store_true", help="Force offline MockLLM/MockEmbedding")
    parser.add_argument("--ragas", action="store_true", help="Run native RAGAS LLM-as-judge scoring")
    parser.add_argument("--markdown", type=str, default=None, help="Output Markdown table path")
    parser.add_argument("--latex", type=str, default=None, help="Output LaTeX table path")
    args = parser.parse_args()
    run_eval(
        use_mock=args.mock,
        use_ragas=args.ragas,
        markdown_out=args.markdown,
        latex_out=args.latex,
    )
