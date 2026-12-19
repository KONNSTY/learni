# Learni Pro für eingeladene Testkonten

Der Pilot nutzt Firebase Auth mit bestätigter E-Mail und Learni-Anmeldecode. Die Lern-API prüft eine befristete Pro-Freigabe in der privaten Firestore-Datenbank. Kontoverwaltung, Export und Löschung bleiben für angemeldete Konten erreichbar. Die Bezahl- und Werbe-Webhooks brauchen im Pilot leere Secrets. Bei aktiven Webhook-Secrets bricht der Pilot beim Start ab.

## Abnahme-Checkliste

| Bereich | Implementierung | Abnahme im Zielsystem |
|---|---|---|
| Login | Firebase-E-Mail und Anmeldecode, SMTP für Bestätigung und Reset | Zustellung, Link öffnen, erneute Anmeldung und Kontolöschung |
| Abo | Je Firebase-UID ein befristeter Firestore-Eintrag | Zwei Konten verwenden. Zugriff vor Freigabe, nach Freigabe und nach Entzug prüfen |
| Credits | SQL-Reservierung vor Providerkosten, Tageswechsel um 00:00 UTC | Limit erreichen, parallele Anfragen prüfen, Konten getrennt abrechnen |
| Tutor | GPT-6 Luna über Azure Responses, Lernplan und kontogebundener RAG-Kontext aus Learni | Je eine gesprochene und getippte Antwort mit Bezug zur Lektion, Tempo und Anbieterkosten messen |
| Deployment | Compose mit getrennter SQL-Owner- und App-Rolle, einzelne Loopback-Bindung | Migration, Rollback, HTTPS, Reverse-Proxy, API-Bereitschaft und Web-Build prüfen |

## Budget und Preisvorschlag

Für den Pilot werden **8 Credits pro UTC-Tag** vorgeschlagen. Ein Credit reserviert **2 EUR-Cent**. Beispielwerte sind `PILOT_CREDIT_RESERVE_CENTS=2`, `PILOT_DAILY_BUDGET_CENTS=16` und `PILOT_GLOBAL_BUDGET_CENTS=160` für bis zu zehn vollständig ausgeschöpfte Tagesbudgets. Ein Dialogturn, Gesprächsstart oder neu erzeugter Erklärungstext nutzt je einen Credit. Mehrkosten, die der Provider intern meldet, können den Tagesdeckel früher erreichen. Bereits begonnene Providerarbeit kann auch bei einem Fehler Kosten verursachen. Der globale Deckel gilt für die in Learni verbuchte API-Nutzung.

Für GPT-6 Luna werden konservativ die EU-Data-Zone-Listenpreise von 0,12 USD Eingabe und 0,60 USD Ausgabe je Million Tokens kalkuliert. Das vorhandene Global-Standard-Deployment ist laut Azure-Liste günstiger und verarbeitet Anfragen global. Bei angenommenen 12.000 Eingabe-Tokens, bis zu 2.268 Ausgabe-Tokens und zwei LLM-Versuchen ergeben sich rund 0,56 USD-Cent. 20 Sekunden Azure-Spracherkennung ergeben bei angesetzten 1,20 USD je Stunde rund 0,67 USD-Cent. Bei 400 Zeichen Azure-Sprachsynthese und angenommenen 15 USD je Million Zeichen kommen bis zu 0,60 USD-Cent dazu. Für weitere Sprachkosten, Schwankungen und Rundung verbleiben im 2-Cent-Budget rund 0,17 Cent bei angenommener USD/EUR-Parität. Vor Freigabe müssen Messwerte aus dem verwendeten Azure-Speech- und Foundry-Tarif diese Reserve bestätigen.

**Preisvorschlag für den späteren Verkauf: 11,99 € brutto monatlich.** Bei 19 % Beispiel-Umsatzsteuer bleiben 10,08 € Nettoerlös. Nach 4,96 € KI-Tagesdeckeln in einem 31-Tage-Monat, 0,60 € angenommenen Zahlungsgebühren und 1,00 € angesetzten Infrastrukturkosten bleiben rund 3,52 € Deckungsbeitrag pro Monat vor Support und Unternehmensteuern. Tatsächliche Steuerpflichten, Zahlungsgebühren und Kosten sind vor Marktstart für den Verkaufsmarkt zu bestätigen. Der Pilot erhebt keine Zahlung.

[Azure-Preismodell für GPT-6](https://azure.microsoft.com/en-us/blog/gpt-6-astra-sol-and-luna-for-production-agents-in-microsoft-foundry/) · [Azure-Speech-Preise](https://azure.microsoft.com/pricing/details/cognitive-services/speech-services/)

## Betrieb

`MANUAL_PRO_PILOT=true` in der Server-Umgebung setzen. Das API-Environment braucht ein GPT-6-Luna-Deployment mit Ressourcen-Endpunkt und serverseitigem Schlüssel, echte STT/TTS-Zugangsdaten, Firebase-Admin-Zugang für das Zielprojekt und ein SMTP-Postfach der Domain `reglerproductions.com`. SMTP verwendet verifiziertes TLS auf 465 oder STARTTLS auf 587. Für die gemeinsame Server-Infrastruktur einen freien Loopback-Port wählen. Die Firebase-HTTP-API und der Web-Build müssen dieselbe Firebase-Projekt-ID verwenden. Die öffentliche Web-Domain für Firebase konfigurieren.

Freigeben oder entziehen aus dem API-Container mit dessen Firebase Admin- und Mail-Umgebung:

```bash
docker compose -p learni-pilot -f compose.yaml -f deploy/pilot/compose.override.yaml exec api python -m learni_api.pilot_subscription grant <firebase-uid> --confirm-project <projekt-id> --days 14
docker compose -p learni-pilot -f compose.yaml -f deploy/pilot/compose.override.yaml exec api python -m learni_api.pilot_subscription revoke <firebase-uid> --confirm-project <projekt-id>
```

Das Werkzeug speichert die Freigabe und verschickt die zugehörige Mitteilung. Exit-Code 2 bedeutet, dass Firestore gespeichert hat und SMTP fehlgeschlagen ist. Bei Zahlungen werden erst nach separater Billing-Abnahme Zahlungsmitteilungen verarbeitet.

Den Web-Build mit öffentlichen Firebase-Webparametern und `EXPO_PUBLIC_API_MODE=http` sowie der öffentlichen HTTPS-API-URL erstellen:

```bash
cd apps/mobile
npm ci
npx expo export --platform web --clear
```

`apps/mobile/dist` hinter dem TLS-Proxy ausliefern. Bei getrennter API-Domain die Web-Origin exakt in `CORS_ORIGINS` eintragen. Die Expo-Clientvariablen sind öffentlich. Firebase-Admin-, SMTP- und Azure-Anmeldedaten gehören in die geschützte API-Umgebung.

### Laufende Pilotinstallation

Der Web-Pilot läuft unter [www.learni-edu.com](https://www.learni-edu.com/) und nutzt das Firebase-Projekt `learni-staging-kr`. `learni-edu.com` liefert denselben Web-Pilot aus, damit bereits gespeicherte Weiterleitungen funktionieren. Die frühere VPS-Adresse leitet auf `www.learni-edu.com` weiter. Das Web-Frontend lässt im Pilot die Anmeldung mit E-Mail und Passwort zu. Auch Konten vor der Freigabe oder nach dem Pro-Entzug können ihr Konto über den Warteschirm löschen. Links zur Bestätigung der E-Mail-Adresse und zum Zurücksetzen des Passworts öffnen den Learni-Handler unter `/konto/aktion`. Firebase prüft die Einmalcodes. Der Code steht im URL-Fragment und der Browser entfernt ihn beim Öffnen. Der Pilot-Web-Build und die API verwenden dafür dieselbe öffentliche Adresse.

Betreiber finden das Compose-Projekt auf dem VPS unter `/opt/learni-pilot` und den Web-Build und den ausgelieferten Git-Stand im jeweiligen Verzeichnis unter `releases/`. Das Projekt betreibt PostgreSQL, Redis, API und Webserver getrennt von den vorhandenen Diensten. Der gemeinsame Caddy-Gateway leitet beide Domainnamen an den Learni-Webcontainer im Docker-Netz `learni-pilot_outbound` weiter. Bei einer Neuerstellung des Gateway-Containers müssen die Learni-Routen aus `/opt/learni-pilot/edge.Caddyfile` in die dann gültige Gateway-Konfiguration übernommen und der Gateway mit diesem Netzwerk verbunden werden. Die Konfiguration vor der Domainumstellung liegt im Release-Verzeichnis.

### Abnahme am 19. Dezember 2026

- Im Zielsystem liefen Registrierung, E-Mail-Bestätigung, Einmalcode, Passwort-Reset und Kontolöschung über Firebase und das vorhandene Domain-Postfach. Die nach dem Reset beobachtete MFA-Sperrfrist von 60 Sekunden ist einkalkuliert.
- Die Lern-API verweigerte den Zugriff vor der manuellen Pro-Freigabe und nach dem Entzug. Die Aktivierungs- und Kündigungsmail erreichten das eigene Testpostfach. Ein direkter Firestore-Clientzugriff mit Testkonto wurde verweigert.
- Chrome prüfte den veröffentlichten Pilot mit einem frischen Firebase-Testkonto. Geprüft wurden die echten Mail-Links für Bestätigung und Passwortwechsel, Anmeldung mit E-Mail-Code, manuelle Freigabe, Onboarding, Tutor-Antwort mit Credit-Abzug, Pro-Entzug und anschließende Kontolöschung. Die beim schnellen Wechsel zur Altersauswahl beobachtete Überschneidung mit dem Laden des Lernstands wurde behoben und nachgetestet.
- Getippter und gesprochener Turn wurden über GPT-6 Luna und Azure Speech verarbeitet. Das Tageskontingent fiel von acht auf sechs Credits. Private Audioantworten waren nur mit der Sitzung abrufbar.
- Ein frisches Testkonto erreichte den Tagesdeckel am veröffentlichten VPS. Sechs parallele Turns wurden angenommen. Von vier weiteren parallelen Turns wurden genau zwei angenommen und zwei mit HTTP 429 abgewiesen. Danach verblieben null Credits. Das Testkonto wurde gelöscht.
- Die Bestätigungsmails haben im Pilot zusätzlich ein gemeinsames Versandlimit über Redis. Der Test des Route-Handlers prüft, dass nach Erreichen des Limits kein weiterer Link erzeugt oder versandt wird.
- Lokal bestanden 213 API- und 48 Mobile-Tests. Der Pilot-Branch löst GitHub Actions inklusive Web-Export mit einer synthetischen Firebase- und API-Konfiguration aus. Der automatisierte Chrome-Workflow mit Firebase-Emulator prüfte Anmeldung, Einmalcode, Freigabe, Studio und Entzug. Ruff, TypeScript, OpenAPI-Verträge und Web-Export waren grün.
- Der Release-Diff enthielt laut Gitleaks keine erkannten Secrets. npm Audit meldete nach der Aktualisierung keine offenen Treffer. Codex Security Deep Scan konnte wegen der fehlenden verwalteten Dateisystem-Berechtigung keine Worker starten.
- Semgrep mit dem OWASP-Regelsatz meldete den FFmpeg-Aufruf. Die manuelle Prüfung stufte ihn als Fehlalarm für Shell-Injection ein. Der ausführbare Pfad stammt aus der Serverkonfiguration, das Format aus einer festen Liste und die Audiodaten werden dem Decoder über stdin übergeben.
- Die Abnahme umfasst den Einladungs-Pilot per Web. Die separate Abnahme mit echten Zahlungen steht aus.
