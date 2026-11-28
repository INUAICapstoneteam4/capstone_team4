"""워크플로의 주요 분기와 검증 회귀 검사."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from capstone_team4.models import Analysis, Draft, EvidenceAssessment, Plan, Session, ToolRequest, ToolResult, Verification
from capstone_team4.verification import Verifier
from capstone_team4.workflow import SupportWorkflow


class WorkflowTests(unittest.TestCase):
    def test_exception_code_routes_to_handoff(self):
        agent = Mock()
        agent.analyze.return_value = Analysis(["안전사고"], "urgent", "consultation", "상해", ["E02"])
        agent.draft.return_value = Draft("가상 접수")
        tools = Mock()
        tools.handoff.return_value = ToolResult(ToolRequest("handoff"), "success")
        verifier = SimpleNamespace(review=lambda *args: Verification(True), check=lambda *args: Verification(True))
        SupportWorkflow(agent, Mock(), tools, verifier).respond("손을 데었어요", Session("C0006"))
        self.assertEqual(tools.handoff.call_args.args[2], ["E02"])
        self.assertIn("손을 데었어요", tools.handoff.call_args.args[3])

    def test_missing_delivery_tool_is_added(self):
        agent = Mock()
        agent.analyze.return_value = Analysis(["배송 상태 조회"], "normal", "consultation")
        agent.plan.return_value = Plan()
        agent.draft.return_value = Draft("출고 전")
        tools = Mock()
        tools.execute.side_effect = lambda request, session: ToolResult(request, "success", {"status": "출고전"})
        rag = SimpleNamespace(assess=lambda *args: EvidenceAssessment("sufficient"))
        verifier = SimpleNamespace(review=lambda *args: Verification(True), check=lambda *args: Verification(True))
        SupportWorkflow(agent, rag, tools, verifier).respond("이불 배송 상태", Session("C0019"))
        self.assertEqual(tools.execute.call_args.args[0].name, "get_delivery_status")

    def test_validation_failure_routes_to_handoff(self):
        agent = Mock()
        agent.analyze.return_value = Analysis([], "normal", "clarify")
        agent.revise.return_value = Draft("수정")
        verifier = SimpleNamespace(review=lambda *args: Verification(False, ["문제"]), check=lambda *args: Verification(True))
        tools = Mock()
        tools.handoff.return_value = ToolResult(ToolRequest("handoff"), "success")
        result = SupportWorkflow(agent, Mock(), tools, verifier).respond("질문", Session("C0004"))
        self.assertIn("상담원 연결 요청을 접수", result)
        self.assertEqual(tools.handoff.call_args.args[2], ["E11"])

    def test_delivery_text_conflict_is_rejected_even_without_claim(self):
        result = ToolResult(ToolRequest("get_delivery_status"), "success", {"status": "출고전"})
        self.assertFalse(Verifier().check(Draft("배송 중입니다."), Session(), [result]).passed)

    def test_handoff_after_lookup_preserves_urgent_code_and_order(self):
        agent = Mock()
        agent.analyze.return_value = Analysis(["주문 조회"], "normal", "consultation")
        request = ToolRequest("get_order", {"query": "상품"})
        agent.plan.return_value = Plan([request])
        agent.draft.return_value = Draft("가상 접수")
        tools = Mock()
        tools.execute.return_value = ToolResult(request, "success", {"order_id": "ORD-20261127-0004"})
        tools.has_repeated_unresolved.return_value = False
        tools.handoff.return_value = ToolResult(ToolRequest("handoff"), "success")
        rag = SimpleNamespace(assess=lambda *args: EvidenceAssessment("handoff", "안전사고", None, ["E02"]))
        verifier = SimpleNamespace(review=lambda *args: Verification(True), check=lambda *args: Verification(True))
        SupportWorkflow(agent, rag, tools, verifier).respond("상품 확인", Session("C0019"))
        self.assertEqual(tools.handoff.call_args.args[2], ["E02"])
        self.assertIn("ORD-20261127-0004", tools.handoff.call_args.args[3])


if __name__ == "__main__":
    unittest.main()
