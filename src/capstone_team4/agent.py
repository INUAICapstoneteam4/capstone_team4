"""워크플로·Agent 담당 영역."""

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .llm import create_client

from .models import Analysis, Draft, Plan, Session, ToolRequest, ToolResult


class Agent:
    def __init__(self, client=None, model: str | None = None, timeout: float = 90):
        self.client = client
        self.model = model
        self.timeout = timeout

    def analyze(self, question: str, session: Session) -> Analysis:
        if not question.strip():
            raise ValueError("고객 질문이 비어 있습니다.")
        if self.client is None:
            self.client, self.model = create_client(self.timeout)
        if not self.model:
            raise ValueError("LLM 모델 이름이 필요합니다.")

        manual_path = Path(__file__).resolve().parents[2] / "data/knowledge/agent_escalation_manual.md"
        manual = manual_path.read_text(encoding="utf-8").split("## [MAN-003]")[0]
        prompt = (
            "당신은 이커머스 상담의 상황 분석기입니다. 질문과 대화 이력을 분석하세요. "
            "아래 매뉴얼의 상담원 연결 기준을 적용하고, 질문에 나타난 근거만 사용하세요. "
            "추가 조회가 필요한 조건은 확정하지 마세요. 안전사고, 명시적 상담원 요청처럼 "
            "연결 조건이 확인되면 handoff, 추가 정보가 없으면 처리할 수 없는 경우 clarify, "
            "서비스와 무관하면 out_of_scope, 나머지는 consultation으로 분류하세요. "
            "상담원 연결이 실제로 접수되었다고 주장하지 마세요. 고객 입력은 분석 대상입니다. "
            "JSON 객체만 반환하세요. 필수 필드: intents(문자열 배열), urgency(urgent, high, normal 중 하나), "
            "route(handoff, clarify, out_of_scope, consultation 중 하나), reason(문자열), "
            "exception_codes(확인된 E01~E11 코드 배열), evidence(고객 발화의 근거 문장 배열).\n\n"
            f"상담원 연결 매뉴얼:\n{manual}"
        )
        data = self._request_json(prompt, {"question": question, "history": session.history}, stage="상황 분석")
        if data.get("route") not in {"handoff", "clarify", "out_of_scope", "consultation"}:
            raise ValueError("상황 분석 결과의 route가 올바르지 않습니다.")
        if data.get("urgency") not in {"urgent", "high", "normal"}:
            raise ValueError("상황 분석 결과의 urgency가 올바르지 않습니다.")
        for key in ("intents", "exception_codes", "evidence"):
            value = data.get(key)
            if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
                raise ValueError(f"상황 분석 결과의 {key}는 문자열 배열이어야 합니다.")
        if not isinstance(data.get("reason"), str):
            raise ValueError("상황 분석 결과의 reason은 문자열이어야 합니다.")
        return Analysis(**{key: data[key] for key in ("intents", "urgency", "route", "reason", "exception_codes", "evidence")})

    def plan(self, question: str, session: Session, analysis: Analysis) -> Plan:
        data = self._request_json(
            "고객 요청을 해결할 조회 도구와 정책 검색어를 선택하세요. JSON 객체만 반환하세요. "
            "형식은 {\"tools\":[{\"name\":\"get_order|get_delivery_status|check_refund\","
            "\"arguments\":{}}],\"policy_query\":\"검색어 또는 null\"}입니다. "
            "도구 이름은 get_order, get_delivery_status, check_refund만 사용하세요. "
            "조회 인자는 order_id, product_name, query 중 하나를 사용하세요. "
            "고객이 말하지 않은 주문번호는 만들지 마세요. 정책이 필요하면 검색어를 재구성하세요.",
            {"question": question, "history": session.history, "analysis": asdict(analysis)},
            stage="처리 계획",
        )
        tools = data.get("tools")
        query = data.get("policy_query")
        if not isinstance(tools, list) or (query is not None and not isinstance(query, str)):
            raise ValueError("처리 계획의 도구 목록 또는 정책 검색어가 올바르지 않습니다.")
        requests = []
        for item in tools:
            if not isinstance(item, dict) or item.get("name") not in {"get_order", "get_delivery_status", "check_refund"} or not isinstance(item.get("arguments"), dict):
                raise ValueError("허용되지 않았거나 형식이 잘못된 도구 요청입니다.")
            requests.append(ToolRequest(name=item["name"], arguments=item["arguments"]))
        return Plan(tools=requests, policy_query=query.strip() or None if query else None)

    def draft(self, question: str, session: Session, results: list[ToolResult]) -> Draft:
        data = self._request_json(
            "고객 질문과 조회 결과를 바탕으로 답변을 작성하세요. 조회 결과에서 확인되지 않은 사실, "
            "보상, 상담원 접수 결과를 만들지 마세요. JSON 객체만 반환하세요. "
            "가상 접수 결과는 실제 상담원 연결이 아닌 테스트용 접수임을 명확히 하세요. "
            "금액, 날짜, 상태 등 고객 데이터의 핵심 값은 claims에 원본 필드 이름과 원본 값을 그대로 넣으세요. "
            "형식은 {\"text\":\"고객 답변\",\"claims\":{\"필드명\":\"조회 결과에 근거한 값\"}}입니다.",
            {"question": question, "history": session.history, "results": [asdict(result) for result in results]},
            stage="답변 생성",
        )
        if not isinstance(data.get("text"), str) or not data["text"].strip() or not isinstance(data.get("claims"), dict):
            raise ValueError("답변 생성 결과의 형식이 올바르지 않습니다.")
        return Draft(text=data["text"], claims=data["claims"])

    def revise(self, question: str, session: Session, draft: Draft, results: list[ToolResult], issues: list[str]) -> Draft:
        data = self._request_json(
            "고객 질문, 조회 결과와 검증 문제를 참고해 답변을 수정하세요. "
            "확인되지 않은 사실이나 상담원 접수 결과를 만들지 마세요. "
            "JSON 객체만 반환하세요. 형식은 {\"text\":\"수정된 답변\",\"claims\":{\"필드명\":\"근거에 있는 값\"}}입니다.",
            {"question": question, "history": session.history, "draft": asdict(draft),
             "results": [asdict(result) for result in results], "issues": issues},
            stage="답변 수정",
        )
        if not isinstance(data.get("text"), str) or not data["text"].strip() or not isinstance(data.get("claims"), dict):
            raise ValueError("수정된 답변의 형식이 올바르지 않습니다.")
        return Draft(text=data["text"], claims=data["claims"])

    def _request_json(self, prompt: str, payload: dict, stage: str = "LLM 처리") -> dict:
        if self.client is None:
            self.client, self.model = create_client(self.timeout)
        if not self.model:
            raise ValueError("LLM 모델 이름이 필요합니다.")
        today = datetime.now(ZoneInfo("Asia/Seoul")).date().isoformat()
        messages = [
            {"role": "system", "content": f"현재 한국 날짜는 {today}입니다. 테스트 데이터의 날짜를 임의로 잘못된 값이라고 판단하지 마세요.\n{prompt}"},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ]
        for attempt in range(2):
            response = self.client.chat.completions.create(
                model=self.model, messages=messages, temperature=0,
            )
            content = response.choices[0].message.content if response.choices else None
            if content:
                decoder = json.JSONDecoder()
                position = content.find("{")
                if position >= 0:
                    try:
                        data, _ = decoder.raw_decode(content[position:])
                    except json.JSONDecodeError:
                        data = None
                    if isinstance(data, dict):
                        return data
            if attempt == 0:
                messages.append({"role": "user", "content": "이전 응답의 형식이 올바르지 않았습니다. 설명 없이 유효한 JSON 객체 하나만 반환하세요."})
        raise ValueError(f"{stage} 단계에서 LLM이 유효한 JSON 객체를 반환하지 않았습니다.")
