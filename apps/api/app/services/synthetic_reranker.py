"""Local cross-encoder stage for synthetic-only retrieval; raw logits, never probabilities."""

from __future__ import annotations

import importlib
import json
import math
import os
import time
import uuid
from pathlib import Path
from typing import Any, Protocol

from app.services.synthetic_retrieval import Retriever, digest

MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"


class PairScorer(Protocol):
    identity: str

    def score(self, question: str, passages: list[str]) -> list[float]: ...


class MiniLMScorer:
    identity = f"{MODEL}@{REVISION}:raw-logits:full-context-v1"

    def __init__(self, cache: Path) -> None:
        self.torch = importlib.import_module("torch")
        transformers = importlib.import_module("transformers")
        self.torch.set_num_threads(min(4, os.cpu_count() or 1))
        self.tokenizer = transformers.AutoTokenizer.from_pretrained(
            MODEL, revision=REVISION, cache_dir=str(cache), trust_remote_code=False
        )
        self.model = (
            transformers.AutoModelForSequenceClassification.from_pretrained(
                MODEL,
                revision=REVISION,
                cache_dir=str(cache),
                trust_remote_code=False,
                use_safetensors=True,
            )
            .to("cpu")
            .eval()
        )

    def score(self, question: str, passages: list[str]) -> list[float]:
        result: list[float] = []
        for offset in range(0, len(passages), 4):
            batch = passages[offset : offset + 4]
            encoded = self.tokenizer([question] * len(batch), batch, truncation=False)
            if any(
                len(ids) > self.model.config.max_position_embeddings for ids in encoded["input_ids"]
            ):
                raise ValueError(
                    "Query/passage pair exceeds reranker context; no silent truncation"
                )
            features = self.tokenizer.pad(encoded, padding=True, return_tensors="pt")
            with self.torch.inference_mode():
                logits = self.model(**features).logits.reshape(-1).tolist()
            result.extend(float(value) for value in logits)
        return result


def rerank(retriever: Retriever, question: str, scorer: PairScorer, cache: Path) -> dict[str, Any]:
    start = time.perf_counter()
    candidates = retriever.search(question, 10)
    retrieval_ms = (time.perf_counter() - start) * 1000
    identity = {
        "organization_id": retriever.organization_id,
        "snapshot": retriever.manifest["snapshot"],
        "encoder": retriever.manifest["encoder"],
        "reranker": scorer.identity,
        "question": question,
        "chunks": [(c["chunk_id"], digest(c["embedding_text"])) for c in candidates],
    }
    key = digest(identity)
    path = cache / f"{key}.json"
    start = time.perf_counter()
    cached = path.exists()
    if cached:
        record = json.loads(path.read_text(encoding="utf-8"))
        if record["key"] != key or record["checksum"] != digest(record["scores"]):
            raise ValueError("Reranker cache integrity failure")
        scores = record["scores"]
    else:
        # Only the raw question and source context, never evaluation annotations.
        scores = scorer.score(question, [c["embedding_text"] for c in candidates])
    if len(scores) != len(candidates) or not all(math.isfinite(float(s)) for s in scores):
        raise ValueError("Invalid reranker scores")
    retriever.check_fresh()
    if not cached:
        cache.mkdir(parents=True, exist_ok=True)
        temporary = cache / f"{key}-{uuid.uuid4().hex}.tmp"
        temporary.write_text(
            json.dumps({"key": key, "scores": scores, "checksum": digest(scores)}), encoding="utf-8"
        )
        os.replace(temporary, path)
    ranked = [
        {**c, "faiss_rank": i + 1, "reranker_score": float(scores[i])}
        for i, c in enumerate(candidates)
    ]
    ranked.sort(key=lambda c: (-c["reranker_score"], c["faiss_rank"]))
    return {
        "faiss": candidates,
        "reranked": ranked,
        "cache_hit": cached,
        "retrieval_ms": retrieval_ms,
        "reranking_ms": (time.perf_counter() - start) * 1000,
    }


def search_with_gate(
    retriever: Retriever, question: str, scorer: PairScorer, cache: Path, policy: dict[str, Any]
) -> dict[str, Any]:
    if (
        policy.get("format") != "synthetic-reranker-gate-v1"
        or policy.get("snapshot") != retriever.manifest["snapshot"]
        or policy.get("organization_id") != retriever.organization_id
        or policy.get("encoder") != retriever.manifest["encoder"]
        or policy.get("reranker") != scorer.identity
        or policy.get("candidate_count") != 10
        or not math.isfinite(float(policy["threshold"]))
    ):
        raise ValueError("Frozen reranker policy mismatch")
    result = rerank(retriever, question, scorer, cache)
    accepted = result["reranked"][0]["reranker_score"] >= policy["threshold"]
    return {
        "status": "evidence_candidates" if accepted else "insufficient_evidence",
        "evidence": result["reranked"][:5] if accepted else [],
        "top_score": result["reranked"][0]["reranker_score"],
        "threshold": policy["threshold"],
        "cache_hit": result["cache_hit"],
        "notice": "Experimental relevance gate, not verified answer sufficiency. "
        "No answer generated.",
    }
