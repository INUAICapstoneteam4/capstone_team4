"""LLM 답변 검토의 사용 여부와 단계별 시간을 비교한다."""

import argparse
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from capstone_team4.agent import Agent
from capstone_team4.models import Session, Verification
from capstone_team4.rag import PolicyRAG
from capstone_team4.tools import SupportTools
from capstone_team4.verification import Verifier
from capstone_team4.workflow import SupportWorkflow


class TimedCalls:
    def __init__(self, target, labels, timings):
        self.target = target
        self.labels = labels
        self.timings = timings

    def __getattr__(self, name):
        method = getattr(self.target, name)
        if name not in self.labels:
            return method

        def call(*args, **kwargs):
            started = time.monotonic()
            try:
                return method(*args, **kwargs)
            finally:
                self.timings[self.labels[name]] += time.monotonic() - started

        return call


class NoReviewVerifier:
    def __init__(self, verifier):
        self.verifier = verifier

    def review(self, question, draft, results):
        return Verification(True)

    def check(self, draft, session, results):
        return self.verifier.check(draft, session, results)


def run_case(question, customer, with_review):
    timings = defaultdict(float)
    agent = TimedCalls(Agent(), {
        "analyze": "상황 분석", "plan": "처리 계획", "draft": "답변 생성", "revise": "답변 수정",
    }, timings)
    rag = TimedCalls(PolicyRAG(), {"search": "정책 검색", "assess": "근거 평가"}, timings)
    tools = TimedCalls(SupportTools(), {"execute": "고객 데이터 조회", "handoff": "상담원 연결"}, timings)
    base_verifier = Verifier()
    verifier = base_verifier if with_review else NoReviewVerifier(base_verifier)
    verifier = TimedCalls(verifier, {"review": "LLM 답변 검토", "check": "Python 최종 검증"}, timings)
    workflow = SupportWorkflow(agent, rag, tools, verifier)
    started = time.monotonic()
    try:
        answer = workflow.respond(question, Session(customer_id=customer))
        error = None
    except Exception as exc:
        answer = None
        error = f"{type(exc).__name__}: {exc}"
    elapsed = time.monotonic() - started
    return answer, error, elapsed, timings


def main():
    parser = argparse.ArgumentParser(description="LLM 답변 검토 시간 비교")
    parser.add_argument("--customer", required=True, help="가상 고객 ID")
    parser.add_argument("--question", help="테스트할 질문. 생략하면 직접 입력")
    args = parser.parse_args()
    question = args.question or input("고객 질문> ").strip()
    if not question:
        parser.error("질문을 입력해 주세요.")
    print("같은 질문을 두 번 실행합니다. 실제 LLM을 호출하므로 시간이 걸릴 수 있습니다.", flush=True)
    print("각 결과는 독립적으로 생성되므로 답변과 처리 경로가 달라질 수 있습니다.")
    for with_review in (True, False):
        label = "LLM 답변 검토 포함" if with_review else "LLM 답변 검토 제외"
        print(f"\n[{label}] 실행 중…", flush=True)
        answer, error, elapsed, timings = run_case(question, args.customer, with_review)
        print(f"전체 소요 시간: {elapsed:.1f}초")
        for stage, seconds in timings.items():
            if not with_review and stage == "LLM 답변 검토":
                continue
            print(f"  {stage}: {seconds:.1f}초")
        if error:
            print(f"실행 오류: {error}")
        else:
            print(f"답변: {answer}")
    print("\n두 답변의 사실과 근거는 사람이 확인해야 합니다.")


if __name__ == "__main__":
    main()
