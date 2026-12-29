---
title: "MVP REST-API-Spezifikation: ER Document Action Planner"
schema_version: "1.0"
version: "0.1.1"
last_updated: "2026-12-29T14:01:53Z"
tier: 5
ai_usage: "allowed"
status: "draft"
---

# MVP REST-API-Spezifikation

> **Stand 28.12.2026:** Dies ist die Zielspezifikation, keine vollständige Beschreibung der vorhandenen API. Der Prototyp akzeptiert lokalen Import als JSON mit Text oder Base64 statt Multipart; verschiedene geplante Detail-, Event- und Kontakte-Endpunkte fehlen. Siehe [README](../README.md) und `backend/app/server.py` für den aktuellen Umfang.

Basis-Pfad: `/api/v1` · Format: `application/json` (außer Upload und `.ics`-Download).

## 1. System & Import

| Methode | Pfad | Zweck |
| --- | --- | --- |
| `GET` | `/health` | Laufzeitstatus, DB-Erreichbarkeit, aktiver Provider (`none` \| `foundry`), OCR-Verfügbarkeit |
| `POST` | `/imports/local` | Multipart-Upload einer PDF-Datei (optional `case_id`) |
| `POST` | `/imports/directory` | Scannt einen konfigurierten lokalen Ordner (Hash-Dedup) |
| `POST` | `/imports/paperless` | Importiert Dokumente aus Paperless-ngx anhand IDs oder Tag/Query |

## 2. Vorgänge (`Cases`)

| Methode | Pfad | Zweck |
| --- | --- | --- |
| `GET` | `/cases` | Liste aller Vorgänge (Filter: `status`, `category`) |
| `POST` | `/cases` | Neuen Vorgang anlegen (`ai_processing_allowed` standardmäßig `false`) |
| `GET` | `/cases/{case_id}` | Vorgangsdetail inkl. Zählern (Dokumente, offene Aufgaben, Konflikte) |
| `PATCH` | `/cases/{case_id}` | Status, Titel, `ai_processing_allowed` aktualisieren |
| `GET` | `/cases/{case_id}/timeline` | Chronologische Zeitleiste (Dokumente, Events, TaskActions) |
| `GET` | `/contacts` | Extrahierte und gepflegte Kontakte aller Vorgänge |
| `POST` | `/contacts` | Kontakt manuell anlegen |
| `PATCH` | `/contacts/{contact_id}` | Kontaktfelder korrigieren |
| `DELETE` | `/contacts/{contact_id}` | Kontakt löschen |
| `GET` | `/contacts/{contact_id}/export.vcf` | Kontakt als vCard 2.1 exportieren |
| `DELETE` | `/cases/{case_id}` | Vollständige Löschkaskade (Vorgang, Dokumente, Texte, Claims, Tasks) |

## 3. Dokumente & Review

| Methode | Pfad | Zweck |
| --- | --- | --- |
| `GET` | `/documents` | Dokumentliste (Filter: `case_id`, `status`) |
| `GET` | `/documents/{document_id}` | Metadaten, Seitenanzahl, Textstatus |
| `GET` | `/documents/{document_id}/pages/{page_number}` | Extrahierter Seitentext + Qualitätsscore |
| `POST` | `/documents/{document_id}/assign` | Dokument einem Vorgang zuordnen |
| `POST` | `/documents/{document_id}/extract` | (Neu-)Extraktion starten (`extraction.v1`) |
| `DELETE` | `/documents/{document_id}` | Löscht Datei, `DocumentText`, zugehörige `DocumentClaim`s und abhängige Ableitungen |
| `GET` | `/review/queue` | Offene Claims, unsichere OCR-Seiten und `ai_recommendation`-Einträge |
| `POST` | `/claims/{claim_id}/review` | Claim bestätigen, korrigieren oder ablehnen |

## 4. Aufgaben, Konflikte & Kalender

| Methode | Pfad | Zweck |
| --- | --- | --- |
| `GET` | `/tasks` | Filter: `case_id`, `status`, `origin_category`, `priority`, `due_before` |
| `POST` | `/tasks` | Manuelle Aufgabe anlegen |
| `PATCH` | `/tasks/{task_id}` | Status/Felder ändern (`reason` Pflicht bei bestätigten/erledigten Aufgaben) |
| `POST` | `/tasks/{task_id}/dependencies` | Vorgänger/Nachfolger verknüpfen (Zykluswarnung statt Absturz) |
| `GET` | `/contradictions` | Offene und gelöste Widersprüche |
| `PATCH` | `/contradictions/{id}` | Konflikt als gelöst/verworfen markieren |
| `GET` | `/events` | Termine und Fristen |
| `GET` | `/cases/{case_id}/export.ics` | RFC-5545-konformer Kalenderexport (`text/calendar`) |

## 5. Fehlerformat

Alle Fehler liefern eine einheitliche Struktur ohne Dokumentinhalte oder Stacktraces:

```json
{
  "error": {
    "code": "POLICY_BLOCKED",
    "message": "AI processing is disabled for this case.",
    "details": {}
  }
}
```
