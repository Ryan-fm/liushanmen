"""Agno evidence agent using the workspace's authenticated JSON transports."""
import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
import json

from agno.agent import Agent
from agno.models.base import Model
from agno.models.response import ModelResponse
from agno.run.base import RunStatus

from .codex_chat import ANSWER_SCHEMA


class JsonModel(Model):
    """Shared Agno transport primitives for single-response JSON providers."""
    async def ainvoke(self, **kwargs):
        return await asyncio.to_thread(self.invoke, **kwargs)

    def _parse_provider_response(self, response, **kwargs):
        return ModelResponse(role="assistant", content=json.dumps(response, ensure_ascii=False))

    def _parse_provider_response_delta(self, response, **kwargs):
        return self._parse_provider_response(response, **kwargs)

    def invoke_stream(self, **kwargs):
        yield self.invoke(**kwargs)

    async def ainvoke_stream(self, **kwargs):
        yield await self.ainvoke(**kwargs)


@dataclass(kw_only=True)
class EvidenceModel(JsonModel):
    """Bridge Agno messages to the existing single-response provider contract."""
    generate: Callable[[str, dict], dict | None] = field(repr=False)

    def invoke(self, messages, **kwargs):
        instructions = "\n".join(message.get_content_string() for message in messages if message.role == "system")
        context = json.loads(messages[-1].get_content_string())
        result = self.generate(instructions, context)
        return self._parse_provider_response(result)


def generate_answer(model_name, instructions, context, generate, *, name="Evidence analyst"):
    agent = Agent(name=name, model=EvidenceModel(id=model_name, generate=generate),
                  system_message=instructions, output_schema=ANSWER_SCHEMA, telemetry=False)
    run = agent.run(json.dumps(context, ensure_ascii=False))
    if run.status != RunStatus.completed:
        return None
    value = run.content
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return None
    return value if isinstance(value, dict) else None
