# Learni-Live-Test vorbereiten

Für eingeladene Pro-Testkonten gilt der [Pilotleitfaden](PILOT.md). Die Zahlungs- und Werbeschritte in diesem Dokument gehören zur späteren Marktabnahme.

## Isolierte Abnahme

Die lokale Abnahme verwendet eine eigene PostgreSQL-Datenbank, Firebase-Auth- und Firestore-Emulator, einen lokalen Redis und synthetische Konten. Caddy und FastAPI binden an Loopback. Für den Browserlauf werden Sprache und Mailversand simuliert. Integrationstests verwenden echte Medien-Dekodierung und prüfen die Fehlerszenarien an den lokalen Diensten. Der CI-Lauf nutzt denselben Vertrag und startet PostgreSQL, Redis und die Firebase-Emulatoren.

Aus dem Repo-Stamm die im Testsystem vorgesehenen Werte für `LEARNI_TEST_MIGRATION_DSN`, `LEARNI_TEST_DATABASE_DSN`, `LEARNI_TEST_REDIS_URL`, `FIREBASE_AUTH_EMULATOR_HOST`, `FIRESTORE_EMULATOR_HOST` und `FFMPEG_BINARY` in einem separaten Terminal setzen. Die Testdatenbank muss auf `_test` enden. Die Firebase-Projekt-ID für die Tests ist `demo-learni`.

```bash
uv sync --project apps/api --locked --extra dev --extra redis
apps/api/.venv/bin/ruff check apps/api
PYTHONPATH=apps/api apps/api/.venv/bin/pytest -q apps/api/tests
npm --prefix packages/contracts run check
npm --prefix apps/mobile run typecheck
npm --prefix apps/mobile test
```

## Reihenfolge für das Zielsystem

1. Ein getrenntes Testprojekt mit eigenen Firebase-, Zahlungs-, Mail- und Werbekonfigurationen auswählen. Testkonten und Empfänger auf das interne Testteam begrenzen. Den [Server-Leitfaden](FIREBASE_SERVER_DEPLOY.md) für HTTPS, PostgreSQL-Rollen und Firestore anwenden.
2. Migrationen bis einschließlich `0014` im Testsystem anwenden. Vor Migration `0012` bereits mehrfach zugeordnete Stripe-Subscription-IDs in den Bestandsdaten klären. API und App bauen und gemeinsam testen. Bestehende Google- und Apple-Sitzungen benötigen in der aktualisierten App einen Learni-Code.
3. Den signierten [n8n-Workflow](../apps/api/n8n/README.md) und die passende API gleichzeitig aktivieren. Zustellung eines Codes, ungültige Signatur und einen simulierten Mail-Ausfall prüfen. Danach den Outbox-Retry und die Verarbeitung einer bereits versandten Nachricht überprüfen.
4. Mit zwei Testkonten Anmeldung, E-Mail-Code, Kontotrennung, Consent-Wechsel, Sprachanfrage, privates Audio und Kontolöschung prüfen. Google und Apple auf unterstützten Geräten zusätzlich testen. Die Kontoverknüpfung und die Wiederherstellung nach einer Adressänderung gehören in denselben Testlauf.
5. Stripe-Testmodus und RevenueCat-Sandbox auf die freigegebenen Learni-Preise und Produkte begrenzen. Je Anbieter Kauf und Ablauf prüfen. Bei zwei aktiven Abos muss nach Ablauf eines Abos der verbleibende Zugang nutzbar sein. Zustellreihenfolge, Erstattung und Transfer separat abnehmen.
6. Für AdMob eine erlaubte Rewarded-Einheit mit genau einem Herz pro Vorgang einrichten. Google-Callback auf `/v1/ads/rewarded/admob` setzen. `ADMOB_REWARD_UNIT_IDS` mit dem Wert aus dem signierten `ad_unit`-Feld befüllen und einen unabhängigen `ADMOB_REWARD_SECRET` mit mindestens 32 Zeichen hinterlegen. Die plattformspezifischen Mobile-IDs in den Testbuild übernehmen. Erste Belohnung, Wiederholung und fremdes Ticket prüfen.
7. Audio, Decoderlast, Redis und Proxy im tatsächlichen Container prüfen. Preise und Reservierungsbeträge für Foundry, STT und TTS mit der geplanten Konfiguration abgleichen. Die Budgetprüfung basiert auf internen Schätzwerten, tatsächliche Abrechnung bleibt beim Anbieter.

Die Ergebnisse des tatsächlichen Zieltests mit Datum, Build, getesteten Anbietern und den beobachteten Resultaten im [Security-Audit](SECURITY_AUDIT.md) festhalten.
