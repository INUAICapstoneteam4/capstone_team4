"""전체 흐름 연결 담당 영역."""

from .agent import Agent
from .models import Draft, Session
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
        results = []
        if analysis.route == "handoff":
            result = self.tools.handoff(session, analysis.reason)
            results.append(result)
            if result.status != "success":
                draft = Draft("상담원 연결 접수 여부를 확인할 수 없습니다.")
            else:
                draft = self.agent.draft(question, session, results)
        elif analysis.route == "clarify":
            draft = Draft("문의하신 상품이나 주문에 대해 조금 더 자세히 알려주시겠어요?")
        elif analysis.route == "out_of_scope":
            draft = Draft("상품과 주문 등 고객 상담에 관한 질문을 도와드릴 수 있습니다.")
        else:
            plan = self.agent.plan(question, session, analysis)
            for request in plan.tools:
                result = self.tools.execute(request, session)
                results.append(result)
                if result.status != "success":
                    return self._verify(question, session, Draft("조회 결과를 확인할 수 없습니다."), results)
            if plan.policy_query:
                results.append(self.rag.search(plan.policy_query))
                if results[-1].status != "success":
                    return self._verify(question, session, Draft("정책을 확인할 수 없습니다."), results)
            assessment = self.rag.assess(question, results)
            if assessment.status == "handoff":
                result = self.tools.handoff(session, assessment.reason)
                results.append(result)
                if result.status != "success":
                    return self._verify(question, session, Draft("상담원 연결 접수 여부를 확인할 수 없습니다."), results)
            elif assessment.status == "insufficient":
                if not assessment.revised_query:
                    return self._verify(question, session, Draft("답변에 필요한 근거를 확인할 수 없습니다."), results)
                result = self.rag.search(assessment.revised_query)
                results.append(result)
                if result.status != "success" or self.rag.assess(question, results).status != "sufficient":
                    return self._verify(question, session, Draft("답변에 필요한 근거를 확인할 수 없습니다."), results)
            draft = self.agent.draft(question, session, results)
        return self._verify(question, session, draft, results)

    def _verify(self, question: str, session: Session, draft: Draft, results: list) -> str:
        review = self.verifier.review(question, draft, results)
        check = self.verifier.check(draft, session, results)
        if not review.passed or not check.passed:
            return "답변을 확인할 수 없습니다. 다시 문의해 주세요."
        return draft.text
