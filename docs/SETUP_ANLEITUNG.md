# Setup-Anleitung: Drittanbieter einbinden

Für erfahrene Entwickler. Reihenfolge: Firebase Auth und Server-PostgreSQL → Microsoft Foundry → Groq → Azure Speech → ElevenLabs → RevenueCat → AdMob/UMP → Apple Developer → Google Sign-In → n8n.
Nach jedem Schritt: `python scripts/smoketest_providers.py --only <provider>` (siehe `docs/KEY_SMOKETEST.md`).

**Grundregeln**
- Serverseitige Secrets stehen **nur** in `apps/api/.env` (lokal) bzw. in den Secrets der Hosting-Plattform. Sie gehören **nie** in `apps/mobile/.env`, nie in `EXPO_PUBLIC_*`, nie ins Repo.
- Der Client ruft KI-Provider **nie direkt** auf, alles läuft über das Backend.
- Für KI-Provider stehen Mocks zur Verfügung. Der Serverstart erfordert eine konfigurierte Kontoschicht und PostgreSQL.

---

## 1. Firebase Authentication und Server-PostgreSQL

Die [Deployment-Anleitung](FIREBASE_SERVER_DEPLOY.md) beschreibt Firebase, lokale Server-Datenhaltung, Auth-Emulator und die Übernahme eines bestehenden Supabase-Bestands.

## 2. Microsoft Foundry Prompt Agent

1. In Microsoft Foundry den Agenten `learni` auswählen. Der Agent bestimmt das verwendete Modell-Deployment.
2. In `apps/api/.env` Projekt-URL, Agentennamen und den Projektschlüssel von der Foundry-Projektstartseite eintragen. Eine konkrete Agentenversion lässt sich beim Projektaufruf optional festlegen.
   ```
   LLM_PROVIDER=foundry
   FOUNDRY_PROJECT_ENDPOINT=https://<resource>.services.ai.azure.com/api/projects/<project>
   FOUNDRY_AGENT_NAME=learni
   FOUNDRY_AGENT_VERSION=
   FOUNDRY_API_KEY=
   FOUNDRY_AGENT_ENDPOINT=
   ```
3. Für Microsoft Entra ID bleibt `FOUNDRY_API_KEY` leer. Mit `FOUNDRY_AGENT_ENDPOINT=https://<resource>.services.ai.azure.com/api/projects/<project>/agents/<agent>/endpoint/protocols/openai` verwendet das Backend den dedizierten Responses-Endpunkt und die in Foundry dafür konfigurierte Version. Bei leerem Agenten-Endpunkt verwendet Entra ID den Projekt-Endpunkt. Lokal über `azd auth login` oder `az login` anmelden. In Azure benötigt die Managed Identity des Backends die Rollen für den gewählten Endpunkt. Für eine benutzerzugewiesene Managed Identity zusätzlich `AZURE_CLIENT_ID` setzen.
4. Mit den Backend-Umgebungsvariablen `python scripts/smoketest_providers.py --only llm` ausführen. Der Test prüft das Antwortschema und meldet Modell, Latenz und geschätzte Kosten. Die Kostenschätzung verwendet `costs.llm_cents_per_1k_tokens` aus `remote_config.json`.

## 3. Groq (STT: Whisper Large v3 Turbo)
1. console.groq.com → API Keys → neuen Key erzeugen.
2. `GROQ_API_KEY=<key>` nur in `apps/api/.env`.
3. Test: `python scripts/smoketest_providers.py --only stt`. Der Sprach-Hint (Lernsprache) wird immer mitgesendet.
4. Fallstricke: Drittlandtransfer (USA) → `docs/LEGAL_TODO.md`. Stille erzeugt Halluzinationen („Thanks for watching“) – der Filter in `voice/pipeline.py` verwirft sie. Preis pro Stunde in `remote_config.json` prüfen **[UNVERIFIZIERT]**.

Im Web- und nativen App-Testmodus spricht die App Mock-TTS-Antworten mit der Gerätestimme (`expo-speech`) aus; dafür ist kein TTS-Key nötig. Für serverseitige Audiodateien kann `TTS_PROVIDER=azure` plus Azure Speech oder `TTS_PROVIDER=piper` plus installierte Piper-Modelle aktiviert werden.

## 4. Azure (TTS + Aussprachebewertung)
1. Azure-Portal → Ressource „Speech“ anlegen, **Region EU** (z. B. `westeurope`).
2. `AZURE_SPEECH_KEY=<key1>`, `AZURE_SPEECH_REGION=westeurope` nur in `apps/api/.env`.
3. Stimmen in `content/voices.json` prüfen (Namen **[UNVERIFIZIERT]**).
4. Test: `python scripts/smoketest_providers.py --only tts,pron --language es`. **Locale-Abdeckung der Aussprachebewertung pro Sprache verifizieren** (Azure deckt nicht jede Locale ab; Lücken → Bewertung wird für die Sprache ausgelassen).
5. Fallstricke: Die REST-API liefert keine Viseme-Zeitstempel. Der Adapter berechnet sie heuristisch (`providers/visemes.py`); echte Zeitstempel gibt das Speech-SDK (`VisemeReceived`) – Erweiterung siehe `docs/DECISIONS.md`. Curriculum-Audio vorab rendern: `python scripts/prerender_audio.py --out ./.audio-cache/cdn`, auf ein CDN laden, `AUDIO_CDN_BASE=https://cdn.example.com` setzen.

## 5. ElevenLabs (optional: STT Scribe, Premium-TTS)
1. elevenlabs.io → API Key. `ELEVENLABS_API_KEY=<key>` nur in `apps/api/.env`.
2. Aktiviert automatisch den Premium-STT für Pro (`ELEVENLABS_STT_MODEL` optional; Standard `scribe_v1`, „Scribe v2“ **[UNVERIFIZIERT]**).
3. Test: `python scripts/smoketest_providers.py --only stt`.

## 6. RevenueCat (Abo, StoreKit 2 / Play Billing)
1. app.revenuecat.com → Projekt → App (iOS) hinzufügen, Bundle-ID `app.learni.mobile` (oder eigene, dann `IOS_BUNDLE_ID` setzen).
2. Produkte in App Store Connect anlegen (Abo-Gruppe „Learni Pro“, monatlich + jährlich, **7 Tage Trial** als Einführungsangebot), in RevenueCat importieren, **Entitlement `pro`** anlegen und Produkte zuordnen, Offering „default“ mit Packages *Monthly* und *Annual*.
3. Öffentlicher SDK-Key (`appl_…`) → `EXPO_PUBLIC_REVENUECAT_IOS_KEY` in `apps/mobile/.env`.
4. Webhook: Integrationen → Webhooks → URL `https://<api-host>/v1/webhooks/revenuecat`, *Authorization header value* = ein langes Zufallsgeheimnis → identisch als `REVENUECAT_WEBHOOK_SECRET` in `apps/api/.env`.
5. **App-User-ID = Firebase-UID** (macht `purchases.init(userId)` automatisch). Anonyme IDs werden im Webhook ignoriert.
6. Test: In RevenueCat „Send test event“ (Antwort `ok`), Sandbox-Kauf mit Sandbox-Tester; Status danach in `/v1/state`.
7. Fallstricke: Ohne Key oder in Expo Go schaltet der **Sandbox-Mock** Free/Pro im Test um (Profil → „Test: → Pro“). RevenueCat braucht einen Dev Build (natives Modul). Ablauf/Kündigung: `EXPIRATION` setzt zurück auf Free, `CANCELLATION` lässt den Zugang bis zum Ablauf.

## 7. AdMob + UMP + ATT
1. admob.google.com → App hinzufügen (iOS), App-ID `ca-app-pub-…~…`; Anzeigenblöcke *Rewarded* und *Interstitial* anlegen.
2. Env (öffentlich): `EXPO_PUBLIC_ADMOB_IOS_APP_ID`, `EXPO_PUBLIC_ADMOB_REWARDED_IOS`, `EXPO_PUBLIC_ADMOB_INTERSTITIAL_IOS` in `apps/mobile/.env`; für den Build zusätzlich `ADMOB_IOS_APP_ID` als EAS-Env (app.config.ts liest sie). Ohne Angabe gelten Googles **Test-IDs**.
3. Consent: AdMob → Datenschutz & Mitteilungen → **EU-Einwilligungsnachricht (UMP/TCF)** erstellen und veröffentlichen. Der Code ruft `AdsConsent.gatherConsent()` und danach `initialize()` auf; ATT-Prompt vorher (nur Erwachsene / unbekanntes Alter nie personalisiert).
4. Mediation: in AdMob Mediation-Gruppen anlegen und Adapter je Netzwerk als Pod/Plugin ergänzen (Vorbereitung; noch keine Netzwerke eingebunden).
5. Test: Im Dev-Build `__DEV__` → Test-Anzeigen. Regeln im Code (`ads/policy.ts`): nie für Pro, nie mitten im Sprechfluss/Lektion, Minderjährige nur nicht-personalisiert. Rewarded ist immer freiwillig.
6. Fallstricke: `app-ads.txt`, SKAdNetwork-Einträge (Google-Plugin-Option `skAdNetworkItems`) vor Release ergänzen; Werbekennzeichnung in Store-Angaben.

## 8. Apple Developer (Sign in with Apple, TestFlight)
1. Apple-Developer-Konto (99 $/Jahr). Identifiers → App-ID `app.learni.mobile` mit Capability **Sign in with Apple**.
2. In Firebase Authentication den Apple-Anbieter für die registrierte iOS-App konfigurieren. Die App tauscht das native Apple-ID-Token mit Nonce gegen eine Firebase-Sitzung.
3. TestFlight: siehe `docs/RELEASE_IOS.md`.
4. Fallstricke: Der native Apple-Login funktioniert nur im Dev Build/auf dem Gerät, nicht in Expo Go mit fremder Bundle-ID. Sign in with Apple ist Pflicht, sobald andere Social-Logins angeboten werden.

## 9. Google Sign-In

Google als Firebase-Anbieter aktivieren, die Geräte-Apps mit Bundle-ID bzw. Package und SHA-Fingerabdrücken registrieren und die OAuth-Client-IDs aus der Deployment-Anleitung setzen. Web verwendet das Firebase-Popup. iOS und Android benötigen einen Development Build oder Release Build.

## 10. n8n

Der [Learni-Workflow](../apps/api/n8n/README.md) verschickt E-Mail-Codes für Passwort-Logins und Transaktionsmails. Bestätigung und Passwort-Reset kommen aus Firebase Auth.

---

## Dev Client statt Expo Go
Expo Go reicht für UI, Mocks, Haptik, Sound und Spracheingabe im Testmodus. Für **Rive, AdMob, RevenueCat** und Apple-Login brauchst du einen Development Build:
```bash
cd apps/mobile
npm install -g eas-cli && eas login
eas build:configure                                  # legt eas.json an
eas build --profile development --platform ios       # Dev Client (Simulator: --profile development-simulator)
npx expo start --dev-client
```
Alternativ lokal mit Xcode: `npx expo prebuild --platform ios && npx expo run:ios --device`.
**Hinweis:** `EXPO_PUBLIC_*` werden beim Bundlen fest eingebettet. Nach Änderung der Werte neu bundlen (`npx expo start --clear` bzw. `npx expo export --clear`), sonst liefert der Metro-Cache alte Werte. EAS-Builds starten sauber.
Backend erreichbar machen: LAN-IP in `EXPO_PUBLIC_API_URL` (Handy und Rechner im selben WLAN, API mit `--host 0.0.0.0`) oder Tunnel (`cloudflared tunnel --url http://localhost:8000`).
