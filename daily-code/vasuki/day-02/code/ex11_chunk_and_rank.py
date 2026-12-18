def chunk(text: str, chunk_size: int = 300) -> list[str]:
    """
    Splits the input text into chunks of the specified size.
    """
    return [text[i:i + chunk_size] for i in range(0, len(text), chunk_size)]


def cosine(a, b) -> float:
    """
    Computes the cosine similarity between two vectors a and b.
    """
    dot_product = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x ** 2 for x in a) ** 0.5
    norm_b = sum(y ** 2 for y in b) ** 0.5
    return dot_product / (norm_a * norm_b) if norm_a and norm_b else 0.0

print(cosine([1, 0], [1, 0]))
print(cosine([1, 0], [0, 1]))
print(cosine([1, 2], [2, 4]))
print(cosine([1, 0], [0, 0]))
print([len(c) for c in chunk("a" * 2500)])