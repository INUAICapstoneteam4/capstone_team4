"""가상 고객의 주문, 배송, 환불 정보 조회."""

import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from .models import Session, ToolRequest, ToolResult

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


class SupportTools:
    def _load(self, filename: str) -> list[dict]:
        return json.loads((DATA_DIR / "system" / f"{filename}.json").read_text(encoding="utf-8"))

    def has_repeated_unresolved(self, session: Session, order_id: str, intents: list[str]) -> bool:
        categories = [category for category in ("배송", "환불", "반품", "교환", "취소") if any(category in intent for intent in intents)]
        if not session.customer_id or not categories:
            return False
        path = DATA_DIR / "knowledge" / "consultation_history.json"
        records = json.loads(path.read_text(encoding="utf-8"))
        related = [record for record in records if record.get("customer_id") == session.customer_id and record.get("order_id") == order_id and any(category in str(record.get("intent", "")) for category in categories)]
        related.sort(key=lambda record: record.get("created_at", ""), reverse=True)
        return len(related) >= 2 and all(record.get("resolution_status") in {"미해결", "부분해결"} for record in related[:2])

    def execute(self, request: ToolRequest, session: Session) -> ToolResult:
        if request.name not in {"get_order", "get_delivery_status", "check_refund"}:
            return ToolResult(request, "error", error="지원하지 않는 도구입니다.")
        if not session.customer_id:
            return ToolResult(request, "error", error="고객 세션이 필요합니다.")
        if set(request.arguments) - {"order_id", "product_name", "query"}:
            return ToolResult(request, "error", error="지원하지 않는 조회 조건입니다.")
        if not all(value is None or isinstance(value, str) for value in request.arguments.values()):
            return ToolResult(request, "error", error="조회 조건은 문자열이어야 합니다.")
        query = " ".join(value for value in request.arguments.values() if value).strip()
        if not query:
            return ToolResult(request, "not_found", error="주문을 특정할 정보가 필요합니다.")
        owned = [row for row in self._load("orders") if row["customer_id"] == session.customer_id]
        order_id = re.search(r"ORD-\d{8}-\d{4}", query.upper())
        if order_id:
            matches = [row for row in owned if row["order_id"] == order_id.group()]
        else:
            terms = set(re.findall(r"[가-힣a-z0-9]+", query.casefold()))
            scored = []
            for row in owned:
                words = {word for item in row["items"] for word in re.findall(r"[가-힣a-z0-9]+", item["product_name"].casefold()) if len(word) >= 2}
                score = sum(any(term == word or term.removeprefix(word) in {"은", "는", "이", "가", "을", "를", "도"} for term in terms) for word in words)
                scored.append((score, row))
            highest = max((score for score, _ in scored), default=0)
            matches = [row for score, row in scored if highest > 0 and score == highest]
        if len(matches) != 1:
            return ToolResult(request, "not_found", error="본인 주문을 특정할 수 없습니다.")
        order = matches[0]
        if request.name == "get_order":
            data = {"order_id": order["order_id"], "status": order["status"], "items": order["items"], "amounts": order["amounts"]}
        elif request.name == "get_delivery_status":
            shipment = next((row for row in self._load("shipments") if row["order_id"] == order["order_id"] and row["customer_id"] == session.customer_id), None)
            if shipment is None:
                return ToolResult(request, "not_found", error="배송 정보를 찾을 수 없습니다.")
            fields = ("order_id", "status", "is_delayed", "delay_reason", "initial_estimated_delivery_date", "estimated_delivery_date", "delivered_at", "shipped_at")
            data = {field: shipment.get(field) for field in fields}
        else:
            conditions = {row["product_id"]: row for row in self._load("product_return_conditions")}
            data = {"order_id": order["order_id"], "order_status": order["status"], "paid_amount": order["amounts"]["paid_amount"], "claim": order.get("claim"), "product_return_conditions": [conditions.get(item["product_id"]) for item in order["items"]]}
        return ToolResult(request, "success", data=data)

    def handoff(self, session: Session, reason: str, codes: list[str] | None = None, summary: str = "") -> ToolResult:
        request = ToolRequest("handoff")
        now = datetime.now(ZoneInfo("Asia/Seoul"))
        codes = codes or []
        urgent = bool(set(codes) & {"E01", "E02", "E08"})
        business_hours = now.weekday() < 5 and (9 <= now.hour < 12 or 13 <= now.hour < 18)
        method = "당직 상담원 연결 요청" if urgent else "일반 상담원 연결 요청" if business_hours else "콜백 요청"
        reference = uuid4().hex
        database = DATA_DIR.parent / ".runtime" / "handoffs.sqlite3"
        try:
            database.parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(database) as connection:
                connection.execute("CREATE TABLE IF NOT EXISTS handoffs (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, customer_id TEXT, method TEXT NOT NULL, reason TEXT NOT NULL, codes TEXT NOT NULL)")
                connection.execute("INSERT INTO handoffs VALUES (?, ?, ?, ?, ?, ?)", (reference, now.isoformat(), session.customer_id, method, f"{reason}\n{summary}".strip(), json.dumps(codes, ensure_ascii=False)))
        except (OSError, sqlite3.Error):
            return ToolResult(request, "error", error="가상 상담원 접수를 저장하지 못했습니다.")
        return ToolResult(request, "success", data={"receipt_id": reference, "method": method, "status": "가상 접수 완료", "created_at": now.isoformat(), "simulation": True})
