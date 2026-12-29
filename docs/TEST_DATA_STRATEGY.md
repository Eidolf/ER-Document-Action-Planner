---
title: "Testdaten- und Evaluationsstrategie: ER Document Action Planner"
schema_version: "1.0"
version: "0.1.1"
last_updated: "2026-12-29T14:01:53Z"
tier: 5
ai_usage: "allowed"
status: "draft"
---

# Testdaten- und Evaluationsstrategie

**Stand 28.12.2026:** `backend/tests/test_goldset.py` enthält 20 kleine synthetische Textfälle mit erwarteten Ergebnissen. Diese prüfen die deterministische Textextraktion, sind aber weder 20 vollständige mehrseitige Vorgänge noch ein repräsentativer PDF-/OCR-/KI-Goldset. Präzision und Recall für die angestrebten realitätsnahen Szenarien sind weiterhin nicht gemessen; eine Abnahme ist offen.

## 1. Grundsatz

Es dürfen **keine** echten Personen-, Gesundheits-, Kontakt- oder Adressdaten sowie keine Secrets in Git, Prompts, Fixtures oder Benchmarks verwendet werden.

## 2. Synthetischer Testkorpus (Phase 0)

Zielgröße vor MVP-Abnahme: **mindestens 20 synthetische Fälle** mit insgesamt 20–50 oder mehr deutschen Dokumenten, darunter mehrere Dokumente für Aktualisierungs- und Konflikttests. Damit wird die strengere Fallanzahl aus dem Entwicklungsplan zugrunde gelegt.

Geplante Dokumenttypen:
- Anschreiben / Bescheid mit Frist (eingebetteter Text)
- Gescanntes PDF (für Tesseract/OCRmyPDF-Test)
- Terminbestätigung und anschließende Terminverschiebung (Diff-/Konflikttest)
- Nachforderung fehlender Unterlagen
- Widersprüchliches Dokument (z. B. abweichendes Aktenzeichen oder abweichendes Datum)
- Duplikat-Datei (Hash-Dedup-Test)
- Schlecht lesbare / unvollständige Seite (Review-Queue-Test)

## 3. Verzeichnisstruktur für Testdaten

```text
tests/synthetic_corpus/
  cases/
    case_01_example/
      01_bescheid.pdf
      01_bescheid.gold.json
      02_termin_verschiebung.pdf
      02_termin_verschiebung.gold.json
  README.md   # Hinweis auf 100 % synthetische Daten
```

## 4. Messbare Erfolgsmetriken (Goldset-Evaluation)

| Metrik | Ziel | Beschreibung |
| --- | --- | --- |
| Deadline Precision / Recall | Messwert vor Go-Live festlegen | Anteil korrekt erkannter Fristen und fehlender Fristen |
| Citation Coverage | 100 % | Jede gespeicherte `direct`-Aussage besitzt `document_id` + `page_number` |
| Halluzinierte Fristen | 0 | Keine Frist ohne Beleg im Quelltext |
| Dedup-Rate | 100 % | Mehrfachimport derselben Datei erzeugt keine neuen Tasks |
| Contradiction Recall | Messwert auf synthetischen Paaren | Erkannte Widersprüche bei absichtlich eingefügten Konflikten |
