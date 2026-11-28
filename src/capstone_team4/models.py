"""워크플로 단계 사이에서 전달하는 공통 자료형."""

from dataclasses import dataclass, field
from typing import Literal


@dataclass
class Session:
    customer_id: str | None = None
    history: list[dict[str, str]] = field(default_factory=list)


@dataclass
class Analysis:
    intents: list[str]
    urgency: str
    route: Literal["consultation", "handoff", "clarify", "out_of_scope"]
    reason: str = ""
    exception_codes: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)


@dataclass
class ToolRequest:
    name: str
    arguments: dict[str, object] = field(default_factory=dict)


@dataclass
class Plan:
    tools: list[ToolRequest] = field(default_factory=list)
    policy_query: str | None = None


@dataclass
class Evidence:
    source: str
    content: str
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass
class ToolResult:
    request: ToolRequest
    status: Literal["success", "not_found", "error"]
    data: object = None
    evidence: list[Evidence] = field(default_factory=list)
    error: str = ""


@dataclass
class EvidenceAssessment:
    status: Literal["sufficient", "insufficient", "handoff"]
    reason: str = ""
    revised_query: str | None = None
    exception_codes: list[str] = field(default_factory=list)


@dataclass
class Draft:
    text: str
    claims: dict[str, object] = field(default_factory=dict)


@dataclass
class Verification:
    passed: bool
    issues: list[str] = field(default_factory=list)
    details: list[str] = field(default_factory=list)
