import pytest
from load_helper import load

m = load("ex11_chunk_and_rank")


def test_chunk_breaks_on_whitespace():
    text = "alpha beta gamma delta"
    chunks = m.chunk_text(text, max_chars=12)
    assert chunks == ["alpha beta", "gamma delta"]
    assert all(len(c) <= 12 for c in chunks)


def test_chunk_no_whitespace_and_empty():
    assert m.chunk_text("abcdefghij", max_chars=4) == ["abcd", "efgh", "ij"]
    assert m.chunk_text("") == []


def test_cosine():
    assert m.cosine_similarity([1, 0], [1, 0]) == pytest.approx(1.0)
    assert m.cosine_similarity([1, 0], [0, 1]) == pytest.approx(0.0)
    assert m.cosine_similarity([1, 1], [1, 0]) == pytest.approx(0.7071, abs=1e-3)
    assert m.cosine_similarity([0, 0], [1, 0]) == 0.0


def test_top_k_orders_and_filters():
    items = [("covenants", [1, 0]), ("collateral", [0, 1]), ("both", [1, 1])]
    best = m.top_k([1, 0], items, k=2)
    assert [t for _, t in best] == ["covenants", "both"]
    assert m.top_k([1, 0], items, k=3, min_score=0.9) == [(pytest.approx(1.0), "covenants")]
