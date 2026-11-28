import argparse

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
    args = parser.parse_args()

    session = Session(customer_id=args.customer)
    workflow = SupportWorkflow(Agent(), PolicyRAG(), SupportTools(), Verifier())
    print("고객 상담 개발용 틀 | /exit 종료 · /reset 대화 초기화")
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


if __name__ == "__main__":
    main()
