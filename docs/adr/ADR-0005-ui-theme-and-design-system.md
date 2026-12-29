---
title: "ADR-0005: Produkt-Theme und ER-DesignSystem-Vertrag"
schema_version: "1.0"
version: "0.1.1"
last_updated: "2026-12-29T14:01:53Z"
tier: 5
ai_usage: "allowed"
status: "draft"
---

# ADR-0005: Produkt-Theme und ER-DesignSystem-Vertrag

## Metadaten

- Entscheidungsstatus: **vorgeschlagen** (Produktname und konkretes Theme offen)
- Datum: 2026-12-27
- Verantwortlich: Projektinhaber
- Ersetzt / ersetzt durch: keine

## Kontext und Problem

Das [ER-DesignSystem](https://github.com/Eidolf/ER-DesignSystem) definiert einen theme-neutralen Vertrag. Kein Beispiel-Theme ist verpflichtend, aber **Theme Switching**, **Light Mode** und **Dark Mode** sind Pflicht.

## Entscheidung und Begründung (Vorschlag)

1. Die UI wird über semantische CSS-Variablen / Design-Tokens aufgebaut, sodass jedes Theme austauschbar bleibt.
2. Für den MVP wird ein neutrales, kontrastreiches Standard-Theme mit Light Mode und Dark Mode sowie Umschalter implementiert.
3. Status, Fehler, Unsicherheit und Herkunftskategorien (`direct`, `derived`, `ai_recommendation`) werden **nie nur durch Farbe**, sondern immer zusätzlich durch Text/Badges/Icons unterschieden.
4. Tastaturbedienbarkeit ist für alle Kernflows Pflicht.

## Offene Punkte

- Endgültiger Produktname.
- Auswahl, ob eines der ER-Beispiel-Themes (z. B. `ER Enterprise`) als Start-Palette adaptiert wird.
