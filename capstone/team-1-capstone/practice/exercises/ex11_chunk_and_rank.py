"""Exercise 11 - chunk and rank, the core of retrieval (Day 2, 🚫 Claude Code Off).

Global Assist splits documents into chunks, embeds each one, and ranks chunks by cosine similarity
to the question. Here you write the chunking and the ranking; the vectors are given.

Run the checks:  pytest practice/tests/test_ex11.py -q
"""

import math


def chunk_text(text: str, max_chars: int = 2500) -> list[str]:
    """Split text into chunks of at most max_chars, breaking at whitespace where possible.

    - Walk forward from the start; the candidate end is start + max_chars.
    - If that end is inside the text, move it back to the nearest whitespace (but not past start;
      if there is no whitespace, cut at max_chars).
    - Strip each chunk; skip empty ones. Empty text -> [].

    (The real one: chunk_text in globalassist_agent_src/agent/src/service/embed_service.py.)
    """
    raise NotImplementedError("TODO - see the docstring above")


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Cosine similarity of two equal-length vectors: dot(a, b) / (|a| * |b|). Return 0.0 if either is all zeros.

    Hints: sum(x * y for x, y in zip(a, b)); math.sqrt.
    """
    raise NotImplementedError("TODO - see the docstring above")


def top_k(query_vec: list[float], items: list[tuple[str, list[float]]], k: int = 3, min_score: float = 0.0):
    """Return the k best (score, text) pairs, highest score first, dropping scores below min_score.

    items = [(chunk_text, chunk_vector), ...]
    A min_score lets the agent say "nothing relevant found" instead of answering from junk.
    """
    raise NotImplementedError("TODO - see the docstring above")
