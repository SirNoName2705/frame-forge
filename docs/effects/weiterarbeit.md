# Weiterarbeit am [Effektinventar](README.md)

## Stand und Vorgehen

Runde 1 erfasst lokale Pakete, zusätzliche dokumentierte Funktionen und FrameForge-Verarbeitung. Runde 1 lässt AFX, Kamera-Hardware, Crop und GUI-Entwürfe außen vor. Keine Installation oder Laufzeitprüfung. Für die erste Liste reichten die lokalen Dateien. Ab Runde 2 ergänzen die versionspassenden PDF-Handbücher die Header.

Arbeitsteilung mit GPT-6.2 Sol, medium, jeweils neuer Kontext

- Agent ar — AR-Header, Guide-Abgleich und AR-Einzeldateien zu vorhandenen Paketen sowie LipSync und Active Speaker Detection.
- Agent native — eigene Effekte und Mischformen aus dem FrameForge-Code.
- Hauptagent — Paketliste, VFX, Einordnung der neuen 3D-Pose, Versionsvergleich, Übersicht und Linkprüfung.

## Runden 2 und 3 · Linux

Die Einzeldateien sind der Speicherstand. Runde 2 erfasst Bedienwerte und technische Konfiguration, Runde 3 die Schnittstellen und Assets. Unbekannte Angaben bleiben offen. Ein Anwendungsbeispiel belegt keinen SDK-Standardwert.

| Aufgabe | Zuständig |
|---|---|
| Green Screen, Background Blur und beide Relighting-Pakete | vfxmask |
| Transfer, Denoising, Upscale, VSR, TrueHDR und Zwischenbilder | vfxother |
| Gesichtserkennung, Landmarks, Mimik und Blick | face |
| Körpererkennung, beide Pose-Verfahren, Sprechererkennung und LipSync | body |
| FrameForge-Filter und Preset-Abgleich | native23 |
| Unabhängige Quellenstichproben | review |
| Artifact Reduction, Inventar, Querverbindungen und Linkprüfung | Hauptagent |

Die sechs Teilaufgaben laufen jeweils mit GPT-6.2 Sol auf medium und getrenntem Startkontext. Die PDF-Verweise verwenden die gedruckten Seiten und Kapitel der im Inventar genannten Fassungen.

## Prüfstand

Runden 2 und 3 sind für die 23 Inventareinträge bearbeitet. Artifact Reduction ist separat als Zukunftsoption ohne aktuelle API erfasst. Der Stand ist eine Quellenanalyse ohne Laufzeittest.

- Parameterstichprobe — TrueHDR, Video Frame Generation, Background Blur, Face Box Detection und Image Tune. Bei Blur sind SDK-Vorgabe, fehlende Preset-Schlüssel und Erststart getrennt.
- Schnittstellenstichprobe — Relighting, Green Screen, Video Frame Generation, Landmark Detection, neue 3D-Pose und Bokeh. Bei Bokeh ist die 100-ms-Grenze als Alter der letzten Maske präzisiert.
- Strukturprüfung — lokale Linkziele, HTML-Anker, Zeilenbereiche, Tabellenspalten, Verweise auf die Feature-Header und Erreichbarkeit aller Einzeldateien vom Inventar.

Für eine UI-Skizze zuerst [Inventar](README.md) und [Datenfluss](datenfluss.md) lesen. Nur die Einzeldateien der gewünschten Gruppe ergänzen. Unbekannte SDK-Vorgaben nicht als feste Reglerwerte übernehmen.


## Runde 4 · Bedienvorschläge

Jede der 24 Seiten enthält am Ende einen [UI-Vorschlag](bedienkonzept.md). Die Auswahl dient der Planung. Bestehende Anwendung und Presets bleiben unverändert. Ein Abgleich mit `EffectsSettings` deckt alle 26 Felder ab.

- Hauptagent — unveränderte Kopien vor Runde 4, FrameForge-Funktionen, Freistellung, Hintergrund, Licht, Artifact Reduction, Platzbedarf und Querverweise.
- GPT-6.2 Sol, medium, jeweils eigener Kontext — Gesicht und Blick, Körper und Sprecher, technische Bild- und Ausgabeeffekte in drei getrennten Aufgaben.
- GPT-6.3 Astra, separater Startkontext — unabhängiges Brainstorming im Projektordner `agents/work/current/feature-brainstorm/`. Es verwendet den Forschungsstand vor den UI-Vorschlägen.

Die Kopien in `human/ui-v2/` und `agents/work/current/ui-v2/` sind Momentaufnahmen. Die unveränderten relativen Quellpfade beziehen sich auf die Verzeichnistiefe von `docs/effects/`. Für die aktuelle Recherche mit funktionierenden Quelllinks das [Inventar](README.md) verwenden.
