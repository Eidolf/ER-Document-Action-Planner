---
title: "ADR-0001: Laufzeitumgebung und Installationsmodell"
schema_version: "1.0"
version: "0.1.1"
last_updated: "2026-12-29T14:01:53Z"
tier: 5
ai_usage: "allowed"
status: "draft"
---

# ADR-0001: Laufzeitumgebung und Installationsmodell

## Metadaten

- Entscheidungsstatus: **vorgeschlagen** (Freigabe durch Projektinhaber offen)
- Datum: 2026-12-27
- Verantwortlich: Projektinhaber
- Beteiligte Rollen: Architektur, Entwicklung, Betrieb
- Ersetzt / ersetzt durch: keine

## Kontext und Problem

Der MVP soll lokal, eigenständig, wartbar und ohne unnötige Infrastruktur (kein Kubernetes, keine Microservices, keine Message Queue ohne nachgewiesenen Bedarf) laufen. Der erste Anwendungsfall ist ein einzelner Arbeitsplatz bzw. eine kleine lokale Installation.

## Entscheidungstreiber

1. Geringe Betriebs- und Wartungskomplexität.
2. Kompatibilität mit bestehenden ER-Mustern (Python/FastAPI, React/TypeScript/Vite).
3. Offline-Nutzbarkeit für lokale Dokumentenverarbeitung.
4. Klare Trennung zwischen Frontend, Backend und austauschbaren Adaptern.

## Optionen

| Option | Nutzen | Nachteile | Risiken |
| --- | --- | --- | --- |
| A: Modularer Monolith (FastAPI + React/TypeScript/Vite), lokal ausführbar | Passt zu ER-Mustern, leicht zu testen, erweiterbar | Zwei Prozesse im Dev-Modus (Node/Python) | Gering |
| B: Desktop-App (z. B. Tauri/Electron) | Ein Installer für Endanwender | Höherer Build-/Packaging-Aufwand für Tesseract/Python | Mittel |
| C: Mehrservice-Containerstack | Gute Isolation | Überdimensioniert für MVP | Hoher Wartungsaufwand |

## Entscheidung und Begründung (Vorschlag)

**Option A** wird für den MVP vorgeschlagen: FastAPI-Backend + React/TypeScript/Vite-Frontend als modularer Monolith. Optional kann später eine einfache `docker-compose.yml` ergänzt werden, ohne die Architektur zu ändern.

## Konsequenzen

- Positiv: Schneller Entwicklungsstart, einfache Tests, klare REST-Grenze (`/api/v1`).
- Negativ: Kein native Desktop-Installer im MVP.
- Rückfalloption: FastAPI + statisches Frontend-Bundle in einem Prozess ausliefern.

## Verifikation und Review

Bestätigung durch Projektinhaber vor Implementierungsstart. Review, sobald Mehrbenutzerbetrieb oder Paketierung für Endanwender angefordert wird.
