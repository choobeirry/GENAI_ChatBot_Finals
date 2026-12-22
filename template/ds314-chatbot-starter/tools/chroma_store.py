from pathlib import Path
import chromadb
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = BASE_DIR / "knowledge"
CHROMA_PATH = BASE_DIR / ".chroma_dpwh"
COLLECTION_NAME = "dpwh_transparency"


def get_collection():
    client = chromadb.PersistentClient(path=str(CHROMA_PATH))
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def chunk_markdown(path: Path, chunk_size: int = 900, overlap: int = 120):
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    chunks = []
    start, idx = 0, 0
    while start < len(text):
        end = start + chunk_size
        chunks.append((
            f"{path.name}::chunk::{idx}",
            text[start:end],
            {"source": path.name, "type": "markdown"},
        ))
        idx += 1
        start = max(end - overlap, start + 1)
    return chunks


def _to_chroma_scalar(val):
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val
    if hasattr(val, "item"):
        val = val.item()
        if isinstance(val, (bool, int, float)):
            return val
    return str(val)


def ingest_knowledge(batch_size: int = 250) -> int:
    collection = get_collection()
    records = []

    # 1. Load markdown guides
    for md_path in sorted(KNOWLEDGE_DIR.glob("*.md")):
        records.extend(chunk_markdown(md_path))

    # 2. Load only cleaned_dpwh.parquet
    parquet_path = KNOWLEDGE_DIR / "cleaned_dpwh.parquet"
    if parquet_path.exists():
        df = pd.read_parquet(parquet_path)
        for i, row in df.iterrows():
            meta = {"source": parquet_path.name, "row_index": int(i), "type": "project"}
            parts = []
            for col, val in row.items():
                if pd.isna(val):
                    continue
                s = str(val)
                parts.append(f"{col}: {s}")
                scalar = _to_chroma_scalar(val)
                if isinstance(scalar, (str, int, float, bool)) and len(str(scalar)) <= 200:
                    meta[str(col)] = scalar
            if parts:
                records.append((f"{parquet_path.name}::row::{i}", " | ".join(parts), meta))
    else:
        print(f"Warning: {parquet_path} not found; skipping parquet ingestion.")

    # 3. Upsert in batches so re-running won't duplicate rows
    total = len(records)
    for start in range(0, total, batch_size):
        batch = records[start : start + batch_size]
        collection.upsert(
            ids=[r[0] for r in batch],
            documents=[r[1] for r in batch],
            metadatas=[r[2] for r in batch],
        )
        print(f"Upserted {min(start + batch_size, total)} / {total}")

    return collection.count()
