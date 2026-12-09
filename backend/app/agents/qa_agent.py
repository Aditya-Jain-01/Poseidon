"""Generic Agent Runner — Executes agent inference turns.

- Dynamically binds agent persona from `soul_store`.
- Dispatches LLM calls using provider clients from `llm_provider`.
- Full OpenAI tool/function-calling capability with response parsing.
- Backwards-compatible interface for LangGraph nodes.
"""

from __future__ import annotations

import json
from typing import Any
from langchain_core.messages import BaseMessage, SystemMessage

from app.agents.profiles import soul_store
from app.agents.providers import llm_provider
from app.security.secrets import redact


class AgentResult(dict):
    """Structured response containing content and optional tool calls.

    Subclasses dict for backward compatibility with str() and dict operations.
    """

    @property
    def content(self) -> str:
        return self.get("content") or ""

    @property
    def tool_calls(self) -> list[dict[str, Any]] | None:
        return self.get("tool_calls")

    def __str__(self) -> str:
        return self.content


def _to_openai_messages(messages: list[BaseMessage]) -> list[dict[str, Any]]:
    """Convert LangChain messages to OpenAI SDK dict format, supporting tool messages."""
    result: list[dict[str, Any]] = []

    for msg in messages:
        msg_type = getattr(msg, "type", "user")

        if msg_type == "system":
            result.append({"role": "system", "content": str(msg.content)})
        elif msg_type in ("human", "user"):
            result.append({"role": "user", "content": str(msg.content)})
        elif msg_type in ("ai", "assistant"):
            entry: dict[str, Any] = {"role": "assistant", "content": str(msg.content or "")}
            raw_tool_calls = getattr(msg, "tool_calls", None) or getattr(msg, "additional_kwargs", {}).get("tool_calls")
            if raw_tool_calls:
                formatted_calls = []
                for tc in raw_tool_calls:
                    if not isinstance(tc, dict):
                        continue
                    if "function" in tc and tc.get("type") == "function":
                        fn_obj = tc["function"]
                        fn_args = fn_obj.get("arguments", "{}")
                        if not isinstance(fn_args, str):
                            fn_args = json.dumps(fn_args)
                        formatted_calls.append({
                            "id": str(tc.get("id") or "call_0"),
                            "type": "function",
                            "function": {
                                "name": fn_obj.get("name", ""),
                                "arguments": fn_args,
                            },
                        })
                    else:
                        fn_name = tc.get("name") or (tc.get("function", {}).get("name") if isinstance(tc.get("function"), dict) else "")
                        fn_args = tc.get("args") if "args" in tc else (
                            tc.get("function", {}).get("arguments") if isinstance(tc.get("function"), dict) else tc.get("arguments", {})
                        )
                        if not isinstance(fn_args, str):
                            fn_args = json.dumps(fn_args)
                        formatted_calls.append({
                            "id": str(tc.get("id") or fn_name or "call_0"),
                            "type": "function",
                            "function": {
                                "name": fn_name,
                                "arguments": fn_args,
                            },
                        })
                if formatted_calls:
                    entry["tool_calls"] = formatted_calls
            result.append(entry)
        elif msg_type == "tool":
            result.append({
                "role": "tool",
                "tool_call_id": getattr(msg, "tool_call_id", getattr(msg, "name", "call")),
                "content": str(msg.content),
            })
        else:
            result.append({"role": "user", "content": str(msg.content)})

    return result


def _inject_agent_soul(agent_id: str, messages: list[BaseMessage], soul_prompt: str | None = None) -> list[BaseMessage]:
    """Ensure system prompt contains agent persona and memory context cleanly."""
    if soul_prompt is None:
        soul_prompt = soul_store.build_system_prompt(agent_id)
    if not messages:
        return [SystemMessage(content=soul_prompt)]

    first = messages[0]
    if getattr(first, "type", "") == "system":
        content = str(first.content)
        if soul_prompt in content:
            return messages

        marker = "=== PERSISTENT MEMORY CONTEXT ==="
        if marker in content:
            _, mem_block = content.split(marker, 1)
            new_system = f"{soul_prompt}\n\n{marker}{mem_block}"
        else:
            new_system = soul_prompt

        return [SystemMessage(content=new_system), *messages[1:]]

    return [SystemMessage(content=soul_prompt), *messages]


async def call(
    agent_id: str | list[BaseMessage] = "poseidon",
    messages: list[BaseMessage] | None = None,
    tools: list[dict[str, Any]] | None = None,
    *,
    soul_prompt: str | None = None,
    model_preset: str | None = None,
) -> AgentResult:
    """Execute inference for the specified agent.

    Args:
        agent_id: Identifier of the agent (e.g., 'poseidon', or custom).
                  If a list of messages is passed as first argument, defaults to 'poseidon'.
        messages: List of conversation messages.
        tools: Optional list of OpenAI-formatted tool schemas.

    Returns:
        AgentResult with 'content' (str | None) and 'tool_calls' (list | None).
    """
    if isinstance(agent_id, list):
        messages = agent_id
        agent_id = "poseidon"

    aid = (agent_id or "poseidon").lower()
    raw_messages = messages or []

    context_messages = _inject_agent_soul(aid, raw_messages, soul_prompt)
    openai_msgs = _to_openai_messages(context_messages)

    selection = {'definition_preset': model_preset} if model_preset is not None else {}
    conf = llm_provider.get_agent_resolved_config(aid, **selection)
    client = llm_provider.get_client(aid, **selection)
    model = conf.get("model") or llm_provider.get_model(aid)
    base_url = conf.get("base_url", "")
    preset = conf.get("preset", "")

    kwargs: dict[str, Any] = {
        "model": model,
        "messages": openai_msgs,
    }

    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"

    try:
        response = await client.chat.completions.create(**kwargs)
    except Exception as e:
        err_text = redact(str(e))
        if "Connection" in err_text or "connect" in err_text.lower() or "11434" in err_text:
            if preset == "local" or "11434" in base_url or "localhost" in base_url:
                raise RuntimeError(
                    f"[{aid.capitalize()}] Could not connect to local Ollama server at {base_url}. "
                    "Ensure Ollama is running (`ollama serve`) or switch to Cloud Free in Settings."
                ) from e
            else:
                raise RuntimeError(
                    f"[{aid.capitalize()}] Could not connect to inference endpoint '{base_url}' with model '{model}': {err_text}. "
                    "Check network access or API credentials."
                ) from e
        raise RuntimeError(f"[{aid.capitalize()}] Inference failed with model '{model}': {err_text}") from e

    choice = response.choices[0]
    msg = choice.message
    content = msg.content

    parsed_tool_calls: list[dict[str, Any]] | None = None
    if msg.tool_calls:
        parsed_tool_calls = []
        for tc in msg.tool_calls:
            args = tc.function.arguments
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:
                    pass
            parsed_tool_calls.append({
                "id": tc.id,
                "name": tc.function.name,
                "arguments": args,
            })

    return AgentResult({
        "content": content.strip() if content else None,
        "tool_calls": parsed_tool_calls,
        "agent_id": aid,
        "model": model,
    })
