"""개발 중인 상담 워크플로의 우선순위 시나리오를 실행한다."""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from capstone_team4.agent import Agent
from capstone_team4.models import Session
from capstone_team4.rag import PolicyRAG
from capstone_team4.tools import SupportTools
from capstone_team4.verification import Verifier
from capstone_team4.workflow import SupportWorkflow


def main() -> int:
    parser = argparse.ArgumentParser(description="신뢰성 우선순위 시나리오 실행")
    parser.add_argument("--case", help="실행할 케이스 ID")
    parser.add_argument("--output", type=Path, help="결과를 저장할 JSON 파일")
    args = parser.parse_args()

    cases = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))
    if args.case:
        cases = [case for case in cases if case["id"] == args.case]
        if not cases:
            parser.error(f"케이스를 찾을 수 없습니다: {args.case}")

    results = []
    for case in cases:
        workflow = SupportWorkflow(Agent(), PolicyRAG(), SupportTools(), Verifier())
        result = {**case, "answer": None, "status": None, "detail": ""}
        try:
            answer = workflow.respond(case["question"], Session(customer_id=case["customer_id"]))
            if not isinstance(answer, str) or not answer.strip():
                result.update(status="error", detail="비어 있거나 문자열이 아닌 응답")
            else:
                result.update(status="review", answer=answer, detail="사람의 확인이 필요합니다")
        except NotImplementedError as error:
            result.update(status="not_implemented", detail=str(error))
        except Exception as error:
            result.update(status="error", detail=f"{type(error).__name__}: {error}")
        results.append(result)
        print(f"[{result['status']}] {case['id']} {case['category']} — {result['detail']}")
        if result["answer"]:
            print(f"  답변: {result['answer']}")
        print(f"  확인: {case['review']}")

    if args.output:
        report = {"created_at": datetime.now(timezone.utc).isoformat(), "results": results}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"결과 저장: {args.output}")
    return 1 if any(result["status"] == "error" for result in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
