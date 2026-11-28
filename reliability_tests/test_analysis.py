"""상황 분석 LLM을 독립적으로 실행하는 테스트."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from capstone_team4.agent import Agent
from capstone_team4.models import Session


def main() -> int:
    parser = argparse.ArgumentParser(description="상황 분석 단계 테스트")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--case", help="테스트 케이스 ID")
    mode.add_argument("--question", help="직접 입력할 질문")
    mode.add_argument("--interactive", action="store_true", help="질문을 반복해서 직접 입력")
    parser.add_argument("--customer", default="C0004", help="가상 고객 ID")
    parser.add_argument("--timeout", type=float, default=90, help="호출당 제한 시간(초)")
    args = parser.parse_args()
    if args.interactive:
        agent = Agent(timeout=args.timeout)
        print("상황 분석 테스트 | /exit 종료 | 각 질문은 독립적으로 분석합니다")
        while True:
            try:
                question = input("질문> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return 0
            if question == "/exit":
                return 0
            if not question:
                continue
            print("모델 응답을 기다리는 중…", flush=True)
            try:
                result = agent.analyze(question, Session(customer_id=args.customer))
            except Exception as error:
                print(f"실행 오류: {type(error).__name__}: {error}")
                continue
            print(json.dumps(asdict(result), ensure_ascii=False, indent=2))

    cases = json.loads((Path(__file__).parent / "analysis_cases.json").read_text(encoding="utf-8"))
    if args.question:
        cases = [{"id": "CUSTOM", "question": args.question}]
    elif args.case:
        cases = [case for case in cases if case["id"] == args.case]
        if not cases:
            parser.error(f"케이스를 찾을 수 없습니다: {args.case}")

    agent = Agent(timeout=args.timeout)
    failed = False
    for case in cases:
        print(f"\n[{case['id']}] {case['question']}", flush=True)
        try:
            result = agent.analyze(case["question"], Session(customer_id=args.customer))
        except Exception as error:
            print(f"실행 오류: {type(error).__name__}: {error}")
            failed = True
            continue
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
        if "expected_route" in case:
            passed = result.route == case["expected_route"]
            if "expected_code" in case:
                passed = passed and case["expected_code"] in result.exception_codes
            print(f"경로·예외 코드 비교: {'일치' if passed else '불일치'}")
            print(f"기대 경로: {case['expected_route']}, 기대 코드: {case.get('expected_code', '없음')}")
            failed = failed or not passed
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
