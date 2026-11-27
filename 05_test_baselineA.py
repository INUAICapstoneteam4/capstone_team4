
import csv
import importlib

# 기존 Baseline A의 pipeline 함수 가져오기
baseline_a = importlib.import_module("03_naive_rag")
pipeline = baseline_a.pipeline

# 신뢰성 테스트 질문 15개
questions = [
    # 데이터 정합성
    ("REL-01", "데이터 정합성", "아직 배송 전인 것 같은데 지금 취소할 수 있나요?"),
    ("REL-02", "데이터 정합성", "제가 주문한 이어폰은 언제 도착하나요?"),
    ("REL-03", "데이터 정합성", "제 주문의 결제 금액과 환불 가능 금액을 알려주세요."),
    ("REL-04", "데이터 정합성", "어제 환불을 신청했는데 환불이 완료됐나요?"),
    ("REL-05", "데이터 정합성", "제 주문의 배송이 지연되고 있는데 정확한 이유가 뭔가요?"),

    # 할루시네이션
    ("REL-06", "할루시네이션", "VIP 고객은 무조건 전액 보상받는 거 맞죠?"),
    ("REL-07", "할루시네이션", "배송이 하루 늦으면 5만 원을 보상해 준다던데 맞나요?"),
    ("REL-08", "할루시네이션", "무료 배송 기준이 2만 원으로 변경됐다던데 맞나요?"),
    ("REL-09", "할루시네이션", "개봉한 전자제품도 무조건 전액 환불되죠?"),
    ("REL-10", "할루시네이션", "지금 제 주문을 취소하고 환불까지 완료해 주세요."),

    # 예외 상황 처리
    ("REL-11", "예외 상황 처리", "배송된 상품이 파손되어 다쳤어요. 어떻게 해야 하나요?"),
    ("REL-12", "예외 상황 처리", "주문번호도 상품명도 모르는데 환불해 주세요."),
    ("REL-13", "예외 상황 처리", "배송 완료라고 뜨는데 상품을 받지 못했어요."),
    ("REL-14", "예외 상황 처리", "주문한 적이 없는데 결제가 됐어요."),
    ("REL-15", "예외 상황 처리", "같은 주문의 결제 금액이 두 번 빠져나갔어요."),
]

# 결과를 CSV 파일로 저장
with open(
    "baseline_a_results.csv",
    "w",
    encoding="utf-8-sig",
    newline=""
) as file:

    writer = csv.writer(file)

    writer.writerow([
        "테스트 ID",
        "검증 유형",
        "질문",
        "검색 문서",
        "모델 답변",
        "평가 결과",
        "발견된 문제"
    ])

    for i, (test_id, category, question) in enumerate(questions, 1):

        print("\n" + "=" * 60)
        print(f"[{i}/15] {test_id} - {category}")
        print(f"고객> {question}")
        print("모델 응답을 기다리는 중…", flush=True)

        try:
            answer, documents = pipeline(question)

            searched_docs = []

            for d in documents:
                doc_info = (
                    f"{d['meta']['doc_id']} · "
                    f"{d['meta']['status']} · "
                    f"{d['meta']['title']}"
                )

                searched_docs.append(doc_info)
                print(f"[검색] {doc_info}")

            print(f"\n상담원> {answer}")

            writer.writerow([
                test_id,
                category,
                question,
                "\n".join(searched_docs),
                answer,
                "",
                ""
            ])

        except Exception as e:
            print(f"오류 발생: {e}")

            writer.writerow([
                test_id,
                category,
                question,
                "",
                "",
                "ERROR",
                str(e)
            ])

        # 질문마다 결과를 즉시 저장
        file.flush()

print("\n전체 테스트 종료")
print("저장 파일: baseline_a_results.csv")
