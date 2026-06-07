from __future__ import annotations

import asyncio
import unittest

from agent_framework import ChatResponse, Message, included_messages

from backend.agent.context_store import ContextStore
from backend.agent.runtime import build_agent_runtime, build_compaction_strategy
from backend.agent.session_registry import SessionRegistry
from backend.configuration import default_config_path, load_config
from backend.container import build_container
from backend.models.domain import HealthState


class _FakeChatClient:
    model = "fake-model"

    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    async def get_response(self, messages, **kwargs):
        self.calls.append(
            {
                "messages": list(messages),
                "kwargs": dict(kwargs),
            }
        )
        return ChatResponse(
            messages=[Message("assistant", ["Stub response from runtime"])],
        )


class AgentRuntimeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config_path = default_config_path()
        self.config = load_config(self.config_path)

    def test_build_container_reports_phase3_llm_readiness(self) -> None:
        container = build_container(self.config, self.config_path)
        self.addCleanup(lambda: asyncio.run(container.aclose()))

        self.assertIsNotNone(container.runtime)
        self.assertEqual(container.status.state, HealthState.DEGRADED)
        self.assertEqual(container.status.llm.state, HealthState.READY)
        self.assertEqual(container.status.mcp.state, HealthState.NOT_READY)
        self.assertIn("MCP", container.status.detail)

    def test_runtime_uses_explicit_history_provider_and_configured_compaction(self) -> None:
        runtime = build_agent_runtime(
            self.config,
            self.config_path,
            SessionRegistry(
                reject_overlapping_requests=self.config.context.reject_overlapping_requests,
            ),
            ContextStore(max_visible_messages=self.config.context.max_visible_messages),
            client=_FakeChatClient(),
        )

        self.assertTrue(runtime.history_provider.load_messages)
        self.assertTrue(runtime.history_provider.store_inputs)
        self.assertTrue(runtime.history_provider.store_outputs)
        self.assertFalse(runtime.history_provider.store_context_messages)
        self.assertTrue(runtime.history_provider.skip_excluded)
        self.assertEqual(
            runtime.compaction_strategy.max_context_window_tokens,
            self.config.llm.max_context_window_tokens,
        )
        self.assertEqual(
            runtime.compaction_strategy.max_output_tokens,
            self.config.llm.max_output_tokens,
        )
        self.assertEqual(
            runtime.compaction_strategy.tool_eviction_threshold,
            self.config.llm.tool_eviction_threshold,
        )
        self.assertEqual(
            runtime.compaction_strategy.truncation_threshold,
            self.config.llm.truncation_threshold,
        )
        self.assertEqual(
            runtime.agent.default_options["temperature"],
            self.config.llm.temperature,
        )
        self.assertEqual(
            runtime.agent.default_options["max_tokens"],
            self.config.llm.max_output_tokens,
        )
        self.assertEqual(runtime.instructions_path.name, "agent_system_prompt.md")
        self.assertIn("BB1 backend assistant", runtime.instructions)

    def test_runtime_appends_assistant_message_and_updates_session_history(self) -> None:
        session_registry = SessionRegistry(
            reject_overlapping_requests=self.config.context.reject_overlapping_requests,
        )
        context_store = ContextStore(
            max_visible_messages=self.config.context.max_visible_messages,
        )
        fake_client = _FakeChatClient()
        runtime = build_agent_runtime(
            self.config,
            self.config_path,
            session_registry,
            context_store,
            client=fake_client,
        )

        asyncio.run(runtime.run_turn("request-1", "hello runtime"))

        self.assertEqual(len(fake_client.calls), 1)
        visible_messages = context_store.list_visible_messages()
        self.assertEqual(len(visible_messages), 1)
        self.assertEqual(visible_messages[0].role.value, "assistant")
        self.assertEqual(visible_messages[0].content, "Stub response from runtime")

        history_state = session_registry.session.state[runtime.history_provider.source_id]
        session_messages = history_state["messages"]
        self.assertEqual([message.role for message in session_messages], ["user", "assistant"])
        self.assertEqual(session_messages[0].text, "hello runtime")
        self.assertEqual(session_messages[1].text, "Stub response from runtime")

    def test_compaction_engages_when_message_history_exceeds_budget(self) -> None:
        llm_config = self.config.llm.model_copy(
            update={
                "max_context_window_tokens": 160,
                "max_output_tokens": 20,
                "tool_eviction_threshold": 0.4,
                "truncation_threshold": 0.5,
            }
        )
        strategy = build_compaction_strategy(llm_config)
        messages = [
            Message("system", ["Keep this system prompt."]),
            Message("user", ["x" * 280]),
            Message("assistant", ["y" * 280]),
            Message("user", ["z" * 280]),
            Message("assistant", ["w" * 280]),
        ]

        changed = asyncio.run(strategy(messages))

        self.assertTrue(changed)
        projected_messages = included_messages(messages)
        self.assertEqual(projected_messages[0].role, "system")
        self.assertLess(len(projected_messages), len(messages))