"""Implement your knowledge retrieval here."""

from functools import lru_cache
from pathlib import Path
import re
import pandas as pd

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"
PARQUET_PATH = KNOWLEDGE_DIR / "cleaned_dpwh.parquet"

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
    """Return relevant project passages with optional status and location filtering."""
    query_lower = query.lower()

    status_filter = None
    if any(word in query_lower for word in ["unfinished", "incomplete", "not finished"]):
        status_filter = {"On-Going", "Not Yet Started"}
    elif "ongoing" in query_lower or "in progress" in query_lower:
        status_filter = {"On-Going"}
    elif "completed" in query_lower or "finished" in query_lower:
        status_filter = {"Completed"}
    elif "procurement" in query_lower:
        status_filter = {"For Procurement"}

    # Identify a location after the word "in"
    location_filter = None
    location_match = re.search(r"\bin\s+([a-zA-Z][a-zA-Z\s.-]*)", query_lower)

    if location_match:
        location_filter = location_match.group(1).strip()

    terms = _tokenize(query)
    if not terms:
        return []

    passages = _load_passages()
    if not passages:
        return []

    scored = []

    for passage in passages:
        fields = passage["fields"]

        if status_filter and fields.get("status") not in status_filter:
            continue

        # Check both the province field and project description
        if location_filter:
            province = str(fields.get("province", "")).lower()

            if location_filter not in province:
                continue

        tokens = _tokenize(passage["text"])
        overlap = len(terms & tokens)

        if overlap == 0:
            continue

        score = round(overlap / len(terms), 3)

        scored.append((
            score,
            {
                "id": passage["id"],
                "source": passage["source"],
                "score": score,
                "fields": {
                    key: fields.get(key)
                    for key in [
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
                    if fields.get(key) is not None
                },
            },
        ))

    scored.sort(key=lambda item: item[0], reverse=True)

    return [item[1] for item in scored[:limit]]



def summarize_projects(query: str) -> dict:
    """Calculate project count and budget statistics for matching projects."""
    query_lower = query.lower()

    # Identify project status
    status_filter = None
    if any(word in query_lower for word in ["unfinished", "incomplete", "not finished"]):
        status_filter = {"On-Going", "Not Yet Started"}
    elif "ongoing" in query_lower or "in progress" in query_lower:
        status_filter = {"On-Going"}
    elif "completed" in query_lower or "finished" in query_lower:
        status_filter = {"Completed"}
    elif "procurement" in query_lower:
        status_filter = {"For Procurement"}

    # Identify location
    location_filter = None
    location_match = re.search(r"\bin\s+([a-zA-Z][a-zA-Z\s.-]*)", query_lower)

    if location_match:
        location_filter = location_match.group(1).strip().rstrip(" .?")

    if not status_filter or not location_filter:
        return {
            "status": "error",
            "message": "Please specify a project status and location."
        }

    passages = _load_passages()
    matching_projects = []

    for passage in passages:
        fields = passage["fields"]

        if fields.get("status") not in status_filter:
            continue

        province = str(fields.get("province", "")).lower()

        if location_filter not in province:
            continue

        matching_projects.append(fields)

    budgets = [
        float(project["budget"])
        for project in matching_projects
        if project.get("budget") is not None
    ]

    return {
        "status": "success",
        "location": location_filter.title(),
        "project_status": list(status_filter),
        "project_count": len(matching_projects),
        "total_budget": round(sum(budgets), 2),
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
            "message": "Please provide at least two contract IDs to compare."
        }

    passages = _load_passages()

    if not passages:
        return {
            "status": "error",
            "message": "The project dataset could not be loaded."
        }

    projects = []

    for contract_id in contract_ids:
        contract_id = contract_id.strip().upper()

        matching_project = next(
            (
                passage["fields"]
                for passage in passages
                if str(passage["fields"].get("contractId", "")).upper()
                == contract_id
            ),
            None,
        )

        if matching_project is None:
            return {
                "status": "error",
                "message": f"No project found with contract ID {contract_id}."
            }

        projects.append(matching_project)

    comparison_fields = [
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

    comparison = []

    for project in projects:
        comparison.append({
            field: project.get(field)
            for field in comparison_fields
        })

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
    """Check a project record for possible data inconsistencies."""

    contract_id = contract_id.strip().upper()
    passages = _load_passages()

    if not passages:
        return {
            "status": "error",
            "message": "The project dataset could not be loaded."
        }

    project = next(
        (
            passage["fields"]
            for passage in passages
            if str(passage["fields"].get("contractId", "")).upper()
            == contract_id
        ),
        None,
    )

    if project is None:
        return {
            "status": "error",
            "message": f"No project found with contract ID {contract_id}."
        }

    discrepancies = []

    # Check missing important information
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
        if project.get(field) is None or project.get(field) == "":
            discrepancies.append({
                "field": field,
                "issue": "Missing important information."
            })

    # Check progress outside the valid range
    progress = project.get("progress")

    if progress is not None:
        if progress < 0 or progress > 100:
            discrepancies.append({
                "field": "progress",
                "issue": f"Progress value of {progress}% is outside the 0% to 100% range."
            })

    # Check completion date earlier than start date
    start_date = project.get("startDate")
    completion_date = project.get("completionDate")

    if start_date and completion_date:
        if completion_date < start_date:
            discrepancies.append({
                "field": "completionDate",
                "issue": "Completion date is earlier than the start date."
            })

    # Check completed status but progress below 100%
    if (
        project.get("status") == "Completed"
        and progress is not None
        and progress < 100
    ):
        discrepancies.append({
            "field": "status/progress",
            "issue": "Project is marked Completed but recorded progress is below 100%."
        })
    # Check 100% progress but status is not completed
    if (
        progress == 100
        and project.get("status") != "Completed"
    ):
        discrepancies.append({
            "field": "status/progress",
            "issue": "Project has 100% recorded progress but is not marked Completed."
        })

    # Check amount paid greater than recorded budget
    amount_paid = project.get("amountPaid")
    budget = project.get("budget")

    if (
        amount_paid is not None
        and budget is not None
        and amount_paid > budget
    ):
        discrepancies.append({
            "field": "amountPaid/budget",
            "issue": "Recorded amount paid is greater than the recorded budget."
        })

    return {
        "status": "success",
        "contract_id": contract_id,
        "project": {
            "description": project.get("description"),
            "status": project.get("status"),
            "budget": budget,
            "amountPaid": amount_paid,
            "progress": progress,
            "contractor": project.get("contractor"),
            "startDate": start_date,
            "completionDate": completion_date,
        },
        "discrepancy_count": len(discrepancies),
        "discrepancies": discrepancies,
        "note": (
            "These are possible record inconsistencies based on the dataset. "
            "They do not prove fraud, corruption, or actual project problems."
        ),
    }
