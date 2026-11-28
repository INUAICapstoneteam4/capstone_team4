"""워크플로·Agent 담당 영역."""

from .models import Analysis, Draft, Plan, Session, ToolResult


class Agent:
    def analyze(self, question: str, session: Session) -> Analysis:
        raise NotImplementedError("상황 분석 LLM을 구현해야 합니다")

    def plan(self, question: str, session: Session, analysis: Analysis) -> Plan:
        raise NotImplementedError("처리 계획과 도구 선택 LLM을 구현해야 합니다")

    def draft(self, question: str, session: Session, results: list[ToolResult]) -> Draft:
        raise NotImplementedError("답변 생성 LLM을 구현해야 합니다")
