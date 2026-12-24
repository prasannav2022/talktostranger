import os
from functools import lru_cache
from threading import Lock

import numpy as np

MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
lock = Lock()


@lru_cache(maxsize=1)
def encoder():
    if os.getenv("COMPACT_MODEL_PATH"):
        from .compact import CompactEncoder

        return CompactEncoder(os.environ["COMPACT_MODEL_PATH"])
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(os.getenv("MODEL_PATH") or MODEL, device="cpu", trust_remote_code=False)


def embed(profile):
    if not profile.text():
        return None
    # Encode fields separately so a long biography cannot truncate all topics.
    parts = [", ".join(profile.interests), profile.bio, ", ".join(profile.topics)]
    with lock:
        texts = [s for s in parts if s]
        if os.getenv("COMPACT_MODEL_PATH"):
            vectors = encoder().encode(texts)
        else:
            vectors = encoder().encode(texts, normalize_embeddings=True, show_progress_bar=False)
    mean = np.mean(vectors, axis=0)
    norm = np.linalg.norm(mean)
    if not np.isfinite(norm) or norm < 1e-8 or mean.shape != (384,):
        raise ValueError("Invalid embedding")
    return (mean / norm).tolist()
