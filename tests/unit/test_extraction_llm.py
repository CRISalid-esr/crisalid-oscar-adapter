"""JSON parsing, retries and the chat model build (AD-42)."""

from typing import Any

import pytest
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from coa.extraction.llm import (
    CORRECTION,
    SYSTEM_PROMPT,
    LLMJsonError,
    StructuredLLM,
    build_chat_model,
    parse_json_object,
)
from coa.extraction.settings import LLMSettings
from tests.fake_llm import scripted

SECRET = "texte du document"


@pytest.mark.parametrize(
    "text",
    [
        '{"a": 1}',
        'Here it is:\n```json\n{"a": 1}\n```\nDone.',
        'Sure. {"a": 1} Hope it helps.',
    ],
)
def test_parse_json_object(text: str) -> None:
    assert parse_json_object(text) == {"a": 1}


@pytest.mark.parametrize("text", [SECRET, f"{{{SECRET}}}", f"[1, 2] {SECRET}"])
def test_parse_failure_does_not_quote_the_answer(text: str) -> None:
    with pytest.raises(LLMJsonError) as caught:
        parse_json_object(text)
    assert SECRET not in str(caught.value)


def test_structured_llm_retries_with_correction() -> None:
    model = scripted(SECRET, "still not json", '{"ok": true}')
    llm = StructuredLLM(model, retries=2)
    answer = llm.json("the prompt")
    assert answer.data == {"ok": True}
    assert answer.text == '{"ok": true}'
    assert llm.calls == 3
    first, _, third = model.calls
    assert first == [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content="the prompt")]
    assert third[:2] == first
    assert third[2].content == "still not json"
    assert third[3] == HumanMessage(content=CORRECTION)


def test_structured_llm_gives_up_after_retries() -> None:
    model = scripted(SECRET, SECRET, f"last {SECRET}")
    with pytest.raises(LLMJsonError) as caught:
        StructuredLLM(model, retries=2).json("p")
    assert str(caught.value) == "no JSON object in the answer after 3 calls"
    assert caught.value.answer == f"last {SECRET}"
    assert len(model.calls) == 3


def test_build_chat_model() -> None:
    values: dict[str, Any] = {
        "_env_file": None,
        "llm_api_base": "http://ilaas.invalid/v1",
        "llm_api_key": "test-key",
        "llm_model": "test-model",
        "llm_timeout_seconds": 12.5,
        "llm_http_retries": 4,
    }
    settings = LLMSettings(**values)
    model = build_chat_model(settings)
    assert isinstance(model, ChatOpenAI)
    assert model.model_name == "test-model"
    assert model.temperature == 0
    assert model.request_timeout == 12.5
    assert model.max_retries == 4
    assert model.openai_api_base == "http://ilaas.invalid/v1"
