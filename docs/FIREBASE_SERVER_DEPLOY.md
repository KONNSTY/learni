# Learni mit Firebase Auth, Firestore und Server-PostgreSQL

Firebase Auth verwaltet Identitäten, Passwörter und Sitzungen. Firestore speichert ausschließlich die Abo-Freigabe pro Konto. FastAPI prüft die ID-Tokens mit dem Firebase Admin SDK einschließlich Widerruf und Kontosperren. Lernstand, Profil, Einwilligungen, persönliche Tutor-Notizen und Zahlungsereignisse liegen in PostgreSQL auf dem VPS. FastAPI bindet die verifizierte Firebase-UID transaktionslokal. PostgreSQL Row-Level Security erzwingt den Kontofilter für die API-Rolle. Personalisierte Tutor-Audios liegen im privaten Server-Volume und sind nur für die jeweilige UID abrufbar. Der Cache hält bis zu 48 Dateien je Konto, jeweils höchstens 2 MiB. Dateien laufen nach 24 Stunden ab. Eingesprochene Aufnahmen werden für die Verarbeitung im Arbeitsspeicher gehalten. Der öffentliche Audio-Cache ist für vorbereitete Übungsdateien vorgesehen.

## Konfiguration vor dem späteren Serverstart

1. Ein eigenes Firebase-Projekt für Learni auswählen und die Web-App registrieren. In **Authentication** E-Mail/Passwort aktivieren, E-Mail-Bestätigung und Passwort-Reset in den Firebase-Mailvorlagen testen und den vorgesehenen Web-Host für OAuth autorisieren. In Firestore die private Datenbank für den Abostatus bereitstellen. [Firebase Authentication](https://firebase.google.com/docs/auth)
2. In den Kontoeinstellungen die clientseitige Kontolöschung deaktivieren (`client.permissions.disabledUserDeletion=true`). Registrierung bleibt erlaubt. Die App löscht über Learni, damit serverseitige Daten und Dateien ebenfalls entfernt werden. Aktuelle Anmeldung ist für eine Löschung erforderlich. Ein fehlgeschlagener Firebase-Löschversuch wird serverseitig wiederholt. [Identity Platform Client Permissions](https://docs.cloud.google.com/config-connector/docs/reference/resource-docs/identityplatform/identityplatformconfig)
3. Für den Server eine auf das Learni-Projekt begrenzte Dienstidentität mit Berechtigungen für Firebase Auth bereitstellen. Docker Compose bindet ihre ADC-Datei schreibgeschützt in den API-Container ein. Die Datei liegt außerhalb des Repositories und muss für Container-UID `10001` lesbar sein. In `apps/api/.env` `FIREBASE_PROJECT_ID`, die öffentliche HTTPS-API-Adresse als `PUBLIC_BASE_URL` und die tatsächlichen Web-Origins als `CORS_ORIGINS` eintragen. `EMAIL_MFA_SECRET` separat erzeugen, etwa mit `openssl rand -hex 32`.
4. [Learni n8n und Brevo](../apps/api/n8n/README.md) für den E-Mail-Code einrichten. In `apps/api/.env` stehen `N8N_BASE_URL`, `N8N_WEBHOOK_SECRET` und `LEARNI_BREVO_SENDER_EMAIL`. Nach der Firebase-Anmeldung prüft Learni bei Passwort, Google und Apple einen an die bestätigte Adresse gebundenen Code. Die App sendet danach `X-Learni-Session` mit dem Firebase-ID-Token. Bei einer Änderung der bereits gebundenen Adresse ist eine beaufsichtigte Kontowiederherstellung erforderlich.
5. Für die App `EXPO_PUBLIC_API_MODE=http`, `EXPO_PUBLIC_API_URL` sowie `EXPO_PUBLIC_FIREBASE_API_KEY`, `EXPO_PUBLIC_FIREBASE_PROJECT_ID`, `EXPO_PUBLIC_FIREBASE_APP_ID` und `EXPO_PUBLIC_FIREBASE_AUTH_DOMAIN` setzen. API und App verwenden dieselbe Projekt-ID. Google verwendet im Browser das Firebase-Popup und auf Geräten den nativen Google-Anmeldefluss. Für native Builds die OAuth-Client-IDs und das iOS-URL-Schema aus `apps/mobile/.env.example` setzen. Für Apple die iOS-App und die OAuth-Code-Konfiguration des Firebase-Anbieters einrichten. Der Server braucht für den Apple-Tokenwiderruf `FIREBASE_WEB_API_KEY` aus demselben Projekt. [Expo Google Sign-In](https://docs.expo.dev/guides/google-authentication/) · [Firebase Apple-Anmeldung](https://firebase.google.com/docs/auth/ios/apple)
6. `FIRESTORE_DATABASE_ID` setzen, wenn das Ziel eine benannte Datenbank verwendet. Der Standard ist `(default)`. Die Dienstidentität braucht für diese Datenbank Lese- und Schreibzugriff, beispielsweise `roles/datastore.user` in einem separaten Learni-Projekt. Die vorbereiteten [Firestore-Regeln](../firestore.rules) sperren direkte Client-Zugriffe. Für eine benannte Datenbank muss die Regelkonfiguration beim späteren Rollout auf diese Datenbank zeigen. Firestore-Serverzugriffe werden über IAM abgesichert. [Firestore-Serverbibliotheken](https://firebase.google.com/docs/firestore/client/libraries)
7. Die Root-`.env` aus `.env.example` anlegen. Zwei verschiedene Hex-Passwörter für die DB-Rollen setzen und den absoluten Dateipfad als `LEARNI_FIREBASE_CREDENTIALS_FILE` eintragen. Das DB-Volume enthält den Bestand und darf bei Anwendungsupdates erhalten bleiben. Die Migration erstellt das Schema mit der Owner-Rolle und vergibt der API eine eigene Rolle für Datenzugriffe. PostgreSQL besitzt keinen veröffentlichten Port.

## Abo und persönliche Tutor-Daten

Signierte Stripe- und RevenueCat-Ereignisse aktualisieren den lokalen Zahlungsstand. Dieselbe SQL-Transaktion stellt die neue Entitlement-Revision für Firestore bereit. Der Webhook synchronisiert sie nach dem Commit. Ein Hintergrundlauf wiederholt ausstehende Synchronisierungen und überträgt vorhandene Abos nach dem Schema-Upgrade. Pro wird nur freigegeben, wenn der lokale Zahlungsstand gültig ist und Firestore dieselbe Revision bestätigt.

`learni_entitlements/{sha256(firebaseUid)}` enthält `pro_access`, `paid_subscription`, `expires_at` und `revision`. Eine Testphase kann Pro freischalten, ohne ein bezahltes Abo zu markieren. Der Zeitstempel begrenzt die Freigabe auch dann, wenn ein Ablauf-Webhook verspätet ankommt. Die Kontolöschung entfernt das zugehörige Dokument und wiederholt fehlgeschlagene Löschungen.

Das Sprachstudio lädt den passenden Lernfortschritt und bis zu vier relevante, freiwillige Notizen direkt aus PostgreSQL. Der Agent erhält begrenzte Lernfakten und Texttreffer für die aktuelle Lektion. Nach einer gültigen Audioantwort speichert der Server erkannte Übungsschwerpunkte und Zielerreichung als Lerndaten. Vollständige Aufnahmen und Transkripte werden für diesen Zweck nicht dauerhaft gespeichert. Das [Sprachstudio](SPRECHSTUDIO.md) beschreibt die API.

## Lokaler Test und späterer Start

Compose veröffentlicht die API ausschließlich auf `127.0.0.1`. Ein HTTPS-Reverse-Proxy kann auf diesen Port weiterleiten. Das Beispiel setzt für Caddy ab 2.10 am Eingang dieselbe Obergrenze von 6 MiB wie in der API. [Caddy-Dokumentation](https://caddyserver.com/docs/caddyfile/directives/request_body)

```caddyfile
api.example.org {
    request_body {
        max_size 6291456
    }
    reverse_proxy 127.0.0.1:8000
}
```

```bash
docker compose config --quiet
docker compose build
docker compose up -d db
docker compose run --rm migrate
docker compose up -d api
curl -fsS http://127.0.0.1:8000/ready
```

`/ready` prüft das Datenbankschema. Für die Abnahme im Zielprojekt mit Testkonten E-Mail-Bestätigung, Passwort-Reset, E-Mail-Code über Brevo, native Google-/Apple-Anmeldung und Löschung einschließlich Apple-Tokenwiderruf prüfen. Das PostgreSQL-Volume und gegebenenfalls die privaten Audio-Dateien folgen dem Backup- und Wiederherstellungsplan des Servers. Für den öffentlichen Übungscache nur gezielt vorbereitete Dateien kopieren. Frühere Audio-Caches können personalisierte Tutor-Antworten enthalten.

Beim Live-Billing müssen `STRIPE_PRICE_IDS` beziehungsweise `REVENUECAT_APP_IDS`, `REVENUECAT_PRODUCT_IDS` und `REVENUECAT_ENTITLEMENT_IDS` zu den tatsächlich verwendeten Learni-Produkten passen. Der Produktionsmodus erwartet Live-Ereignisse, ein Firebase-Entwicklungssetup erwartet Sandbox-Ereignisse. Stripe-Kundenbezüge für neue Konten stammen aus vom Betreiber gesetzten Metadaten. Ein bestehender Kundenbezug hat Vorrang. Die [offenen Szenarien im Security-Audit](SECURITY_AUDIT.md#offene-punkte-für-den-live-test) gehören zur Billing-Abnahme.

Die Emulatoren verwenden das lokale Projekt `demo-learni`. Für den lokalen Test mit Java 25 die Emulatoren mit `npx -y firebase-tools@15.40.0 emulators:start --only auth,firestore --project demo-learni` starten. Backend mit `APP_ENV=dev`, `FIREBASE_PROJECT_ID=demo-learni`, `FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099`, `FIRESTORE_EMULATOR_HOST=127.0.0.1:8089`, einem lokalen `DATABASE_URL` und `EMAIL_MFA_SECRET` starten. Der integrierte Test ersetzt den Mailversand durch eine Testfunktion und nutzt `LEARNI_TEST_MIGRATION_DSN` sowie `LEARNI_TEST_DATABASE_DSN` für eine leere lokale PostgreSQL-Datenbank mit Namen auf `_test`. In Produktion lehnt die Anwendung den Emulator-Modus ab. [Firebase Auth Emulator](https://firebase.google.com/docs/emulator-suite/connect_auth)

## Bestehende Supabase-Konten und Lernstand übernehmen

Vor der Umschaltung einen Sicherungsstand mit Schreibpause erstellen. Ein leeres, separates Firebase-Ziel und eine migrierte, leere Learni-Serverdatenbank verwenden. Während der Übernahme dürfen im Firebase-Ziel keine neuen Konten entstehen. Für den Transfer die Ziel-Owner-Verbindung als `DATABASE_URL` und die Quell-DB-Verbindung als `LEGACY_SUPABASE_DATABASE_URL` setzen. Das Tool liest aus einer schreibgeschützten Transaktion und prüft UID-, E-Mail- und Provider-Konflikte vor dem Import.

```bash
cd apps/api
uv run python -m learni_api.migrate_supabase --confirm-project <firebase-projekt-id>
uv run python -m learni_api.migrate_supabase --confirm-project <firebase-projekt-id> --apply
```

Der erste Aufruf prüft auch die Ziel-Constraints und rollt die Datenbankänderungen zurück. Der zweite importiert mit unveränderten UIDs, vorhandenen bcrypt-Passwort-Hashes und Google-/Apple-Provider-IDs. Konten ohne Passwort können ein Firebase-Passwort über den Reset-Link setzen. Wenn Apple-Provider-IDs aus einer anderen Services-ID oder Entwicklerteam-Konfiguration stammen, die Zuordnung vor der Übernahme mit Testkonten prüfen. Abweichende Identitätstypen oder verwaiste Referenzen stoppen den Import. [Firebase Admin User Import](https://firebase.google.com/docs/auth/admin/import-users)

Bei einem abgebrochenen Import prüft `--resume` die inzwischen vorhandenen Firebase-Einträge auf UID, E-Mail, Bestätigungsstatus und Provider, bevor fehlende Konten importiert werden. Der Ziel-Datenbestand muss dafür weiterhin leer sein. Bei der eigentlichen Umschaltung werden bisherige Supabase-Sitzungen durch eine erneute Anmeldung ersetzt. Firebase-ID-Tokens und Learni-E-Mail-Code erhalten neue Sitzungen. Die alten Supabase-Dateien im Repository dokumentieren den Quellstand für einen Import.
