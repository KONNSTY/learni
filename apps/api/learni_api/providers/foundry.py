"""Call Learni's existing Microsoft Foundry Prompt Agent via Responses."""
from __future__ import annotations

import asyncio
import os
from contextlib import AsyncExitStack
from urllib.parse import parse_qsl, urlsplit

from azure.ai.projects.aio import AIProjectClient
from azure.core.exceptions import AzureError
from azure.identity.aio import DefaultAzureCredential, ManagedIdentityCredential
from openai import AsyncOpenAI, Omit, OpenAIError

from .base import LLMResult, ProviderError


class FoundryAgentLLM:
    name, is_mock = "foundry-agent", False

    def __init__(self, project_endpoint: str, agent_name: str, *, agent_version: str = "",
                 api_key: str = "", agent_endpoint: str = "",
                 production: bool = False, cost_cents_per_1k_tokens: float = 0.03,
                 model_endpoint: str = "", model_deployment: str = ""):
        self.project_endpoint = project_endpoint.rstrip("/")
        self.model_endpoint = model_endpoint.rstrip("/")
        self.model_deployment = model_deployment
        if model_endpoint or model_deployment:
            parsed = urlsplit(model_endpoint)
            if (
                parsed.scheme != "https" or not parsed.hostname
                or not parsed.hostname.endswith((".openai.azure.com", ".services.ai.azure.com"))
                or parsed.netloc != parsed.hostname or parsed.path not in {"", "/"}
                or parsed.query or parsed.fragment or not model_deployment or not api_key
            ):
                raise ValueError("Configure a trusted Azure Foundry resource, deployment name and key")
        agent_base_url, _, agent_query = agent_endpoint.partition("?")
        self.agent_endpoint = agent_base_url.rstrip("/").removesuffix("/responses")
        self.agent_query = {"api-version": "v1", **dict(parse_qsl(agent_query))}
        self.api_key = api_key
        self.agent_reference = {"type": "agent_reference", "name": agent_name}
        if agent_version:
            self.agent_reference["version"] = agent_version
        self.production = production
        self.cost_per_1k = cost_cents_per_1k_tokens

    async def complete(self, system: str, messages: list[dict[str, str]], *, max_tokens: int, model_tier: str = "default") -> LLMResult:
        del model_tier  # The configured agent owns model selection.
        inputs = [{"type": "message", "role": "developer", "content": system}]
        inputs.extend({"type": "message", **message} for message in messages)
        if self.model_deployment and sum(len(message["content"].encode("utf-8")) for message in inputs) > 12_000:
            raise ProviderError("Foundry input exceeds the pilot context budget")
        reference = {"agent_reference": self.agent_reference}
        try:
            async with asyncio.timeout(30), AsyncExitStack() as stack:
                options = {"timeout": 25.0, "max_retries": 0}
                headers = None
                model_options = {}
                if self.model_deployment:
                    reference = {}
                    model_options = {"model": self.model_deployment, "reasoning": {"effort": "low"}}
                if self.api_key:
                    client = AsyncOpenAI(
                        base_url=f"{self.model_endpoint or self.project_endpoint}/openai/v1/",
                        api_key=self.api_key,
                        **options,
                    )
                    headers = {"Authorization": Omit(), "api-key": self.api_key}
                else:
                    credential = (
                        ManagedIdentityCredential(client_id=os.environ.get("AZURE_CLIENT_ID"))
                        if self.production else DefaultAzureCredential()
                    )
                    await stack.enter_async_context(credential)
                    project = await stack.enter_async_context(
                        AIProjectClient(endpoint=self.project_endpoint, credential=credential)
                    )
                    if self.agent_endpoint:
                        options.update(base_url=self.agent_endpoint, default_query=self.agent_query)
                        reference = {}
                    client = project.get_openai_client(**options)
                await stack.enter_async_context(client)
                response = await client.responses.create(
                    input=inputs,
                    extra_body=reference,
                    extra_headers=headers,
                    tool_choice="none",
                    # Foundry includes GPT-5 mini's reasoning in this limit.
                    max_output_tokens=max_tokens + 2048,
                    store=False,
                    **model_options,
                )
        except (AzureError, OpenAIError, TimeoutError) as exc:
            status = getattr(exc, "status_code", None)
            detail = f"HTTP {status}" if status else type(exc).__name__
            raise ProviderError(f"Foundry agent request failed: {detail}") from None

        if response.incomplete_details and response.incomplete_details.reason == "max_output_tokens":
            raise ProviderError("Foundry agent exhausted its output token budget")
        if response.status != "completed" or not response.output_text.strip():
            raise ProviderError("Foundry agent did not return a complete text response")
        if self.model_deployment and not (
            response.model == "gpt-6-luna" or response.model.startswith("gpt-6-luna-")
        ):
            raise ProviderError("Foundry deployment did not report GPT-6 Luna")
        usage = response.usage
        input_tokens = usage.input_tokens if usage else 0
        output_tokens = usage.output_tokens if usage else 0
        if self.model_deployment:
            # EU Data Zone, short context. EUR/USD parity is a budgeting assumption.
            if usage is None:
                raise ProviderError("Foundry did not return usage for pilot accounting")
            cost_cents = (input_tokens * 0.12 + output_tokens * 0.60) / 10_000
        else:
            cost_cents = (input_tokens + output_tokens) / 1000 * self.cost_per_1k
        return LLMResult(response.output_text, response.model, input_tokens, output_tokens, cost_cents)
