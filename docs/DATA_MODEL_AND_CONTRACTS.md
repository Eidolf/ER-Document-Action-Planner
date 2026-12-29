---
title: "Datenmodell und Verträge: ER Document Action Planner"
schema_version: "1.0"
version: "0.1.1"
last_updated: "2026-12-29T14:01:53Z"
tier: 5
ai_usage: "allowed"
status: "draft"
---

# Datenmodell und Verträge

> **Stand 28.12.2026:** Dies beschreibt das Zielmodell, nicht durchgängig die vorhandene SQLite-/Python-Implementierung. KI-Ausgaben werden vor Speicherung auf Struktur, Seitenbezug, Textbeleg und datierte direkte Aussagen geprüft; eine fachliche Richtigkeitsgarantie besteht nicht. Zusammengeführter Paperless-OCR-Text hat keine verifizierte Quellseite. Siehe [README](../README.md).

> Maßgebliche Entwurfsbasis für Backend-ORM (SQLAlchemy/SQLite), Pydantic-Schemas und Provider-Adapter. Alle Code-Bezeichner sind auf Englisch.

## 1. Kern-Entitäten (SQLite-Entwurf)

### `Case` (allgemeiner Vorgang)
| Feld | Typ | Beschreibung |
| --- | --- | --- |
| `id` | `TEXT (UUID)` | Primärschlüssel |
| `title` | `TEXT` | Kurztitel des Vorgangs |
| `category` | `TEXT` | Allgemein (z. B. `care`, `insurance`, `legal`, `other`) |
| `status` | `TEXT` | `active` \| `on_hold` \| `closed` \| `archived` |
| `sensitivity_tier` | `INTEGER` | Standard `2`; `1` für besonders schutzbedürftig |
| `ai_processing_allowed` | `INTEGER (bool)` | Standard `0` (Opt-in pro Vorgang erforderlich) |
| `created_at`, `updated_at` | `TEXT (ISO-8601)` | Zeitstempel (UTC) |

### `Document`
| Feld | Typ | Beschreibung |
| --- | --- | --- |
| `id` | `TEXT (UUID)` | Primärschlüssel |
| `case_id` | `TEXT (UUID, NULL)` | Zugeordneter Vorgang (`NULL` bei offener Zuordnung) |
| `filename` | `TEXT` | Ursprünglicher Dateiname |
| `sha256` | `TEXT (UNIQUE)` | Duplikaterkennung |
| `source_type` | `TEXT` | `local_file` \| `local_dir` \| `paperless` |
| `external_id` | `TEXT (NULL)` | z. B. Paperless-Dokument-ID |
| `document_date` | `TEXT (DATE, NULL)` | Erkanntes Dokumentdatum |
| `sender`, `recipient` | `TEXT (NULL)` | Extrahierte Kurzangaben |
| `page_count` | `INTEGER` | Seitenanzahl |
| `status` | `TEXT` | `imported` \| `text_extracted` \| `needs_ocr` \| `ocr_done` \| `extracted` \| `needs_review` \| `failed` |
| `storage_path` | `TEXT` | Relativer Pfad im lokalen Dokumentenspeicher |
| `imported_at` | `TEXT (ISO-8601)` | Importzeitpunkt |

### `DocumentText`
| Feld | Typ | Beschreibung |
| --- | --- | --- |
| `id` | `TEXT (UUID)` | Primärschlüssel |
| `document_id` | `TEXT (FK)` | Cascade delete |
| `version` | `INTEGER` | Versionsnummer bei erneuter Extraktion |
| `page_number` | `INTEGER` | 1-basiert |
| `method` | `TEXT` | `embedded` \| `paperless_ocr` \| `tesseract_ocr` \| `ocrmypdf` |
| `quality_score` | `REAL (NULL)` | 0.0–1.0 (Heuristic / OCR confidence) |
| `needs_review` | `INTEGER (bool)` | `1`, wenn Textqualität unter Schwellwert |
| `text_content` | `TEXT` | Extrahierter Seitentext (nie in Logs ausgeben) |

### `DocumentClaim`
| Feld | Typ | Beschreibung |
| --- | --- | --- |
| `id` | `TEXT (UUID)` | Primärschlüssel |
| `case_id` | `TEXT (FK, NULL)` | Vorgangsbezug |
| `document_id` | `TEXT (FK)` | Quell-Dokument (Cascade delete) |
| `claim_type` | `TEXT` | `deadline` \| `appointment` \| `requirement` \| `contact` \| `reference` \| `fact` \| `status_update` |
| `raw_text` | `TEXT` | Belegstelle / kurzes Zitat |
| `normalized_value` | `TEXT (NULL)` | z. B. ISO-Datum, Aktenzeichen |
| `page_number` | `INTEGER (NULL)` | Quellseite |
| `line_hint` | `TEXT (NULL)` | Zeilen-/Absatzhinweis |
| `confidence` | `REAL (NULL)` | 0.0–1.0 |
| `origin_category` | `TEXT` | `direct` \| `derived` \| `ai_recommendation` |
| `review_status` | `TEXT` | `pending` \| `confirmed` \| `rejected` \| `superseded` |
| `provider_run_id` | `TEXT (FK, NULL)` | Verweis auf Extraktionslauf |

### `Task` & `TaskDependency` & `TaskAction`
- **`Task`:** `id`, `case_id`, `title`, `description`, `origin_category` (`direct` | `derived` | `ai_recommendation`), `status` (`open` | `in_progress` | `waiting` | `done` | `cancelled`), `priority` (`low` | `medium` | `high` | `critical`), `due_date` (`NULL` erlaubt; nie erfinden!), `source_claim_id`, `rationale`, `confirmed_by_user` (`bool`), `created_at`, `updated_at`.
- **`TaskDependency`:** `predecessor_task_id`, `successor_task_id`, `dependency_type` (`blocks` | `related`).
- **`TaskAction`:** `id`, `task_id`, `action_type` (`created` | `confirmed` | `status_changed` | `edited` | `reopened`), `old_value`, `new_value`, `reason` (Pflicht bei Änderungen bestätigter/erledigter Aufgaben), `created_at`.

### `Event`, `Contact`, `Contradiction`, `ProviderRun`
- **`Event`:** `id`, `case_id`, `event_type` (`deadline` | `appointment` | `milestone` | `document_received`), `title`, `starts_at`, `ends_at`, `timezone` (Standard `Europe/Berlin`), `all_day` (`bool`), `source_claim_id`, `export_to_ics` (`bool`), `status` (`active` | `rescheduled` | `cancelled`).
- **`Contact`:** `id`, `case_id`, `role`, `organization`, `name`, `phone`, `fax`, `email`, `address`, `source_claim_id`, `document_id` (Löschkaskade mit dem Quelldokument; leer bei manuell angelegten Kontakten).
- **`Contradiction`:** `id`, `case_id`, `claim_a_id`, `claim_b_id`, `summary`, `status` (`open` | `resolved` | `dismissed`), `resolution_note`.
- **`ProviderRun`:** `id`, `provider_name` (`none` | `foundry` | `local`), `model_name`, `prompt_version`, `schema_version` (`extraction.v1`), `input_tokens`, `output_tokens`, `estimated_cost_usd`, `duration_ms`, `status` (`success` | `error` | `blocked_policy`), `error_message` (bereinigt, ohne Dokumenttext), `created_at`.

## 2. JSON-Schema-Vertrag für KI-Extraktion (`extraction.v1`)

Jeder `ExtractionProvider` gibt exakt dieses validierte Schema zurück:

```json
{
  "schema_version": "extraction.v1",
  "document_summary": {
    "document_type": "letter | invoice | notice | medical_report | form | other",
    "document_date": "YYYY-MM-DD | null",
    "sender": "string | null",
    "recipient": "string | null",
    "reference_numbers": ["string"]
  },
  "claims": [
    {
      "claim_type": "deadline | appointment | requirement | contact | reference | fact | status_update",
      "origin_category": "direct | derived | ai_recommendation",
      "raw_text": "string",
      "normalized_value": "string | null",
      "page_number": 1,
      "confidence": 0.0,
      "rationale": "string | null"
    }
  ],
  "warnings": [
    "string"
  ]
}
```

### Verbindliche Validierungsregeln nach der Modellausgabe
1. `origin_category` darf für `deadline` und `appointment` niemals still von `ai_recommendation` zu `direct` hochgestuft werden.
2. `page_number` muss zwischen `1` und `document.page_count` liegen.
3. Unbekannte Datumsformate werden als `normalized_value: null` gespeichert und erzeugen eine Warnung (`needs_review`).
4. `raw_text` muss (normalisiert) im übergebenen Seitentext vorkommen; andernfalls wird der Claim mit `confidence <= 0.3` und `review_status = pending` markiert, auf `ai_recommendation` herabgestuft, ohne normierten Wert gespeichert und in der Oberfläche als nicht belegt gekennzeichnet.
5. Ein direkt normiertes Datum muss als explizites Jahr-Datum im wörtlichen `raw_text` vorkommen (deutsches Zahlenformat inklusive OCR-Leerzeichen oder ISO-Format); mehrere Daten im Zitat sind zulässig, sofern der normierte Wert einem davon entspricht. Andernfalls wird der Wert vor dem Speichern auf `null` gesetzt; der Claim bleibt `pending`, und die Antwort zählt ihn in `ai_dates_discarded`. Andere Schema- und Quellenfehler lehnen die KI-Antwort des Dokuments ab; die regelbasierten Claims werden trotzdem gespeichert und der Fehler wird mit `ai_status = failed` gemeldet.

## 3. Provider-Adapter-Vertrag (Python-Protokoll)

```python
from typing import Protocol

class ExtractionProvider(Protocol):
    provider_name: str
    model_name: str

    def extract(
        self,
        *,
        document_id: str,
        pages: list[dict[str, object]],
        prompt_version: str,
    ) -> dict[str, object]:
        """Return a validated extraction.v1 payload or raise a typed ProviderError."""
```

- `NoneProvider`: Gibt leere `claims` zurück und loggt `status = "skipped_disabled_ai"`, damit die App rein deterministisch nutzbar bleibt.
- `FoundryProvider`: Prüft vor dem Aufruf `case.ai_processing_allowed == True` und das globale Feature-Flag. Bei Sperre wird `PolicyBlockedError` geworfen (kein stiller Fallback).
