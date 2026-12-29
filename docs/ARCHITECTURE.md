---
title: "Architektur (arc42-kompakt): ER Document Action Planner"
schema_version: "1.0"
version: "0.1.1"
last_updated: "2026-12-29T14:01:53Z"
tier: 5
ai_usage: "allowed"
status: "draft"
---

# Architektur (arc42-kompakt)

## Implementierter Stand (28.12.2026)

Der lokale Prototyp verwendet Python-Standardbibliothek und `http.server`, SQLite sowie statisches HTML/CSS/JavaScript, nicht das nachfolgend vorgeschlagene FastAPI-/React-Zielbild. PDF-Text benötigt PyMuPDF, OCR zusätzlich Tesseract; Zugangsdaten benötigen den System-Schlüsselbund mit Python-`keyring` oder Umgebungsvariablen. Paperless-Text besitzt keine verifizierten Seitenangaben. Externe KI wird nur bei globalem und vorgangsbezogenem Opt-in und expliziter Indexierung oder Extraktion angesprochen. Neue automatische Fristaufgaben sind standardmäßig deaktiviert.

Quellenbezug und Teilvalidierung verhindern nicht alle falschen semantischen Interpretationen. Bereits vorhandene verwaiste Altdaten werden nicht automatisch bereinigt. Löschungen erfassen keine Backups oder garantierte physische Vernichtung. Windows-Paket, echte Anbieter, vollständiger Theme-Vertrag, Zugriffsschutz und repräsentative Qualitätsmessung bleiben offen. Keine Nutzung mit echten sensiblen Daten freigegeben.

> Dieses Dokument beschreibt die **vorgeschlagene** Zielarchitektur für den MVP. Alle offenen Entscheidungen sind als `proposed` in den ADRs unter `docs/adr/` markiert. Code-Identifikatoren und Verzeichnisnamen sind auf Englisch gehalten.

## 1. Einführung und Ziele

Die Anwendung erfasst Dokumente (lokale PDFs, Verzeichnisse, optional Paperless-ngx), gewinnt Text und strukturierte Aussagen (`DocumentClaim`), ordnet diese einem allgemeinen Vorgang (`Case`) zu und erzeugt einen chronologischen, prüfbaren Handlungsplan (`Task`, `Event`, `Contradiction`).

Wichtigste Qualitätsziele:

1. **Nachvollziehbarkeit:** Jede relevante Aussage und Aufgabe verweist auf Dokument-ID, Seite und Textstelle.
2. **Trennung der Herkunft:** Direkte Dokumentaussagen (`direct`), abgeleitete Aufgaben (`derived`) und KI-Empfehlungen (`ai_recommendation`) sind technisch und in der UI strikt getrennt.
3. **Datenschutz & Lokalität:** Betrieb auch ohne externe KI möglich; keine Dokumentinhalte oder Secrets in Logs.
4. **Wartbarkeit:** Modularer Monolith statt verteilter Microservices.

Die optionale KI-Diagnose verbindet Provider-Empfang und nachgelagerte
Schema-/Quellenvalidierung per Aufruf-ID im lokalen JSONL-Debuglog.
Validierungsdetails bestehen nur aus festen Fehlertexten, Indizes, Zählern,
Booleschen Werten und maskierten Datumsformaten; Modell- und Dokumentinhalte
werden nicht übernommen. Ein Schreibfehler wird ohne sensible Fehlerdetails
über den Python-Logger gemeldet und ändert die Extraktionsentscheidung nicht.

## 2. Randbedingungen

- Nutzerdokumente können personenbezogene oder besonders schutzbedürftige Daten enthalten; ihr Schutzbedarf ist unabhängig vom Quellrepository zu bestimmen.
- Es gelten die Freigabegrenzen in [AGENTS.md](../AGENTS.md).
- UI muss den [ER-DesignSystem](https://github.com/Eidolf/ER-DesignSystem)-Vertrag erfüllen (Light/Dark + Theme Switching).

## 3. Kontextabgrenzung

```text
[Benutzer / Browser]
        |
        v
[ER Document Action Planner (Lokal / Self-Hosted)]
   |            |                 |                  |
   v            v                 v                  v
[Lokale PDFs] [Paperless-ngx]  [Tesseract/OCRmyPDF] [Optional: Microsoft Foundry]
(Datei/Ordner) (HTTP API)       (lokaler Prozess)    (nur nach Freigabe)
   |
   v
[ICS-Export (.ics Datei)]
```

## 4. Lösungsstrategie

| Bereich | Empfehlung (MVP) | ADR |
| --- | --- | --- |
| Architekturstil | Modularer Monolith (FastAPI + React/TypeScript/Vite) | [ADR-0001](adr/ADR-0001-runtime-and-deployment.md) |
| Datenhaltung | SQLite + lokaler Dateispeicher für Originale/Artefakte | [ADR-0002](adr/ADR-0002-storage-and-deletion.md) |
| Text & OCR | Eingebetteter PDF-Text (PyMuPDF) vor lokalem Tesseract/OCRmyPDF | [ADR-0003](adr/ADR-0003-ocr-and-ai-providers.md) |
| KI-Integration | Austauschbarer Provider-Adapter (`none`, `foundry`, später `local`) | [ADR-0003](adr/ADR-0003-ocr-and-ai-providers.md) |
| Datenschutz | Schutzbedarf je Vorgang, Datenminimierung, harte Löschkaskade, KI standardmäßig gesperrt für sensible Vorgänge | [ADR-0004](adr/ADR-0004-data-privacy-and-classification.md) |
| UI & Theme | Theme-neutral, Light/Dark Mode + Theme Switcher | [ADR-0005](adr/ADR-0005-ui-theme-and-design-system.md) |

## 5. Bausteinsicht

Geplante Repository-Struktur ab Implementierungsfreigabe:

```text
backend/
  app/
    main.py                 # FastAPI app entrypoint & error handlers
    config.py               # Env-based settings (no secrets in code)
    db/
      database.py           # SQLAlchemy engine & session (SQLite)
      models.py             # ORM models (see DATA_MODEL_AND_CONTRACTS.md)
      migrations/           # Alembic migrations (optional from MVP start)
    schemas/                # Pydantic request/response & extraction v1 schemas
    api/
      cases.py
      documents.py
      tasks.py
      review.py
      events.py
      imports.py
      health.py
    services/
      import_service.py     # Local PDF, directory scan, hash dedup
      paperless_client.py   # Read-only Paperless-ngx API adapter
      text_extraction.py    # Embedded text (PyMuPDF) + quality heuristics
      ocr_service.py        # Tesseract / OCRmyPDF wrapper
      extraction_service.py # Orchestrates rules + optional AI provider
      matching_service.py   # Cross-document case suggestion & diffing
      task_service.py       # Task lifecycle, dependencies, audit log
      ics_export.py         # RFC-compliant .ics generator
      deletion_service.py   # Cascading deletion of doc, text, claims, tasks
    providers/
      base.py               # ExtractionProvider protocol
      none_provider.py      # Disabled-AI fallback (rules only)
      foundry_provider.py   # Microsoft Foundry / GPT-4o mini adapter
  tests/
    unit/
    integration/
    goldset/                # Evaluation harness against synthetic corpus
frontend/
  src/
    api/                    # Typed API client
    theme/                  # ER-DesignSystem theme contract (Light/Dark + switch)
    components/             # Shared UI (source link, provenance badge, review card)
    pages/
      DashboardPage.tsx
      CasesPage.tsx
      CaseDetailPage.tsx
      TasksPage.tsx
      TimelinePage.tsx
      ReviewPage.tsx
      ImportPage.tsx
tests/
  synthetic_corpus/         # 20-50 synthetic German docs + gold JSON (no real data)
docs/
```

## 6. Laufzeitsicht: Dokument-Import & Verarbeitung

1. **Import:** Datei oder Verzeichnis wird eingelesen (oder aus Paperless-ngx abgerufen); SHA-256-Hash prüft auf Duplikate.
2. **Textgewinnung:** Eingebetteter Text wird seitenweise extrahiert. Nur Seiten unterhalb definierter Qualitätsmetriken (Zeichenmenge, Lesbarkeit) gehen an lokale OCR (`Tesseract`/`OCRmyPDF`).
3. **Vorgangszuordnung:** Hash, externe ID, Referenznummern und Sender/Empfänger erzeugen Zuordnungsvorschläge. Bei Unsicherheit erfolgt **keine** automatische Zuordnung.
4. **Extraktion:** Deterministische Regeln erkennen Daten, Aktenzeichen und bekannte Fristmuster. Falls KI für den Vorgang freigegeben und aktiviert ist, erzeugt der `ExtractionProvider` ein versioniertes JSON (`extraction.v1`).
5. **Validierung & Diff:** Schema- und Plausibilitätsprüfungen laufen deterministisch. Neue Aussagen werden gegen bestehende Claims im Vorgang verglichen; Konflikte werden als `Contradiction` gespeichert.
6. **Review:** Unsichere Aussagen, abgeleitete Aufgaben und KI-Empfehlungen landen im Review-Status. Bestätigte oder erledigte Aufgaben werden niemals still überschrieben.

## 7. Querschnittskonzepte

- **Logging:** Strukturiertes JSON-Logging mit Request-/Run-ID, Status und Dauer. **Striktes Verbot:** keine Dokumenttexte, Personennamen, Adressen, Rohprompts oder Secrets in Logs.
- **Fehlerbehandlung:** Explizite Fehlerzustände (`failed`, `needs_review`). Keine stillen Fallbacks oder "erfolgreich"-wirkenden Ersatzwerte.
- **Sicherheit:** Secrets nur über Umgebungsvariablen / Secret Store. PDF-Verarbeitung mit Größen- und Seitenlimits.

## 8. Offene Punkte vor Implementierungsstart

- Endgültige Bestätigung von `ADR-0001` bis `ADR-0005` durch den Projektinhaber.
- Zielumgebung für lokalen Start (direkte Python/Node-Ausführung vs. Docker Compose).
- Konkrete Paperless-ngx-API-Version (falls Import ab Tag 1 benötigt wird).
