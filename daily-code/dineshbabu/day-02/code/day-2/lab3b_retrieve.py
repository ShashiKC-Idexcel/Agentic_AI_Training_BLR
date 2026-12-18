"""Lab 3b - embed and retrieve over participants/<ME>/docs/ with Titan v2 embeddings.

    python lab3b_retrieve.py rank "How long is the grace period?"

Embeds every chunk of every docs/*.txt file, embeds the question with the same model,
ranks chunks by cosine similarity and prints the top 3 with scores.
"""

import json
import math
import os
import sys
from functools import lru_cache
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

load_dotenv()
load_dotenv(find_dotenv("bootcamp.env"))

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "day-1"))
from lab1_model import model_account_session  # noqa: E402

DOCS_DIR = HERE.parent / "docs"
EMBED_MODEL_ID = os.environ["EMBED_MODEL_ID"]
MIN_SCORE = 0.2


def chunk_text(text: str, max_chars: int = 2500) -> list[str]:
    """Split text into chunks of at most max_chars, breaking at whitespace where possible."""
    chunks = []
    start = 0
    while start < len(text):
        end = start + max_chars
        if end < len(text):
            cut = end
            while cut > start and not text[cut].isspace():
                cut -= 1
            end = cut if cut > start else end
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        start = end
    return chunks


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """dot(a, b) / (|a| * |b|); 0.0 if either vector is all zeros."""
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return sum(x * y for x, y in zip(a, b)) / (norm_a * norm_b)


def top_k(query_vec, items, k: int = 3, min_score: float = 0.0):
    """Return the k best (score, item) pairs, highest first, dropping scores below min_score.

    items = [(item, vector), ...]
    """
    scored = [(cosine_similarity(query_vec, vec), item) for item, vec in items]
    scored = [pair for pair in scored if pair[0] >= min_score]
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored[:k]


@lru_cache(maxsize=1)
def _bedrock():
    return model_account_session().client("bedrock-runtime")


def embed(text: str) -> list[float]:
    """Titan v2 embedding for one piece of text, through the Lab 1 cross-account session."""
    response = _bedrock().invoke_model(
        modelId=EMBED_MODEL_ID,
        body=json.dumps({"inputText": text}),
        contentType="application/json",
        accept="application/json",
    )
    return json.loads(response["body"].read())["embedding"]


@lru_cache(maxsize=1)
def _index() -> list[tuple[dict, list[float]]]:
    """Embed every chunk of every docs/*.txt once: [({"source", "text"}, vector), ...]."""
    index = []
    for path in sorted(DOCS_DIR.glob("*.txt")):
        for chunk in chunk_text(path.read_text(encoding="utf-8")):
            index.append(({"source": path.name, "text": chunk}, embed(chunk)))
    return index


def search_docs(query: str, top_k_results: int = 3) -> list[dict]:
    """Top chunks for the query as [{"source", "text", "score"}], best first."""
    ranked = top_k(embed(query), _index(), k=top_k_results, min_score=MIN_SCORE)
    return [{**item, "score": round(score, 4)} for score, item in ranked]


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] != "rank":
        sys.exit('usage: python lab3b_retrieve.py rank "<question>"')
    question = " ".join(sys.argv[2:])
    results = search_docs(question)
    if not results:
        print("Nothing relevant found.")
    for r in results:
        print(f"{r['score']:.4f}  {r['source']}  {r['text'][:100]!r}")
