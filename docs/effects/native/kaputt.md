# Kaputt

Kaputt simuliert das Bild einer gestörten Webcam. Drei Modi erzeugen Unschärfe, Überbelichtung, horizontale Streifen und Rauschen (`artifact_storm`), starke Verpixelung (`heavy_pixelation`) oder ein zeitweise gehaltenes, grob verpixeltes Bild mit gelegentlich verschobenem Bildstreifen (`freeze_glitch`).

## Ein- und Ausgabe

Der Effekt nimmt einen BGR-Frame mit 8 Bit pro Kanal und liefert einen gestörten Frame mit denselben Abmessungen. Zwischen den eingestellten Aktualisierungszeitpunkten gibt er den zuletzt erzeugten Frame erneut aus. Die eingestellte Rate begrenzt das Aktualisieren des Effektbilds. Der Ausgabetakt der Pipeline ist davon unabhängig. Wenn Kaputt aktiv ist und die Intensität oberhalb der Einschaltschwelle liegt, verarbeitet die Effektkette den Eingangsframe direkt mit Kaputt und überspringt ihre übrigen Effekte. Beim Ausschalten leert Kaputt den internen Bildpuffer.

## Parameter

| YAML-Schlüssel unter `effects` | Typ und gültige Werte | Standard | GUI |
| --- | --- | --- | --- |
| `fault_sim_enabled` | Bool, `true` / `false` | `false` | Kaputt ein/aus |
| `fault_sim_mode` | String, `artifact_storm`, `heavy_pixelation` oder `freeze_glitch` | `artifact_storm` | Modusauswahl |
| `fault_sim_intensity` | Float, 0,0–1,0 | 0,85 | Intensitätsregler 0–100, schreibt den Wert geteilt durch 100 |
| `fault_sim_fps_cap` | Float, 1,0–30,0 FPS | 5,0 FPS | Über die Preset-Datei einstellbar |

Fehlende YAML-Schlüssel erhalten die Tabellenwerte. Ein unbekannter Modus fällt auf `artifact_storm` zurück. Das mitgelieferte Preset `Kaputt` schaltet die Simulation mit `artifact_storm`, Intensität 0,88 und 4,0 FPS ein. Der interne Standardwert beim direkten Aufruf von `FaultSimEffect.apply()` beträgt ebenfalls 4,0 FPS. Die Effektkette übergibt immer den Wert aus dem aktiven Preset. [Preset-Felder und Normalisierung](../../../src/frame_forge/presets.py#L253-L288) · [Kaputt-Preset](../../../src/frame_forge/presets.py#L471-L479) · [GUI](../../../src/frame_forge/ui/main_window.py#L676-L689) · [Interne Vorgabe](../../../src/frame_forge/effects/fault_sim.py#L19-L33) · [Aufruf in der Effektkette](../../../src/frame_forge/effects/base.py#L104-L115)

Kaputt greift bei aktiviertem Schalter und einer Intensität über 0,01 (in der GUI ab 2). Oberhalb der Schwelle rechnet der Effekt mit mindestens 0,05. Bei `artifact_storm` steuert die Intensität Verkleinerung, Weichzeichnung, Belichtung, Streifen und Rauschen. Bei `heavy_pixelation` steuert sie den Teiler für die verkleinerte Bildgröße. `freeze_glitch` verwendet eine feste Verkleinerung und eine feste Wahrscheinlichkeit von 35 % für den verschobenen Streifen. Die Intensität entscheidet in diesem Modus nur über die Aktivierung. [Schwelle und interne Begrenzung](../../../src/frame_forge/effects/fault_sim.py#L27-L42) · [Wirkung pro Modus](../../../src/frame_forge/effects/fault_sim.py#L44-L93)

## Daten und Laufzeit

Kaputt läuft auf der CPU mit OpenCV und NumPy. Es benötigt keine Modell- oder Bilddateien und hat keinen alternativen Provider. Die Effektkette übergibt den bereits zugeschnittenen BGR8-Frame direkt. Kaputt verwendet die Bildpixel, die aktuellen Einstellungen und einen eigenen Zufallszahlengenerator. Intern speichert es den erzeugten BGR8-Frame und seinen Zeitstempel. [Importe, Puffer und Zufallsquelle](../../../src/frame_forge/effects/fault_sim.py#L5-L26) · [Zuschnitt und Aufruf](../../../src/frame_forge/pipeline/controller.py#L530-L559) · [Vorrang in der Effektkette](../../../src/frame_forge/effects/base.py#L104-L115)

Die monotone Uhr bestimmt den Mindestabstand `1 / fps_cap` zwischen Aktualisierungen bei gleich großen Frames. Kommt ein Frame früher an, liefert Kaputt den gepufferten Effektframe. Bei geänderten Abmessungen erzeugt es sofort ein neues Effektbild. Liegt der Eingangstakt unter der Obergrenze, kann höchstens bei jedem eingehenden Frame ein neues Effektbild entstehen. Der Writer der virtuellen Kamera verwendet seinen eigenen Ausgabetakt und liest den zuletzt verfügbaren Frame aus dem Pipeline-Puffer. [Zeit- und Größenprüfung](../../../src/frame_forge/effects/fault_sim.py#L27-L55) · [Ausgabetakt](../../../src/frame_forge/pipeline/controller.py#L591-L613)

## Quellen

- [Fehlersimulation und Bildpuffer](../../../src/frame_forge/effects/fault_sim.py)
- [Vorrang in der Effektkette](../../../src/frame_forge/effects/base.py)
- [Effekteinstellungen und Kaputt-Preset](../../../src/frame_forge/presets.py)
- [Bedienelemente](../../../src/frame_forge/ui/main_window.py)

[Zurück zum Inventar](../README.md)

## UI-Vorschlag

Während der tatsächlich aktiven Simulation ab 2 % Intensität den Hinweis „Übrige Effekte pausiert“ samt direkt erreichbarem Ausschalter an der Vorschau zeigen.

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| `fault_sim_enabled` | QCheckBox „Kamerastörung simulieren“ | Schaltet die Simulation gezielt ein und aus. Die Konfiguration der übrigen Effekte bleibt erhalten. |
| `fault_sim_mode` | QComboBox „Störung“ | „Streifen und Rauschen“ → `artifact_storm`, „Verpixelung“ → `heavy_pixelation`, „Standbild mit Aussetzern“ → `freeze_glitch`. Kleine Beispielbilder erleichtern die Auswahl. |
| `fault_sim_intensity` | QSlider + QSpinBox „Intensität“ | 0–100 %, Wert ÷ 100. 0–1 % pausiert, 2–5 % wirken gleich. Bei Standbild statt eines wirkungslosen Schiebereglers nur Status „aktiv“ oder „Intensität zu gering“ und bei Bedarf eine Aktion „Auf 5 % setzen“ zeigen. |
| `fault_sim_fps_cap` | QDoubleSpinBox „Bildwechsel pro Sekunde“ | 1–30, Dezimalwerte zulassen. Begrenzt die Aktualisierung des Störbildes. Die virtuelle Kamera sendet weiter im Ausgabetakt. |

[Bedienkonzept](../bedienkonzept.md)
