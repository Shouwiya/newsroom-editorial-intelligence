"""Interactive, local-only synthetic retrieval demo. No generation or live database access."""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

from app.services.synthetic_reranker import MiniLMScorer, rerank
from app.services.synthetic_retrieval import LocalBGE, Retriever, build_index


def corpus_organization(database: Path) -> str:
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as connection:
        rows = connection.execute("SELECT id FROM organizations").fetchall()
    if len(rows) != 1:
        raise ValueError("Demo requires exactly one isolated synthetic organization")
    return str(rows[0][0])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--question", help="Run once instead of opening the interactive prompt")
    args = parser.parse_args()
    database = Path("data/ai-beta-corpus/synthetic-transcripts.sqlite3")
    organization = corpus_organization(database)
    encoder = LocalBGE(Path("data/synthetic-retrieval-model"))
    index = Path("data/ai-beta-index")
    if not (index / "index.json").exists():
        print("Building isolated synthetic index; first launch may take a few minutes.")
        build_index(database, organization, index, encoder)
    retriever = Retriever(database, organization, index, encoder)
    scorer = MiniLMScorer(Path("data/synthetic-reranker-model"))
    print("\nNEWSROOM AI BETA - FICTIONAL SYNTHETIC TRANSCRIPTS ONLY")
    print("BGE + FAISS top 10 -> MiniLM reranker. No generated answers.")
    print("Scores are relevance, NOT confidence. Candidates may not answer your question.")
    print("No calibrated gate for this regenerated corpus; published evaluation is separate.")
    print("Try: Which two school totals appear in Public Forum's Brindle leaflet account?")
    print("Type exit to quit. No API, worker or real YouTube records are used.\n")
    while True:
        try:
            question = args.question if args.question is not None else input("Question: ")
        except (EOFError, KeyboardInterrupt):
            break
        if question.strip().lower() in {"exit", "quit"}:
            break
        if not question.strip():
            if args.question is not None:
                parser.error("Question must not be blank")
            continue
        result = rerank(retriever, question, scorer, Path("data/ai-beta-results"))
        for number, hit in enumerate(result["reranked"][:3], 1):
            print(
                f"\n[{number}] SYNTHETIC | original FAISS rank {hit['faiss_rank']} | "
                f"reranker {hit['reranker_score']:.3f}"
            )
            print(
                f"Transcript {hit['transcript_id']} | "
                f"{hit['start_ms'] / 1000:.0f}-{hit['end_ms'] / 1000:.0f} seconds"
            )
            print(hit["embedding_text"])
        print(f"\nCached reranking: {result['cache_hit']}\n")
        if args.question is not None:
            break


if __name__ == "__main__":
    main()
