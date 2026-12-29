---
title: "ADR-0004: Datenschutz, Schutzklasse und Aufbewahrung"
schema_version: "1.0"
version: "0.1.1"
last_updated: "2026-12-29T14:01:53Z"
tier: 5
ai_usage: "allowed"
status: "draft"
---

# ADR-0004: Datenschutz, Schutzklasse und Aufbewahrung

## Metadaten

- Entscheidungsstatus: **vorgeschlagen** (Freigabe durch Projektinhaber offen)
- Datum: 2026-12-27
- Verantwortlich: Projektinhaber
- Ersetzt / ersetzt durch: keine

## Kontext und Problem

Dokumente können besonders schutzbedürftige personenbezogene Daten enthalten. Ihr Schutzbedarf ist unabhängig von der Einstufung des Quellrepositories zu bewerten.

## Entscheidung und Begründung (Vorschlag)

1. **Standard-Schutzklasse:** Jeder neue Vorgang (`Case`) startet mit `sensitivity_tier = 2` und `ai_processing_allowed = false`.
2. **Testdatenregel:** Keine echten Personen-, Gesundheits-, Kontakt- oder Adressdaten in Git, Tests, Fixtures oder Prompts.
3. **Logging-Minimierung:** Logs enthalten ausschließlich IDs, Status, Latenzen und Fehlercodes – niemals Dokumentinhalte, Namen, Rohprompts oder Secrets.
4. **Secrets:** Ausschließlich über Umgebungsvariablen oder einen lokalen Secret Store.
5. **Aufbewahrung & Löschung:** Keine stillen Schattenkopien. Harte Löschung über API entfernt Datei, Seitentext, Claims und Ableitungen gemeinsam.
6. **Vor produktivem Foundry-Einsatz:** Vertragliche Prüfung zu Region, Training, Speicherung und Aufbewahrung dokumentieren.

## Konsequenzen

- Höherer initialer Prüfaufwand vor realer Datennutzung, aber klares, sicheres Default-Verhalten.
