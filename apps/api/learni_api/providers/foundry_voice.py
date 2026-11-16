"""Microsoft Foundry realtime voice-agent adapter for the Learni LLM contract."""
from __future__ import annotations

import asyncio
import json

from azure.ai.projects.aio import AIProjectClient
from azure.ai.projects.models import (
    RealtimeConversationItemMessageUser,
    RealtimeConversationItemMessageUserContent,
    RealtimeConversationItemType,
    RealtimeServerEventError,
    RealtimeServerEventResponseAudioTranscriptDone,
    RealtimeServerEventResponseDone,
    RealtimeServerEventResponseTextDone,
    RealtimeServerEventSessionCreated,
    RealtimeServerEventSessionUpdated,
    VoiceAgentResponseCreateParams,
)
from azure.identity.aio import DefaultAzureCredential

from .base import LLMResult, ProviderError


class FoundryVoiceAgentLLM:
    """Call an existing Foundry voice agent with text and adapt its reply to LLMTurn."""

    name, is_mock = "foundry-voice-agent", False

    def __init__(self, project_endpoint: str, agent_name: str, cost_cents_per_1k_tokens: float = 0.03):
        self.project_endpoint = project_endpoint.rstrip("/")
        self.agent_name = agent_name
        self.cost_per_1k = cost_cents_per_1k_tokens

    async def complete(self, system: str, messages: list[dict[str, str]], *, max_tokens: int, model_tier: str = "default") -> LLMResult:
        del model_tier  # The voice agent owns its model selection.
        instructions = _request_instructions(system)
        prompt = _request_text(messages)
        try:
            say, input_tokens, output_tokens = await self._request(instructions, prompt, max_tokens=max_tokens)
        except ProviderError:
            raise
        except Exception as exc:
            # Keep credentials, request content, and service response bodies out of logs/errors.
            raise ProviderError(f"Foundry voice-agent request failed: {type(exc).__name__}") from None

        say = say.strip()[:400].strip()
        if not say:
            raise ProviderError("Foundry voice-agent returned no text")
        # The voice agent returns natural speech; the app still owns exercise state and scoring.
        turn = {"say": say, "exercise_type": "none", "expected_answer": None}
        cost_cents = (input_tokens + output_tokens) / 1000 * self.cost_per_1k
        return LLMResult(json.dumps(turn, ensure_ascii=False), f"foundry:{self.agent_name}", input_tokens, output_tokens, cost_cents, False)

    async def _request(self, instructions: str, prompt: str, *, max_tokens: int) -> tuple[str, int, int]:
        async with (
            DefaultAzureCredential() as credential,
            AIProjectClient(
                endpoint=self.project_endpoint,
                credential=credential,
                allow_preview=True,
            ) as project,
            project.beta.voice_agents.realtime.connect(
                agent_name=self.agent_name,
                extra_query={"store": "false"},
            ) as connection,
        ):
            events = connection.__aiter__()
            try:
                async with asyncio.timeout(15):
                    while True:
                        event = await anext(events)
                        if isinstance(event, (RealtimeServerEventSessionCreated, RealtimeServerEventSessionUpdated)):
                            break
                        if isinstance(event, RealtimeServerEventError):
                            raise ProviderError("Foundry voice-agent session failed")
            except TimeoutError:
                raise ProviderError("Foundry voice-agent session timed out") from None
            except StopAsyncIteration:
                raise ProviderError("Foundry voice-agent session closed unexpectedly") from None

            await connection.conversation.item.create(
                item=RealtimeConversationItemMessageUser(
                    type=RealtimeConversationItemType.MESSAGE,
                    content=[RealtimeConversationItemMessageUserContent(type="input_text", text=prompt)],
                )
            )
            await connection.response.create(
                response=VoiceAgentResponseCreateParams(
                    instructions=instructions,
                    output_modalities=["text"],
                    max_output_tokens=max_tokens,
                )
            )

            transcript = ""
            input_tokens = output_tokens = 0
            try:
                async with asyncio.timeout(45):
                    while True:
                        event = await anext(events)
                        if isinstance(event, RealtimeServerEventResponseTextDone):
                            transcript = event.text
                        elif isinstance(event, RealtimeServerEventResponseAudioTranscriptDone):
                            transcript = event.transcript
                        elif isinstance(event, RealtimeServerEventError):
                            raise ProviderError("Foundry voice-agent response failed")
                        elif isinstance(event, RealtimeServerEventResponseDone):
                            if event.response.status != "completed":
                                raise ProviderError("Foundry voice-agent response did not complete")
                            input_tokens, output_tokens = _token_counts(event.response.usage)
                            if not input_tokens and not output_tokens:
                                input_tokens = max(1, (len(prompt) + 3) // 4)
                                output_tokens = max(1, (len(transcript) + 3) // 4)
                            return transcript, input_tokens, output_tokens
            except TimeoutError:
                raise ProviderError("Foundry voice-agent response timed out") from None
            except StopAsyncIteration:
                raise ProviderError("Foundry voice-agent connection closed unexpectedly") from None


def _request_instructions(system: str) -> str:
    # Keep Learni's rules and context as model instructions. The app consumes
    # plain text, not the JSON object expected by its other LLM providers.
    system_context = system.split("\n# Ausgabeformat", 1)[0]
    return "\n\n".join(
        [
            system_context,
            "Reply in plain natural language, in at most two short sentences and under 400 characters. Do not output JSON. The app handles exercises and scoring.",
            "No profile or storage tools are available to this request; do not claim to retrieve or save learner data.",
        ]
    )


def _request_text(messages: list[dict[str, str]]) -> str:
    history = messages[:-1]
    latest = messages[-1]["content"] if messages else ""
    parts = []
    if history:
        parts.append("\nRecent conversation, for context only:")
        parts.extend(f"{message.get('role', 'user').capitalize()}: {message.get('content', '')}" for message in history)
    parts.append("\nLatest learner message:\n" + latest)
    return "\n".join(parts)


def _token_counts(usage: object) -> tuple[int, int]:
    if usage is None:
        return 0, 0
    if hasattr(usage, "as_dict"):
        usage = usage.as_dict()
    if isinstance(usage, dict):
        return max(0, int(usage.get("input_tokens") or 0)), max(0, int(usage.get("output_tokens") or 0))
    return max(0, int(getattr(usage, "input_tokens", 0) or 0)), max(0, int(getattr(usage, "output_tokens", 0) or 0))
