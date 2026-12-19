from concurrent.futures import ThreadPoolExecutor

from conftest import b64, new_user, wav_bytes


def test_studio_courses_use_sources_and_stay_in_language(client, user):
    _, headers = user
    for language in ("en", "es", "fr", "hr", "id", "tr"):
        state = client.get("/v1/studio", params={"language": language}, headers=headers).json()
        assert state["source"]["url"].startswith("https://")
        assert len(state["lessons"]) >= 5
        for entry in state["lessons"]:
            if language == "en":
                assert entry["source_url"].startswith("https://learningenglish.voanews.com/a/")
            else:
                assert entry["source_url"] == f"{state['source']['url']}#page={entry['page']}"
        lesson = state["lessons"][0]
        assert lesson["reference"] and lesson["goal"]
        reply = client.post("/v1/studio/turn", headers=headers, json={
            "language": language, "lesson_id": lesson["id"], "opening": True,
        })
        assert reply.status_code == 200, reply.text
        data = reply.json()
        assert data["caption"] and data["audio"][0]["text"] == data["caption"]
        assert data["translation"] and not data["transcript"]
        assert data["state"]["spoken_turns"] == 0
    wrong_course = client.post("/v1/studio/turn", headers=headers, json={
        "language": "tr", "lesson_id": "es-01", "opening": True,
    })
    assert wrong_course.status_code == 404


def test_spoken_progress_reward_and_preferences_are_scoped_to_owner(client, user):
    _, headers = user
    _, other = new_user()
    request = {"language": "es", "lesson_id": "es-01", "audio_b64": b64(wav_bytes()), "audio_seconds": 1}
    assert client.post("/v1/studio/turn", headers=headers, json=request).status_code == 403
    response = client.patch("/v1/profile", headers=headers, json={
        "consents": {"voice_processing": True},
        "interests": {"hobbies": "Fotografie", "favorite_animal": "Otter"},
    })
    assert response.json()["interests"]["favorite_animal"] == "Otter"
    for turn in range(4):
        response = client.post("/v1/studio/turn", headers=headers, json=request)
        assert response.status_code == 200, response.text
        state = response.json()["state"]
        assert state["spoken_turns"] == turn + 1
        assert state["xp"] == (15 if turn >= 2 else 0)
        assert state["credits"]["remaining"] == 29 - turn
    assert client.get("/v1/studio?language=es", headers=other).json()["spoken_turns"] == 0
    assert client.get("/v1/profile", headers=other).json()["interests"] == {}


def test_credit_debit_is_atomic_in_memory(store):
    uid, _ = new_user()
    with ThreadPoolExecutor(max_workers=8) as threads:
        claims = list(threads.map(lambda _: store.spend_studio_credit(uid, "2026-12-17", 3), range(20)))
    assert sum(claims) == 3


def test_model_context_uses_only_relevant_own_learning_data(client, user, monkeypatch):
    uid, headers = user
    other_uid, other = new_user()
    messages = []
    llm = client.app.state.providers.llm
    complete = llm.complete

    async def capture(system, sent, **kwargs):
        messages.extend(sent)
        return await complete(system, sent, **kwargs)

    monkeypatch.setattr(llm, "complete", capture)
    for auth, language, note in (
        (headers, "es", "café relevantnote"),
        (headers, "fr", "café wronglanguage"),
        (headers, "es", "backpack unrelatednote"),
        (other, "es", "café otheraccount"),
    ):
        assert client.post("/v1/studio/notes", headers=auth, json={"language": language, "body": note}).status_code == 201
    store = client.app.state.store
    store.record_studio_turn(uid, "es", "es-01", "2026-12-17", "grammar", True, 3)
    store.record_studio_turn(other_uid, "es", "es-01", "2026-12-17", "comprehension", False, 3)
    response = client.post("/v1/studio/turn", headers=headers, json={"language": "es", "lesson_id": "es-01", "text": "Quiero un café"})
    assert response.status_code == 200, response.text
    memory = next(msg["content"] for msg in messages if "learner_context" in msg["content"])
    assert all(value in memory for value in ("relevantnote", "grammar", '"objective_demonstrated": true'))
    assert all(value not in memory for value in ("wronglanguage", "unrelatednote", "otheraccount", "comprehension", uid, other_uid))


def test_studio_retries_tutor_reply_without_a_next_question_and_explanation(client, user, monkeypatch):
    from learni_api.providers.base import LLMResult

    prompts = []

    async def reply(system, *_args, **_kwargs):
        prompts.append(system)
        if len(prompts) == 1:
            return LLMResult(
                '{"say":"¡Hola!","translation":"Hallo!","exercise_type":"none","expected_answer":null}', "synthetic-model",
            )
        return LLMResult(
            '{"say":"¡Hola! ¿Cómo te llamas?","translation":"Hallo! Wie heißt du?",'
            '"hint":"Mit Me llamo … stellst du dich vor.","exercise_type":"none","expected_answer":null}',
            "synthetic-model",
        )

    monkeypatch.setattr(client.app.state.providers.llm, "complete", reply)
    result = client.post("/v1/studio/turn", headers=user[1], json={
        "language": "es", "lesson_id": "es-01", "text": "Hola",
    })
    assert result.status_code == 200, result.text
    assert result.json()["caption"] == "¡Hola! ¿Cómo te llamas?"
    assert result.json()["hint"] == "Mit Me llamo … stellst du dich vor."
    assert len(prompts) == 2
    assert "Feedback und nächste Frage" in prompts[0]
    assert "Stelle in say am Ende genau eine Frage" in prompts[1]
