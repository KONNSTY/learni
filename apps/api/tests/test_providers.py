import asyncio
import base64
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from conftest import ROOT, wav_bytes
from openai import Omit

from learni_api.config import RemoteConfig, Settings
from learni_api.providers.base import ProviderError
from learni_api.providers.factory import build_providers
from learni_api.providers.foundry import FoundryAgentLLM
from learni_api.providers.pronunciation import AzurePronunciation
from learni_api.providers.stt import AzureShortSTT, ElevenLabsSTT, GroqSTT
from learni_api.providers.tts import AzureTTS, ElevenLabsTTS, PiperTTS

VOICES = {k: v for k, v in json.loads((ROOT / "content" / "voices.json").read_text()).items() if not k.startswith("_")}


def run(coro):
    return asyncio.run(coro)


def client_with(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_factory_falls_back_to_mocks_without_keys():
    s = Settings(content_dir=ROOT / "content")
    p = build_providers(s, RemoteConfig(s))
    assert set(p.mock_names) == {"llm", "stt", "tts", "pronunciation"} and p.stt_premium is None


def test_factory_uses_real_adapters_with_keys():
    s = Settings(content_dir=ROOT / "content", foundry_project_endpoint="https://foundry.example.com/api/projects/p", foundry_agent_name="tutor",
                 groq_api_key="g", azure_speech_key="a", elevenlabs_api_key="e")
    p = build_providers(s, RemoteConfig(s))
    assert p.mock_names == [] and p.stt_premium is not None and p.tts.name == "azure-tts"
    assert isinstance(p.llm, FoundryAgentLLM)


def test_missing_keys_warning_list():
    s = Settings(content_dir=ROOT / "content")
    missing = s.missing_keys()
    assert len(missing) == 4
    assert any("FOUNDRY_PROJECT_ENDPOINT" in m for m in missing)
    s.groq_api_key = "x"
    assert not any("GROQ" in m for m in s.missing_keys())


def test_foundry_calls_configured_agent_and_rejects_incomplete_output(monkeypatch):
    project, client = MagicMock(), MagicMock()
    project.__aenter__.return_value = project
    project.get_openai_client.return_value = client
    client.__aenter__.return_value = client
    monkeypatch.setattr("learni_api.providers.foundry.AIProjectClient", lambda **_: project)
    monkeypatch.setattr("learni_api.providers.foundry.DefaultAzureCredential", MagicMock())
    response = SimpleNamespace(status="completed", incomplete_details=None, output_text='{"say":"Hola","exercise_type":"none"}',
                               model="gpt-5-mini", usage=SimpleNamespace(input_tokens=100, output_tokens=50))
    client.responses.create = AsyncMock(return_value=response)
    llm = FoundryAgentLLM("https://foundry.example.com/api/projects/p", "tutor", agent_version="3")
    messages = [{"role": "assistant", "content": "Hola"}, {"role": "user", "content": "Hola"}]
    result = run(llm.complete("sys", messages, max_tokens=220))
    client.responses.create.assert_awaited_once_with(
        input=[
            {"type": "message", "role": "developer", "content": "sys"},
            {"type": "message", "role": "assistant", "content": "Hola"},
            {"type": "message", "role": "user", "content": "Hola"},
        ],
        extra_body={"agent_reference": {"type": "agent_reference", "name": "tutor", "version": "3"}},
        extra_headers=None,
        tool_choice="none",
        max_output_tokens=2268,
        store=False,
    )
    assert result.text == response.output_text and result.model == "gpt-5-mini"
    assert result.output_tokens == 50 and result.cost_cents == pytest.approx(0.0045)
    response.status = "incomplete"
    with pytest.raises(ProviderError):
        run(llm.complete("sys", messages, max_tokens=220))


def test_foundry_project_key_takes_precedence_over_dedicated_endpoint(monkeypatch):
    client = MagicMock()
    client.__aenter__.return_value = client
    client.responses.create = AsyncMock(return_value=SimpleNamespace(
        status="completed", incomplete_details=None, output_text="Hola", model="gpt-5-mini", usage=None,
    ))
    openai = MagicMock(return_value=client)
    monkeypatch.setattr("learni_api.providers.foundry.AsyncOpenAI", openai)
    monkeypatch.setenv("FOUNDRY_PROJECT_ENDPOINT", "https://foundry.example.com/api/projects/p")
    monkeypatch.setenv("FOUNDRY_AGENT_ENDPOINT", "https://foundry.example.com/api/projects/p/agents/tutor/endpoint/protocols/openai")
    monkeypatch.setenv("FOUNDRY_AGENT_NAME", "tutor")
    monkeypatch.setenv("FOUNDRY_AGENT_VERSION", "3")
    monkeypatch.setenv("FOUNDRY_API_KEY", "test-key")
    monkeypatch.setenv("LLM_PROVIDER", "foundry")
    settings = Settings.from_env()
    llm = build_providers(settings, RemoteConfig(settings)).llm
    assert run(llm.complete("sys", [], max_tokens=220)).text == "Hola"
    options = openai.call_args.kwargs
    assert options["base_url"] == "https://foundry.example.com/api/projects/p/openai/v1/"
    headers = client.responses.create.call_args.kwargs["extra_headers"]
    assert headers["api-key"] == "test-key"
    assert isinstance(headers["Authorization"], Omit)
    assert client.responses.create.call_args.kwargs["extra_body"] == {
        "agent_reference": {"type": "agent_reference", "name": "tutor", "version": "3"},
    }
    assert "test-key" not in repr(settings)


def test_foundry_dedicated_endpoint_uses_entra_and_endpoint_routing(monkeypatch):
    project, client = MagicMock(), MagicMock()
    project.__aenter__.return_value = project
    project.get_openai_client.return_value = client
    client.__aenter__.return_value = client
    client.responses.create = AsyncMock(return_value=SimpleNamespace(
        status="completed", incomplete_details=None, output_text="Hola", model="gpt-5-mini", usage=None,
    ))
    monkeypatch.setattr("learni_api.providers.foundry.AIProjectClient", lambda **_: project)
    monkeypatch.setattr("learni_api.providers.foundry.DefaultAzureCredential", MagicMock())
    project_endpoint = "https://foundry.example.com/api/projects/p"
    endpoint = f"{project_endpoint}/agents/tutor/endpoint/protocols/openai"
    llm = FoundryAgentLLM(project_endpoint, "tutor", agent_endpoint=f"{endpoint}/responses?api-version=v1")
    assert run(llm.complete("sys", [], max_tokens=220)).text == "Hola"
    project.get_openai_client.assert_called_once_with(
        base_url=endpoint, default_query={"api-version": "v1"}, timeout=25.0, max_retries=0,
    )
    assert client.responses.create.call_args.kwargs["extra_body"] == {}


def test_groq_stt_request_has_language_hint_and_word_timestamps():
    def handler(req: httpx.Request):
        body = req.content.decode("latin-1")
        assert 'name="language"' in body and "\r\n\r\nes\r\n" in body and "whisper-large-v3-turbo" in body and "word" in body
        assert req.headers["authorization"] == "Bearer g"
        return httpx.Response(200, json={"text": " hola ", "language": "es", "duration": 1.2, "words": [{"word": "hola", "start": 0, "end": 0.5}]})

    r = run(GroqSTT("g", client=client_with(handler)).transcribe(wav_bytes(), language_hint="es"))
    assert r.text == "hola" and r.words[0]["word"] == "hola" and r.cost_cents > 0


def test_elevenlabs_stt_parses_words():
    h = lambda req: httpx.Response(200, json={"text": "hola", "language_code": "es", "words": [{"text": "hola", "start": 0, "end": 0.4, "type": "word"}, {"text": " ", "type": "spacing"}]})  # noqa: E731
    r = run(ElevenLabsSTT("e", client=client_with(h)).transcribe(wav_bytes(), language_hint="es"))
    assert r.text == "hola" and len(r.words) == 1
    with pytest.raises(ProviderError):
        run(ElevenLabsSTT("e", client=client_with(lambda q: httpx.Response(429))).transcribe(b"", language_hint="es"))


def test_azure_tts_ssml_and_headers():
    def handler(req: httpx.Request):
        assert req.url.host == "westeurope.tts.speech.microsoft.com"
        assert req.headers["ocp-apim-subscription-key"] == "k" and req.headers["content-type"] == "application/ssml+xml"
        ssml = req.content.decode()
        assert "es-ES-ElviraNeural" in ssml and "rate='-20%'" in ssml and "&lt;b&gt;" in ssml  # Text ist escaped
        return httpx.Response(200, content=b"ID3mp3")

    tts = AzureTTS("k", "westeurope", VOICES, client=client_with(handler))
    r = run(tts.synthesize("<b>Hola</b>", language="es", speed=0.8))
    assert r.mime == "audio/mpeg" and r.visemes[-1]["viseme"] == 0 and r.cost_cents > 0
    with pytest.raises(ProviderError):
        run(tts.synthesize("x", language="zz"))


def test_elevenlabs_tts_needs_voice():
    tts = ElevenLabsTTS("k", {"es": "voiceid"}, client=client_with(lambda r: httpx.Response(200, content=b"mp3")))
    assert run(tts.synthesize("Hola", language="es")).audio == b"mp3"
    with pytest.raises(ProviderError):
        run(tts.synthesize("Hola", language="fr"))


def test_piper_reports_available_languages(tmp_path):
    (tmp_path / "es_ES-davefx-medium.onnx").write_bytes(b"x")
    p = PiperTTS("piper", str(tmp_path), VOICES)
    assert p.available_languages() == ["es"]
    with pytest.raises(ProviderError):
        run(p.synthesize("Hallo", language="hr"))  # Luecke dokumentiert: kein Piper-Modell


def test_azure_pronunciation_header_and_parse():
    def handler(req: httpx.Request):
        cfg = json.loads(base64.b64decode(req.headers["pronunciation-assessment"]))
        assert cfg["ReferenceText"] == "hola" and cfg["GradingSystem"] == "HundredMark"
        assert req.url.params["language"] == "es-ES"
        return httpx.Response(200, json={"NBest": [{"PronunciationAssessment": {"PronScore": 88.5}, "Words": [{"Word": "hola", "PronunciationAssessment": {"AccuracyScore": 90}}]}]})

    p = AzurePronunciation("k", "westeurope", {"es": "es-ES"}, client=client_with(handler))
    r = run(p.assess(wav_bytes(), reference_text="hola", language="es"))
    assert r.overall == 88.5 and r.words == [{"word": "hola", "score": 90}]
    with pytest.raises(ProviderError):
        run(p.assess(b"", reference_text="x", language="xx"))


def test_foundry_pilot_uses_gpt6_deployment_with_internal_context_and_usage(monkeypatch):
    client = MagicMock()
    client.__aenter__.return_value = client
    response = SimpleNamespace(
        status="completed", incomplete_details=None, output_text="Hola",
        model="gpt-6-luna-2026-09-22", usage=SimpleNamespace(input_tokens=6000, output_tokens=1500),
    )
    client.responses.create = AsyncMock(return_value=response)
    openai = MagicMock(return_value=client)
    monkeypatch.setattr("learni_api.providers.foundry.AsyncOpenAI", openai)
    llm = FoundryAgentLLM(
        "", "", model_endpoint="https://learni-test.openai.azure.com",
        model_deployment="pilot-tutor", api_key="synthetic",
    )
    context = "Verified lesson: order a drink politely."
    result = run(llm.complete(context, [{"role": "user", "content": "Hola"}], max_tokens=220))
    sent = client.responses.create.await_args.kwargs
    assert sent["input"][0]["content"] == context
    assert sent["model"] == "pilot-tutor" and sent["extra_body"] == {}
    assert sent["tool_choice"] == "none" and sent["store"] is False
    assert result.cost_cents == pytest.approx(0.162)
    response.model = "gpt-5-mini"
    with pytest.raises(ProviderError, match="GPT-6 Luna"):
        run(llm.complete(context, [], max_tokens=220))


def test_azure_pilot_stt_recognizes_normalized_audio_and_records_cost():
    audio = wav_bytes(3)

    def handler(request):
        assert request.url.host == "westeurope.stt.speech.microsoft.com"
        assert request.url.params["language"] == "es-ES"
        assert request.headers["Content-Type"].startswith("audio/wav")
        assert request.content == audio
        return httpx.Response(200, json={"RecognitionStatus": "Success", "DisplayText": "Hola."})

    stt = AzureShortSTT("synthetic", "westeurope", {"es": "es-ES"}, client=client_with(handler))
    result = run(stt.transcribe(audio, language_hint="es"))
    assert result.text == "Hola." and not result.mock
    assert result.cost_cents == pytest.approx(0.10)
