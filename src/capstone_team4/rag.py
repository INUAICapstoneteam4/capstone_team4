"""RAG 및 근거 평가 담당 영역."""

from .models import EvidenceAssessment, ToolResult


class PolicyRAG:
    def rewrite_query(self, question: str) -> str:
        raise NotImplementedError("정책 검색어 재구성을 구현해야 합니다")

    def search(self, query: str) -> ToolResult:
        raise NotImplementedError("정책 검색을 구현해야 합니다")

    def assess(self, question: str, results: list[ToolResult]) -> EvidenceAssessment:
        raise NotImplementedError("근거 평가 LLM을 구현해야 합니다")
