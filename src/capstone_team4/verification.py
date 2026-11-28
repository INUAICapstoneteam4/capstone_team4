"""LLM 신뢰성 검증과 Python 규칙 검증 담당 영역."""

from .models import Draft, Session, ToolResult, Verification


class Verifier:
    def review(self, question: str, draft: Draft, results: list[ToolResult]) -> Verification:
        raise NotImplementedError("LLM 신뢰성 검증을 구현해야 합니다")

    def check(self, draft: Draft, session: Session, results: list[ToolResult]) -> Verification:
        raise NotImplementedError("Python 최종 검증을 구현해야 합니다")
