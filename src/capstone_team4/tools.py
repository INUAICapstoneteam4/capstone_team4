"""고객 데이터 조회 및 상담원 연결 담당 영역."""

from pathlib import Path

from .models import Session, ToolRequest, ToolResult

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


class SupportTools:
    def execute(self, request: ToolRequest, session: Session) -> ToolResult:
        raise NotImplementedError("권한 확인과 고객 데이터 조회를 구현해야 합니다")

    def handoff(self, session: Session, reason: str) -> ToolResult:
        raise NotImplementedError("상담원 연결 접수를 구현해야 합니다")
