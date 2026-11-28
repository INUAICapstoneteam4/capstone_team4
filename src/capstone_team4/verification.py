"""답변에 대한 LLM 검토와 구조화된 값 확인."""

from dataclasses import asdict
import json
import re

from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric
from deepeval.test_case import LLMTestCase

from .agent import Agent
from .deepeval_model import EvaluationModel
from .models import Draft, Session, ToolResult, Verification

EVALUATION_THRESHOLD = 0.7


class Verifier:
    def __init__(self, agent: Agent | None = None):
        self.agent = agent or Agent()

    def review(self, question: str, draft: Draft, results: list[ToolResult]) -> Verification:
        data = self.agent._request_json(
            "답변이 고객 질문과 조회 결과에 부합하는지 검토하세요. 근거 없는 사실, 잘못된 금액·상태, "
            "접수되지 않은 상담원 연결 주장, 빠진 예외 처리가 있으면 실패입니다. "
            "성공한 도구 조회 결과의 주문번호와 상태는 확인된 사실입니다. "
            "조회 요청의 인자에 주문번호가 없다는 이유로 성공한 조회 결과를 부정하지 마세요. "
            "JSON 객체 {\"passed\":true 또는 false,\"issues\":[\"문제\"]}만 반환하세요.",
            {"question": question, "draft": asdict(draft), "results": [asdict(result) for result in results]},
            stage="답변 검토",
        )
        if not isinstance(data.get("passed"), bool) or not isinstance(data.get("issues"), list) or not all(isinstance(item, str) for item in data["issues"]):
            raise ValueError("답변 검토 결과 형식이 올바르지 않습니다.")
        if not data["passed"]:
            return Verification(False, data["issues"])

        context = []
        for result in results:
            if result.status != "success":
                continue
            if result.data is not None:
                context.append(json.dumps({"도구": result.request.name, "조회 결과": result.data}, ensure_ascii=False))
            context.extend(f"정책 {item.source}\n{item.content}" for item in result.evidence)
        case = LLMTestCase(input=question, actual_output=draft.text, retrieval_context=context or None)
        evaluator = EvaluationModel(self.agent)
        metrics = [("답변 관련성", AnswerRelevancyMetric(model=evaluator, threshold=EVALUATION_THRESHOLD, async_mode=False))]
        if context:
            metrics.insert(0, ("근거 일치도", FaithfulnessMetric(model=evaluator, threshold=EVALUATION_THRESHOLD, async_mode=False)))
        details = []
        issues = []
        try:
            for name, metric in metrics:
                metric.measure(case, _show_indicator=False)
                if metric.score is None:
                    raise ValueError(f"{name} 점수가 없습니다.")
                details.append(f"{name} {metric.score:.2f}")
                if not metric.is_successful():
                    issues.append(f"{name} {metric.score:.2f}: {metric.reason or '기준 미달'}")
        except Exception as error:
            raise ValueError(f"DeepEval 검증 실패: {type(error).__name__}: {error}") from error
        if not context:
            details.append("조회 근거가 없어 근거 일치도 평가 생략")
        return Verification(not issues, issues, details)

    def check(self, draft: Draft, session: Session, results: list[ToolResult]) -> Verification:
        values = {}

        def collect(value):
            if isinstance(value, dict):
                for key, child in value.items():
                    if not isinstance(child, (dict, list)):
                        values.setdefault(key, []).append(child)
                    collect(child)
            elif isinstance(value, list):
                for child in value:
                    collect(child)

        for result in results:
            if result.status == "success":
                collect(result.data)
        issues = []
        for key, value in draft.claims.items():
            if not any(type(value) is type(found) and value == found for found in values.get(key, [])):
                issues.append(f"{key} 값이 해당 조회 필드와 일치하지 않습니다.")
        for result in results:
            if result.request.name != "get_delivery_status" or result.status != "success" or not isinstance(result.data, dict):
                continue
            status = result.data.get("status")
            if status == "출고전" and re.search(r"배송\s*중(?:입니다|이에요|입니다만)", draft.text):
                issues.append("출고 전인 주문을 배송 중이라고 안내했습니다.")
            if status == "배송완료" and re.search(r"배송\s*중(?:입니다|이에요|입니다만)", draft.text):
                issues.append("배송 완료 주문을 배송 중이라고 안내했습니다.")
        return Verification(not issues, issues)
