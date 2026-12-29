---
title: "ADR-0002: Primäre Datenhaltung und Löschkonzept"
schema_version: "1.0"
version: "0.1.1"
last_updated: "2026-12-29T14:01:53Z"
tier: 5
ai_usage: "allowed"
status: "draft"
---

# ADR-0002: Primäre Datenhaltung und Löschkonzept

## Metadaten

- Entscheidungsstatus: **vorgeschlagen** (Freigabe durch Projektinhaber offen)
- Datum: 2026-12-27
- Verantwortlich: Projektinhaber
- Ersetzt / ersetzt durch: keine

## Kontext und Problem

Metadaten, extrahierte Seitentexte, `DocumentClaim`s, Aufgaben, Konflikte und Prüfprotokolle müssen lokal, transaktional und sauber löschbar gespeichert werden.

## Entscheidungstreiber

1. Kein zusätzlicher Datenbankserver im MVP nötig.
2. Zuverlässige Fremdschlüssel und Löschkaskaden.
3. Einfache Backups und lokale Verschlüsselungsoption.

## Optionen

| Option | Nutzen | Nachteile | Risiken |
| --- | --- | --- | --- |
| A: SQLite + lokaler Dateispeicher | Null Infrastruktur, dateibasiert, ausreichend für Einzelinstallation | Begrenzte Schreibparallelität | Gering bei Einbenutzerbetrieb |
| B: PostgreSQL | Stark bei Mehrbenutzerbetrieb | Zusätzlicher Dienst und Setup | Unnötige Komplexität im MVP |

## Entscheidung und Begründung (Vorschlag)

**Option A**: SQLite (mit `PRAGMA foreign_keys = ON` und WAL-Modus) über SQLAlchemy sowie ein lokaler Dateispeicher für Original-PDFs (referenziert über relative Pfade und SHA-256).

## Konsequenzen

- Eine Löschung (`DELETE /documents/{id}` bzw. `DELETE /cases/{id}`) entfernt sowohl DB-Einträge (per Cascade) als auch die gespeicherte Datei auf der Festplatte.
- Keine Dokumenttexte in Logs oder Debug-Ausgaben.

## Verifikation und Review

Löschtest im MVP: Nach `DELETE` sind weder DB-Zeilen noch Dateien oder abgeleitete Claims/Tasks vorhanden.
