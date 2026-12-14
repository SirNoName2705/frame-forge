# Image Tune

Image Tune hellt Schatten bei Gegenlicht auf, verschiebt den Farbeindruck zwischen kühl und warm und schärft Details nach. Die drei Korrekturen gehören zum selben Effekt und lassen sich unabhängig voneinander einstellen.

## Ein- und Ausgabe

Der Effekt verarbeitet einen BGR-Frame mit 8 Bit pro Kanal und gibt einen korrigierten Frame im selben Format und mit denselben Abmessungen zurück. Die Verarbeitung läuft nach den aktiven Blick- und Hintergrundeffekten. Zuerst hebt eine Tonwertkurve die Luminanz an und lokaler Kontrast (CLAHE) wird beigemischt. Danach folgen eine Farbtabelle pro Kanal und die Schärfung per Unscharfmaskierung. Bei ausgeschaltetem Effekt oder neutraler Einstellung wird der Eingangsframe durchgereicht.

## Parameter

| YAML-Schlüssel unter `effects` | Typ und gültige Werte | Standard | GUI |
| --- | --- | --- | --- |
| `image_tune_enabled` | Bool, `true` / `false` | `false` | Image Tune ein/aus |
| `shadow_lift` | Float, 0,0–1,0 | 0,0 | Schattenaufhellung 0–100 % |
| `color_temp` | Float, −1,0 bis +1,0 | 0,0 | Farbtemperatur −100 bis +100 |
| `sharpen_amount` | Float, 0,0–1,0 | 0,0 | Nachschärfen 0–100 % |

Die drei Schieberegler schreiben den angezeigten Wert geteilt durch 100. Fehlende YAML-Schlüssel und alle mitgelieferten Presets verwenden die Tabellenwerte. Der GUI-Reset für AI Relighting und Image Tune setzt dieselben Werte im aktuellen Preset. [Preset-Felder und Normalisierung](../../../src/frame_forge/presets.py#L249-L282) · [Mitgelieferte Presets](../../../src/frame_forge/presets.py#L432-L481) · [GUI](../../../src/frame_forge/ui/main_window.py#L749-L776) · [Reset](../../../src/frame_forge/ui/main_window.py#L1293-L1305)

Bei eingeschaltetem Image Tune arbeitet jede Korrektur oberhalb eines Betrags von 0,01 (in der GUI ab 2 beziehungsweise ab −2 in Richtung kühl). Positives `color_temp` hebt Rot an und senkt Blau ab, negatives kühlt das Bild durch die umgekehrte Verschiebung. Die Verschiebung ist in den Mitteltönen am stärksten. Die Schärfung gewichtet die Differenz zum weichgezeichneten Bild intern mit `0.90 * sharpen_amount`. [Farbtemperatur-LUT](../../../src/frame_forge/effects/image_tune.py#L37-L47) · [Schwellen und Schärfung](../../../src/frame_forge/effects/image_tune.py#L53-L87)

## Daten und Laufzeit

Image Tune läuft auf der CPU mit OpenCV und NumPy. Es benötigt weder Modell- noch Bilddateien und hat keinen alternativen Provider. Die Effektkette übergibt den bereits zugeschnittenen BGR8-Frame nach der Blick- und Hintergrundverarbeitung. Image Tune verwendet ausschließlich die Bildpixel und die aktuellen Einstellungen. Die Personenmaske der Hintergrundverarbeitung wird nicht weitergereicht. [Importe und interne Daten](../../../src/frame_forge/effects/image_tune.py#L5-L19) · [Zuschnitt und Aufruf](../../../src/frame_forge/pipeline/controller.py#L530-L559) · [Position in der Effektkette](../../../src/frame_forge/effects/base.py#L117-L159)

Die beiden intern erzeugten 8-Bit-Lookup-Tabellen enthalten je 256 Einträge pro verarbeitetem Kanal. FrameForge speichert die Tabellen zwischen Frames und erstellt sie bei geändertem, auf drei Nachkommastellen gerundetem Reglerwert neu. Die Schattenaufhellung verarbeitet den Y-Kanal in YCrCb mit einem CLAHE-Raster von 8 × 8 Kacheln. Die Schärfung arbeitet in der Größe des zugeschnittenen Frames mit festem Gauß-Sigma von 1,15 Pixeln. Bei größeren Frames werden mehr Pixel verarbeitet, während der Maßstab der Weichzeichnung gleich bleibt. Die Rechenzeit für konkrete Auflösungen ist hier nicht gemessen. [LUT-Erzeugung und Zwischenspeicherung](../../../src/frame_forge/effects/image_tune.py#L14-L51) · [Bildverarbeitung](../../../src/frame_forge/effects/image_tune.py#L67-L87)

## Quellen

- [Bildkorrektur und Reihenfolge](../../../src/frame_forge/effects/image_tune.py)
- [Aufruf in der Effektkette](../../../src/frame_forge/effects/base.py)
- [Preset-Einstellungen](../../../src/frame_forge/presets.py)
- [Bedienelemente](../../../src/frame_forge/ui/main_window.py)

[Zurück zum Inventar](../README.md)

## UI-Vorschlag

Drei gleich breite Zeilen mit eigener Rückstellung auf null. Bei Werten von −1 bis +1 auf der Anzeigeskala bleibt die jeweilige Korrektur neutral.

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| `image_tune_enabled` | QCheckBox „Bildkorrektur“ | Ein Schalter für die drei Korrekturen. Werte beim Abschalten behalten. |
| `shadow_lift` | QSlider + QSpinBox „Schatten aufhellen“ | 0–100 %, Wert ÷ 100. Links bleiben die Schatten unverändert. |
| `color_temp` | QSlider mit Mittelmarke + QSpinBox „Farbtemperatur“ | −100 „Kühl“ bis +100 „Warm“, Mitte 0. Wert ÷ 100. Relative Änderung ohne Kelvin-Angabe. |
| `sharpen_amount` | QSlider + QSpinBox „Schärfen“ | 0–100 %, Wert ÷ 100. Ein Vorschauausschnitt in Originalgröße hilft beim Beurteilen von Kanten. |

[Bedienkonzept](../bedienkonzept.md)
