# Learni Sprachstudio

[Bearbeitbarer Figma-Entwurf](https://www.figma.com/design/j6D792GsSxEBJeEmyrjAAQ/Learni-Sprachstudio?node-id=2-2)

Der Tutor leitet die gewählte Lektion mit kurzen Fragen. Nach einer Antwort gibt er konkretes Feedback oder korrigiert einen wichtigen Punkt und stellt die nächste Frage in der Zielsprache. Unter **Kurz erklärt** steht ein Lernhinweis in der App-Sprache. **Erklärung anhören** liest ihn mit der Stimme des Geräts vor.

Das Sprachstudio ist der Web-Einstieg nach der Anmeldung. Die erste Nachricht wird anhand der gewählten Lektion erzeugt. Der Nutzer antwortet per Mikrofon oder über das optionale Textfeld. Die Antwort erscheint in der Lernsprache als Untertitel. Die deutsche oder englische Übersetzung kann eingeblendet werden. Für den Lernfortschritt zählen erkannte Audioantworten im Unterricht. Eine Lektion vergibt nach drei gesprochenen Antworten einmalig 15 XP. Der Abschluss dokumentiert die Übungspraxis. Beobachtete Sprechziele und Übungsschwerpunkte erscheinen zusätzlich im Lernprofil. Die Einstufung bleibt die aus dem bestehenden Learni-Lernstand.

## Lehrplan und Quellen

Die 32 Einstiegslektionen übernehmen die Reihenfolge ausgewählter Quelleinheiten und adaptieren deren Sprechziele für einen Tutor-Dialog. Der Lernpfad nennt Herausgeber und Kurstitel oberhalb der Lektionen. Jede Lektion verlinkt die zugehörige VOA-Lektionsseite oder die Einstiegsseite der Einheit im Original-PDF. Die PDF-Seitenzahl bezieht sich auf die Position im Scan. Die JSON-Dateien unter [curriculum](../content/curriculum) enthalten auch Rechtehinweise und den SHA-256-Wert der verwendeten Quellfassung.

### Kommerzielle Nutzung im RAG

| Sprache und Quelle | Für Learni kommerziell nutzbarer Umfang | Rechte im Original |
| --- | --- | --- |
| Englisch · [VOA Learning English, Let's Learn English Level 1](https://learningenglish.voanews.com/p/5644.html), Einheiten 1–5 | Adaptierte Sprechziele, Alltagswortschatz und Sprechimpulse. Für von VOA selbst produzierte Learning-English-Texte erlaubt VOA ausdrücklich kommerzielle Wiederverwendung mit Nennung von `learningenglish.voanews.com`. Die Quellenangabe steht im Lernpfad. | Drittmaterial fällt aus der VOA-Erlaubnis heraus. Das RAG enthält die ausgewählten Learni-Lerntexte. [VOA-Hinweise zur kommerziellen Nutzung](https://learningenglish.voanews.com/p/6861.html) |
| Spanisch · [FSI Spanish Basic Course, Volume 1](https://www.livelingua.com/fsi/Fsi-SpanishBasicCourse-Volume1-StudentText.pdf), Einheiten 1–6 | Unterrichtsthemen, übliche spanische Wendungen, allgemeiner Wortschatz und selbst formulierte Sprechaufgaben. | Das Vorwort nennt das FSI-Sprachpersonal als Urheber der ursprünglichen Fassung. Die weltweiten Rechte am vollständigen Lehrwerk, an den Dialogen und Aufnahmen sind offen. [Vorwort](https://www.livelingua.com/fsi/Fsi-SpanishBasicCourse-Volume1-StudentText.pdf#page=3) |
| Französisch · [FSI French Basic Course, Revised](https://files.eric.ed.gov/fulltext/ED138118.pdf), Einheiten 1–5 | Grammatikfakten, übliche französische Ausdrücke und eigene Sprechaufgaben zu den ausgewählten Themen. | Das FSI beschreibt die Überarbeitung und frühere Beiträge im Vorwort. Die weltweiten Rechte an Originaldialogen, Übungen und Aufnahmen sind offen. [Vorwort](https://files.eric.ed.gov/fulltext/ED138118.pdf#page=4) |
| Kroatisch · [FSI Serbo-Croatian Basic Course, Volume 1](https://fsi-languages.yojik.eu/languages/oldfsi/languages/serbo-croatian.html), Einheiten 1–6 | Themen und Sprachfakten aus den Quelleinheiten, gängige Ausdrücke im modernen Standardkroatisch und eigene Rollenspielimpulse. | Der Archivbetreiber stuft alte FSI-Kurse als gemeinfrei ein. Eine weltweite Freigabe des Rechteinhabers für Originaltexte und Aufnahmen ist offen. [Hinweise des Yojik-Archivs](https://fsi-languages.yojik.eu/languages/fsi.html) |
| Indonesisch · [DLI Indonesian Basic Course, Volume I](https://files.eric.ed.gov/fulltext/ED057696.pdf), Einheiten 1–5 | Unterrichtsthemen, übliche Wörter und Redemittel in aktueller indonesischer Rechtschreibung, Grammatikfakten und selbst formulierte Sprechbeispiele. | Das Vorwort verweist Anfragen zur Vervielfältigung von Teilen oder des ganzen Lehrwerks an das DLI. Für den Import von Originalpassagen, Dialogen oder Illustrationen ist die Rechteklärung offen. [DLI-Vorwort](https://files.eric.ed.gov/fulltext/ED057696.pdf#page=3) |
| Türkisch · [FSI Turkish Basic Course](https://files.eric.ed.gov/fulltext/ED013451.pdf), Einheiten 1–5 | Übliche Höflichkeitsformeln, Fragen und Sprachmuster des Standardtürkischen sowie eigene kurze Sprechaufgaben. | Die Ausgabe nennt einen Fördervertrag und frühere Beiträge. Die Rechte an sämtlichen Originaldialogen, Übungen und Aufnahmen sind für die Zielmärkte offen. [Original und Vorwort](https://files.eric.ed.gov/fulltext/ED013451.pdf#page=4) |

Für die fünf FSI- und DLI-Pakete stützt sich die Nutzung auf die Art der tatsächlich übernommenen Inhalte. Allgemeine Sprachfakten, gewöhnliche Wendungen und eigene Lerntexte sind die Grundlage. Entscheidend bei einem übernommenen Ausdruck ist seine schöpferische Eigenart. Die Gemeinfreiheit amtlich erstellter US-Regierungswerke in den USA klärt die Nutzung in anderen Märkten und Rechte an einzelnen Drittbeiträgen nicht automatisch. [§ 2 UrhG](https://www.gesetze-im-internet.de/urhg/__2.html) · [EuGH, Infopaq](https://eur-lex.europa.eu/legal-content/en/ALL/?uri=celex%3A62008CJ0005) · [17 U.S.C. §§ 101 und 105](https://www.copyright.gov/title17/92chap1.html) · [ERIC-Rechtehinweise](https://eric.ed.gov/?copyright=)

**Umfang des RAG-Imports.** Der Produktionskatalog enthält die kuratierten Lektionen als JSON. Vollständige Originaltexte, Scans, Transkripte, Originaldialoge, Übungen, Bilder und Tonaufnahmen werden bis zur Klärung der jeweils nötigen Rechte nicht importiert. Für eine spätere Aufnahme geschützter Originalinhalte muss die Berechtigung zur Speicherung, Übergabe an den Modellanbieter und Ausgabe in der kostenpflichtigen App für die vorgesehenen Märkte dokumentiert sein. Ein öffentlicher Download ersetzt diese Berechtigung nicht. [ERIC-Rechtehinweise](https://eric.ed.gov/?copyright=) · [§ 44b UrhG](https://www.gesetze-im-internet.de/urhg/__44b.html)

## Server

Der API-Container kopiert `content/curriculum` beim Build nach `/srv/content/curriculum`. Die API lädt den Katalog einmal beim Start. Bei einer Antwort sucht sie passende Passagen in der gewählten Lektion und sendet Lernziel und Treffer als Kontext an den vorhandenen Foundry-Agenten. Projekt, Agent und Modell-Deployment kommen weiter aus der Foundry-Konfiguration.

Firebase Auth liefert die verifizierte UID. PostgreSQL speichert Lernstand, Übungsschwerpunkte, Fortschritt, Interessen, persönliche Notizen und Credit-Verbrauch je UID. Vor einem Dialogzug sucht FastAPI sprach- und kontogebunden nach relevanten Studio-Notizen und lädt den Fortschritt der aktuellen Lektion. Foundry erhält die ausgewählten Lernfakten und Notiztreffer als Gesprächskontext. Die Responses-API wird mit `store=False` aufgerufen. Datenverarbeitung und Aufbewahrung durch den gewählten Foundry-Anbieter richten sich nach dessen Konfiguration.

Nutze `GET /v1/studio/notes?language=es` für eigene Notizen, `POST /v1/studio/notes` mit `language` und `body` zum Speichern und `DELETE /v1/studio/notes/{note_id}?language=es` zum Löschen. Pro Sprache lassen sich bis zu 80 Notizen à 400 Zeichen speichern. Kontoexport und Löschung erfassen Notizen und Fortschritt. Die Löschung des Tutor-Profils entfernt auch die Notizen der gewählten Sprache.

Für die Installation auf einem Learni-Zielsystem gilt die [Server-Anleitung](FIREBASE_SERVER_DEPLOY.md). Nach dem API-Container-Build und der Migration muss das Ziel `/ready` liefern. Anschließend `GET /v1/studio?language=es` und einen gesprochenen Turn mit einem Testkonto prüfen. Für den manuellen Pro-Pilot gilt das [kostenbasierte Tageskontingent](PILOT.md#budget-und-preisvorschlag). Im regulären Produktionsmodus muss für Gesprächscredits `STUDIO_PAID_DAILY_CREDITS` mit einem freigegebenen Tageskontingent gesetzt sein. Der Wert `0` hält das produktive Gespräch geschlossen. Der Mock-Entwicklungsmodus hat 30 lokale Testcredits pro UTC-Tag. Das Kontingent belastet bei einer akzeptierten Anfrage einen Credit, vor dem Aufruf der Sprachdienste. Preise, Tarifmix, Kauf und Testphase sind offen.

Web-Export

```bash
cd apps/mobile
EXPO_PUBLIC_API_URL=https://api.example.org npx expo export --platform web
```

Die Ausgabe liegt unter `apps/mobile/dist`. Die Web-Origin muss in der API-CORS-Konfiguration und im Firebase-Zielprojekt hinterlegt sein.
