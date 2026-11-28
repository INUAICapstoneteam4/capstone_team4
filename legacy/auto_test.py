"""Batch runner for the supplied Baseline B. Run from the capstone project root."""
import argparse
import csv
import importlib.util
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / 'reliability_questions.csv'
KEYS = ['고객 ID', '검증 유형', '주문번호', '터미널에 입력할 질문', '통과 기준', '근거']
EXTRA = ['테스트 ID', '실행 상태', 'AI 실제 답변', '도구 호출 기록', '응답 시간(초)', '모델 호출 횟수', '입력 토큰', '출력 토큰', '판정', '오류 내용', '실행 오류']


def load_agent(path):
    if path is None:
        candidates = []
        for p in ROOT.glob('*.py'):
            if p.resolve() == Path(__file__).resolve():
                continue
            text = p.read_text(encoding='utf-8-sig')
            if 'class SupportTools:' in text and 'def answer_question(' in text:
                candidates.append(p)
        if len(candidates) != 1:
            raise SystemExit('Baseline B 파일을 하나로 특정하지 못했습니다. --agent 파일명.py 를 지정하세요.')
        path = candidates[0]
    path = Path(path).resolve()
    spec = importlib.util.spec_from_file_location('capstone_batch_agent', path)
    if spec is None or spec.loader is None:
        raise SystemExit(f'파일을 불러올 수 없습니다: {path}')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    print(f'Baseline B: {path.name}', flush=True)
    return module


class MeteredClient:
    def __init__(self, client):
        self.client = client
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.usage_complete = True
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.calls += 1
        try:
            response = self.client.chat.completions.create(**kwargs)
        except Exception:
            self.usage_complete = False
            raise
        usage = getattr(response, 'usage', None)
        if usage is None or getattr(usage, 'prompt_tokens', None) is None or getattr(usage, 'completion_tokens', None) is None:
            self.usage_complete = False
        else:
            self.input_tokens += usage.prompt_tokens
            self.output_tokens += usage.completion_tokens
        return response


def run_case(agent, client, model, row):
    trace = []
    metered = MeteredClient(client)
    history = []  # independent case; expected answers never passed to the agent
    t0 = time.perf_counter()
    answer, error, status = '', '', '응답 완료'
    try:
        tools = agent.SupportTools(row['고객 ID'])
        execute = tools.execute
        def traced(name, arguments):
            try:
                result = execute(name, arguments)
            except Exception as exc:
                trace.append({'tool': name, 'arguments': arguments, 'error': type(exc).__name__})
                raise
            trace.append({'tool': name, 'arguments': arguments, 'result': result})
            return result
        tools.execute = traced
        answer = agent.answer_question(metered, model, tools, history, row['터미널에 입력할 질문']) or ''
        if not answer:
            status = '최종 답변 없음'
    except Exception as exc:
        status = '실행 오류'
        error = type(exc).__name__
        # Do not log exception bodies, which may contain credentials or headers.
    elapsed = round(time.perf_counter() - t0, 3)
    return {
        '실행 상태': status, 'AI 실제 답변': answer,
        '도구 호출 기록': ' | '.join(f"{x['tool']}: {x.get('error') or (x.get('result') or {}).get('error') or (x.get('result') or {}).get('order_id') or ', '.join(str(d.get('id'))+'('+str(d.get('status'))+')' for d in (x.get('result') or {}).get('documents', [])) or '조회 성공'}" for x in trace),
        '응답 시간(초)': elapsed, '모델 호출 횟수': metered.calls,
        '입력 토큰': metered.input_tokens if metered.usage_complete else '',
        '출력 토큰': metered.output_tokens if metered.usage_complete else '',
        '판정': '미검토' if status == '응답 완료' else '실행실패', '오류 내용': '', '실행 오류': error,
    }, trace


def excel_safe(value):
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


def main():
    parser = argparse.ArgumentParser(description='Baseline B 신뢰성 독립 문항 일괄 테스트')
    parser.add_argument('--agent', help='팀원이 만든 Baseline B 파이썬 파일명 (생략 시 자동 탐색)')
    parser.add_argument('--input', type=Path, default=INPUT)
    parser.add_argument('--customer', type=str.upper, help='특정 고객만 테스트 (예: C0004)')
    parser.add_argument('--limit', type=int, help='이번 실행에서 처리할 최대 문항 수')
    parser.add_argument('--timeout', type=int, default=90)
    parser.add_argument('--output', type=Path, default=ROOT / 'baseline_b_results.csv')
    parser.add_argument('--dry-run', action='store_true', help='모델 호출 없이 선택 문항 확인')
    args = parser.parse_args()
    if args.timeout < 1 or (args.limit is not None and args.limit < 1):
        parser.error('timeout과 limit은 양수여야 합니다.')
    with args.input.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        if not all(key in (reader.fieldnames or []) for key in KEYS):
            parser.error('입력 CSV 열 이름이 원본과 다릅니다.')
        rows = [(str(i), {k: r[k] for k in KEYS}) for i, r in enumerate(reader, 1)]
    rows = [(i, r) for i, r in rows if not args.customer or r['고객 ID'] == args.customer]
    if not rows:
        parser.error('선택한 고객의 질문이 없습니다.')
    out = args.output.resolve()
    if out == args.input.resolve():
        parser.error('입력과 출력은 서로 다른 파일이어야 합니다.')
    done = set()
    if out.exists() and out.stat().st_size:
        with out.open(encoding='utf-8-sig', newline='') as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != KEYS + EXTRA:
                parser.error('기존 결과 파일 형식이 다릅니다. 다른 --output 파일을 사용하세요.')
            done = {r['테스트 ID'] for r in reader}
    pending = [(i, r) for i, r in rows if i not in done]
    if args.limit is not None:
        pending = pending[:args.limit]
    print(f'선택 {len(rows)}문항 / 이미 기록 {len(rows)-sum(i not in done for i,r in rows)}문항 / 이번 실행 {len(pending)}문항')
    if args.dry_run:
        for i, r in pending:
            print(i, r['고객 ID'], r['검증 유형'], r['터미널에 입력할 질문'])
        return
    if not pending:
        print('추가 실행할 문항이 없습니다. 다시 측정하려면 새 --output 파일명을 지정하세요.')
        return
    agent = load_agent(args.agent)
    from llm_client import MODEL, client
    from openai import Timeout
    model_client = client.with_options(timeout=Timeout(args.timeout, connect=min(args.timeout, 10)), max_retries=0)
    out.parent.mkdir(parents=True, exist_ok=True)
    trace_path = out.with_suffix('.jsonl')
    new = not out.exists() or out.stat().st_size == 0
    # UTF-8 BOM written once for Excel; append without another BOM.
    with out.open('a', encoding='utf-8-sig' if new else 'utf-8', newline='') as f, trace_path.open('a', encoding='utf-8') as logs:
        writer = csv.DictWriter(f, fieldnames=KEYS+EXTRA)
        if new:
            writer.writeheader()
            f.flush()
        for j, (case_id, row) in enumerate(pending, 1):
            print(f'\n[{j}/{len(pending)}] {row["고객 ID"]} · {row["검증 유형"]}', flush=True)
            result, trace = run_case(agent, model_client, MODEL, row)
            logs.write(json.dumps({'test_id': case_id, 'customer': row['고객 ID'], 'question': row['터미널에 입력할 질문'], 'model': MODEL, 'result': result, 'tool_trace': trace}, ensure_ascii=False, default=str)+'\n')
            logs.flush()
            writer.writerow({k: excel_safe(v) for k,v in {**row, '테스트 ID':case_id, **result}.items()})
            f.flush()
            print(f'{result["실행 상태"]} · {result["응답 시간(초)"]}초 · 저장 완료', flush=True)
            if result['실행 오류'] in {'AuthenticationError', 'PermissionDeniedError', 'APIConnectionError', 'RateLimitError'}:
                print('서버 연결/인증/요청 제한 오류로 중단했습니다. 원인 해결 후 다시 실행하세요. 실패 문항 재실행은 새 결과 파일을 사용하세요.')
                break
    print(f'결과: {out}\n상세 로그: {trace_path}')


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\n중단했습니다. 이전에 기록된 문항은 다음 실행에서 건너뜁니다.')
        sys.exit(130)
