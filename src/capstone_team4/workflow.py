"""전체 흐름 연결 담당 영역."""

from .agent import Agent
from .models import Draft, Session, ToolRequest
from .rag import PolicyRAG
from .tools import SupportTools
from .verification import Verifier

ROUTES = {"handoff": "상담원 연결", "clarify": "추가 질문", "out_of_scope": "상담 범위 밖", "consultation": "일반 상담"}
STATUSES = {"success": "성공", "not_found": "정보 없음", "error": "오류", "sufficient": "충분", "insufficient": "부족", "handoff": "상담원 연결 필요"}
TOOL_NAMES = {"get_order": "주문", "get_delivery_status": "배송", "check_refund": "환불"}


class SupportWorkflow:
    def __init__(self, agent: Agent, rag: PolicyRAG, tools: SupportTools, verifier: Verifier, trace=None):
        self.agent = agent
        self.rag = rag
        self.tools = tools
        self.verifier = verifier
        self.trace = trace or (lambda message: None)

    def respond(self, question: str, session: Session) -> str:
        analysis = self.agent.analyze(question, session)
        self.trace(f"상황 분석 완료 · 처리 방향 {ROUTES[analysis.route]}")
        results = []
        if analysis.route == "handoff":
            result = self.tools.handoff(session, analysis.reason, analysis.exception_codes)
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
            self.trace("처리 계획 완료")
            for request in plan.tools:
                if not request.arguments:
                    request = ToolRequest(request.name, {"query": question})
                result = self.tools.execute(request, session)
                self.trace(f"{TOOL_NAMES.get(request.name, request.name)} 조회 결과 · {STATUSES.get(result.status, result.status)}")
                results.append(result)
                if result.status != "success":
                    return self._verify(question, session, Draft("조회 결과를 확인할 수 없습니다."), results)
            if plan.policy_query:
                results.append(self.rag.search(plan.policy_query))
                self.trace(f"정책 검색 결과 · {STATUSES.get(results[-1].status, results[-1].status)}")
                if results[-1].status != "success":
                    return self._verify(question, session, Draft("정책을 확인할 수 없습니다."), results)
            assessment = self.rag.assess(question, results)
            self.trace(f"근거 평가 결과 · {STATUSES.get(assessment.status, assessment.status)} · {assessment.reason}")
            if assessment.status == "insufficient" and assessment.revised_query:
                result = self.rag.search(assessment.revised_query)
                results.append(result)
                if result.status != "success":
                    return self._verify(question, session, Draft("답변에 필요한 근거를 확인할 수 없습니다."), results)
                assessment = self.rag.assess(question, results)
                self.trace(f"재검색 후 근거 평가 · {STATUSES.get(assessment.status, assessment.status)} · {assessment.reason}")
            if assessment.status == "handoff":
                result = self.tools.handoff(session, assessment.reason)
                results.append(result)
                if result.status != "success":
                    return self._verify(question, session, Draft("상담원 연결 접수 여부를 확인할 수 없습니다."), results)
            elif assessment.status == "insufficient":
                return self._verify(question, session, Draft("답변에 필요한 근거를 확인할 수 없습니다."), results)
            draft = self.agent.draft(question, session, results)
        return self._verify(question, session, draft, results)

    def _verify(self, question: str, session: Session, draft: Draft, results: list) -> str:
        review = self.verifier.review(question, draft, results)
        check = self.verifier.check(draft, session, results)
        self.trace(f"답변 검토 · {'통과' if review.passed else '실패'} · {'; '.join(review.issues)}")
        self.trace(f"Python 검증 · {'통과' if check.passed else '실패'} · {'; '.join(check.issues)}")
        if review.passed and check.passed:
            return draft.text

        issues = review.issues + check.issues
        revised = self.agent.revise(question, session, draft, results, issues)
        review = self.verifier.review(question, revised, results)
        check = self.verifier.check(revised, session, results)
        self.trace(f"수정 답변 검토 · {'통과' if review.passed else '실패'} · {'; '.join(review.issues)}")
        self.trace(f"수정 답변 Python 검증 · {'통과' if check.passed else '실패'} · {'; '.join(check.issues)}")
        if review.passed and check.passed:
            return revised.text
        return "답변을 확인할 수 없습니다. 다시 문의해 주세요."
