---
title: "Agent instructions: ER Document Action Planner"
schema_version: "1.0"
version: "0.1.1"
last_updated: "2026-12-29T14:01:53Z"
tier: 5
ai_usage: "allowed"
status: "draft"
---

# Agent instructions

## Einstieg

- [README](README.md): Zweck und aktueller Projektstand.
- [Entwicklungsplan](docs/DEVELOPMENT_PLAN.md): maßgebliche fachliche und technische Planung.
- [Knowledge-Platform](https://github.com/Eidolf/Knowledge-Platform): Architektur-, Sicherheits-, Dokumentations- und Agentenstandards.
- [ER-DesignSystem](https://github.com/Eidolf/ER-DesignSystem): verpflichtende UI- und Theme-Vertragsprüfung.

Die ER-KnowledgeBase ist standardmäßig privat und Tier 2. Dieses Projekt darf dort erst nach einer dokumentierten Projektregistrierung und KI-Freigabe aktualisiert werden.

## Freigabestatus

Ein experimenteller Prototyp ist vorhanden. Die Freigabe des Quellstands zur Veröffentlichung ist keine Freigabe für echte sensible Daten, externe KI-Übertragung oder Produktivbetrieb.

Vor einer weitergehenden Produktiv- oder Anbieterfreigabe müssen mindestens entschieden beziehungsweise dokumentiert werden:

1. Laufzeitumgebung und Installationsmodell.
2. Primäre Datenhaltung.
3. Nutzung Microsoft Foundry oder lokale Verarbeitung.
4. Produkt-Theme und Produktname.
5. Datenschutz-, Aufbewahrungs- und Löschrichtlinie.
6. Akzeptierte Modell- und OCR-Anbieter.

## Arbeitsregeln

- Nur freigegebene Quellen verwenden.
- Verifizierte Fakten, Annahmen, Empfehlungen und offene Entscheidungen deutlich trennen.
- Keine Unterlagen, Kontaktdaten, echten Personen, echten Gesundheitsdaten oder Secrets als Testdaten verwenden.
- Keine KI-generierten Fristen oder Verpflichtungen als dokumentierte Tatsachen behandeln.
- Direkte Dokumentinformationen, abgeleitete Aufgaben und KI-Empfehlungen technisch und fachlich trennen.
- Keine Geheimnisse in Git, Prompts, Logs oder Beispieldaten aufnehmen.
- Bei Unsicherheit zu Schutzbedarf restriktiv handeln.
- Bestehende ER-Standards prüfen, statt neue Standards zu erfinden.
- Kleine, wartbare Lösungen bevorzugen. Keine Microservices, zusätzlichen Dienste, Vector-/Graphdatenbanken oder Agentenframeworks ohne begründeten, messbaren Bedarf.
- Änderungen mit den kleinsten relevanten Tests und Dokumentprüfungen verifizieren.
- Code nur auf Englisch benennen, kommentieren und dokumentieren, sofern keine bestehende projektspezifische Regel anders entscheidet.

## Erlaubter Workflow

1. Betroffene Anforderungen und Akzeptanzkriterien aus dem Entwicklungsplan lesen.
2. Bestehenden Architekturstand prüfen.
3. Kleinste zusammenhängende Änderung durchführen.
4. Gezielte Tests ausführen.
5. README, Architektur- und Entscheidungsdokumente aktualisieren.
6. Offene Entscheidungen, Annahmen und Nachweisgrenzen sichtbar lassen.

## Verbote

- Keine Implementierung außerhalb des ausdrücklich beauftragten Rahmens.
- Keine Commits, Pushes, Releases, Hostingänderungen oder Datenübertragungen ohne Auftrag.
- Keine ER-Private-Infrastruktur oder geheimen personenbezogenen Daten als KI-Kontext verwenden.
- Keine stillen Defaults, erfundenen Nachweise oder scheinbar erfolgreichen Ersatzwerte.
- Keine destruktiven Repository- oder Datenoperationen.

