"""3. Naive RAG 파이프라인 — 검색한 문서를 프롬프트에 넣어 답변 생성"""
import pathlib

from llm_client import client, MODEL
from policy_search import load_policy_docs, rank_policies


DOCS = [d for f in sorted(pathlib.Path("data/knowledge").glob("*.md")) for d in load_policy_docs(f)]


def search_policy(question, k=3):
    return rank_policies(question, DOCS, k)


def ask_llm(prompt):
    resp = client.chat.completions.create(
    model=MODEL, messages=[{"role": "user", "content":prompt}], temperature=0)
    return resp.choices[0].message.content

def pipeline(question):
    documents = search_policy(question)
    context = "\n\n".join(d["text"] for d in documents)

    prompt = f"""다음 문서를 참고하여 고객 질문에 답변하세요.
    참고 문서:
    {context}
    고객 질문:
    {question}"""
    answer = ask_llm(prompt)
    return answer, documents

if __name__ == "__main__":
    answer, documents = pipeline("무료 배송 기준이 얼마인가요?")
    for d in documents:
        print(f"[검색] {d['meta']['doc_id']} · {d['meta']['status']} · {d['meta']['title']}")
        print("[답변]", answer)