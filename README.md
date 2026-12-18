# Learni

Learni ist ein KI-Sprachtutor für gesprochene Übungen, Wiederholungen und geführte Dialoge. Die Lern-Engine im Backend steuert Einstufung, Übungsauswahl, Wiederholungen nach FSRS, Herzen und Fortschritt. Der Tutor formuliert Gesprächsbeiträge, Hinweise und Korrekturen. Die API validiert die strukturierte Modellantwort, bevor die App sie anzeigt oder vorliest.

Die App verwendet React Native, Expo und TypeScript. Sie kann als Web-Vorschau und als native App gebaut werden. Für native Anmeldung, Käufe, Werbung und Rive wird ein Expo Development Build mit den jeweiligen Projektkonfigurationen benötigt.

## Aufbau des Repositories

| Pfad | Aufgabe |
| --- | --- |
| [`apps/mobile`](apps/mobile) | Expo-App mit Navigation, Anmeldung, Lernoberfläche, Sprechstudio, Audio und Avatar. |
| [`apps/api/learni_api`](apps/api/learni_api) | Python-/FastAPI-Backend mit Lernlogik, Zugriffskontrollen, PostgreSQL-Store und Anbietern für Sprache und KI. |
| [`apps/api/learni_api/postgres`](apps/api/learni_api/postgres) | Versionierte Migrationen der Learni-Serverdatenbank. |
| [`apps/api/supabase`](apps/api/supabase) | Historische Migrationen für die Herkunftsdatenbank und ihre RLS-Tests. |
| [`apps/api/n8n`](apps/api/n8n) | Importierbarer Workflow für E-Mail-Codes und transaktionale Nachrichten. |
| [`packages/contracts`](packages/contracts) | OpenAPI, JSON-Schemas und daraus generierte TypeScript-Typen. |
| [`packages/tokens`](packages/tokens) | Gemeinsame Design-Tokens für App und Design. |
| [`content`](content) | Sprach- und Stimmenkonfiguration, Content-Packs, Szenarien, Tutor-Prompts und quellenbasierte Studio-Lektionen. |
| [`scripts`](scripts) | Lokaler API-Start, Inhaltsvalidierung, Audio-Vorbereitung und Provider-Prüfungen. |

### Datenfluss und Zuständigkeiten

1. Die App sendet Lernaktionen und Texte an FastAPI. Audio wird nur bei erteilter Einwilligung zur Verarbeitung angenommen.
2. Bei einer Audioanfrage transkribiert ein STT-Anbieter die Aufnahme. Für eine Ausspracheübung kann ein Aussprachebericht erstellt werden. Im Dialog erhält der Microsoft-Foundry-Agent den aufbereiteten Gesprächskontext.
3. Das Backend prüft das Modell-JSON und bereitet die Tutor-Antwort für Text-to-Speech vor. Die App erhält Text, Ereignisse und gegebenenfalls einen Audio-Link.
4. Das Server-Setup prüft Firebase-ID-Tokens und den per E-Mail-Code erworbenen Learni-Sitzungsnachweis bei Passwort-, Google- und Apple-Anmeldungen. Benutzerbezogene Daten sind an die serverseitig geprüfte Firebase-UID gebunden. PostgreSQL speichert unter anderem Profil, Einwilligungen, Lernstand, Mitgliedschaft und Nutzung. Eine private Firestore-Projektion bestätigt im Serverbetrieb den Pro-Status. Persönliche Tutor-Audios werden mit Authentifizierung ausgeliefert.

Das [Sprechstudio](docs/SPRECHSTUDIO.md) ergänzt den übungsbasierten Lernpfad um Dialoge, die sich auf eine ausgewählte Unterrichtseinheit beziehen. Weitere Informationen zu Figma und App-Assets stehen unter [Design](docs/DESIGN.md).

## Lokal starten

Benötigt werden Git, Node.js ab Version 22 und npm für die App sowie Python ab Version 3.11 und `uv` für die API. Das Startskript verwendet Python 3.12.

### Schnell zur Web-Vorschau

```bash
cd apps/mobile
npm ci
EXPO_PUBLIC_API_MODE=mock npm run web -- --host localhost --port 8097
```

Die Vorschau läuft unter [localhost:8097](http://localhost:8097/). Im Mock-Modus lassen sich App-Navigation und Lernübungen lokal ausprobieren. Für einen nativen Development Build heißen die Startskripte `npm run ios` und `npm run android`.

### Die lokale API verbinden

Aus dem Repo-Stamm starten. `apps/api/.env.example` nur beim ersten Start nach `apps/api/.env` kopieren.

```bash
test -f apps/api/.env || cp apps/api/.env.example apps/api/.env
./scripts/run_local_prototype_api.sh
```

Die App aus einem zweiten Terminal im Repo-Stamm starten.

```bash
cd apps/mobile
EXPO_PUBLIC_API_MODE=http EXPO_PUBLIC_API_URL=http://localhost:8000 npm run web -- --host localhost --port 8097
```

Der lokale Server ist standardmäßig an Loopback gebunden. [`/health`](http://localhost:8000/health) zeigt die laufende API-Version und aktive Mock-Anbieter, [`/ready`](http://localhost:8000/ready) prüft die Betriebsbereitschaft. Der Entwicklungsmodus ohne Firebase verwendet lokalen Test-Login und einen flüchtigen Lernstand. Für einen privaten Gerätetest im eigenen WLAN kann die API mit `LEARNI_API_HOST=0.0.0.0` gestartet werden. In diesem Fall müssen `PUBLIC_BASE_URL` und die mobile API-URL dieselbe LAN-Adresse verwenden, damit private Audio-Links korrekt aufgelöst werden. Entwicklungs-Logins sind für synthetische Testkonten vorgesehen.

### Microsoft Foundry mit Entra ID

Diese Werte gehören in `apps/api/.env`. Den tatsächlichen Projekt-Endpunkt im Microsoft-Foundry-Projekt kopieren.

```dotenv
LLM_PROVIDER=foundry
FOUNDRY_PROJECT_ENDPOINT=
FOUNDRY_AGENT_NAME=learniAgent1
FOUNDRY_AGENT_VERSION=
FOUNDRY_API_KEY=
FOUNDRY_AGENT_ENDPOINT=
```

Bei leerem API-Key nutzt der lokale Adapter eine Azure-Entwickleridentität, zum Beispiel aus einer Azure-CLI-Anmeldung. Im Produktionsmodus nutzt er für diesen Pfad eine Managed Identity, die das Foundry-Projekt aufrufen darf. `FOUNDRY_AGENT_VERSION` kann für reproduzierbare Tests auf eine veröffentlichte Version gesetzt werden. `FOUNDRY_AGENT_ENDPOINT` ist optional für einen dedizierten agentenspezifischen Responses-Endpunkt. Die App ruft den Tutor über FastAPI auf. Die API kann bei fehlender Provider-Konfiguration mit Mock-Diensten laufen. Die [Provider-Prüfung](docs/KEY_SMOKETEST.md) und der Healthcheck helfen beim Einordnen einer Antwort.

## Konfiguration und Serverbetrieb

| Ort | Inhalt |
| --- | --- |
| [`apps/api/.env.example`](apps/api/.env.example) | Firebase-Projekt und Serveridentität, PostgreSQL, Microsoft Foundry, Sprache, n8n, Abrechnung und Limits. |
| [`apps/mobile/.env.example`](apps/mobile/.env.example) | Öffentliche Expo-, Firebase- und SDK-Konfiguration. `EXPO_PUBLIC_*` wird in die App eingebettet. |
| [`.env.example`](.env.example) im Repo-Stamm | Compose-Variablen für den API-Port, Datenbankrollen und den Pfad der Firebase-Anmeldeinformationen. |
| [`remote_config.json`](apps/api/learni_api/remote_config.json) | Einstellungen für Lernmechanik, Gesprächslimits und öffentliche App-Konfiguration. |

Der [Server-Leitfaden](docs/FIREBASE_SERVER_DEPLOY.md) beschreibt das Produktionssetup mit Firebase Auth, privatem PostgreSQL, Migration, HTTPS-Reverse-Proxy und E-Mail-Code über n8n. Die [Live-Test-Abnahme](docs/LIVE_TEST_ABNAHME.md) beschreibt die notwendigen Prüfungen im getrennten Testprojekt. Befunde und Testergebnisse stehen im [Security-Audit](docs/SECURITY_AUDIT.md).

## Testen und Änderungen pflegen

Aus dem Repo-Stamm:

```bash
uv sync --project apps/api --locked --extra dev
apps/api/.venv/bin/ruff check apps/api
PYTHONPATH=apps/api apps/api/.venv/bin/pytest -q apps/api/tests
PYTHONPATH=apps/api apps/api/.venv/bin/python scripts/import_content.py validate
```

```bash
cd apps/mobile
npm ci
npm test
npm run typecheck
node scripts/gen-tokens.mjs --check
```

```bash
cd packages/contracts
npm ci
npm run check
```

API-Änderungen beginnen beim Vertrag unter [`packages/contracts`](packages/contracts). Nach einer Vertragsänderung dort `npm run gen` ausführen und die generierten Dateien prüfen. Änderungen an der Serverdatenbank als neue nummerierte Migration ergänzen. Die Integrationssuite nutzt eine separate PostgreSQL-Testdatenbank und den Firebase-Auth-Emulator, wie im [Server-Leitfaden](docs/FIREBASE_SERVER_DEPLOY.md) beschrieben.

Für den [Browser-Test](apps/mobile/e2e/flow.mjs) die lokale API in einem isolierten Entwicklungssetup mit Mock-Providern starten. Bei laufender Web-Vorschau aus `apps/mobile` den Befehl `BASE_URL=http://localhost:8097 node e2e/flow.mjs` ausführen. Playwright nutzt auf macOS eine vorhandene Chrome-Installation. Auf anderen Systemen kann der Browserpfad über `CHROMIUM` gesetzt werden.

Weitere Details stehen in der [Setup-Anleitung](docs/SETUP_ANLEITUNG.md), im [QA-Testplan](docs/QA_TESTPLAN.md) und in der [iOS-Release-Anleitung](docs/RELEASE_IOS.md).
