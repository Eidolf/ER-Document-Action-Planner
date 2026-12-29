---
title: "ADR-0003: OCR- und KI-Provider-Strategie"
schema_version: "1.0"
version: "0.1.1"
last_updated: "2026-12-29T14:01:53Z"
tier: 5
ai_usage: "allowed"
status: "draft"
---

# ADR-0003: OCR- und KI-Provider-Strategie

## Metadaten

- Entscheidungsstatus: **vorgeschlagen** (Freigabe durch Projektinhaber offen)
- Datum: 2026-12-27
- Verantwortlich: Projektinhaber
- Ersetzt / ersetzt durch: keine

## Kontext und Problem

Die Anwendung muss PDFs mit und ohne eingebettetem Text verarbeiten, soll aber auch mit deaktivierter KI vollständig nutzbar bleiben. Externe Datenübertragung (z. B. Microsoft Foundry / GPT-4o mini) erfordert explizite Freigabe.

## Entscheidungstreiber

1. Datenschutz und Kostenkontrolle.
2. Austauschbarkeit der Modelle/Anbieter ohne Agentenframework.
3. Nachvollziehbare Qualität auf deutschen Dokumenten.

## Entscheidung und Begründung (Vorschlag)

1. **Textgewinnung:** Eingebetteter PDF-Text (PyMuPDF) hat Vorrang. Paperless-ngx-OCR wird übernommen, falls vorhanden. Nur fehlende oder qualitativ schlechte Seiten gehen an **lokales Tesseract/OCRmyPDF** (deutsches Sprachpaket `deu`).
2. **KI-Provider:** Ein schlankes `ExtractionProvider`-Protokoll (siehe [DATA_MODEL_AND_CONTRACTS.md](../DATA_MODEL_AND_CONTRACTS.md)) unterstützt:
   - `none` (Default, rein deterministische Regeln, keine externe Übertragung)
   - `foundry` (Microsoft Foundry / GPT-4o mini, nur nach Opt-in auf Vorgangs- und Umgebungsebene)
   - später `local` (lokales Modell)

## Konsequenzen

- Providerfehler oder Policy-Sperren erzeugen explizite Fehlerstatus (`error` / `blocked_policy`), keine stillen Fallbacks.
- Cloud-OCR ist im MVP ausgeschlossen.

## Verifikation und Review

Goldset-Evaluation gegen 20–50 synthetische deutsche Dokumente (Phase 0/1).
