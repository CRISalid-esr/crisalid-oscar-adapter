"""A scripted chat model for offline tests (pattern of crisalid-agents `tests/fake_llm.py`).

Each call returns the next scripted answer, or raises it when it is an exception, and records
the messages it received. No test calls ILaaS.
"""

from collections.abc import Callable
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field


class ScriptedChatModel(BaseChatModel):
    responses: list[str | Exception]
    calls: list[list[BaseMessage]] = Field(default_factory=list)
    on_call: Callable[[], None] | None = None
    """Runs before each answer, for example to change the database mid-run."""

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.calls.append(list(messages))
        if self.on_call is not None:
            self.on_call()
        index = len(self.calls) - 1
        if index >= len(self.responses):
            raise AssertionError(f"ScriptedChatModel: no scripted answer for call #{index + 1}")
        response = self.responses[index]
        if isinstance(response, Exception):
            raise response
        message = AIMessage(content=response)
        return ChatResult(generations=[ChatGeneration(message=message)])

    def prompts(self) -> list[str]:
        """The human message of each call's first turn: the rendered template."""
        return [str(call[1].content) for call in self.calls]


def scripted(*responses: str | Exception) -> ScriptedChatModel:
    return ScriptedChatModel(responses=list(responses))
