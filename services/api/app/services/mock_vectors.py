"""Small deterministic feature-hash vectors shared by local embeddings and offline evals."""

import hashlib
import math
import re

_WORD_SPLIT_RE = re.compile(r"\w+", re.UNICODE)


def embed_mock_text(text: str, dimensions: int) -> list[float]:
    tokens = [token.lower() for token in _WORD_SPLIT_RE.findall(text)]
    if not tokens:
        vector = [0.0] * dimensions
        vector[0] = 1.0
        return vector

    vector = [0.0] * dimensions
    features = list(tokens)
    features.extend(f"{tokens[index]}_{tokens[index + 1]}" for index in range(len(tokens) - 1))

    for feature in features:
        hashed = int(hashlib.sha256(feature.encode("utf-8")).hexdigest(), 16)
        dimension = hashed % dimensions
        sign = 1.0 if ((hashed >> 16) & 1) == 1 else -1.0
        vector[dimension] += sign

    norm = math.sqrt(sum(value * value for value in vector))
    if norm < 1e-9:
        vector[0] = 1.0
        return vector
    return [round(value / norm, 6) for value in vector]
