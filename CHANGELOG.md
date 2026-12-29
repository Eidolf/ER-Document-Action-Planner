---
title: "Changelog: ER Document Action Planner"
schema_version: "1.0"
version: "0.1.1"
last_updated: "2026-12-29T14:01:53Z"
tier: 5
ai_usage: "allowed"
status: "draft"
---

# Changelog

## 0.1.0

### Maßnahmenblöcke und Kontakte

- Dokumenttext für dokumentbasierte Kontakte im Overlay einsehbar; eine genaue
  Fundstelle wird nicht gespeichert.
- Glas-/Neon-Logo in Anwendung und README ergänzt.
- Maßnahmenblöcke („Vereinbarte Maßnahme … Zu erledigen bis“) werden lokal und ohne KI
  mit Titel und Fälligkeit erkannt.
- Neuer Tab „Kontakte“ mit lokaler Kontakterkennung, Bearbeitung und vCard-Export.

### Indexierung und Review

- Nicht wörtliche KI-Zitate werden als unbelegte KI-Empfehlung markiert statt die
  Antwort zu verwerfen. KI-Fehler stoppen die Indexierung des Vorgangs nicht mehr.
- Allgemeine Ausfüllhinweise (etwa „gut lesbar schreiben“) sind in der Review-Queue
  ausgeblendet und über den Filter „Nur Ausfüllhinweise“ abrufbar.
- Nicht vorhandene KI-Seitennummern werden korrigiert, wenn das Zitat eindeutig auf
  einer Seite steht.
- Die Review-Queue bietet für Fristen ohne Jahr und Halbjahresangaben einen
  gekennzeichneten Datumsvorschlag an. Er wird erst nach Übernahme durch den Nutzer verwendet.

- Unbelegte direkte KI-Datumswerte brechen die Indexierung nicht mehr ab. Sie werden
  verworfen, der Claim bleibt zur Prüfung offen, und die Anzahl wird angezeigt.

### KI-Diagnose

- Optionales Debuglog um korrelierte Validierungsergebnisse, betroffene Claim-Indizes
  und datensparsame Datumsdiagnostik ergänzt; keine Dokumenttexte, Rohantworten
  oder konkreten Datumswerte im Log. Schreibfehler werden explizit gemeldet.

### Datenschutz und Zuverlässigkeit

- Quellenvalidierung erkennt normierte Fristen mit mehreren Quelldaten, ISO-Format und OCR-Leerzeichen, ohne nicht belegte Daten zuzulassen.
- Laufzeitdaten, Secrets und Build-Artefakte von Git ausgeschlossen.
- Quellenprüfung für KI-Ergebnisse, offene Jahreszahlen, idempotente Indexierung, Löschkaskade und Attachment-Upload korrigiert; automatische Aufgaben für neue Konfigurationen standardmäßig deaktiviert.
- PDF-OCR mit lokalem Tesseract verknüpft, fehlgeschlagene Importe wiederholbar gemacht und Paperless-Seitenangaben ohne Beleg offengelassen.
- System-Schlüsselbund statt selbst verwaltetem Secret-Store; alte Secret-Dateien bleiben unverändert und benötigen eine manuelle Migration.
- Systemmodus ergänzt, portable Dokumentation erweitert und automatische GitHub-Releases entfernt. Bestehende Paketartefakte wurden nicht überschrieben.
- Synthetische Regressionstests und ein kleiner Text-Goldset ergänzt; keine Abnahme für reale Daten oder externe Dienste.

### Hinzugefügt

- Initiale Projektstruktur mit [README.md](README.md), [AGENTS.md](AGENTS.md) und [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md).
- Architektureinstieg (arc42-kompakt) in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
- Datenmodell-, Extraktionsschema- und Provider-Adapter-Spezifikation in [docs/DATA_MODEL_AND_CONTRACTS.md](docs/DATA_MODEL_AND_CONTRACTS.md).
- MVP-REST-API-Spezifikation in [docs/API_SPEC.md](docs/API_SPEC.md).
- Strategie für synthetische Testdaten und Goldset-Evaluation in [docs/TEST_DATA_STRATEGY.md](docs/TEST_DATA_STRATEGY.md).
- Vorgeschlagene Architekturentscheidungen (`ADR-0001` bis `ADR-0005`) in `docs/adr/`.
- Phase-1-Backend-Grundgerüst unter `backend/` (SQLite-Schema, `NoneProvider`, Textextraktion, deterministische Extraktion, Import/Dedup/Löschkaskade) inkl. `pytest`-Suite.
- Lauffähiger HTTP-Server (`backend/app/server.py`) mit automatischem `Port + 1`-Fallback (Standard-Port `18420`), `POST /api/v1/shutdown` und `data/`-Pfadauflösung relativ zur `.exe`.
- Persistentes Optionsmenü, System-Schlüsselbund, Ordner-Watcher, Paperless-ngx-Integration, optionaler Foundry-Adapter und lokaler Tesseract-Wrapper.
- Deterministische Extraktion mit deutschen Datumsformaten, offenen Jahreszahlen sowie Prüfung und Kennzeichnung von Herkunft und Unsicherheit.
- Web-Frontend (`frontend/`): Light/Dark Mode & Theme Switcher, verschiebbare nicht-modale Hilfe-Overlays, 10-Punkte-Modellbewertung mit Hover-Detail-Overlay, offline QR-Scanner (`jsQR`), OCR-Hover-/Klick-Vorschau mit markierter Quellzeile, Aufgabendetails mit Notizen und Dateianhängen, Review-Queue mit Sortierung/Filter/Inline-Datum/Massenlöschung sowie `Indexieren`-Button pro Vorgang.
- Portables Testpaket (`scripts/build_portable_package.py`), lokaler Windows-EXE-Build via Docker+Wine (`scripts/build_windows_exe_docker.sh`) und GitHub-Actions-Release-Workflow (`.github/workflows/release-package.yml`).

### Geändert

- [README.md](README.md) um Dokumentenübersicht, Freigabe-Checkliste und Startpfad für die Implementierung ergänzt.

### Behoben

Noch keine bestätigten Einträge.

### Sicherheit

Datenschutzanforderungen und offene Entscheidungen stehen in [docs/adr/ADR-0004-data-privacy-and-classification.md](docs/adr/ADR-0004-data-privacy-and-classification.md). Eine vollständige Sicherheits- oder Datenschutzabnahme liegt nicht vor.
