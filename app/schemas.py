from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class RunRequest(BaseModel):
    objective: str = "Auto-fill the ESG questionnaire with evidence, calculate emissions, check compliance and report."
    document_ids: List[str] = Field(default_factory=list)
    questionnaire_id: Optional[str] = None
    company: Optional[str] = None
    period: Optional[str] = None
    entity_profile: Dict[str, Any] = Field(default_factory=dict)
    activity_data: List[Dict[str, Any]] = Field(default_factory=list)
    denominators: Dict[str, Any] = Field(default_factory=dict)
    emission_factors: List[Dict[str, Any]] = Field(default_factory=list)
    enable_web: bool = False
    web_queries: List[str] = Field(default_factory=list)
    max_web_sources: int = 5
    inject_failure: Dict[str, str] = Field(default_factory=dict, description='Fault injection for demos: {"agent_name": "transient"|"permanent"}')
    wait: bool = False


class AskRequest(BaseModel):
    question: str
    document_ids: List[str]
    top_k: int = 5


class CalcRequest(BaseModel):
    activity_data: List[Dict[str, Any]]
    entity: Dict[str, Any] = Field(default_factory=lambda: {"country": "IN"})
    denominators: Dict[str, Any] = Field(default_factory=dict)
    emission_factors: List[Dict[str, Any]] = Field(default_factory=list)


class ApprovalRequest(BaseModel):
    item_type: str = Field(description="answer | conflict | report")
    item_id: str
    decision: str = Field(description="approved | rejected | needs_changes")
    approver: str
    comment: Optional[str] = None
    resolution_value: Optional[Any] = Field(default=None, description="For conflicts: the value the human approver selects")


class EvaluateRequest(BaseModel):
    document_ids: List[str]
    ground_truth: Dict[str, Any]
    company: Optional[str] = None
    period: Optional[str] = None


class SearchRequest(BaseModel):
    query: str
    document_ids: List[str]
    top_k: int = 5
    filters: Optional[Dict[str, Any]] = None


class ProcessDocumentRequest(BaseModel):
    force: bool = False
