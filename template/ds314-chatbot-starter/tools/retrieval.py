"""Implement your knowledge retrieval here."""

from functools import lru_cache
from pathlib import Path
import re
import pandas as pd

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"
PARQUET_PATH = KNOWLEDGE_DIR / "dpwh_transparency_data.parquet"

STOPWORDS = {
    "the", "a", "an", "is", "are", "what", "how", "for", "to", "of", "in",
    "and", "or", "on", "at", "by", "with", "from", "about", "ang", "ng",
    "sa", "mga", "na", "ni", "kay", "ba", "po",
}


def _tokenize(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]+", str(text).lower())
        if len(token) > 1 and token not in STOPWORDS
    }


def _json_safe_value(value):
    if value is None or pd.isna(value):
        return None
    if hasattr(value, "item"):
        return value.item()
    return str(value) if not isinstance(value, (str, int, float, bool)) else value


@lru_cache(maxsize=1)
def _load_passages() -> list[dict]:
    """Load Parquet rows once and turn each into a labeled, JSON-safe passage."""
    if not PARQUET_PATH.exists():
        return []

    df = pd.read_parquet(PARQUET_PATH)
    passages: list[dict] = []

    for idx, row in df.iterrows():
        fields = {
            str(col): _json_safe_value(val)
            for col, val in row.items()
            if _json_safe_value(val) not in (None, "")
        }
        text = " | ".join(f"{k}: {v}" for k, v in fields.items())
        passages.append(
            {
                "id": f"row-{idx}",
                "source": PARQUET_PATH.name,
                "text": text[:1500],  # keep payloads small for tool responses
                "fields": fields,
            }
        )
    return passages


def search(query: str, limit: int = 5) -> list[dict]:
    """Return a small list of relevant passages, or [] when there is no match."""
    terms = _tokenize(query)
    if not terms:
        return []

    passages = _load_passages()
    if not passages:
        return []

    scored: list[tuple[float, dict]] = []
    for passage in passages:
        tokens = _tokenize(passage["text"])
        overlap = len(terms & tokens)
        if overlap == 0:
            continue
        score = round(overlap / len(terms), 3)
        scored.append(
            (
                score,
                {
                    "id": passage["id"],
                    "source": passage["source"],
                    "score": score,
                    "text": passage["text"],
                    "fields": passage["fields"],
                },
            )
        )

    scored.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored[:limit]]
