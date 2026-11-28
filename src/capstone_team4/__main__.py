import argparse
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from openai import APIError

from .agent import Agent
from .models import Session
from .rag import PolicyRAG
from .tools import SupportTools
from .verification import Verifier
from .workflow import SupportWorkflow


def main() -> None:
    parser = argparse.ArgumentParser(description="고객 상담 아키텍처 개발용 실행 틀")
    parser.add_argument("--customer", help="가상 고객 ID")
    parser.add_argument("--timeout", type=float, default=90, help="LLM 호출당 제한 시간(초)")
    parser.add_argument("--trace", action="store_true", help="처리 단계와 검증 결과 출력")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("제한 시간은 0보다 커야 합니다.")

    session = Session(customer_id=args.customer)
    agent = Agent(timeout=args.timeout)
    events = []
    def trace(message):
        events.append(message)
        if args.trace:
            print(f"[처리 과정] {message}", flush=True)
    workflow = SupportWorkflow(agent, PolicyRAG(agent), SupportTools(), Verifier(agent), trace=trace)
    print("가상 고객 상담 | /exit 종료 · /reset 대화 초기화")
    while True:
        try:
            question = input("고객> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if question == "/exit":
            break
        if question == "/reset":
            session.history.clear()
            continue
        if not question:
            continue
        events.clear()
        print("상담 내용을 확인하는 중…", flush=True)
        try:
            answer = workflow.respond(question, session)
        except NotImplementedError as error:
            print(f"미구현: {error}")
            continue
        except (APIError, ValueError) as error:
            print(f"처리 오류: {type(error).__name__}: {error}")
            continue
        print(f"상담원> {answer}")
        session.history.extend([
            {"role": "user", "content": question},
            {"role": "assistant", "content": answer},
        ])
        log_path = Path(__file__).resolve().parents[2] / ".runtime" / "conversations.jsonl"
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as log:
                log.write(json.dumps({"time": datetime.now(ZoneInfo("Asia/Seoul")).isoformat(), "customer_id": session.customer_id, "question": question, "answer": answer, "events": events}, ensure_ascii=False) + "\n")
        except OSError:
            print("처리 기록을 저장하지 못했습니다.")


if __name__ == "__main__":
    main()
