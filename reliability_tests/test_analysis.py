"""상황 분석 LLM을 독립적으로 실행하는 테스트."""

import argparse
import json
import sys
from pathlib import Path

from openai import APIConnectionError, APITimeoutError

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from capstone_team4.agent import Agent
from capstone_team4.models import Session

ROUTES = {
    "handoff": "상담원 연결 필요",
    "consultation": "일반 상담 진행",
    "clarify": "고객에게 추가 질문 필요",
    "out_of_scope": "상담 서비스 범위 밖",
}
URGENCY = {"urgent": "긴급", "high": "높음", "normal": "보통"}
EXCEPTIONS = {
    "E01": "법적 분쟁 언급", "E02": "신체 상해·화재·안전사고",
    "E03": "반복적인 욕설·폭언·협박", "E04": "보상·위로금·재량 보상 요구",
    "E05": "정책상 불가한 사항의 예외 요구", "E06": "50만 원 이상 환불 예정",
    "E07": "배송 사고 접수 또는 하자 판정", "E08": "개인정보 유출 또는 계정 도용 의심",
    "E09": "동일 문의 3회 이상 미해결", "E10": "상담원 연결 요청",
    "E11": "답변 근거를 찾을 수 없음",
}
TOOLS = {"get_order": "주문 조회", "get_delivery_status": "배송 조회", "check_refund": "환불 확인"}
ARGUMENTS = {"order_id": "주문번호", "product_name": "상품명", "query": "검색 내용"}


def describe_exception(code: str) -> str:
    return EXCEPTIONS.get(code, f"분류 확인 필요 ({code})")


def show_result(result, plan=None):
    print("\n[상황 분석 결과]")
    print(f"고객의 요청: {', '.join(result.intents) or '확인된 요청 없음'}")
    print(f"긴급도: {URGENCY.get(result.urgency, '확인 필요')}")
    print(f"처리 방향: {ROUTES.get(result.route, '확인 필요')}")
    print(f"판단 이유: {result.reason or '제시되지 않음'}")
    exceptions = [describe_exception(code) for code in result.exception_codes]
    print(f"확인된 예외 상황: {', '.join(exceptions) or '없음'}")
    print(f"판단에 사용한 고객 발화: {', '.join(result.evidence) or '제시되지 않음'}")
    if plan is not None:
        print("\n[예상 처리 계획]")
        if plan.tools:
            for request in plan.tools:
                print(f"- {TOOLS.get(request.name, '이름을 확인해야 하는 도구')}")
                for key, value in request.arguments.items():
                    print(f"  {ARGUMENTS.get(key, key)}: {value}")
        else:
            print("- 선택된 조회 도구 없음")
        print(f"정책 검색어: {plan.policy_query or '정책 검색 계획 없음'}")
        print("위 내용은 모델이 제안한 계획입니다. 실제 조회는 실행하지 않았습니다.")
    print()


def show_error(error):
    if isinstance(error, APITimeoutError):
        print("모델 응답 시간이 초과됐습니다. 서버 상태를 확인해 주세요.")
    elif isinstance(error, APIConnectionError):
        print("모델 서버에 연결할 수 없습니다. 서버와 연결 설정을 확인해 주세요.")
    else:
        print(f"분석 중 오류가 발생했습니다. 상세 내용: {error}")


def main() -> int:
    parser = argparse.ArgumentParser(description="상황 분석 단계 테스트")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--case", help="테스트 케이스 ID")
    mode.add_argument("--question", help="직접 입력할 질문")
    mode.add_argument("--interactive", action="store_true", help="질문을 반복해서 직접 입력")
    parser.add_argument("--customer", default="C0004", help="가상 고객 ID")
    parser.add_argument("--timeout", type=float, default=90, help="호출당 제한 시간(초)")
    parser.add_argument("--plan", action="store_true", help="상황 분석 후 처리 계획도 출력")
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
                plan = agent.plan(question, Session(customer_id=args.customer), result) if args.plan and result.route == "consultation" else None
            except Exception as error:
                show_error(error)
                continue
            show_result(result, plan)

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
            plan = agent.plan(case["question"], Session(customer_id=args.customer), result) if args.plan and result.route == "consultation" else None
        except Exception as error:
            show_error(error)
            failed = True
            continue
        show_result(result, plan)
        if "expected_route" in case:
            passed = result.route == case["expected_route"]
            if "expected_code" in case:
                passed = passed and case["expected_code"] in result.exception_codes
            print(f"경로·예외 코드 비교: {'일치' if passed else '불일치'}")
            expected_exception = describe_exception(case["expected_code"]) if case.get("expected_code") else "별도로 지정하지 않음"
            print(f"기대 처리 방향: {ROUTES[case['expected_route']]}, 기대 예외 상황: {expected_exception}")
            failed = failed or not passed
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
