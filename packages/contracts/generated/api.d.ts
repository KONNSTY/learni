// AUTO-GENERIERT aus packages/contracts (npm run gen). Nicht von Hand aendern.
export interface paths {
    "/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Liveness */
        get: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["Health"];
                    };
                };
            };
        };
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/ready": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Bereitschaft der API und der Datenbank */
        get: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description bereit */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description vorübergehend nicht verfügbar */
                503: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/config": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Remote Config (Preise, Limits, Feature-Flags) */
        get: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": {
                            [key: string]: unknown;
                        };
                    };
                };
            };
        };
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/languages": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Sprachen inkl. Tier */
        get: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["Language"][];
                    };
                };
            };
        };
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/auth/sync": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Legt Profil/Mitgliedschaft nach Login an (idempotent) */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody: {
                content: {
                    "application/json": components["schemas"]["AuthSyncRequest"];
                };
            };
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["UserState"];
                    };
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/auth/register": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Lokales Konto mit E-Mail+Passwort anlegen (nur Dev) */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody: {
                content: {
                    "application/json": components["schemas"]["RegisterRequest"];
                };
            };
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["AuthTokenResponse"];
                    };
                };
                /** @description E-Mail bereits vergeben */
                409: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/auth/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Mit E-Mail+Passwort anmelden (nur Dev) */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody: {
                content: {
                    "application/json": components["schemas"]["LoginRequest"];
                };
            };
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["AuthTokenResponse"];
                    };
                };
                /** @description Ungueltige Zugangsdaten */
                401: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/auth/email/verify": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Sendet den Firebase-Bestätigungslink über den Domain-Mailserver */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description Versand erfolgreich oder Adresse bereits bestätigt */
                204: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Domain-Mail im Zielsystem nicht konfiguriert */
                404: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Versandlimit erreicht */
                429: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Auth- oder Maildienst nicht verfügbar */
                503: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/auth/password/reset": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Nimmt eine Anfrage zum Zurücksetzen des Firebase-Passworts entgegen */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody: {
                content: {
                    "application/json": {
                        /** Format: email */
                        email: string;
                    };
                };
            };
            responses: {
                /** @description Anfrage angenommen */
                202: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Domain-Mail im Zielsystem nicht konfiguriert */
                404: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Versandlimit erreicht */
                429: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/auth/email-mfa/start": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Sendet einen Challenge-Code an die bestätigte Firebase-E-Mail-Adresse */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description Code gesendet */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["EmailMFAChallenge"];
                    };
                };
                /** @description Ungültiges Firebase-ID-Token */
                401: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description E-Mail nicht bestätigt oder seit der MFA-Bindung geändert */
                403: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Zu viele Versuche */
                429: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Auth- oder Maildienst nicht verfügbar */
                503: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/auth/email-mfa/verify": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Erstellt nach Codeprüfung den Sitzungsnachweis für X-Learni-Session */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody: {
                content: {
                    "application/json": components["schemas"]["EmailMFAVerifyRequest"];
                };
            };
            responses: {
                /** @description Sitzungsnachweis */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["EmailMFASession"];
                    };
                };
                /** @description Ungültiger oder abgelaufener Code */
                401: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description E-Mail nicht bestätigt oder seit der MFA-Bindung geändert */
                403: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Zu viele Versuche */
                429: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Auth- oder Challenge-Speicher nicht verfügbar */
                503: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/profile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Profil lesen */
        get: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["Profile"];
                    };
                };
            };
        };
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Profil/Einstellungen aendern */
        patch: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody: {
                content: {
                    "application/json": components["schemas"]["ProfilePatch"];
                };
            };
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["Profile"];
                    };
                };
            };
        };
        trace?: never;
    };
    "/v1/onboarding": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Onboarding speichern (Level, Ziel, Tagesziel) */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody: {
                content: {
                    "application/json": components["schemas"]["OnboardingRequest"];
                };
            };
            responses: {
                /** @description Lernplan */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["LearningPlan"];
                    };
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/state": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Aktueller Lernstand, Herzen, Streak, Budget */
        get: {
            parameters: {
                query: {
                    language: string;
                };
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["UserState"];
                    };
                };
            };
        };
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/plan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Lernplan */
        get: {
            parameters: {
                query: {
                    language: string;
                };
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["LearningPlan"];
                    };
                };
            };
        };
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/exercises/next": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Orchestrator waehlt naechste Uebung (deterministisch) */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody: {
                content: {
                    "application/json": components["schemas"]["NextExerciseRequest"];
                };
            };
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["NextExerciseResponse"];
                    };
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/exercises/{exercise_id}/answer": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Antwort auswerten */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path: {
                    exercise_id: string;
                };
                cookie?: never;
            };
            requestBody: {
                content: {
                    "application/json": components["schemas"]["AnswerRequest"];
                };
            };
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["AnswerResponse"];
                    };
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/lessons/complete": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Lektion abschliessen (XP, Streak, Tagesziel) */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody: {
                content: {
                    "application/json": components["schemas"]["LessonCompleteRequest"];
                };
            };
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["EventsResponse"];
                    };
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/studio": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Quellengestützter Lehrplan und persönlicher Lernstand */
        get: {
            parameters: {
                query: {
                    language: string;
                };
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description Lernpfad der gewählten Sprache */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["StudioState"];
                    };
                };
                /** @description Unbekannte Sprache oder fehlender Lernpfad */
                404: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/studio/notes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Eigene Studionotizen für eine Sprache abrufen */
        get: {
            parameters: {
                query: {
                    language: string;
                };
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description Neueste Notizen zuerst */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["StudioNote"][];
                    };
                };
                /** @description Unbekannte Sprache */
                404: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        put?: never;
        /** Eigene Studionotiz hinzufügen */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody: {
                content: {
                    "application/json": components["schemas"]["StudioNoteRequest"];
                };
            };
            responses: {
                /** @description Gespeicherte Notiz */
                201: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["StudioNote"];
                    };
                };
                /** @description Unbekannte Sprache */
                404: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Notizlimit der Sprache erreicht */
                409: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Ungültige Eingabe */
                422: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/studio/notes/{note_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Eigene Studionotiz löschen */
        delete: {
            parameters: {
                query: {
                    language: string;
                };
                header?: never;
                path: {
                    note_id: string;
                };
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description Notiz gelöscht */
                204: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Sprache oder Notiz nicht gefunden */
                404: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/studio/turn": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Gespräch mit Learni anhand der ausgewählten Lektion */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody: {
                content: {
                    "application/json": components["schemas"]["StudioTurnRequest"];
                };
            };
            responses: {
                /** @description Sprachantwort, Untertitel und Lernstand */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["StudioReply"];
                    };
                };
                /** @description Es sind keine aktiven Credits verfügbar */
                402: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Für Audio fehlt die Einwilligung */
                403: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Die Lektion gehört nicht zur gewählten Sprache */
                404: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Das Nutzungsbudget ist erreicht */
                429: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/voice/turn": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Ein Sprach-Turn (STT, LLM, TTS). Audio wird nie gespeichert. */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody: {
                content: {
                    "application/json": components["schemas"]["VoiceTurnRequest"];
                };
            };
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["VoiceTurnResponse"];
                    };
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/ads/rewarded": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Lokale Entwicklungsprämie */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["EventsResponse"];
                    };
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/ads/rewarded/intent": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Ticket für serverseitig geprüfte Belohnung erstellen */
        post: {
            parameters: {
                query: {
                    language: string;
                };
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description Verschlüsseltes Ticket für AdMob custom_data */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": {
                            ticket: string;
                        };
                    };
                };
                /** @description Serverseitige Prüfung nicht konfiguriert */
                503: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/ads/rewarded/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Verbuchung für ein eigenes Werbeticket prüfen */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody: {
                content: {
                    "application/json": {
                        ticket: string;
                    };
                };
            };
            responses: {
                /** @description Status der Belohnung */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": {
                            /** @enum {unknown} */
                            status: "pending" | "granted" | "rejected";
                        };
                    };
                };
                /** @description Ticket gehört nicht zum Konto */
                404: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/ads/rewarded/admob": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Signierter AdMob-Callback zur einmaligen Buchung */
        get: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description Callback bestätigt */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Callback ungültig */
                400: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Verifikation vorübergehend nicht verfügbar */
                503: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/explain": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Kurzerklaerung eines Items in der UI-Sprache (gecacht) */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody: {
                content: {
                    "application/json": components["schemas"]["ExplainRequest"];
                };
            };
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["ExplainResponse"];
                    };
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/tutor-profile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** KI-Nutzerprofil einsehen */
        get: {
            parameters: {
                query: {
                    language: string;
                };
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["TutorProfile"];
                    };
                };
            };
        };
        put?: never;
        post?: never;
        /** KI-Nutzerprofil loeschen */
        delete: {
            parameters: {
                query: {
                    language: string;
                };
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description geloescht */
                204: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/export": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Datenexport (DSGVO Art. 20) */
        get: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": {
                            [key: string]: unknown;
                        };
                    };
                };
            };
        };
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/account": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Löscht App-Daten, private Audios und das Firebase-Konto */
        delete: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: {
                content: {
                    "application/json": {
                        token: string;
                        /** @enum {unknown} */
                        token_type: "CODE" | "ACCESS_TOKEN";
                    };
                };
            };
            responses: {
                /** @description gelöscht */
                204: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description erneute Anmeldung oder Apple-Autorisierung erforderlich */
                403: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Löschung vorübergehend nicht verfügbar */
                503: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/analytics/events": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** KPI-Events */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody: {
                content: {
                    "application/json": components["schemas"]["AnalyticsEvent"];
                };
            };
            responses: {
                /** @description angenommen */
                202: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/webhooks/revenuecat": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** RevenueCat-Webhook (Signaturpruefung per Authorization-Header) */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody: {
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description ungueltige Signatur */
                401: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/webhooks/stripe": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Signierter Stripe-Webhooks für Abonnements */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description ungültige Signatur */
                400: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description vorübergehend nicht verfügbar */
                503: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/private-audio/{name}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Personalisierte Tutor-Audiodatei der eigenen UID abrufen */
        get: {
            parameters: {
                query?: never;
                header?: never;
                path: {
                    name: string;
                };
                cookie?: never;
            };
            requestBody?: never;
            responses: {
                /** @description Tutor-Audio */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "audio/mpeg": string;
                        "audio/wav": string;
                    };
                };
                /** @description Anmeldung erforderlich */
                401: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
                /** @description Datei nicht gefunden oder abgelaufen */
                404: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/dev/membership": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** NUR APP_ENV=dev - Mock-Sandbox schaltet Free/Pro */
        post: {
            parameters: {
                query?: never;
                header?: never;
                path?: never;
                cookie?: never;
            };
            requestBody: {
                content: {
                    "application/json": {
                        /** @enum {unknown} */
                        tier: "free" | "pro";
                    };
                };
            };
            responses: {
                /** @description ok */
                200: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content: {
                        "application/json": components["schemas"]["UserState"];
                    };
                };
                /** @description nicht in Produktion */
                404: {
                    headers: {
                        [name: string]: unknown;
                    };
                    content?: never;
                };
            };
        };
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        Health: {
            status: string;
            mock_providers: string[];
            version?: string;
        };
        Language: {
            code: string;
            name: string;
            native_name: string;
            /** @enum {unknown} */
            tier: "A" | "B" | "C";
            /** @description Kuerzel fuer Icon, keine Flagge */
            badge: string;
            region_variants?: string[];
        };
        AuthSyncRequest: {
            native_language?: string;
            /** @enum {unknown} */
            ui_language?: "de" | "en";
            display_name?: string;
            /** @description ISO-Land des Geraets (Geo-Tiering der Kostenlimits) */
            region?: string;
        };
        RegisterRequest: {
            /** Format: email */
            email: string;
            password: string;
        };
        LoginRequest: {
            /** Format: email */
            email: string;
            password: string;
        };
        EmailMFAVerifyRequest: {
            /** Format: uuid */
            challenge_id: string;
            code: string;
        };
        EmailMFAChallenge: {
            /** @constant */
            status: "otp_required";
            /** Format: uuid */
            challenge_id: string;
        };
        EmailMFASession: {
            session_proof: string;
        };
        AuthTokenResponse: {
            token: string;
            user_id: string;
        };
        ProfilePatch: {
            display_name?: string;
            native_language?: string;
            /** @enum {unknown} */
            ui_language?: "de" | "en";
            /** @enum {unknown} */
            age_bracket?: "under_16" | "16_17" | "18_plus";
            settings?: components["schemas"]["Settings"];
            consents?: components["schemas"]["Consents"];
            interests?: components["schemas"]["LearnerInterests"];
        };
        LearnerInterests: {
            hobbies?: string | null;
            favorite_animal?: string | null;
        };
        Settings: {
            avatar_voice?: boolean;
            sfx?: boolean;
            haptics?: boolean;
            show_translation?: boolean;
            auto_vad?: boolean;
        };
        Consents: {
            voice_processing?: boolean;
            personalized_ads?: boolean;
            analytics?: boolean;
        };
        Profile: {
            user_id: string;
            display_name?: string | null;
            native_language: string;
            ui_language: string;
            age_bracket?: string | null;
            avatar?: {
                [key: string]: unknown;
            };
            settings: components["schemas"]["Settings"];
            consents: components["schemas"]["Consents"];
            interests?: components["schemas"]["LearnerInterests"];
        };
        Membership: {
            /** @enum {unknown} */
            tier: "free" | "pro";
            status: string;
            trial?: boolean;
            expires_at?: string | null;
            source?: string;
            regional_tier?: string;
        };
        BudgetState: {
            ai_seconds_used: number;
            ai_seconds_limit: number;
            cost_cents_used: number;
            cost_cents_limit: number;
            limited: boolean;
        };
        UserState: {
            profile: components["schemas"]["Profile"];
            membership: components["schemas"]["Membership"];
            learning: components["schemas"]["LearningState"];
            budget?: components["schemas"]["BudgetState"];
        };
        StudioState: {
            source: {
                title: string;
                publisher: string;
                /** Format: uri */
                url: string;
                rights: string;
                /** Format: uri */
                rights_url: string;
                sha256: string;
            };
            lessons: {
                id: string;
                title: string;
                goal: string;
                reference: string;
                page: number;
                /** Format: uri */
                source_url: string;
                spoken_turns: number;
                completed: boolean;
                objective_demonstrated: boolean;
            }[];
            /** @enum {unknown} */
            level: "A1" | "A2" | "B1" | "B2";
            xp: number;
            hearts: number | null;
            streak_days: number;
            spoken_turns: number;
            practice_focus: ("vocabulary" | "grammar" | "comprehension")[];
            turns_per_lesson: number;
            credits: {
                remaining: number;
                limit: number;
            };
        };
        StudioNote: {
            /** Format: uuid */
            note_id: string;
            body: string;
            /** Format: date-time */
            created_at: string;
        };
        StudioNoteRequest: {
            language: string;
            body: string;
        };
        StudioTurnRequest: {
            language: string;
            lesson_id: string;
            opening?: boolean;
            audio_b64?: string;
            audio_seconds?: number;
            /** @enum {unknown} */
            audio_mime?: "audio/wav" | "audio/mp4" | "audio/mpeg" | "audio/webm" | "audio/ogg";
            text?: string;
            slow?: boolean;
        };
        StudioReply: {
            transcript: string;
            caption: string | null;
            translation: string | null;
            hint: string | null;
            test_mode: boolean;
            audio: {
                text: string;
                audio_url: string | null;
                mock: boolean;
            }[];
            state: components["schemas"]["StudioState"];
        };
        LearningState: {
            language?: string;
            /** @enum {unknown} */
            level?: "A1" | "A2" | "B1" | "B2";
            goal?: string;
            daily_goal_minutes?: number;
            daily_xp?: number;
            daily_xp_target?: number;
            xp?: number;
            streak_days?: number;
            streak_freezes?: number;
            hearts?: number;
            max_hearts?: number | null;
            unlimited_hearts?: boolean;
            trophies?: string[];
            skills?: {
                [key: string]: number;
            };
        };
        OnboardingRequest: {
            language: string;
            /** @enum {unknown} */
            self_level: "none" | "few_words" | "simple_conversations" | "everyday";
            adaptive_answers?: {
                item_id: string;
                correct: boolean;
            }[];
            /** @enum {unknown} */
            goal: "travel" | "work" | "family" | "fun";
            /** @enum {unknown} */
            daily_goal_minutes: 5 | 10 | 15 | 20;
        };
        LearningPlan: {
            language: string;
            level: string;
            weeks_to_next_level: number;
            daily_goal_minutes: number;
            topics: string[];
            /** @constant */
            paywall_trigger: "onboarding_plan";
        };
        NextExerciseRequest: {
            language: string;
            /** @enum {unknown} */
            mode?: "curriculum" | "conversation";
        };
        NextExerciseResponse: {
            exercise: components["schemas"]["exercise.schema"];
            events: components["schemas"]["events.schema"][];
            test_mode?: boolean;
        };
        AnswerRequest: {
            language: string;
            answer: string | string[];
            response_ms?: number;
            pronunciation_score?: number;
        };
        AnswerResponse: {
            events: components["schemas"]["events.schema"][];
        };
        EventsResponse: {
            events: components["schemas"]["events.schema"][];
        };
        LessonCompleteRequest: {
            language: string;
            xp: number;
            mistakes: number;
            minutes: number;
        };
        VoiceTurnRequest: {
            /** @description Lernsprache = STT-Sprach-Hint */
            language: string;
            /** @description PCM/WAV, nur im Speicher verarbeitet, nie persistiert */
            audio_b64?: string;
            audio_seconds?: number;
            /**
             * @default audio/wav
             * @enum {unknown}
             */
            audio_mime: "audio/wav" | "audio/mp4" | "audio/mpeg" | "audio/webm" | "audio/ogg";
            /** @description Fallback ohne Audio */
            text?: string;
            slow?: boolean;
            exercise_id?: string;
        };
        VoiceTurnResponse: {
            transcript: string;
            events: components["schemas"]["events.schema"][];
            latency_ms: {
                [key: string]: number;
            };
            test_mode?: boolean;
        };
        ExplainRequest: {
            language: string;
            item_id: string;
        };
        ExplainResponse: {
            text: string;
            cached: boolean;
            test_mode?: boolean;
            events?: components["schemas"]["events.schema"][];
        };
        TutorProfile: {
            language?: string;
            goals?: string[];
            interests?: string[];
            typical_mistakes?: string[];
            pace?: string;
            preferences?: {
                [key: string]: unknown;
            };
            updated_at?: string;
        };
        AnalyticsEvent: {
            /** @enum {unknown} */
            name: "app_open" | "trial_start" | "trial_converted" | "purchase" | "ad_impression" | "lesson_complete" | "voice_turn" | "error" | "paywall_shown";
            language?: string;
            props?: {
                [key: string]: unknown;
            };
        };
        /**
         * Exercise
         * @description Uebungen sind Daten. Das Frontend rendert sie ueber eine Renderer-Registry pro `type`.
         */
        "exercise.schema": {
            /** @constant */
            schema_version: "1.0.0";
            id: string;
            /** @enum {unknown} */
            type: "multiple_choice" | "matching" | "fill_blank" | "listen_pick" | "speak_repeat" | "word_order" | "roleplay" | "flashcard";
            language: string;
            item_id: string;
            /** @enum {unknown} */
            skill: "listening" | "speaking" | "vocabulary" | "grammar";
            /** @enum {unknown} */
            level?: "A1" | "A2" | "B1" | "B2";
            /** @description true: richtig/falsch entscheidbar, Fehler kosten Herzen. false: nie Herzverlust. */
            decidable: boolean;
            prompt: {
                say: string;
                translation?: string | null;
                audio_url?: string | null;
                hint?: string | null;
            };
            content: {
                options?: string[];
                pairs?: {
                    left: string;
                    right: string;
                }[];
                tokens?: string[];
                sentence_with_blank?: string;
                scenario?: string;
                target_text?: string;
            };
            /** @description Wird NICHT an das Frontend gesendet (Auswertung im Backend). Nur in internen Speichermodellen. */
            expected_answer?: string | unknown[] | null;
            /** @enum {unknown} */
            source?: "curriculum" | "llm" | "mock";
            /** @enum {unknown} */
            pack_status?: "draft" | "reviewed" | "published";
        };
        /**
         * LearniEvent
         * @description Semantische Events Backend -> Frontend. Keine UI-Anweisungen. Aussehen, Klang und Haptik entscheidet das Frontend.
         */
        "events.schema": {
            /** @constant */
            event_version: "1.0.0";
            type: string;
            ts: string;
            payload: Record<string, never>;
        } & ({
            /** @constant */
            type?: "answer.evaluated";
            payload?: {
                exercise_id: string;
                correct: boolean;
                decidable: boolean;
                hearts_lost: number;
                feedback_key: string;
                correct_answer?: string | unknown[] | null;
                pronunciation_score?: number | null;
            };
        } | {
            /** @constant */
            type?: "reward.granted";
            payload?: {
                /** @enum {unknown} */
                kind: "xp" | "heart" | "streak_freeze" | "trophy";
                amount: number;
                reason?: string;
                trophy_id?: string;
            };
        } | {
            /** @constant */
            type?: "hearts.changed";
            payload?: {
                hearts: number;
                max_hearts: number | null;
                unlimited?: boolean;
            };
        } | {
            /** @constant */
            type?: "hearts.empty";
            payload?: {
                /** @constant */
                paywall_trigger?: "hearts_empty";
            };
        } | {
            /** @constant */
            type?: "streak.updated";
            payload?: {
                days: number;
                freeze_used: boolean;
                at_risk?: boolean;
            };
        } | {
            /** @constant */
            type?: "level.up";
            payload?: {
                language: string;
                level: string;
                skill?: string;
            };
        } | {
            /** @constant */
            type?: "daily_goal.reached";
            payload?: {
                xp: number;
            };
        } | {
            /** @constant */
            type?: "lesson.completed";
            payload?: {
                xp_gained: number;
                mistakes: number;
                minutes: number;
            };
        } | {
            /** @constant */
            type?: "avatar.speak";
            payload?: {
                text: string;
                audio_url: string | null;
                visemes: {
                    t_ms: number;
                    viseme: number;
                }[];
                /** @enum {unknown} */
                emotion: "neutral" | "happy" | "encouraging" | "thinking" | "surprised" | "sad" | "celebrate";
                mock?: boolean;
            };
        } | {
            /** @constant */
            type?: "budget.limited";
            payload?: {
                /** @enum {unknown} */
                reason: "ai_minutes" | "cost_cents" | "fair_use";
                /** @constant */
                fallback: "cached_content";
                paywall_trigger?: string | null;
            };
        } | {
            /** @constant */
            type?: "paywall.requested";
            payload?: {
                /** @enum {unknown} */
                trigger: "hearts_empty" | "ai_minutes_exhausted" | "pro_feature" | "streak_at_risk" | "onboarding_plan";
            };
        } | {
            /** @constant */
            type?: "membership.changed";
            payload?: {
                /** @enum {unknown} */
                tier: "free" | "pro";
                status: string;
            };
        });
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export type operations = Record<string, never>;
