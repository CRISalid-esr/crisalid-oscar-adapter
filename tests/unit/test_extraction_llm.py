"""JSON parsing, retries, the chat model build (AD-42) and call error classes (AD-46)."""

from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from coa.extraction.llm import (
    CORRECTION,
    SYSTEM_PROMPT,
    LLMJsonError,
    StructuredLLM,
    bad_call_reason,
    build_chat_model,
    classify_call_error,
    describe_call_error,
    is_call_error,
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


# AD-46: a real ChatOpenAI on a mock transport, no retries, no network
BODY_SECRET = "RESPONSE-BODY-SECRET"


def _error_of(handler: Callable[[httpx2.Request], httpx2.Response]) -> BaseException:
    model = ChatOpenAI(
        model="test-model",
        api_key=SecretStr("test-key"),
        base_url="http://ilaas.invalid/v1",
        max_retries=0,
        http_client=httpx2.Client(transport=httpx2.MockTransport(handler)),
    )
    with pytest.raises(Exception) as caught:
        StructuredLLM(model).json("prompt")
    return caught.value


def _status(code: int, message: str = BODY_SECRET) -> Callable[[httpx2.Request], httpx2.Response]:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(code, json={"error": {"message": message, "type": "x"}})

    return handler


def _raise(error: type[httpx2.TransportError]) -> Callable[[httpx2.Request], httpx2.Response]:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise error("mock transport", request=request)

    return handler


@pytest.mark.parametrize(
    ("handler", "expected", "status"),
    [
        pytest.param(_status(401), "unavailable", 401, id="401"),
        pytest.param(_status(403), "unavailable", 403, id="403"),
        pytest.param(_status(429), "unavailable", 429, id="429"),
        pytest.param(_status(500), "unavailable", 500, id="500"),
        pytest.param(_status(503), "unavailable", 503, id="503"),
        pytest.param(_raise(httpx2.ConnectError), "unavailable", None, id="connect"),
        pytest.param(_status(400), "bad_call", 400, id="400"),
        pytest.param(_raise(httpx2.ReadTimeout), "bad_call", None, id="timeout"),
        pytest.param(_status(404), None, 404, id="404"),
        pytest.param(_status(422), None, 422, id="422"),
    ],
)
def test_call_errors_are_classified(
    handler: Callable[[httpx2.Request], httpx2.Response], expected: str | None, status: int | None
) -> None:
    error = _error_of(handler)
    assert classify_call_error(error) == expected
    assert is_call_error(error)
    description = describe_call_error(error)
    assert BODY_SECRET not in description
    assert description.endswith(f"(HTTP {status})") if status else "HTTP" not in description


def test_bad_call_reasons_hold_no_body() -> None:
    assert bad_call_reason(_error_of(_raise(httpx2.ReadTimeout))) == "model call timed out"
    assert (
        bad_call_reason(_error_of(_status(400))) == "model call refused: invalid request (HTTP 400)"
    )
    overflow = _error_of(_status(400, "context_length_exceeded"))
    assert classify_call_error(overflow) == "bad_call"
    assert bad_call_reason(overflow) == "model call refused: context too long"


def test_other_errors_are_not_classified() -> None:
    assert classify_call_error(KeyError("bug")) is None
    assert not is_call_error(KeyError("bug"))
