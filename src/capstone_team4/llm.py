"""프로젝트 공통 LLM 연결."""

import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI


def create_client(timeout: float = 90) -> tuple[OpenAI, str]:
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    model = os.getenv("LLM_MODEL")
    if not model:
        raise ValueError("LLM_MODEL이 설정되지 않았습니다. 프로젝트 루트의 .env를 확인하세요.")
    client = OpenAI(
        base_url=os.getenv("LLM_BASE_URL", "http://localhost:8000/v1"),
        api_key=os.getenv("LLM_API_KEY", "none"),
        timeout=timeout,
        max_retries=0,
    )
    return client, model
