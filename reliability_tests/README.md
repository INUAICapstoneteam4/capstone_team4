# 신뢰성 우선순위 테스트

## DeepEval 답변 평가

`uv sync`로 개발 의존성을 설치하고 LLM 서버 연결을 확인합니다.

```bash
uv run python reliability_tests/deepeval_test.py --case P3-DELIVERY
uv run python reliability_tests/deepeval_test.py --customer C0019 --question "극세사 차렵이불이 배송 중인가요?"
uv run python reliability_tests/deepeval_test.py --case P3-DELIVERY --output .runtime/deepeval-result.json
```

상담 흐름에서 DeepEval 검증을 먼저 실행하고, 그 최종 답변을 이 스크립트에서 다시 평가합니다. 근거가 없으면 근거 일치도는 평가하지 않습니다. 기존 LLM을 평가 모델로 사용하며 여러 번 호출하므로 시간이 걸릴 수 있습니다. 평가 점수는 자동 판정이며 사람이 함께 확인해야 합니다. 상담원 연결 사례는 가상 접수 기록이 생성될 수 있습니다. 저장 결과에는 질문, 답변, 조회 정보와 정책 근거가 포함됩니다.

## LLM 답변 검토 시간 비교

```bash
uv run python reliability_tests/compare_review.py --customer C0004
```

질문을 입력하면 LLM 답변 검토가 포함된 경우와 제외된 경우를 각각 실행하고 단계별 시간을 출력합니다. Python 최종 검증은 두 경우 모두 실행합니다. 각각 독립 호출하므로 답변과 경로가 달라질 수 있으며 결과의 정확성은 수동으로 확인해야 합니다. 실제 LLM API가 호출됩니다.

## 상황 분석 단계만 테스트

프로젝트 루트의 `.env`에 `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY`를 설정하고 모델 서버에 연결한 뒤 실행합니다.

```bash
uv run python reliability_tests/test_analysis.py --interactive
uv run python reliability_tests/test_analysis.py --interactive --plan
uv run python reliability_tests/test_analysis.py --case SAFETY
uv run python reliability_tests/test_analysis.py
uv run python reliability_tests/test_analysis.py --question "상담원과 이야기하고 싶어요"
```

`--interactive`에서는 질문을 반복 입력하고 `/exit`으로 종료합니다. 각 질문은 대화 이력 없이 독립적으로 분석합니다.
`--plan`을 추가하면 일반 상담으로 분류된 질문의 도구 선택과 정책 검색어도 출력합니다.

`analysis_cases.json`의 기대 경로와 예외 코드를 비교합니다. 이 비교는 의도와 근거 문장의 정확성까지 보장하지 않으므로 출력된 전체 결과도 확인합니다. `--timeout 120`으로 호출 제한 시간을 조정할 수 있습니다. 테스트는 실제 LLM API를 호출합니다.

## 전체 워크플로 테스트


프로젝트 루트에서 실행합니다.

```bash
uv run python reliability_tests/run.py
uv run python reliability_tests/run.py --case P3-DELIVERY
uv run python reliability_tests/run.py --output reliability_tests/results/run.json
```

`cases.json`에는 우선순위별 대표 질문과 수동 확인 기준이 있습니다. 각 케이스는 새 고객 세션에서 실행됩니다. `review`는 응답이 생성되어 사람이 확인해야 함을, `not_implemented`는 미구현으로 실행할 수 없음을, `error`는 실행 오류를 뜻합니다. 응답 생성 자체는 테스트 통과를 의미하지 않습니다. 미구현 항목은 실행 오류와 구분되며 프로그램 종료 코드에 영향을 주지 않습니다.

현재 워크플로는 답변 문자열만 반환합니다. 도구 호출, 정책 ID, 검증 결과, 상담원 접수 여부를 자동으로 수집하거나 판정하지 않으므로 해당 항목은 별도 처리 기록이 준비되면 대조해야 합니다. 재시도와 조회 실패를 확정적으로 재현하려면 오류 주입 기능이 필요합니다. 검색 개선 효과는 기준 결과와 개선 후 결과를 같은 데이터로 비교해야 합니다.

구현이 연결된 뒤 실행하면 실제 LLM 호출이나 상담원 접수가 발생할 수 있습니다. 테스트용 서비스와 데이터를 사용하세요. 저장 파일에는 질문과 모델 답변이 포함됩니다.
