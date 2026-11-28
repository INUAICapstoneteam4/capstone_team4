"""전체 흐름 연결 담당 영역."""

from .agent import Agent
from .models import Session
from .rag import PolicyRAG
from .tools import SupportTools
from .verification import Verifier


class SupportWorkflow:
    def __init__(self, agent: Agent, rag: PolicyRAG, tools: SupportTools, verifier: Verifier):
        self.agent = agent
        self.rag = rag
        self.tools = tools
        self.verifier = verifier

    def respond(self, question: str, session: Session) -> str:
        analysis = self.agent.analyze(question, session)
        raise NotImplementedError(
            f"상황 분석 이후의 분기와 검증 흐름을 구현해야 합니다 (경로: {analysis.route})"
        )
