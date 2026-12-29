---
title: "ER Document Action Planner"
schema_version: "1.0"
version: "0.1.1"
last_updated: "2026-12-29T14:01:53Z"
tier: 5
ai_usage: "allowed"
status: "draft"
---

# ER Document Action Planner

<img src="frontend/logo.svg" alt="Logo: Dokument und Häkchen mit ER-Kennzeichnung" width="128" />

Lokale, eigenständige Anwendung zur Analyse von Dokumenten und Erstellung eines nachvollziehbaren, chronologischen Handlungsplans.

Die Anwendung ist für unterschiedliche Vorgänge und Dokumentarten ausgelegt und nicht auf eine bestimmte Branche beschränkt.

## Aktueller Stand

- **Version 0.1.0: lokaler Prototyp, keine MVP-Abnahme.** Textimport, Review, Aufgaben, Anhänge, Dokumentlöschung, Kalenderexport und optionale Integrationen sind implementiert; Grenzen und offene Nachweise stehen unten und in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
- **Starten (Python 3.11+):**
  ```bash
  cd backend && python3 -m app.server
  ```
  Standardadresse: `http://127.0.0.1:18420`. Bei belegtem Port wird ein anderer Port gewählt und auf der Konsole ausgegeben. Die ausführbare Datei bzw. die Paketstarter öffnen den tatsächlich verwendeten Port.
- **Zusatzabhängigkeiten:** PDF-Text benötigt `pymupdf`; Scan-OCR benötigt zusätzlich Tesseract mit deutschem Sprachpaket. Gespeicherte Zugangsdaten benötigen `keyring` und einen verfügbaren System-Schlüsselbund; alternativ Umgebungsvariablen nutzen. Installation beispielsweise mit `python3 -m pip install '.[pdf,secrets]'` im Verzeichnis `backend/`.
- **Lokales Testpaket:** `python3 scripts/build_portable_package.py` erstellt ein ZIP unter `dist/`. Ein vorhandenes ZIP wird nicht überschrieben; vorhandene Pakete können älter als der Quellstand sein. Der Workflow [.github/workflows/release-package.yml](.github/workflows/release-package.yml) ist nur manuell auslösbar und veröffentlicht kein Release.
- Der Quellstand ist für die Veröffentlichung vorgesehen. Das ist keine Freigabe für Produktiveinsätze, echte sensible Daten oder KI-Datenübermittlung.

### Schutz und Grenzen

- Für neue Konfigurationen sind externe KI und automatische Fristaufgaben standardmäßig ausgeschaltet. Bestehende Einstellungen werden nicht automatisch verändert. Ergebnisse müssen überprüft werden; Datumsangaben ohne Jahr bleiben offen.
- Beim erneuten Indexieren bleiben bestehende Aussagen und Aufgaben erhalten. Das Löschen einer Aussage oder eines Dokuments entfernt zugehörige Aufgaben und Anhänge. Bereits zuvor verwaiste Daten werden nicht automatisch verändert; Backups, SQLite-WAL und sichere physische Datenvernichtung sind nicht abgedeckt.
- Frühere `secrets.enc`-/`.secret.key`-Dateien werden nicht automatisch gelesen oder gelöscht. Zugangsdaten müssen im System-Schlüsselbund neu eingegeben oder per Umgebungsvariable bereitgestellt werden. Alte Dateien nur nach eigener Prüfung sicher entfernen.
- Paperless liefert hier zusammengeführten OCR-Text ohne nachweisbare Originalseite; die Seitenangabe bleibt deshalb offen. Das Original-PDF bleibt in Paperless. Fehlender OCR-Text wird nicht durch einen Dateinamen ersetzt.
- Kein Zugriffsschutz für Mehrbenutzerbetrieb; Foundry, echte Paperless-Versionen, reale OCR-Qualität, Windows-EXE und vollständige DesignSystem-Konformität sind nicht abgenommen.
- Die Tests enthalten 20 kleine synthetische Textfälle; sie ersetzen weder einen repräsentativen PDF-/OCR-Goldset noch eine Datenschutz- und Sicherheitsabnahme.

## Maßnahmenblöcke und Kontakte

Blöcke der Form „Vereinbarte Maßnahme: … Zu erledigen bis: … TT.MM.JJJJ“ werden lokal
und ohne KI erkannt: Die Maßnahme wird zum Aufgabentitel, das Datum zur Fälligkeit;
Blöcke mit Stand „erledigt“ erzeugen eine Statusmeldung statt einer Frist. Abweichende
Layouts, insbesondere PDFs, deren Textebene die Werte vor den Spaltenüberschriften
ausgibt, werden so nicht erkannt.

Beim Indexieren werden außerdem Kontaktdaten lokal und heuristisch (ausgehend von
Telefon- und E-Mail-Zeilen) in den Tab „Kontakte“ übernommen. Sie sind dort prüf- und
korrigierbar und je Kontakt als vCard (z. B. für Outlook) exportierbar. Ein gelöschter,
automatisch erkannter Kontakt kann beim erneuten Indexieren wieder angelegt werden.
Für dokumentbasierte Kontakte zeigt „Dokumenttext anzeigen“ den erkannten Text im
fixierbaren Overlay. Eine genaue Fundstelle oder Seite pro Kontakt wird nicht gespeichert;
manuelle Änderungen sind nicht automatisch durch den Dokumenttext belegt. Zusammengehörige
Angaben können auf mehrere Kontakte verteilt sein und müssen manuell geprüft werden.

## KI-Fehlerdiagnose

Bei aktiviertem KI-Debuglog (Optionen) enthält `data/ai_debug.log` nach `received`
zusätzlich `validation_passed` oder `validation_failed`. `received` bestätigt nur
den Empfang der Antwort, nicht deren fachliche Gültigkeit. Die Einträge eines
Aufrufs teilen dieselbe `run_id`; `diagnostics_version: 1` kennzeichnet die
erweiterte Diagnose.

Bei Validierungsfehlern enthalten `errors` und `claim_diagnostics` den Claim-Index
(ab 0) und die verletzte Regel.

Steht ein KI-Zitat nicht wörtlich im Dokument, wird der Eintrag als unbelegte
KI-Empfehlung ohne Datum markiert (`unverified_claims` im Log). Ist die KI-Antwort eines
Dokuments insgesamt unbrauchbar, bleiben die Regel-Ergebnisse erhalten, die übrigen
Dokumente werden weiter verarbeitet und die Oberfläche meldet den Fehler.

Allgemeine Ausfüllhinweise ohne Frist oder Einreichungs-/Unterschriftsaufforderung
blendet die Review-Queue standardmäßig aus. Sie bleiben gespeichert und sind über den
Filter „Nur Ausfüllhinweise“ sichtbar.

Eine nicht vorhandene KI-Seitennummer wird korrigiert, wenn das Zitat auf genau einer
Seite steht. Fehlt bei einer Frist das Jahr (oder ist nur ein Kalenderhalbjahr genannt),
zeigt die Review-Queue einen abgeleiteten Vorschlag. Er wird nicht gespeichert und erst
nach Klick auf „Vorschlag übernehmen“ und Bestätigung als Fälligkeit verwendet.

Ein direktes KI-Datum, das im Zitat nicht belegt ist, bricht die Indexierung nicht ab:
Der Datumswert wird verworfen, der Claim bleibt zur Prüfung offen, und die Oberfläche
nennt die Anzahl. Das Log führt diese Fälle unter `discarded_dates` mit:

- `reason: date_mismatch`: gültige Quelldaten erkannt, aber keines passt zum KI-Wert.
- `reason: no_recognized_source_date`: kein unterstütztes vollständiges Datum im Zitat erkannt.
- `source_has_yearless_date`: eine erkannte Datumsangabe im Zitat hat kein Jahr.
- `normalized_date_in_page`: der KI-Wert kommt als erkanntes Datum auf derselben Seite vor,
  aber nicht im Claim-Zitat. Das kann auf ein unvollständiges Zitat oder eine falsche Zuordnung hinweisen.
- `source_numeric_date_shapes`: ausschließlich maskierte Zahlenformate, etwa `dd/dd/dddd`;
  damit werden bisher nicht unterstützte Formate sichtbar.

Dokumenttexte, konkrete Datumswerte, Rohantworten und Zugangsdaten werden nicht
protokolliert. Die Protokollierung verändert keine Validierungsentscheidung und sendet
keine zusätzlichen Daten. Ohne aktiviertes Debuglog werden keine Einträge
geschrieben. Nach einem Update muss die Anwendung mit dem neuen Quellstand bzw.
einem neu erstellten Paket gestartet werden.

## Dokumentation

| Dokument | Inhalt |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Arbeitsregeln, Freigabestatus und Verbote |
| [CHANGELOG.md](CHANGELOG.md) | Änderungsprotokoll |
| [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md) | Fachliche Analyse, Meilensteine und Akzeptanzkriterien |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Kompakte arc42-Zielarchitektur und geplante Verzeichnisstruktur |
| [docs/DATA_MODEL_AND_CONTRACTS.md](docs/DATA_MODEL_AND_CONTRACTS.md) | SQLite-Datenmodell, JSON-Schema `extraction.v1` und Provider-Vertrag |
| [docs/API_SPEC.md](docs/API_SPEC.md) | MVP-REST-API-Endpunkte und Fehlerformat |
| [docs/TEST_DATA_STRATEGY.md](docs/TEST_DATA_STRATEGY.md) | Synthetischer Testkorpus und Goldset-Metriken |
| [docs/adr/](docs/adr/) | Vorgeschlagene Architekturentscheidungen (`ADR-0001` bis `ADR-0005`) |

## Lizenz

Der Projektcode steht unter der [MIT-Lizenz](LICENSE). Die eingebundene
Bibliothek [jsQR 1.4.0](https://github.com/cozmo/jsQR) steht separat unter der
[Apache License 2.0](frontend/vendor/jsQR.LICENSE). Weitere optionale
Abhängigkeiten unterliegen ihren jeweiligen Lizenzen. Insbesondere müssen vor
der Weitergabe von Windows-Binärpaketen die Lizenzen und Pflichten aller
mitgelieferten Komponenten, einschließlich PyMuPDF, gesondert geprüft werden.

## Offene Entscheidungen vor weiterer Freigabe

- [ ] [ADR-0001](docs/adr/ADR-0001-runtime-and-deployment.md): Laufzeitumgebung & Installationsmodell (FastAPI + React/TS/Vite) bestätigen.
- [ ] [ADR-0002](docs/adr/ADR-0002-storage-and-deletion.md): Primäre Datenhaltung (SQLite + lokaler Dateispeicher) bestätigen.
- [ ] [ADR-0003](docs/adr/ADR-0003-ocr-and-ai-providers.md): OCR (lokal Tesseract/OCRmyPDF) & KI-Provider (`none` default, optional Foundry) bestätigen.
- [ ] [ADR-0004](docs/adr/ADR-0004-data-privacy-and-classification.md): Datenschutz-, Aufbewahrungs- und Löschrichtlinie bestätigen.
- [ ] [ADR-0005](docs/adr/ADR-0005-ui-theme-and-design-system.md): Produktname und Start-Theme (Light/Dark + Theme Switcher) festlegen.

## Für Folge-Agenten

Vor jeder Änderung [AGENTS.md](AGENTS.md) lesen und zuerst die in der Planungsphase offen gehaltenen Entscheidungen prüfen.

## Nichtziele der ersten Version

- Keine direkte Microsoft-Graph-/Outlook-Anbindung.
- Keine direkte Microsoft-Planner-Anbindung.
- Keine allgemeine Agenten-Infrastruktur.
- Kein zwingendes Microservice-/Kubernetes-Deployment.
- Keine zusätzliche Vector-/Graphdatenbank ohne nachgewiesenen Bedarf.

