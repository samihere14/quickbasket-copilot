from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from pydantic import ConfigDict, Field
from langchain_core.embeddings import DeterministicFakeEmbedding
from qdrant_client import QdrantClient


def fake_embeddings() -> DeterministicFakeEmbedding:
    return DeterministicFakeEmbedding(size=64)


def memory_qdrant() -> QdrantClient:
    return QdrantClient(":memory:")

class FakeChatModel(BaseChatModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    replies: list[Any] = Field(default_factory=list)
    seen: list[list[BaseMessage]] = Field(default_factory=list)
    bound_tools: list[Any] = Field(default_factory=list)
    _idx: int = 0

    @property
    def _llm_type(self) -> str:
        return "fake"

    def _next_reply(self) -> Any:
        if self._idx >= len(self.replies):
            raise IndexError("FakeChatModel ran out of scripted replies")
        item = self.replies[self._idx]
        self._idx += 1
        return item

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.seen.append(list(messages))
        item = self._next_reply()

        if isinstance(item, AIMessage):
            msg = item
        elif isinstance(item, dict) and "tool_call" in item:
            name, args = item["tool_call"]
            msg = AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": name,
                        "args": args,
                        "id": f"call_{self._idx}",
                        "type": "tool_call",
                    }
                ],
            )
        else:
            msg = AIMessage(content=str(item))

        return ChatResult(generations=[ChatGeneration(message=msg)])

    def bind_tools(self, tools: Any, **kwargs: Any) -> "FakeChatModel":
        self.bound_tools = list(tools)
        return self

    def with_structured_output(self, schema: Any, **kwargs: Any) -> RunnableLambda:
        def _invoke(inp: Any) -> Any:
            if isinstance(inp, list):
                self.seen.append(list(inp))
            else:
                self.seen.append([inp])
            return self._next_reply()

        return RunnableLambda(_invoke)