"""Mock-Adapter: deterministisch, ohne Keys, klar als Mock markiert. Ausgaben werden nie als Lerninhalt gespeichert."""
from __future__ import annotations

import io
import json
import math
import re
import struct
import wave

from .base import LLMResult, PronResult, STTResult, TTSResult
from .visemes import text_to_visemes

# Feste Beispieldialoge pro Sprache (Test-Tutor). Index = Anzahl bisheriger Nutzer-Turns.
MOCK_DIALOGS: dict[str, list[dict]] = {
    "es": [
        {"say": "¡Hola! ¿Cómo te llamas?", "exercise_type": "none", "expected_answer": None, "hint": "Sag: Me llamo …"},
        {"say": "Mucho gusto. ¿Qué quieres beber?", "exercise_type": "multiple_choice", "options": ["Un café", "Un coche", "Una casa"], "expected_answer": "Un café", "hint": "Denk an ein Getränk."},
        {"say": "¡Muy bien! Repite: Quiero un café.", "exercise_type": "speak_repeat", "expected_answer": "Quiero un café", "hint": None},
        {"say": "¡Excelente! Hasta luego.", "exercise_type": "none", "expected_answer": None, "hint": None},
    ],
    "en": [
        {"say": "Hello! What is your name?", "exercise_type": "none", "expected_answer": None, "hint": "Say: My name is …"},
        {"say": "Nice to meet you. What would you like to drink?", "exercise_type": "multiple_choice", "options": ["Coffee", "Car", "House"], "expected_answer": "Coffee", "hint": None},
        {"say": "Great! Repeat: I would like a coffee.", "exercise_type": "speak_repeat", "expected_answer": "I would like a coffee", "hint": None},
        {"say": "Excellent! See you later.", "exercise_type": "none", "expected_answer": None, "hint": None},
    ],
    "fr": [
        {"say": "Bonjour ! Comment tu t'appelles ?", "exercise_type": "none", "expected_answer": None, "hint": None},
        {"say": "Enchanté. Tu veux boire quoi ?", "exercise_type": "multiple_choice", "options": ["Un café", "Une voiture", "Une maison"], "expected_answer": "Un café", "hint": None},
        {"say": "Très bien ! Répète : Je voudrais un café.", "exercise_type": "speak_repeat", "expected_answer": "Je voudrais un café", "hint": None},
        {"say": "Parfait ! À bientôt.", "exercise_type": "none", "expected_answer": None, "hint": None},
    ],
    "hr": [
        {"say": "Bok! Kako se zoveš?", "exercise_type": "none", "expected_answer": None, "hint": None},
        {"say": "Drago mi je. Što želiš piti?", "exercise_type": "multiple_choice", "options": ["kava", "automobil", "kuća"], "expected_answer": "kava", "hint": None},
        {"say": "Odlično! Ponovi: Želim kavu.", "exercise_type": "speak_repeat", "expected_answer": "Želim kavu", "hint": None},
        {"say": "Super! Vidimo se.", "exercise_type": "none", "expected_answer": None, "hint": None},
    ],
    "id": [
        {"say": "Halo! Siapa namamu?", "exercise_type": "none", "expected_answer": None, "hint": None},
        {"say": "Senang bertemu denganmu. Kamu mau minum apa?", "exercise_type": "multiple_choice", "options": ["kopi", "mobil", "rumah"], "expected_answer": "kopi", "hint": None},
        {"say": "Bagus! Ulangi: Saya mau kopi.", "exercise_type": "speak_repeat", "expected_answer": "Saya mau kopi", "hint": None},
        {"say": "Sampai jumpa!", "exercise_type": "none", "expected_answer": None, "hint": None},
    ],
    "tr": [
        {"say": "Merhaba! Adın ne?", "exercise_type": "none", "expected_answer": None, "hint": None},
        {"say": "Tanıştığıma memnun oldum. Ne içmek istersin?", "exercise_type": "multiple_choice", "options": ["kahve", "araba", "ev"], "expected_answer": "kahve", "hint": None},
        {"say": "Harika! Tekrar et: Bir kahve istiyorum.", "exercise_type": "speak_repeat", "expected_answer": "Bir kahve istiyorum", "hint": None},
        {"say": "Görüşürüz!", "exercise_type": "none", "expected_answer": None, "hint": None},
    ],
}
GENERIC_DIALOG = [
    {"say": "Hello!", "exercise_type": "none", "expected_answer": None, "hint": None},
    {"say": "Repeat after me.", "exercise_type": "speak_repeat", "expected_answer": "Hello", "hint": None},
]


class MockLLM:
    name, is_mock = "mock-llm", True

    def __init__(self, language_hint: str = "es"):
        self.language_hint = language_hint

    async def complete(self, system: str, messages: list[dict[str, str]], *, max_tokens: int, model_tier: str = "default") -> LLMResult:
        if "Erklärungsmodus: Die App hat diesen Modus ausgewählt" in system:
            ui = re.search(r"(?m)^- Aktiver UI-Sprachcode für diese Anfrage \(technischer Kontext\): (de|en)$", system)
            request = messages[-1]["content"] if messages else ""
            item = re.search(r"„(.+?)“ \(([^)]+)\)", request)
            if item and ui and ui.group(1) == "de":
                say = f"„{item.group(1)}“ bedeutet „{item.group(2)}“."
            elif item:
                say = f"“{item.group(1)}” means “{item.group(2)}.”"
            else:
                say = "Die Erklärung ist gerade nicht verfügbar." if ui and ui.group(1) == "de" else "The explanation is unavailable right now."
            turn = {"say": say, "exercise_type": "none", "options": [], "expected_answer": None, "hint": None, "translation": None}
            return LLMResult(json.dumps(turn, ensure_ascii=False), "mock", 0, 0, 0.0, True)
        active_language = re.search(r"(?m)^- Aktiver Sprachcode für diese Anfrage \(technischer Kontext\): ([a-z]{2,3})$", system)
        active_ui = re.search(r"(?m)^- Aktiver UI-Sprachcode für diese Anfrage \(technischer Kontext\): (de|en)$", system)
        lang = active_language.group(1) if active_language else (self.language_hint if self.language_hint in MOCK_DIALOGS else "")
        script = MOCK_DIALOGS.get(lang, GENERIC_DIALOG)
        idx = min(sum(1 for m in messages if m["role"] == "user") - 1, len(script) - 1)
        turn = {k: v for k, v in script[max(idx, 0)].items() if v is not None or k == "expected_answer"}
        ui_language = active_ui.group(1) if active_ui else "en"
        if "# Live-Sprachlektion" in system:
            translations = {
                "de": ["Hallo! Wie heißt du?", "Schön, dich kennenzulernen. Was möchtest du trinken?",
                       "Sehr gut! Wiederhole: Ich möchte einen Kaffee.", "Sehr gut! Bis bald."],
                "en": ["Hello! What is your name?", "Nice to meet you. What would you like to drink?",
                       "Great! Repeat: I would like a coffee.", "Excellent! See you later."],
            }
            turn.update(exercise_type="none", options=[], expected_answer=None, translation=translations[ui_language][max(idx, 0)])
        elif turn["exercise_type"] == "multiple_choice":
            turn["options"] = ["Kaffee", "Auto", "Haus"] if ui_language == "de" else ["Coffee", "Car", "House"]
            turn["expected_answer"] = turn["options"][0]
            turn["hint"] = "Denk an ein Getränk." if ui_language == "de" else "Think of a drink."
        elif turn["exercise_type"] == "speak_repeat":
            translations = {
                "es": {"de": "Ich möchte einen Kaffee.", "en": "I would like a coffee."},
                "en": {"de": "Ich möchte einen Kaffee.", "en": "I would like a coffee."},
                "fr": {"de": "Ich möchte einen Kaffee.", "en": "I would like a coffee."},
                "hr": {"de": "Ich möchte einen Kaffee.", "en": "I would like a coffee."},
                "id": {"de": "Ich möchte einen Kaffee.", "en": "I would like a coffee."},
                "tr": {"de": "Ich möchte einen Kaffee.", "en": "I would like a coffee."},
            }
            turn["translation"] = translations.get(lang, translations["en"])[ui_language]
        return LLMResult(json.dumps(turn, ensure_ascii=False), "mock", 0, 0, 0.0, True)


class MockSTT:
    name, is_mock = "mock-stt", True

    async def transcribe(self, audio: bytes, *, language_hint: str, mime: str = "audio/wav") -> STTResult:
        return STTResult("hola", language_hint, [{"word": "hola", "start": 0.0, "end": 0.5}], 0.5, 0.0, True)


def make_wav(duration_ms: int, sample_rate: int = 16000, freq: float = 220.0) -> bytes:
    n = int(sample_rate * duration_ms / 1000)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n):
            env = min(1.0, i / 400, (n - i) / 400)
            frames += struct.pack("<h", int(6000 * env * math.sin(2 * math.pi * freq * i / sample_rate)))
        w.writeframes(bytes(frames))
    return buf.getvalue()


class MockTTS:
    """Lokaler Test-TTS: erzeugt einen Ton (Dauer ~ Textlaenge) plus deterministische Visemes."""
    name, is_mock = "mock-tts", True

    async def synthesize(self, text: str, *, language: str, voice: str | None = None, speed: float = 1.0) -> TTSResult:
        duration = int(max(400, 65 * len(text)) / max(speed, 0.25))
        return TTSResult(make_wav(duration), "audio/wav", duration, text_to_visemes(text, duration), 0.0, True)


class MockPronunciation:
    name, is_mock = "mock-pron", True

    async def assess(self, audio: bytes, *, reference_text: str, language: str) -> PronResult:
        words = reference_text.split()
        scores = [{"word": w, "score": 70 + (sum(map(ord, w)) % 26)} for w in words]
        overall = round(sum(s["score"] for s in scores) / len(scores), 1) if scores else 0.0
        return PronResult(overall, scores, True)
