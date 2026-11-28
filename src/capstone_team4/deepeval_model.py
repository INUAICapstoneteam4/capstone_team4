"""프로젝트의 LLM을 DeepEval 평가 모델로 연결한다."""

import asyncio
import json

from deepeval.models import DeepEvalBaseLLM

from .llm import create_client


class EvaluationModel(DeepEvalBaseLLM):
    def __init__(self, agent):
        self.agent = agent
        super().__init__()

    def load_model(self):
        return self.agent

    def get_model_name(self):
        if self.agent.model is None:
            self.agent.client, self.agent.model = create_client(self.agent.timeout)
        return self.agent.model

    def generate(self, prompt, schema=None):
        if schema is not None:
            data = self.agent._request_json(
                "다음 평가 요청을 수행하고 지정된 JSON 스키마에 맞는 객체만 반환하세요. "
                + json.dumps(schema.model_json_schema(), ensure_ascii=False),
                {"evaluation_prompt": prompt}, stage="DeepEval 평가",
            )
            return schema.model_validate(data)
        if self.agent.client is None:
            self.get_model_name()
        response = self.agent.client.chat.completions.create(
            model=self.agent.model, messages=[{"role": "user", "content": prompt}], temperature=0,
        )
        content = response.choices[0].message.content if response.choices else None
        if not content:
            raise ValueError("평가 모델이 빈 응답을 반환했습니다.")
        return content

    async def a_generate(self, prompt, schema=None):
        return await asyncio.to_thread(self.generate, prompt, schema)
