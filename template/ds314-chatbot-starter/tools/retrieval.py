
import re
from pathlib import Path

import pandas as pd

from tools.chroma_store import get_collection


BASE_DIR = Path(__file__).resolve().parent.parent
PARQUET_PATH = BASE_DIR / "knowledge" / "cleaned_dpwh.parquet"

DISPLAY_FIELDS = [
    "contractId",
    "description",
    "category",
    "componentCategories",
    "status",
    "budget",
    "amountPaid",
    "progress",
    "location",
    "province",
    "region",
    "municipality",
    "city",
    "contractor",
    "startDate",
    "completionDate",
    "infraYear",
    "programName",
    "sourceOfFunds",
]


def _load_df():
    """Load the cleaned DPWH dataset."""
    if not PARQUET_PATH.exists():
        print("DATASET NOT FOUND:", PARQUET_PATH)
        return pd.DataFrame()

    df = pd.read_parquet(PARQUET_PATH)

    if "contractId" in df.columns:
        df["_contract_id_norm"] = (
            df["contractId"].astype(str).str.strip().str.upper()
        )

    return df


def _is_missing(value):
    """Check whether a value is missing."""
    if value is None:
        return True

    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _json_safe(value):
    """Convert values into JSON-safe Python values."""
    if _is_missing(value):
        return None

    if hasattr(value, "item"):
        value = value.item()

    if hasattr(value, "isoformat"):
        return value.isoformat()

    return value


def _detect_status(query):
    """Identify a project status in a query."""
    query = query.lower()
    query = re.sub(r"[^a-z0-9\s-]", " ", query)
    query = " ".join(query.split())

    statuses = {
        "On-Going": ["on-going", "ongoing"],
        "Completed": ["completed"],
        "For Procurement": ["for procurement"],
        "Not Yet Started": ["not yet started"],
        "Terminated": ["terminated"],
    }

    all_statuses = set(statuses.keys())

    for status, terms in statuses.items():
        for term in terms:
            pattern = rf"\b{re.escape(term)}\b"

            if re.search(pattern, query):
                negative_pattern = (
                    rf"\b(?:not|never|is not|isn't)\s+"
                    rf"{re.escape(term)}\b"
                )

                if re.search(negative_pattern, query):
                    return all_statuses - {status}

                return {status}

    return None


def _extract_location(query):
    """Detect a valid location mentioned in the query."""
    df = _load_df()

    if df.empty:
        return None

    location_columns = [
        "province",
        "region",
        "municipality",
        "city",
    ]

    query = re.sub(r"[^a-z0-9\s]", " ", query.lower())
    query = " ".join(query.split())

    locations = set()

    for column in location_columns:
        if column not in df.columns:
            continue

        for value in df[column].dropna().astype(str).unique():
            value = value.strip().lower()

            # Remove district office suffixes.
            value = re.sub(
                r"\s+\d+(st|nd|rd|th)\s+deo$", "", value
            )
            value = re.sub(r"\s+deo$", "", value)

            value = " ".join(value.split())

            if len(value) <= 2:
                continue

            pattern = rf"\b{re.escape(value)}\b"

            if re.search(pattern, query):
                locations.add(value)

    if not locations:
        return None

    return max(locations, key=len)


def _get_contract_column(df):
    """Return the normalized contract ID column."""
    if "_contract_id_norm" not in df.columns:
        if "contractId" not in df.columns:
            return None

        df["_contract_id_norm"] = (
            df["contractId"].astype(str).str.strip().str.upper()
        )

    return "_contract_id_norm"


def _project_result(row, idx):
    """Format a project record for retrieval results."""
    fields = {
        key: _json_safe(row.get(key))
        for key in DISPLAY_FIELDS
        if key in row.index and not _is_missing(row.get(key))
    }

    return {
        "id": f"row-{idx}",
        "source": PARQUET_PATH.name,
        "type": "project",
        "score": None,
        "fields": fields,
    }


def search(query: str, limit: int = 5) -> list[dict]:
    """Search knowledge documents or DPWH project records."""
    query = query.strip()

    if not query:
        return []

    query_lower = query.lower()

    # Search exact contract IDs directly in the dataset.
    contract_match = re.search(
        r"\b\d{2}[A-Z]{2}\d+\b",
        query.upper()
    )

    if contract_match:
        contract_id = contract_match.group(0)
        df = _load_df()
        contract_column = _get_contract_column(df)

        if df.empty or contract_column is None:
            return []

        matches = df[df[contract_column] == contract_id]

        if matches.empty:
            print("PROJECT NOT FOUND:", contract_id)
            return []

        print("EXACT CONTRACT ID MATCH:", contract_id)

        return [
            _project_result(row, idx)
            for idx, row in matches.head(limit).iterrows()
        ]

    knowledge_terms = [
        "what does",
        "meaning of",
        "explain the meaning",
        "how should",
        "how do",
        "how does",
        "interpret",
        "definition",
        "what is the meaning",
        "what does it mean",
        "recorded progress",
        "project progress",
        "project status",
    ]

    project_terms = [
        "contract",
        "contractor",
        "budget",
        "amount paid",
        "amountpaid",
        "startdate",
        "completiondate",
        "start date",
        "completion date",
        "project details",
        "project records",
    ]

    has_project_terms = any(
        term in query_lower for term in project_terms
    )

    location = _extract_location(query_lower)

    is_knowledge_query = (
        any(term in query_lower for term in knowledge_terms)
        and not has_project_terms
        and location is None
    )

    status_filter = (
        None if is_knowledge_query
        else _detect_status(query_lower)
    )

    location_filter = (
        None if is_knowledge_query
        else location
    )

    try:
        collection = get_collection()

        if is_knowledge_query:
            res = collection.query(
                query_texts=[query],
                n_results=min(limit, 5),
                where={"type": "markdown"},
                include=["documents", "metadatas", "distances"],
            )
        else:
            fetch_k = min(max(limit * 10, 50), 100)

            res = collection.query(
                query_texts=[query],
                n_results=fetch_k,
                where={"type": "project"},
                include=["documents", "metadatas", "distances"],
            )

        ids = (res.get("ids") or [[]])[0]
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        distances = (res.get("distances") or [[]])[0]

        results = []

        for doc_id, doc, meta, distance in zip(
            ids, docs, metas, distances
        ):
            meta = meta or {}

            if status_filter and meta.get("status") not in status_filter:
                continue

            if location_filter:
                location_values = [
                    meta.get("province", ""),
                    meta.get("region", ""),
                    meta.get("municipality", ""),
                    meta.get("city", ""),
                    meta.get("location", ""),
                    doc or "",
                ]

                location_text = " ".join(
                    str(value).lower()
                    for value in location_values
                )

                if location_filter not in location_text:
                    continue

            if is_knowledge_query:
                fields = {}
            else:
                fields = {
                    key: _json_safe(meta.get(key))
                    for key in DISPLAY_FIELDS
                    if not _is_missing(meta.get(key))
                }

            score = (
                round(1.0 / (1.0 + float(distance)), 3)
                if distance is not None
                else None
            )

            results.append({
                "id": doc_id,
                "source": meta.get("source", "dpwh_transparency"),
                "type": meta.get("type"),
                "score": score,
                "text": (doc or "")[:1000],
                "fields": fields,
            })

            if len(results) >= limit:
                break

        if results:
            if is_knowledge_query:
                print("RETRIEVAL TYPE: KNOWLEDGE")

                for item in results:
                    print("SOURCE:", item["source"])
                    print("CONTENT:", item["text"])

            return results

        if is_knowledge_query:
            print("RETRIEVAL: No matching knowledge documents found.")
            return []

        print("CHROMA: No matching project results. Using Parquet fallback.")

    except Exception as exc:
        import traceback
        print("RETRIEVAL ERROR:", type(exc).__name__, exc)
        traceback.print_exc()


    # Fallback to the cleaned Parquet dataset.
    df = _load_df()

    if df.empty:
        return []

    sub = df

    if status_filter and "status" in sub.columns:
        sub = sub[sub["status"].isin(status_filter)]

    if location_filter:
        location_mask = pd.Series(False, index=sub.index)

        for column in (
            "province",
            "region",
            "municipality",
            "city",
            "location",
        ):
            if column in sub.columns:
                location_mask |= (
                    sub[column]
                    .astype(str)
                    .str.lower()
                    .str.contains(
                        re.escape(location_filter),
                        na=False,
                    )
                )

        sub = sub[location_mask]

    terms = [
        term for term in re.findall(r"[a-z0-9]+", query_lower)
        if len(term) > 1
    ]

    if terms and "description" in sub.columns:
        mask = pd.Series(False, index=sub.index)

        for term in terms:
            mask |= (
                sub["description"]
                .astype(str)
                .str.lower()
                .str.contains(re.escape(term), na=False)
            )

        filtered = sub[mask]

        if not filtered.empty:
            sub = filtered

    return [
        _project_result(row, idx)
        for idx, row in sub.head(limit).iterrows()
    ]


def summarize_projects(query: str) -> dict:
    """Summarize project counts and budgets by status and location."""
    query_lower = query.lower()

    status_filter = _detect_status(query_lower)
    location_filter = _extract_location(query_lower)

    if not status_filter or not location_filter:
        return {
            "error": (
                "Please specify both a project status and a location "
                "to summarize the matching projects."
            )
        }

    df = _load_df()

    if df.empty:
        return {"error": "The cleaned DPWH dataset could not be loaded."}

    sub = df[df["status"].isin(status_filter)].copy()

    location_mask = pd.Series(False, index=sub.index)

    for column in (
        "province",
        "region",
        "municipality",
        "city",
        "location",
    ):
        if column in sub.columns:
            location_mask |= (
                sub[column]
                .astype(str)
                .str.lower()
                .str.contains(re.escape(location_filter), na=False)
            )

    sub = sub[location_mask]

    budget_total = (
        float(pd.to_numeric(sub["budget"], errors="coerce").sum())
        if "budget" in sub.columns
        else 0.0
    )

    return {
        "status": ", ".join(sorted(status_filter)),
        "location": location_filter,
        "project_count": int(len(sub)),
        "total_budget": budget_total,
        "average_budget": (
            float(pd.to_numeric(sub["budget"], errors="coerce").mean())
            if not sub.empty and "budget" in sub.columns
            else None
        ),
    }


def compare_projects(contract_ids: list[str]) -> list[dict]:
    """Compare projects using their exact contract IDs."""
    df = _load_df()

    if df.empty:
        return []

    contract_column = _get_contract_column(df)

    if contract_column is None:
        return []

    requested_ids = [
        str(contract_id).strip().upper()
        for contract_id in contract_ids
    ]

    results = []

    for contract_id in requested_ids:
        matches = df[df[contract_column] == contract_id]

        if matches.empty:
            results.append({
                "contractId": contract_id,
                "found": False,
                "message": "No matching project record was found.",
            })
            continue

        row = matches.iloc[0]

        fields = {
            key: _json_safe(row.get(key))
            for key in DISPLAY_FIELDS
            if key in df.columns and not _is_missing(row.get(key))
        }

        results.append({
            "contractId": contract_id,
            "found": True,
            "fields": fields,
        })

    return results


def check_record_discrepancies(contract_id: str) -> dict:
    """Check a project record for missing fields and possible inconsistencies."""
    df = _load_df()

    if df.empty:
        return {"error": "The cleaned DPWH dataset could not be loaded."}

    contract_column = _get_contract_column(df)

    if contract_column is None:
        return {"error": "The contract ID column was not found."}

    normalized_id = str(contract_id).strip().upper()
    matches = df[df[contract_column] == normalized_id]

    if matches.empty:
        return {
            "contractId": normalized_id,
            "found": False,
            "message": "No matching project record was found.",
        }

    row = matches.iloc[0]

    missing_fields = []

    for field in (
        "description",
        "status",
        "progress",
        "budget",
        "contractor",
        "startDate",
        "completionDate",
    ):
        if field in df.columns and _is_missing(row.get(field)):
            missing_fields.append(field)

    issues = []

    progress = pd.to_numeric(
        pd.Series([row.get("progress")]), errors="coerce"
    ).iloc[0]

    budget = pd.to_numeric(
        pd.Series([row.get("budget")]), errors="coerce"
    ).iloc[0]

    amount_paid = pd.to_numeric(
        pd.Series([row.get("amountPaid")]), errors="coerce"
    ).iloc[0]

    if pd.notna(progress):
        if progress < 0 or progress > 100:
            issues.append(
                "Recorded progress is outside the 0% to 100% range."
            )

    start_date = pd.to_datetime(row.get("startDate"), errors="coerce")
    completion_date = pd.to_datetime(
        row.get("completionDate"), errors="coerce"
    )

    if pd.notna(start_date) and pd.notna(completion_date):
        if completion_date < start_date:
            issues.append(
                "The recorded completion date is earlier than the start date."
            )

    status = str(row.get("status", "")).strip().lower()

    if status == "completed" and pd.notna(progress) and progress < 100:
        issues.append(
            "The recorded status is Completed, but progress is below 100%."
        )

    if status == "on-going" and pd.notna(progress) and progress == 100:
        issues.append(
            "The recorded status is On-Going, but progress is 100%. "
            "This difference may require further checking."
        )

    if (
        pd.notna(budget)
        and pd.notna(amount_paid)
        and amount_paid > budget
    ):
        issues.append(
            "The recorded amount paid is greater than the recorded budget."
        )

    fields = {
        key: _json_safe(row.get(key))
        for key in DISPLAY_FIELDS
        if key in df.columns and not _is_missing(row.get(key))
    }

    return {
        "contractId": normalized_id,
        "found": True,
        "fields": fields,
        "missing_fields": missing_fields,
        "possible_inconsistencies": issues,
        "issue_count": len(issues),
    }
