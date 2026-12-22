"""Implement your knowledge retrieval here."""

from functools import lru_cache
from pathlib import Path
import re
from typing import Any

import pandas as pd

from tools.chroma_store import get_collection

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"
PARQUET_PATH = KNOWLEDGE_DIR / "cleaned_dpwh.parquet"

STATUS_MAP: dict[str, set[str]] = {
    "unfinished": {"On-Going", "Not Yet Started"},
    "incomplete": {"On-Going", "Not Yet Started"},
    "not finished": {"On-Going", "Not Yet Started"},
    "ongoing": {"On-Going"},
    "on-going": {"On-Going"},
    "in progress": {"On-Going"},
    "completed": {"Completed"},
    "finished": {"Completed"},
    "procurement": {"For Procurement"},
    "for procurement": {"For Procurement"},
}

DISPLAY_FIELDS = [
    "contractId",
    "description",
    "status",
    "province",
    "region",
    "budget",
    "amountPaid",
    "contractor",
    "startDate",
    "completionDate",
]

COMPARISON_FIELDS = [
    "contractId",
    "description",
    "budget",
    "amountPaid",
    "progress",
    "status",
    "contractor",
    "startDate",
    "completionDate",
    "province",
    "region",
]


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and pd.isna(value):
        return True
    try:
        na = pd.isna(value)
        if isinstance(na, (bool,)):
            return na
    except Exception:
        pass
    return str(value).strip() == ""


def _to_number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        num = float(value)
        return None if pd.isna(num) else num
    if hasattr(value, "item"):
        val = value.item()
        if isinstance(val, bool):
            return None
        if isinstance(val, (int, float)):
            num = float(val)
            return None if pd.isna(num) else num
    cleaned = re.sub(r"[^\d.-]", "", str(value))
    if not cleaned or cleaned in {"-", "."}:
        return None
    try:
        num = float(cleaned)
        return None if pd.isna(num) else num
    except ValueError:
        return None


def _to_date(value: Any) -> pd.Timestamp | None:
    if _is_missing(value):
        return None
    ts = pd.to_datetime(value, errors="coerce")
    if pd.isna(ts):
        return None
    return ts


def _json_safe(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and pd.isna(value):
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


@lru_cache(maxsize=1)
def _load_df() -> pd.DataFrame:
    if not PARQUET_PATH.exists():
        return pd.DataFrame()
    df = pd.read_parquet(PARQUET_PATH)
    df.columns = [str(c) for c in df.columns]
    if "contractId" in df.columns:
        df["_contract_id_norm"] = (
            df["contractId"].astype(str).str.strip().str.upper()
        )
    else:
        df["_contract_id_norm"] = ""
    return df


def _detect_status(query_lower: str) -> set[str] | None:
    for key, statuses in STATUS_MAP.items():
        if re.search(rf"\b{re.escape(key)}\b", query_lower):
            return statuses
    return None


def _extract_location(query_lower: str) -> str | None:
    match = re.search(
        r"\bin\s+([a-z0-9][a-z0-9\s.-]{1,40}?)(?=\s+(?:with|where|for|under|over|budget|cost|status|from|to|and|or)\b|[?.!]|$)",
        query_lower,
    )
    if not match:
        return None
    loc = match.group(1).strip(" .?-")
    return loc or None


def _find_contract_row(contract_id: str) -> dict[str, Any] | None:
    df = _load_df()
    if df.empty or "_contract_id_norm" not in df.columns:
        return None
    target = contract_id.strip().upper()
    matches = df[df["_contract_id_norm"] == target]
    if matches.empty:
        return None
    row = matches.iloc[0].drop(labels=["_contract_id_norm"], errors="ignore")
    return {k: _json_safe(v) for k, v in row.to_dict().items() if not _is_missing(v)}


def search(query: str, limit: int = 5) -> list[dict]:
    """Query ChromaDB for semantic matches across DPWH projects and guides."""
    query = query.strip()
    if not query:
        return []

    query_lower = query.lower()
    status_filter = _detect_status(query_lower)
    location_filter = _extract_location(query_lower)

    try:
        collection = get_collection()
        where_filter: dict[str, Any] | None = None
        if status_filter and len(status_filter) == 1:
            where_filter = {"status": next(iter(status_filter))}

        has_filter = bool(status_filter or location_filter)
        fetch_k = min(max(limit * 10, 50), 100) if has_filter else limit
        query_kwargs: dict[str, Any] = {
            "query_texts": [query],
            "n_results": fetch_k,
            "include": ["documents", "metadatas", "distances"],
        }
        if where_filter is not None:
            query_kwargs["where"] = where_filter

        try:
            res = collection.query(**query_kwargs)
        except Exception:
            # Retry without metadata `where` in case a collection lacks that key.
            query_kwargs.pop("where", None)
            res = collection.query(**query_kwargs)


        ids = (res.get("ids") or [[]])[0]
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]

        results: list[dict] = []
        for doc_id, doc, meta, dist in zip(ids, docs, metas, dists):
            meta = meta or {}
            if status_filter and meta.get("status") not in status_filter:
                continue
            if location_filter:
                prov = str(meta.get("province", "")).lower()
                reg = str(meta.get("region", "")).lower()
                doc_l = str(doc or "").lower()
                if location_filter not in prov and location_filter not in reg and location_filter not in doc_l:
                    continue

            fields = {k: _json_safe(meta.get(k)) for k in DISPLAY_FIELDS if not _is_missing(meta.get(k))}
            score = round(1.0 / (1.0 + float(dist)), 3) if dist is not None else 0.0
            results.append(
                {
                    "id": doc_id,
                    "source": meta.get("source", "dpwh_transparency"),
                    "score": score,
                    "text": (doc or "")[:1000],
                    "fields": fields,
                }
            )
            if len(results) >= limit:
                break

        if results:
            return results
    except Exception as exc:
        # Surface a non-crashing fallback note if Chroma is unavailable on a machine.
        fallback_note = f"Chroma query fallback ({exc})"
    else:
        fallback_note = None

    # Fallback: Parquet substring/status/location match
    df = _load_df()
    if df.empty:
        return []

    sub = df
    if status_filter and "status" in sub.columns:
        sub = sub[sub["status"].isin(status_filter)]
    if location_filter and "province" in sub.columns:
        sub = sub[sub["province"].astype(str).str.lower().str.contains(re.escape(location_filter), na=False)]

    terms = [t for t in re.findall(r"[a-z0-9]+", query_lower) if len(t) > 1]
    if terms and "description" in sub.columns:
        mask = pd.Series(False, index=sub.index)
        for t in terms:
            mask = mask | sub["description"].astype(str).str.lower().str.contains(re.escape(t), na=False)
        filtered = sub[mask]
        if not filtered.empty:
            sub = filtered

    out: list[dict] = []
    for idx, row in sub.head(limit).iterrows():
        row_dict = row.drop(labels=["_contract_id_norm"], errors="ignore").to_dict()
        fields = {k: _json_safe(row_dict.get(k)) for k in DISPLAY_FIELDS if not _is_missing(row_dict.get(k))}
        item = {
            "id": f"row-{idx}",
            "source": PARQUET_PATH.name,
            "score": None,
            "fields": fields,
        }
        if fallback_note:
            item["note"] = fallback_note
        out.append(item)
    return out


def summarize_projects(query: str) -> dict:
    """Calculate exact project count and budget statistics from Parquet."""
    query_lower = query.lower()
    status_filter = _detect_status(query_lower)
    location_filter = _extract_location(query_lower)

    if not status_filter or not location_filter:
        return {
            "status": "error",
            "message": "Please specify both a project status and a location (for example, 'completed projects in bukidnon').",
        }

    df = _load_df()
    if df.empty:
        return {"status": "error", "message": "The project dataset could not be loaded."}

    sub = df
    if "status" in sub.columns:
        sub = sub[sub["status"].isin(status_filter)]

    loc_mask = pd.Series(False, index=sub.index)
    for col in ("province", "region", "municipality", "city"):
        if col in sub.columns:
            loc_mask = loc_mask | sub[col].astype(str).str.lower().str.contains(
                re.escape(location_filter), na=False
            )
    sub = sub[loc_mask]

    budgets: list[float] = []
    if "budget" in sub.columns:
        for raw in sub["budget"].tolist():
            num = _to_number(raw)
            if num is not None:
                budgets.append(num)

    count = int(len(sub))
    return {
        "status": "success",
        "location": location_filter.title(),
        "project_status": sorted(status_filter),
        "project_count": count,
        "total_budget": round(sum(budgets), 2) if budgets else 0.0,
        "average_budget": round(sum(budgets) / len(budgets), 2) if budgets else None,
        "highest_budget": max(budgets) if budgets else None,
        "lowest_budget": min(budgets) if budgets else None,
        "projects_with_budget": len(budgets),
    }


def compare_projects(contract_ids: list[str]) -> dict:
    """Compare infrastructure projects using their contract IDs."""
    if len(contract_ids) < 2:
        return {
            "status": "error",
            "message": "Please provide at least two contract IDs to compare.",
        }

    if _load_df().empty:
        return {"status": "error", "message": "The project dataset could not be loaded."}

    comparison = []
    for raw_id in contract_ids:
        contract_id = raw_id.strip().upper()
        project = _find_contract_row(contract_id)
        if project is None:
            return {
                "status": "error",
                "message": f"No project found with contract ID {contract_id}.",
            }
        comparison.append({field: project.get(field) for field in COMPARISON_FIELDS})

    return {
        "status": "success",
        "project_count": len(comparison),
        "projects": comparison,
        "note": (
            "Comparisons are based on recorded dataset values. "
            "They do not verify actual project conditions."
        ),
    }


def check_record_discrepancies(contract_id: str) -> dict:
    """Check a project record for missing fields and possible inconsistencies."""
    contract_id = contract_id.strip().upper()
    if _load_df().empty:
        return {"status": "error", "message": "The project dataset could not be loaded."}

    project = _find_contract_row(contract_id)
    if project is None:
        return {
            "status": "error",
            "message": f"No project found with contract ID {contract_id}.",
        }

    discrepancies: list[dict[str, str]] = []

    important_fields = [
        "description",
        "status",
        "budget",
        "contractor",
        "startDate",
        "completionDate",
        "progress",
    ]
    for field in important_fields:
        if _is_missing(project.get(field)):
            discrepancies.append({"field": field, "issue": "Missing important information."})

    progress = _to_number(project.get("progress"))
    if progress is not None and (progress < 0 or progress > 100):
        discrepancies.append(
            {
                "field": "progress",
                "issue": f"Progress value of {progress}% is outside the 0% to 100% range.",
            }
        )

    start_ts = _to_date(project.get("startDate"))
    completion_ts = _to_date(project.get("completionDate"))
    if start_ts is not None and completion_ts is not None and completion_ts < start_ts:
        discrepancies.append(
            {
                "field": "completionDate",
                "issue": "Completion date is earlier than the start date.",
            }
        )

    status_val = str(project.get("status") or "").strip()
    if status_val == "Completed" and progress is not None and progress < 100:
        discrepancies.append(
            {
                "field": "status/progress",
                "issue": "Project is marked Completed but recorded progress is below 100%.",
            }
        )
    if progress == 100 and status_val and status_val != "Completed":
        discrepancies.append(
            {
                "field": "status/progress",
                "issue": "Project has 100% recorded progress but is not marked Completed.",
            }
        )

    amount_paid = _to_number(project.get("amountPaid"))
    budget = _to_number(project.get("budget"))
    if amount_paid is not None and budget is not None and amount_paid > budget:
        discrepancies.append(
            {
                "field": "amountPaid/budget",
                "issue": "Recorded amount paid is greater than the recorded budget.",
            }
        )

    return {
        "status": "success",
        "contract_id": contract_id,
        "project": {
            "description": project.get("description"),
            "status": project.get("status"),
            "budget": budget if budget is not None else project.get("budget"),
            "amountPaid": amount_paid if amount_paid is not None else project.get("amountPaid"),
            "progress": progress if progress is not None else project.get("progress"),
            "contractor": project.get("contractor"),
            "startDate": project.get("startDate"),
            "completionDate": project.get("completionDate"),
        },
        "discrepancy_count": len(discrepancies),
        "discrepancies": discrepancies,
        "note": (
            "These are possible record inconsistencies based on the dataset. "
            "They do not prove fraud, corruption, or actual project problems."
        ),
    }
