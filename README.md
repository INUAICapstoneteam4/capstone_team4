# 이커머스 상담 AI

새 아키텍처를 개발하기 위한 프로젝트입니다. 기존 베이스라인 코드와 실행 방법은 [legacy](legacy/README.md)에 보관합니다. 기존 코드와 새 구현에서 사용할 상담 데이터는 `data/`에 있습니다.

## 공통 코드 틀

프로젝트 루트에서 `uv run python -m capstone_team4 --customer C0004`로 실행합니다. 현재는 개발용 인터페이스이며 질문을 입력하면 구현이 필요한 단계가 표시됩니다.

| 파일 | 담당 범위 |
| --- | --- |
| `models.py` | 단계 사이에서 공유할 세션, 계획, 조회 결과, 근거, 답변과 검증 결과 |
| `workflow.py`, `agent.py` | 전체 흐름 연결, 상황 분석, 계획과 답변 생성 |
| `rag.py` | 검색어 재구성, 정책 검색, 근거 평가 |
| `tools.py`, `verification.py` | 고객 데이터 조회, 상담원 접수, LLM 및 Python 검증 |

각 파일은 `src/capstone_team4/`에 있습니다. 공통 자료형은 개발 과정에서 팀이 합의해 확장합니다. 워크플로 분기와 재검색 연결은 작성되어 있으며, 실제 조회, 상담원 접수, 근거 평가 및 검증 기능은 구현이 필요합니다.

Agent는 `get_order`, `get_delivery_status`, `check_refund` 도구 요청과 정책 검색어를 계획합니다. `SupportTools.execute(request, session)`은 `ToolResult`를 반환하고 고객 소유권과 인자를 확인해야 합니다. `PolicyRAG.search(query)`도 `ToolResult`를 반환하며, `assess(question, results)`는 `EvidenceAssessment`를 반환합니다. 상담원 접수와 두 검증 함수도 각각 `tools.py`, `verification.py`의 인터페이스에 맞춰 구현합니다. 워크플로는 근거가 부족하면 수정 검색어로 한 번 재검색하며, 검증 함수가 연결되기 전에는 답변을 내보내지 않습니다.
