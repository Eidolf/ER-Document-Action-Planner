---
title: "Technische Analyse und Entwicklungsplan"
schema_version: "1.0"
version: "0.1.1"
last_updated: "2026-12-29T14:01:53Z"
tier: 5
ai_usage: "allowed"
status: "draft"
---

# Technische Analyse und Entwicklungsplan

> **Stand 28.12.2026:** Die folgenden Phasen und Kriterien sind der Plan, kein Abnahmenachweis. Ein lokaler Python-/SQLite-/JavaScript-Prototyp ist vorhanden; siehe [aktuellen Stand](../README.md) und [Architektur](ARCHITECTURE.md). Externe Verarbeitung und Produktivbetrieb sind nicht freigegeben.

## 1. Zusammenfassung des Produktziels

**Historische Ausgangslage der Planung:** Zum Zeitpunkt der ursprünglichen Analyse war noch kein implementierter Quellbestand vorhanden. Die fachlichen Ziele unten gelten weiterhin; der aktuelle Implementierungsstand ist separat dokumentiert.

Die Anwendung soll Dokumente aus mehreren Quellen erfassen, Text und strukturierte Metadaten gewinnen, Informationen einem Vorgang zuordnen und daraus einen prüfbaren, chronologischen Handlungsplan erzeugen.

Der MVP beantwortet mindestens:

- Welche Aufgabe ist als Nächstes fällig?
- Welche Fristen und Termine stehen an?
- Welche Unterlagen werden benötigt?
- Welche Kontakte sind zuständig?
- Welche Aufgaben hängen voneinander ab?
- Welche Punkte sind erledigt oder noch ungeklärt?
- Welche Aussage stammt aus welchem Dokument und an welcher Stelle?

Die Kernmodelle und Tests sollen unterschiedliche Arten von Vorgängen und Dokumenten unterstützen.

**Empfehlung:** Als MVP eine selbst gehostete Einbenutzer-/kleine-Installationslösung mit lokaler Datenhaltung, optionalem Microsoft-Foundry-Provider und expliziter Benutzerprüfung entwickeln.

## 2. Analyse der Anforderungen

### Verbindlicher Funktionsumfang

1. Lokalen PDF- und Verzeichnisimport sowie optionales Directory Watching.
2. Paperless-ngx-Import über API, vorzugsweise mit vorhandenen OCR-/Dokumentmetadaten.
3. PDF ohne Texterkennung mit lokaler OCR verarbeiten.
4. Dokument-, Sender-, Empfänger-, Datum-, Termin-, Frist-, Handlungs- und Referenzdaten extrahieren.
5. Jede relevante Aussage einer Dokumentquelle und möglichst einer Seite/Zeile zuordnen.
6. Direkte Aufgaben, abgeleitete Aufgaben und KI-Empfehlungen getrennt speichern.
7. Neue Dokumente in bestehende Vorgänge einordnen und Aktualisierungen nachvollziehbar anwenden.
8. Aufgaben bestätigen, korrigieren und erledigen.
9. Widersprüche, Unsicherheit und offene Fragen sichtbar machen.
10. ICS-Kalenderdateien exportieren.

### Nichtfunktionen

- Datenschutz, Löschung und Datenminimierung sind MVP-Anforderungen.
- Der Betrieb soll auch mit deaktivierter KI weiter nutzbar sein.
- OCR-/KI-Ausgaben dürfen nie still als Fakten übernommen werden.
- Der Benutzer muss bestätigte oder erledigte Aufgaben ändern können, aber Änderungen müssen begründet und protokollierbar sein.

### Begründung der Kategorien

| Kategorie | Bedeutung | UI-Quelle | Bestätigung |
| --- | --- | --- | --- |
| Direkt dokumentiert | Das Dokument fordert oder bestätigt die Aktion ausdrücklich | Direkte Extraktion | Pflichtprüfung bei Unsicherheit |
| Abgeleitet | Aus mehreren Aussagen fachlich abgeleitet | Deterministische Regel oder KI mit Begründung | Benutzerprüfung empfohlen |
| KI-Empfehlung | Nicht dokumentierte organisatorische Empfehlung | KI-Vorschlag | Immer sichtbar als Empfehlung |

Fristen, Terminzusagen oder rechtliche Anforderungen dürfen ausschließlich aus direkt dokumentierten oder verlässlich extrahierten Aussagen stammen. Fehlende Daten werden als offen markiert.

## 3. Prüfung bestehender ER-Standards

### Verifizierte Befunde

- Die Knowledge-Platform fordert Markdown, ein projektübergreifendes ADR-Verfahren, Tier-Klassifizierung und Security/Privacy by Design.
- Das ER-DesignSystem ist ein theme-neutraler Vertrag. Light/Dark und Theme Switching sind Pflicht; kein Beispieltheme ist vorgegeben.
- Die ER-KnowledgeBase ist privat, standardmäßig Tier 2 und nicht automatisch für KI freigegeben.
- Bestehende Projekte nutzen je nach Werkzeugwahl FastAPI/Python, React/TypeScript/Vite oder Desktoptechnologien. Das ist keine verbindliche gemeinsame Plattformvorgabe.
- Neue Projektartefakte sollen README, AGENTS, CHANGELOG, passende Lizenz und einen knappen arc42-Einstieg enthalten.
- ER-Private darf nicht als KI-Kontext verwendet werden.

### Technische Annahmen

- Für ein lokales Dokumentenportal passen Python/FastAPI und React/TypeScript am besten zu vorhandenen ER-Entwicklungsmustern.
- SQLite kann für den MVP ausreichen, wenn eine Einzelinstallation und begrenzte Schreibparallelität realistisch sind.
- Kein bestehender Standardskriptortrag oder bereits verwendeter OCR-/Foundry-Adapter wurde als verifiziertes Projektmerkmal gefunden.

### Offene Entscheidungen

- Endgültige Repository-Sichtbarkeit und weitere Projektpflege.
- Zentraler Webdienst oder Desktop-/lokaler Monolith.
- Geforderte Mehrbenutzerfunktion.
- Einsatzort und Freigabestatus für Foundry.
- Lizenz und Releaseziele.

## 4. Technische Machbarkeitsbewertung

### Kernarchitektur

**Empfehlung:** Modularer Monolith.

Bausteine:

1. Importadapter für lokale Dateien, Verzeichnisse und Paperless-ngx.
2. Dokumenten-/Seitenspeicher.
3. Textextraktion mit eingebettetem Text bevorzugt vor OCR.
4. OCR-Pipeline mit Queue nur bei Bedarf.
5. Extraktionspipeline mit strukturiertem KI-/Regeloutput.
6. Vorgangs-, Aufgaben-, Termin- und Konfliktmodell.
7. Review-/Bestätigungsworkflow.
8. Adapter für Foundry und spätere lokale oder andere Anbieter.
9. React-Oberfläche.
10. ICS-Generator.

Zusätzliche Services werden erst vorgeschlagen, wenn Warteschlangen, parallele OCR oder Mehrbenutzerbetrieb messbare Anforderungen sind.

### Lokale Verarbeitung

Für PDFs zuerst eingebetteten Text mit PyMuPDF oder vergleichbaren Bibliotheken prüfen. Bei gescannten Seiten Tesseract mit deutschem Sprachmodell einsetzen. Für einen robusteren PDF-Workflow kann OCRmyPDF Tesseract kapseln und durchsuchbare PDFs erzeugen.

Qualitätsprüfung pro Seite: Texterkennungsmessung, Zeichenmenge, Confidence, Seitenbild und manuelle Nachprüfung. Unsichere Seiten werden nicht still als sichere Daten übernommen.

### Paperless-ngx

**Annahme:** Die Paperless-API kann Dokumente, Metadaten und vorhandene OCR-Texte bereitstellen. Die konkrete API-Version, Berechtigung und IDs müssen gegen die reale Instanz geprüft werden.

In der Importpriorität gilt:

1. vorhandene Document-ID, Titel, Tags und Metadaten übernehmen,
2. vorhandenen OCR/Textkorpus verwenden,
3. nur fehlende oder qualitativ schlechte Seiten erneut verarbeiten,
4. Herkunfts-ID und Synchronisationsstatus speichern.

## 5. Bewertung von GPT-4o mini

### Machbarkeit

GPT-4o mini kann strukturiertes Extraktions-/Klassifizierungswerkzeug sein, wenn:

- Dokumenttext in begrenzte, annotierte Abschnitte zerlegt wird,
- JSON-Schema-Ausgaben erzwungen werden,
- Quellenhinweise pro Extraktion zurückgegeben werden,
- Modelloutput gegen Textstellen und Schema geprüft wird,
- Regeln und Plausibilitätsprüfungen vor der Speicherung laufen.

Für Fristentypen, Datumswerte und einfache Klassifikationen sollte GPT-4o mini mit einem kleinen, freigegebenen Testkorpus gemessen werden. Keine generelle Qualität oder Leistungsfähigkeit ist ohne diesen Lauf verifiziert.

### Grenzen

- Lange Vorgangsverläufe überschreiten leicht das Kontextbudget.
- Datums- und Terminsemantik erfordert deterministische Normalisierung.
- Widersprüche werden nicht zuverlässig erkannt, wenn Dokumente isoliert verarbeitet werden.
- Kleine Modelle neigen zu fehlenden Feldern oder belegten, aber falschen Implikationen.
- Anbieterpreise, Kontingente und Kontextgrenzen sind zeitabhängig und müssen in der Foundry-Instanz verifiziert werden.

### Empfehlung

Ein kleiner, austauschbarer Provider-Adapter reicht. Die Abstraktion sollte höchstens Dokument in Prompt-Anfrage, strukturierte Antwort, Token-/Kostenmessung und Fehlerstatus enthalten. Kein Agentenframework.

Mehrstufige Verarbeitung:

1. deterministische Texterkennung und Seitentrennung,
2. kleines Modell klassifiziert Dokumenttyp und extrahiert Statements,
3. deterministische Regeln normalisieren Datum, Frist und Referenz,
4. Cross-Document-Lookup vergleicht bestehende Vorgänge,
5. KI erstellt nur Begründungen und Empfehlungen,
6. Benutzer bestätigt unsichere oder folgenreiche Aussagen.

Komplexere Dokumente können später an ein größeres Modell übergeben werden. Die Routingregel wird über Coverage, Unsicherheitswert und Kostenmessung entschieden.

## 6. Vergleich der OCR-Möglichkeiten

| Option | Vorteile | Nachteile | MVP-Eignung |
| --- | --- | --- | --- |
| Eingebetteter PDF-Text | Schnell, kostenlos, keine OCR-Fehler | Bei Scans nutzlos oder fehlerhaft | Zuerst nutzen |
| Tesseract + deutsche Modelle | Lokal, Open Source, geringe laufende Kosten | Schwankende Qualität bei schlechten Scans | Empfohlen |
| OCRmyPDF | Bietet Texterkennung, Searchable-PDF und Workflows | Zusätzliche Systemabhängigkeit | Sinnvoll als Wrapper |
| Microsoft-/Foundry-OCR | Gute Qualität, Integration möglich | Laufende Kosten, Datenübermittlung | Nur nach Datenschutzprüfung |
| Lokales Vision-Modell | Keine externe Datenübertragung | Ressourcenintensiv, schwieriger Betrieb | Nur für komplexe Seiten als späterer Pfad |

**Empfehlung:** Tesseract/OCRmyPDF lokal als Default. Cloud-OCR optional und nicht für sensible Daten ohne Freigabe.

## 7. Vorschlag für die Systemarchitektur

```text
React/TypeScript UI
        |
        v
FastAPI-Anwendungsmonolith
  - Import
  - Vorgänge
  - Extraktion
  - Aufgaben
  - Review
  - ICS
        |
        +-- SQLite (MVP)
        +-- lokaler Dateispeicher
        +-- optionaler OCR-Worker
        +-- Provider-Adapter
              +-- Microsoft Foundry
              +-- lokales Modell später
              +-- keine KI möglich
```

**Empfehlung:** FastAPI/SQLAlchemy oder bestehendes ER-Python-Muster bei Bedarf. Das React/TypeScript/Vite-Frontend passt zu bestehenden Projekten.

Das konkrete Backend-Framework, Datenbankbibliothek und Deployment werden erst nach einem kleinen Machbarkeitsnachweis entschieden. Keine Agenten-/Queue-/Containerarchitektur vorschreiben, solange die Last dies nicht begründet.

## 8. Datenhaltung

### Empfohlenes Datenmodell

- `Case` / `Matter`: allgemeiner Vorgang, Titel, Kategorie, Status, Schutzklasse.
- `Document`: Dateiname, Hash, Quelle, External-ID, Status, Seitenzahl, Importzeit.
- `DocumentText`: Textversion, Seiten, Extraktionsmethode, Qualität.
- `DocumentClaim`: Aussage, Typ, normierter Wert, Unsicherheit, Dokument-/Seiten-/Textreferenz.
- `Task`: Herkunftskategorie, Titel, Status, Priorität, Datum, Fälligkeit, Begründung.
- `TaskDependency`: Vorgänger/Nachfolger-Beziehung.
- `Contact`: Rolle, Organisation, Name, Adressdaten.
- `Event`: Termin oder Frist.
- `TaskAction`: Statuswechsel, Korrektur und Bestätigung mit Zeitstempel.
- `Contradiction`: konfliktbehaftete Aussagen und betroffene Dokumente.
- `ProviderRun`: Modell, Promptversion, Kosten-/Tokenstatistik, Fehlerstatus, kein Rohprompt mit sensiblen Daten.

### Datenhaltung

SQLite ist für einen lokalen MVP ein realistischer Start. Die Datenbank enthält keine Dokumentinhalte in Logs oder Debugausgaben. Dokumente werden mit Original-ID und Hash gespeichert.

Löschung muss Dokument, extrahierten Text, Claims, Aufgaben und technische Ableitungen gemeinsam und nachvollziehbar entfernen. Papierkorb-/Retentionsregeln werden in einer separaten ADR festgelegt.

## 9. KI-Verarbeitung

### Pflichtprinzipien

- Prompt-Inhalt bleibt Datenverarbeitungsannahme; Dokumenttext wird nicht als Systemanweisung behandelt.
- Prompts und Providerparameter werden versioniert.
- Jede Extraktion enthält Schema-Version, Dokument-ID, Seiten- oder Textbereich, Confidence, Herkunft und Fehlerstatus.
- Deterministische Plausibilitätsprüfungen laufen nach der Modellausgabe.
- Keine stillen Korrekturen von Terminen oder Fristen.
- Neue Dokumente führen einen Diff gegen bestehende Aussagen.

### Dokumentenübergreifende Aktualisierung

Bei jedem Dokumentimport:

1. Duplikathash prüfen.
2. Vorgang durch Referenznummern, Sender/Empfänger, Betroffenen-/Fallkennungen und Textähnlichkeit vorschlagen.
3. Kandidaten sichtbar machen; keine automatische Zuordnung bei unsicherem Ergebnis.
4. Bestehende Aussagen gegen neue Aussagen vergleichen.
5. Verschiebungen, ersetzte Fristen, Erledigungen und Widersprüche als Ereignisse speichern.
6. Bestätigte/erledigte Aufgaben nur mit sichtbarer Begründung und Benutzeraktion verändern.

Eine neue, stärkere Korrelation darf bestätigte Aussagen ergänzen, aber nicht heimlich überschreiben.

## 10. Konzept für die Benutzeroberfläche

**Empfehlung:** Mehrere gekoppelte Ansichten statt einer monolithischen Detailseite.

- **Dashboard:** nächste Aufgaben, überfällige Fristen, Termine, offene Prüfungen.
- **Vorgangsliste:** Status, letzte Aktualisierung, offene Fragen.
- **Vorgangsdetail:** Dokumente, Aufgaben, Chronologie und Kontakte.
- **Aufgabenliste:** Filter nach Status, Priorität, Fälligkeit und Herkunft.
- **Chronologische Zeitleiste:** Dokumente, Termine, Statusänderungen und Änderungen.
- **Kalenderansicht:** optional im MVP, exportierbare Termine klar markieren.
- **Review-Seite:** Extraktionen und Unsicherheiten mit Quellseite prüfen.

Jede relevante Aussage erhält einen Link zum Quelldokument und zur Seite. Hinweise unterscheiden direkte Aussage, Ableitung und Empfehlung.

Light/Dark Mode und Theme Switching werden gemäß ER-DesignSystem umgesetzt. Ein konkretes Theme ist erst nach einer separaten Designentscheidung festzulegen.

## 11. Sicherheits- und Datenschutzbewertung

**Verifizierter Standard:** Dokumente können sensible oder personenbezogene Daten enthalten. Der Schutzbedarf tatsächlicher Daten ist unabhängig vom Quellrepository jeweils gesondert zu prüfen.

MVP-Schutzanforderungen:

- Keine echten Gesundheitsdaten in Tests oder Beispielen.
- Lokale Verschlüsselung prüfen, wenn die gewählte Laufzeit dies unterstützt.
- Zugriffsschutz für Web-/Desktopoberfläche.
- Secrets ausschließlich in Environment-/Secret-Store.
- Keine Secrets oder Dokumentinhalte in Logs.
- Datenübertragung an Foundry nur nach dokumentierter Freigabe.
- Datenschutzfolgenabschätzung prüfen, bevor reale Daten an externe Dienste gehen.
- Retention, Export und Löschung dokumentieren.
- Minimal nötige Metadaten und Textfelder speichern.
- Foundry-Vertrag auf Speicherung, Training, Region, Zugriff und Aufbewahrung prüfen.

Lokales Modell/Foundry nur als spätere Option bewerten; lokale Ausführung beseitigt kein DSGVO- oder Datenklassifizierungsrisiko.

## 12. Risiken und offene Entscheidungen

| ID | Thema | Art | Status |
| --- | --- | --- | --- |
| R-01 | Schutzklasse realer Dokumente | Annahme | Vor Datenimport entscheiden |
| R-02 | Foundry-Vertrag, Region und Training/Retention | Offene Prüfung | Vor Produktivbetrieb |
| R-03 | OCR-Qualität bei deutschen Scans | Technische Annahme | Mit realem, synthetischem Korpus messen |
| R-04 | Genauigkeit kleiner KI-Modelle | Technische Annahme | Benchmark durchführen |
| R-05 | Mehrbenutzer-/Mandantenbetrieb | Offene Entscheidung | MVP nicht vorsorglich bauen |
| R-06 | PDF- und Dokumentensicherheit | Offene Prüfung | Malware-/Parser-Risiken vor Import |
| R-07 | Paperless-API-Kompatibilität | Annahme | Gegen reale API-Version testen |
| R-08 | ICS-Zeitzonen und Erinnerungen | Offene Entscheidung | RFC-konformen Export messen |
| R-09 | Lizenzierung von Tesseract und Zusatzpaketen | Prüfung | Vor Distribution |

Vor Implementierung zu entscheiden:

- Einzelinstallation oder Mehrbenutzerbetrieb.
- Lokale, Foundry- oder hybride KI-Verarbeitung.
- SQLite oder bereits vorhandener Datenbankstandard.
- Desktop-/Web-/Containerdeployment.
- Theme und Branding.
- Projektregistrierung und Repository-Sichtbarkeit.
- Aufbewahrung, Löschung und Sicherung.
- Annahme-/Reviewrolle und Zuständigkeiten.

## 13. Vorschlag für den MVP

Der MVP umfasst:

- Lokale PDF- und Verzeichnisimporte.
- Eingebetteten Text zuerst nutzen.
- Tesseract-OCR bei fehlendem Text.
- Optionaler Paperless-ngx-Import mit vorhandenen OCR-Daten.
- GPT-4o mini oder alternativ lokaler/kein KI-Modus hinter austauschbarer Schnittstelle.
- Ein Vorgang mit Dokumenten, Claims, Aufgaben, Kontakten, Terminen und Fristen.
- Benutzerreview für unsichere und zusätzliche KI-Aussagen.
- Aufgabenstatus, Abhängigkeiten und Konfliktanzeige.
- Chronologische Darstellung.
- ICS-Export.
- Sichere lokale Speicherung, Minimaldatenprinzip und dokumentierte Löschung.

Nicht im MVP:

- Microsoft Graph.
- Microsoft Planner.
- Mehrmandanten-/Enterprise-Administration.
- Vollautomatische Erledigung oder Friständerung.
- Agentenframework.
- Vector-/Graphdatenbank.
- Komplexes Directory Watching außerhalb eines nachgewiesenen Bedarfs.

## 14. Entwicklungsphasen und Meilensteine

### Phase 0: Entscheidungen und Testdaten

- Schutzklasse, Laufzeitmodell und Providerfreigabe festlegen.
- 20–50 synthetische deutsche Dokumente erstellen.
- Gold-Extraktionen und Seitenreferenzen manuell erfassen.
- Erfolgsmetriken einfrieren.
- ADRs für Datenhaltung, KI und Deployment vorbereiten.

**Meilenstein:** Freigegebene Testbasis und entschiedenes MVP-Zielbild.

### Phase 1: Technischer Machbarkeitsnachweis

- PDF-Textextraktion.
- Tesseract-OCR.
- Dokument-/Seitenmodell.
- GPT-4o mini mit strukturiertem Schema.
- Vergleich: KI versus deterministische Regeln.
- Provider-Fehler und Unsicherheit prüfen.

**Meilenstein:** Reproduzierbare Extraktion mit dokumentierten Fehlermaßen.

### Phase 2: Vorgänge und Dokumentimport

- Lokaler Datei-/Verzeichnisimport.
- Hash-/Duplikatprüfung.
- Paperless-Adapter.
- Vorgangsmodell und Dokumentzuordnung.
- Persistenz und Löschung.

**Meilenstein:** Mehrere Dokumente werden einem Vorgang zugeordnet und wieder aufgerufen.

### Phase 3: Handlungsplan

- Claims, Aufgaben, Fristen, Termine, Kontakte und Abhängigkeiten.
- Kategorie direkte/abgeleitete/KI-Empfehlung.
- Benutzerreview und Korrektur.
- Begründungen und Quellverweise.

**Meilenstein:** Aus einem anonymisierten Vorgang entsteht ein prüfbarer Plan.

### Phase 4: Aktualisierung und Konflikte

- Neue Dokumente aktualisieren bestehende Vorgänge.
- Verschiebung, Erledigung, Widerspruch und neue Anforderungen erkennen.
- Duplikate vermeiden.
- Bestätigte/erledigte Änderungen protokollieren.

**Meilenstein:** Wiederholte Dokumentimporte verändern den Plan deterministisch und nachvollziehbar.

### Phase 5: Oberfläche und Export

- Dashboard, Vorgänge, Aufgabenliste und Chronologie.
- Review-Ansichten.
- Theme-/Modusumschaltung.
- ICS-Export.

**Meilenstein:** Der MVP ist per Tastatur und in Light/Dark vollständig bedienbar.

### Phase 6: Qualität, Sicherheit und Releasevorbereitung

- Goldset, Adversarialtests und Regressionen.
- Datenschutz-/Sicherheitsprüfung.
- Installations-, Backup- und Löschtests.
- Dokumentation und Lizenzprüfung.
- Keine Freigabe ohne explizite menschliche Abnahme.

**Meilenstein:** Abnahmekriterien erfüllt und Freigabeentscheidung dokumentiert.

## 15. Konkrete Akzeptanzkriterien

### Import und OCR

- Eine PDF mit eingebettetem Text benötigt keine OCR.
- Eine gescannte deutsche Seite wird lokal OCR-verarbeitet und textlich auffindbar.
- Mehrfachimporte derselben Datei werden ohne duplizierte Aufgaben erkannt.
- Paperless-Dokumente übernehmen vorhandenen Text, Metadaten und External-ID.
- Eine fehlende Textqualität führt zu einem sichtbaren Reviewstatus.

### Extraktion

- Jedes extrahierte Feld kann seine Dokument-ID und nach Möglichkeit Seiten-/Textreferenz nennen.
- Der JSON-Output entspricht dem versionierten Schema.
- Ein unbekanntes oder widersprüchliches Feld wird nicht still standardisiert.
- Direkte, abgeleitete und KI-Empfehlungsdaten bleiben im Datenmodell getrennt.
- Keine erfundene Frist wird aus fehlenden Daten erzeugt.

### Handlungsplan

- Jede Aufgabe zeigt Kategorie, Status, Begründung und Quelle.
- Überfällige und bevorstehende Aufgaben sind chronologisch unterscheidbar.
- Abhängigkeiten verhindern keine visuelle Darstellung bei zyklischen Daten.
- Erledigte und bestätigte Aufgaben benötigen eine sichtbare Begründung für Änderungen.
- Widersprüchliche Angaben werden als Konflikt angezeigt.

### Aktualisierung

- Neues Dokument mit gleicher Fall-ID wird vorgeschlagenem vorhandenen Vorgang zugeordnet.
- Duplikat-Import erzeugt keine neuen Aufgaben.
- Terminverschiebung erzeugt kein zusätzliches Ereignis ohne Auflösungs-/Archivierungshistorie.
- Ein erneut bearbeitetes Dokument wird als neue Dokument-/Extraktionsversion gespeichert.

### Oberfläche

- Alle Kernaktionen sind per Tastatur ausführbar.
- Fehler, Leerlauf, Laden und Unsicherheit sind nicht nur durch Farbe unterscheidbar.
- Light/Dark sind für das gewählte Produkttheme verfügbar.
- Quellseiten öffnen sich direkt aus Review-/Aufgabenansicht.

### Sicherheit

- Keine echten Personendaten oder Secrets sind in Test- oder Dokumentationsdateien enthalten.
- Providerübertragung ist für sensible Vorgänge standardmäßig gesperrt.
- Löschung entfernt Dokument, Text, Extraktionen und Ableitungen.
- Providerfehler werden sichtbar gemeldet; keine success-shaped Fallbacks.
- Logs enthalten keine Dokumenttexte, Namen oder Secrets.

### Qualität

- Vor der MVP-Abnahme sind mindestens 20 anonymisierte oder synthetische Fälle mit Goldextraktionen vorhanden.
- Fristen werden mindestens mit Precision/Recall und einem Extraktionsfehlerabgleich gemessen.
- Dokumentzuordnung wird mit einer fehlermarkierten Zuordnungsrate gemessen.
- Widersprüche werden in synthetischen Fällen mindestens nach Recall geprüft.
- Jeder geänderte Extraktions-/Prompt-Pfad führt einen reproduzierbaren Goldset-Test aus.

