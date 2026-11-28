"""상담 결과를 DeepEval로 별도로 평가한다."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric
from deepeval.test_case import LLMTestCase

from capstone_team4.agent import Agent
from capstone_team4.deepeval_model import EvaluationModel
from capstone_team4.models import Session
from capstone_team4.rag import PolicyRAG
from capstone_team4.tools import SupportTools
from capstone_team4.verification import Verifier
from capstone_team4.workflow import SupportWorkflow


class CaptureResults:
    def __init__(self, target, results, methods):
        self.target = target
        self.results = results
        self.methods = methods

    def __getattr__(self, name):
        method = getattr(self.target, name)
        if name not in self.methods:
            return method

        def capture(*args, **kwargs):
            result = method(*args, **kwargs)
            self.results.append(result)
            return result

        return capture


def main():
    parser = argparse.ArgumentParser(description="DeepEval 상담 답변 평가")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--case", help="기존 테스트 케이스 ID")
    group.add_argument("--question", help="직접 입력할 고객 질문")
    parser.add_argument("--customer", help="직접 질문에 사용할 가상 고객 ID")
    parser.add_argument("--timeout", type=float, default=90, help="LLM 호출당 제한 시간(초)")
    parser.add_argument("--output", type=Path, help="평가 결과 JSON 저장 경로")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("제한 시간은 0보다 커야 합니다.")
    if args.case:
        cases = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))
        case = next((item for item in cases if item["id"] == args.case), None)
        if case is None:
            parser.error("해당 테스트 케이스가 없습니다.")
        question, customer = case["question"], case["customer_id"]
    else:
        question, customer = args.question.strip(), args.customer
        if not question:
            parser.error("질문을 입력하세요.")

    captured = []
    agent = Agent(timeout=args.timeout)
    tools = CaptureResults(SupportTools(), captured, {"execute", "handoff"})
    rag = CaptureResults(PolicyRAG(agent), captured, {"search"})
    workflow = SupportWorkflow(agent, rag, tools, Verifier(agent))
    print("상담을 실행하는 중입니다…", flush=True)
    try:
        answer = workflow.respond(question, Session(customer_id=customer))
        context = []
        for result in captured:
            if result.status != "success":
                continue
            if result.data is not None:
                context.append(json.dumps({"도구": result.request.name, "조회 결과": result.data}, ensure_ascii=False))
            context.extend(f"정책 {item.source}\n{item.content}" for item in result.evidence)
        test_case = LLMTestCase(input=question, actual_output=answer, retrieval_context=context or None)
        evaluator = EvaluationModel(agent)
        metrics = [("답변 관련성", AnswerRelevancyMetric(model=evaluator, async_mode=False))]
        if context:
            metrics.insert(0, ("근거 일치도", FaithfulnessMetric(model=evaluator, async_mode=False)))
        print(f"상담원 답변: {answer}", flush=True)
        scores = {}
        for name, metric in metrics:
            print(f"{name} 평가 중…", flush=True)
            metric.measure(test_case)
            scores[name] = {"score": metric.score, "reason": metric.reason}
            print(f"{name}: {metric.score} | 이유: {metric.reason}")
        if not context:
            print("근거 일치도: 조회된 근거가 없어 평가하지 않았습니다.")
        if args.output:
            report = {"question": question, "customer_id": customer, "answer": answer,
                      "tool_results": [asdict(result) for result in captured], "evaluation": scores}
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"결과 저장: {args.output}")
    except Exception as error:
        print(f"실행 실패: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    print("점수는 자동 평가 결과입니다. 고객 데이터와 정책에 맞는지는 함께 확인해 주세요.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
