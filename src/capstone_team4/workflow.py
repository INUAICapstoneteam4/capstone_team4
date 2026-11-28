"""전체 흐름 연결 담당 영역."""

import re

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
        exception_codes = [code for code in analysis.exception_codes if re.fullmatch(r"E(?:0[1-9]|1[01])", code)]
        if analysis.route == "handoff" or exception_codes:
            result = self._handoff(question, session, analysis.reason, exception_codes, results)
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
            selected = {request.name for request in plan.tools}
            intents = " ".join(analysis.intents)
            if "배송" in intents and any(word in intents for word in ("조회", "상태", "도착")) and "get_delivery_status" not in selected:
                plan.tools.append(ToolRequest("get_delivery_status", {"query": question}))
            if "환불" in intents and any(word in intents for word in ("조회", "상태", "완료", "내역")) and "check_refund" not in selected:
                plan.tools.append(ToolRequest("check_refund", {"query": question}))
            for request in plan.tools:
                if not request.arguments:
                    request = ToolRequest(request.name, {"query": question})
                result = self.tools.execute(request, session)
                self.trace(f"{TOOL_NAMES.get(request.name, request.name)} 조회 결과 · {STATUSES.get(result.status, result.status)}")
                results.append(result)
                if result.status != "success":
                    message = "주문을 찾을 수 없습니다. 상품명이나 주문번호를 알려주시겠어요?" if result.status == "not_found" else "조회 중 문제가 발생해 확인할 수 없습니다."
                    return self._verify(question, session, Draft(message), results)
                order_id = result.data.get("order_id") if isinstance(result.data, dict) else None
                if order_id and self.tools.has_repeated_unresolved(session, order_id, analysis.intents):
                    handoff = self._handoff(question, session, "동일 주문의 반복 문의가 미해결", ["E09"], results)
                    results.append(handoff)
                    draft = Draft("테스트용 상담원 연결 요청이 접수되었습니다." if handoff.status == "success" else "상담원 연결 접수 여부를 확인할 수 없습니다.")
                    return self._verify(question, session, draft, results)
                if request.name == "check_refund" and isinstance(result.data, dict):
                    claim = result.data.get("claim") or {}
                    refund = claim.get("refund") or {}
                    amount = refund.get("amount")
                    if isinstance(amount, (int, float)) and not isinstance(amount, bool) and amount >= 500000 and claim.get("status") != "환불완료":
                        handoff = self._handoff(question, session, "환불 예정 금액 50만원 이상", ["E06"], results)
                        results.append(handoff)
                        draft = Draft("테스트용 상담원 연결 요청이 접수되었습니다." if handoff.status == "success" else "상담원 연결 접수 여부를 확인할 수 없습니다.")
                        return self._verify(question, session, draft, results)
            if plan.policy_query:
                results.append(self.rag.search(plan.policy_query))
                self.trace(f"정책 검색 결과 · {STATUSES.get(results[-1].status, results[-1].status)}")
                if results[-1].status != "success":
                    if results[-1].status == "not_found":
                        return self._missing_evidence(question, session, results)
                    return self._verify(question, session, Draft("정책을 확인할 수 없습니다."), results)
            assessment = self.rag.assess(question, results)
            self.trace(f"근거 평가 결과 · {STATUSES.get(assessment.status, assessment.status)} · {assessment.reason}")
            if assessment.status == "insufficient" and assessment.revised_query:
                result = self.rag.search(assessment.revised_query)
                results.append(result)
                if result.status != "success":
                    if result.status == "not_found":
                        return self._missing_evidence(question, session, results)
                    return self._verify(question, session, Draft("정책 검색 중 문제가 발생했습니다."), results)
                assessment = self.rag.assess(question, results)
                self.trace(f"재검색 후 근거 평가 · {STATUSES.get(assessment.status, assessment.status)} · {assessment.reason}")
            if assessment.status == "handoff" or assessment.exception_codes:
                codes = assessment.exception_codes or re.findall(r"\bE(?:0[1-9]|1[01])\b", assessment.reason.upper())
                result = self._handoff(question, session, assessment.reason, codes, results)
                results.append(result)
                if result.status != "success":
                    return self._verify(question, session, Draft("상담원 연결 접수 여부를 확인할 수 없습니다."), results)
            elif assessment.status == "insufficient":
                return self._missing_evidence(question, session, results)
            draft = self.agent.draft(question, session, results)
        return self._verify(question, session, draft, results)

    def _verify(self, question: str, session: Session, draft: Draft, results: list) -> str:
        review = self.verifier.review(question, draft, results)
        check = self.verifier.check(draft, session, results)
        self.trace(f"답변 검토 · {'통과' if review.passed else '실패'} · {'; '.join(review.issues)}")
        for detail in review.details:
            self.trace(f"DeepEval · {detail}")
        self.trace(f"Python 검증 · {'통과' if check.passed else '실패'} · {'; '.join(check.issues)}")
        if review.passed and check.passed:
            return draft.text

        issues = review.issues + check.issues
        revised = self.agent.revise(question, session, draft, results, issues)
        review = self.verifier.review(question, revised, results)
        check = self.verifier.check(revised, session, results)
        self.trace(f"수정 답변 검토 · {'통과' if review.passed else '실패'} · {'; '.join(review.issues)}")
        for detail in review.details:
            self.trace(f"수정 답변 DeepEval · {detail}")
        self.trace(f"수정 답변 Python 검증 · {'통과' if check.passed else '실패'} · {'; '.join(check.issues)}")
        if review.passed and check.passed:
            return revised.text
        if any(result.request.name == "handoff" and result.status == "success" for result in results):
            return "답변 검증에 실패했습니다. 테스트용 상담원 연결 요청이 이미 접수되었습니다."
        result = self._handoff(question, session, "답변 검증에 반복 실패", ["E11"], results)
        if result.status == "success":
            return "답변을 확인할 수 없어 테스트용 상담원 연결 요청을 접수했습니다."
        return "답변과 상담원 연결 접수 여부를 확인할 수 없습니다."

    def _missing_evidence(self, question: str, session: Session, results: list) -> str:
        result = self._handoff(question, session, "답변에 필요한 근거를 확인할 수 없음", ["E11"], results)
        results.append(result)
        message = "답변 근거를 찾지 못해 테스트용 상담원 연결 요청을 접수했습니다." if result.status == "success" else "답변 근거와 상담원 접수 여부를 확인할 수 없습니다."
        return self._verify(question, session, Draft(message), results)

    def _handoff(self, question: str, session: Session, reason: str, codes: list[str], results: list):
        order_ids = sorted({str(result.data["order_id"]) for result in results if isinstance(result.data, dict) and result.data.get("order_id")})
        history = "\n".join(f"{entry.get('role', '')}: {entry.get('content', '')}" for entry in session.history)
        summary = f"주문번호: {', '.join(order_ids) or '미확인'}\n고객 질문: {question}\n이전 대화:\n{history}"
        self.trace(f"상담원 연결 요청 · {', '.join(codes) or '코드 미확인'}")
        return self.tools.handoff(session, reason, codes, summary)
