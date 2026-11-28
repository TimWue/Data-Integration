# Dokumentation

Alle Diagramme sind in [Mermaid](https://mermaid.js.org/) geschrieben. GitHub stellt sie
direkt als Grafiken dar, und lokal geht das z. B. mit der VS-Code-Erweiterung
„Markdown Preview Mermaid Support“. Änderungen an den Diagrammen sind einfache
Text-Diffs und werden zusammen mit dem Code versioniert.

| Dokument | Inhalt |
|---|---|
| [Architektur](architektur.md) | Gesamtbild, Schichten des Data Lakes, Code-Module |
| [Ablauf eines Pipeline-Laufs](ablauf.md) | Sequenzdiagramm, inkrementelles Laden, Status eines Laufs |
| [Datenmodell](datenmodell.md) | Ablage im Lake, dbt-Lineage, Tabellen im Warehouse |
| [Betrieb](betrieb.md) | Docker Compose, Scheduler, lokale Entwicklung |
