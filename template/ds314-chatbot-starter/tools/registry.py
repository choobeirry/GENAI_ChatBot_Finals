
"""Declare each callable tool once. Its schema also validates incoming arguments."""

from dataclasses import dataclass
from typing import Callable

from pydantic import BaseModel, ConfigDict, Field

from tools.retrieval import (
    search,
    summarize_projects,
    compare_projects,
    check_record_discrepancies,
)


@dataclass(frozen=True)
class Tool:
    description: str
    inputs: type[BaseModel]
    run: Callable

    def declaration(self, name):
        return {
            "name": name,
            "description": self.description,
            "parameters": self.inputs.model_json_schema(),
        }


class SearchProjectsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(description="The user's question about DPWH projects.")
    limit: int = Field(default=5, ge=1, le=10)


class SummarizeProjectsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(
        description="The user's question about project totals, counts, or budgets."
    )


class CompareProjectsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contract_ids: list[str] = Field(
        min_length=2,
        max_length=10,
        description="Two or more exact DPWH project contract IDs to compare."
    )


class CheckRecordDiscrepanciesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contract_id: str = Field(
        description="The exact DPWH project contract ID to check."
    )


TOOLS: dict[str, Tool] = {
    "search_projects": Tool(
        description=(
            "Search the DPWH dataset and knowledge base. "
            "Use this tool when users ask about infrastructure projects, "
            "project details, project descriptions, locations, contractors, "
            "recorded statuses, progress percentages, dataset terms, "
            "column meanings, or how to interpret project information. "
            "Also use it to retrieve explanations from the knowledge base, "
            "even when the user is not asking about a specific project."
        ),
        inputs=SearchProjectsInput,
        run=search,
    ),
    "summarize_projects": Tool(
        description=(
            "Calculate the total budget and number of all DPWH projects "
            "matching a specified status and location."
        ),
        inputs=SummarizeProjectsInput,
        run=summarize_projects,
    ),
    "compare_projects": Tool(
        description=(
            "Compare two or more DPWH infrastructure projects using their "
            "contract IDs, including budget, amount paid, progress, status, "
            "contractor, and project timeline."
        ),
        inputs=CompareProjectsInput,
        run=compare_projects,
    ),
    "check_record_discrepancies": Tool(
        description=(
            "Check a DPWH project record for missing information and "
            "possible inconsistencies in progress, dates, status, and budget."
        ),
        inputs=CheckRecordDiscrepanciesInput,
        run=check_record_discrepancies,
    ),
}
