"""The LLM call, following CRISalid agents (`common/llm.py`, `trm/llm.py`) (AD-42).

One system message and one human message holding the rendered template, synchronous
`invoke`, lenient JSON parsing and a correction message when an answer holds no JSON object.
No provider structured-output feature is used.
"""

import json
import re
from dataclasses import dataclass
from typing import Any, Final

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from coa.extraction.settings import LLMSettings

SYSTEM_PROMPT: Final = (
    "You are a careful research-office analyst. You always answer with valid JSON only."
)
CORRECTION: Final = (
    "Your answer was not a valid JSON object. Answer again with the JSON object only."
)

_FENCED = re.compile(r"```(?:json)?\s*(\{.*\})\s*```", re.S)


def build_chat_model(settings: LLMSettings) -> BaseChatModel:
    """`ChatOpenAI` on the ILaaS endpoint, at temperature 0."""
    return ChatOpenAI(
        model=settings.llm_model,
        api_key=settings.llm_api_key,
        base_url=settings.llm_api_base,
        temperature=0,
        timeout=settings.llm_timeout_seconds,
        max_retries=settings.llm_http_retries,
    )


class LLMJsonError(ValueError):
    """An answer with no JSON object. The message never holds the answer."""

    def __init__(self, message: str, answer: str | None = None) -> None:
        super().__init__(message)
        self.answer = answer
        """The raw text of the last answer, for the record file only."""


def parse_json_object(text: str) -> dict[str, Any]:
    """The fenced JSON block, else the text from the first `{` to the last `}`."""
    text = text.strip()
    fenced = _FENCED.search(text)
    if fenced:
        text = fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise LLMJsonError("no JSON object in the answer")
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as error:
        raise LLMJsonError(f"invalid JSON in the answer at position {error.pos}") from None
    if not isinstance(data, dict):
        raise LLMJsonError("the answer is not a JSON object")
    return data


@dataclass(frozen=True)
class JsonAnswer:
    data: dict[str, Any]
    text: str
    """The raw text of the answer the object came from."""


class StructuredLLM:
    """JSON answers from a chat model, asking again at most `retries` times."""

    def __init__(self, llm: BaseChatModel, retries: int = 2) -> None:
        self.llm = llm
        self.retries = retries
        self.calls = 0

    def json(self, prompt: str) -> JsonAnswer:
        """IF no answer holds a JSON object, THEN raise `LLMJsonError` with the last answer."""
        messages: list[BaseMessage] = [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(prompt)]
        text: str | None = None
        for _ in range(self.retries + 1):
            self.calls += 1
            answer = self.llm.invoke(messages)
            text = answer.text
            try:
                return JsonAnswer(parse_json_object(text), text)
            except LLMJsonError:
                messages = [*messages[:2], answer, HumanMessage(CORRECTION)]
        raise LLMJsonError(f"no JSON object in the answer after {self.retries + 1} calls", text)
