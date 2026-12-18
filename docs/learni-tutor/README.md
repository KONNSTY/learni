# Learni tutor integration

Paste [system-prompt.en.md](system-prompt.en.md) into Foundry agent Instructions for the plain-text Voice Live path. It includes an ordered A1–C1 pathway for each of Learni's six languages. The teaching outcomes are Learni proposals informed by the [Council of Europe CEFR scale](https://www.coe.int/en/web/common-European-framework-reference-languages/table-1-cefr-3.3-common-reference-levels-global-scale).

## What Learni can deliver today

The current [content packs](../../content/packs) contain A1 drafts for all six languages and an additional Spanish A2 draft. The [progression engine](../../apps/api/learni_api/engine/gamification.py) currently operates within the [A1–B2 level catalogue](../../apps/api/learni_api/content.py). The roadmap describes future units as well. Release a unit only after its activities, source material, and assessment have been authored and reviewed. Add C1 to the curriculum engine, API, and clients before enabling verified C1 progress.

## Per-learner profile

Generate [user.md](user.md) from authenticated, owner-scoped records. The [existing learning service](../../apps/api/learni_api/service.py) already stores learner state, item reviews, and tutor profiles by account and language. Use those records for current level, skill scores, due reviews, and lesson counts. A complete dated history for every lesson and objective requires explicit completion events. Older completion counts can remain available without inventing past events.

Let the learner save or clear optional interests and self-reported strengths through an authenticated app flow. Compute documented skill strengths from sufficient exercise evidence. Keep recorded facts separate from preferences and model observations. Assemble a bounded active-language view per request instead of placing personal profiles in shared retrieval. Profile exports and account deletion should cover the underlying records as well as any generated snapshot.

## Runtime contract

The [Voice adapter](../../apps/api/learni_api/providers/foundry_voice.py) takes natural text. The [gateway provider](../../apps/api/learni_api/providers/llm_gateway.py) expects JSON matching the existing exercise contract. Keep its output schema when adapting the teaching rules. The [runtime prompt builder](../../apps/api/learni_api/prompts.py) currently generates a target-language-only coach rule. Update that rule when wiring this design into Learni so the beginner can receive guidance in the interface language.

Track attempts on the current activity in the backend. At two consecutive unsuccessful or unclear attempts use a simpler activity and keep the same objective. Reset the counter when the active activity changes. Record progress and choose the next released unit through the app. Use the model to explain and practise the next step. Verify with a fresh learner, a returning learner, two unclear voice attempts, and an unavailable planned unit.

This package specifies the instructions and profile design. It leaves the deployed agent, app code, storage, and available packs as they are.
