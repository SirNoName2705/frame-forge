# Studio Dim

Studio Dim dunkelt den Hintergrund ab und verringert seine Sättigung. Eine Personenmaske schützt den Vordergrund. Die gemeinsame Einstellung für die Stärke der Unschärfe erlaubt zusätzlich einen weichgezeichneten Hintergrund.

## Ein- und Ausgabe

Die Effektstufe erhält einen BGR-Frame mit 8 Bit pro Kanal. Sie erzeugt eine Personenmaske und kombiniert den Vordergrund mit dem abgedunkelten Hintergrund zu einem BGR-Frame derselben Größe.

FrameForge berechnet die Abdunklung und Entsättigung mit OpenCV. Bei NVIDIA Video Effects wird die Maske über AI Green Screen erstellt und der bearbeitete Hintergrund für das Compositing zurück an die GPU übertragen. TensorRT mit MODNet und der portable CPU-Pfad mit PP-HumanSeg verwenden für die Bildmischung den gemeinsamen OpenCV-Compositor. Mit verfügbarer VFX-Hintergrundverarbeitung hat VFX Vorrang. Beim Start ohne sie werden TensorRT/MODNet und danach CPU/ONNX geprüft.

## Parameter

| YAML-Schlüssel unter `effects` | Typ und gültige Werte | Standard | GUI |
| --- | --- | --- | --- |
| `blur_enabled` | Bool, `true` / `false` | `false` | Hintergrundeffekt ein/aus |
| `blur_mode` | String, `bokeh` / `studio_dim`; unbekannte Werte fallen auf `bokeh` zurück | `bokeh` | Hintergrundmodus „Studio Dim (Dark + Blur)“ |
| `blur_strength` | Float, 0,0–1,0 | 0,65 | Stärkeregler 0–100, schreibt den Wert geteilt durch 100 |
| `studio_dim_darkness` | Float, 0,0–0,85 | 0,45 | Abdunkelungsregler 0–85, schreibt den Wert geteilt durch 100 |

Die Tabelle zeigt die Standardwerte für fehlende YAML-Schlüssel. Das mitgelieferte Preset `Studio Relight` aktiviert Studio Dim mit Stärke 0,60 und Abdunkelung 0,45. Der Abdunkelungsregler ist Teil der gemeinsamen Hintergrundgruppe und wirkt nur im Modus `studio_dim`. [Preset-Felder und Normalisierung](../../../src/frame_forge/presets.py#L240-L273) · [Studio-Relight-Preset](../../../src/frame_forge/presets.py#L453-L469) · [GUI](../../../src/frame_forge/ui/main_window.py#L658-L674)

Bei aktiviertem Hintergrundeffekt läuft der Unschärfefilter ab `blur_strength > 0.01`, die Abdunkelung samt Entsättigung ab `studio_dim_darkness > 0.01` (in der GUI jeweils ab 2). Die Abdunkelung mischt 65 % Hintergrundfarbe mit 35 % Graustufen und multipliziert das Ergebnis mit `max(0.15, 1 - darkness)`. Liegen beide Werte bei höchstens 0,01, entfällt der Studio-Dim-Schritt im VFX-Pfad. TensorRT und CPU segmentieren bei aktiviertem Studio Dim auch in diesem Fall und mischen eine auf ungefähr ein Viertel pro Achse verkleinerte Hintergrundkopie ein (mindestens 32 Pixel je Achse vor dem Hochskalieren). Dadurch kann der Hintergrund auch bei beiden Reglern auf null weicher wirken. [VFX-Aktivierung](../../../src/frame_forge/effects/vfx_studio.py#L459-L470) · [VFX-Hintergrundverarbeitung](../../../src/frame_forge/effects/vfx_studio.py#L516-L551) · [OpenCV-Compositor](../../../src/frame_forge/effects/blur.py#L22-L41) · [TensorRT-Aktivierung](../../../src/frame_forge/effects/blur.py#L207-L217) · [CPU-Aktivierung](../../../src/frame_forge/effects/portable.py#L41-L44)

## Modelle und Laufzeit

Studio Dim verwendet dieselben Segmentierungsmodelle, Frameformate und dieselbe Startreihenfolge wie [Bokeh Blur](bokeh-blur.md#modelle-und-laufzeit). Beide Modi beziehen ihre Personenmaske vom jeweils ausgewählten Provider. Ohne verfügbaren Provider bleibt Studio Dim inaktiv. Die OpenCV-Verarbeitung für Abdunklung und Entsättigung verwendet keine eigenen Modell- oder Bilddateien. [Auswahl und Weitergabe der Einstellungen](../../../src/frame_forge/effects/base.py#L54-L75) · [Aufruf nach Provider](../../../src/frame_forge/effects/base.py#L126-L148) · [OpenCV-Compositor](../../../src/frame_forge/effects/blur.py#L22-L41)

- **NVIDIA Video Effects.** Green Screen, optionales Background Blur und AI Relighting verwenden denselben GPU-Frame und dieselbe 8-Bit-Alphamaske. Für Studio Dim kopiert FrameForge den zu bearbeitenden Hintergrund bei aktiver Abdunkelung zur CPU, bearbeitet ihn mit OpenCV in Framegröße und lädt ihn wieder zur GPU. NvCVImage kombiniert den Hintergrund mit dem ursprünglichen oder neu beleuchteten Vordergrund und kopiert das Ergebnis zur CPU. Fehlt das Symbol `NvCVImage_Composite`, gibt der VFX-Pfad nur den gewählten Vordergrundpuffer aus. [Gemeinsame Maske](../../../src/frame_forge/effects/vfx_studio.py#L487-L514) · [Hintergrundtransfers](../../../src/frame_forge/effects/vfx_studio.py#L516-L551) · [Compositing und Ausgabe](../../../src/frame_forge/effects/vfx_studio.py#L553-L628)
- **TensorRT/MODNet und OpenCV/PP-HumanSeg.** Die Modelle liefern nur die Personenmaske. OpenCV berechnet die Abdunkelung und optionale Unschärfe auf einer verkleinerten Hintergrundkopie und mischt sie in der ursprünglichen Framegröße mit dem Vordergrund. [MODNet-Maske](../../../src/frame_forge/effects/blur.py#L219-L258) · [PP-HumanSeg-Maske](../../../src/frame_forge/effects/portable.py#L48-L71) · [Gemeinsamer Compositor](../../../src/frame_forge/effects/blur.py#L22-L41)

AI Relighting ist im VFX-Pfad optional und setzt ein `relight_*.trtpkg` sowie eine verfügbare HDR-Umgebung voraus. Fehlen diese Assets, bleibt Studio Dim verfügbar, sofern Green Screen und Background Blur einsatzbereit sind. Bei einem Relighting-Mix unter 0,999 blendet VFX zwischen dem neu beleuchteten und dem unveränderten Vordergrund über demselben Studio-Dim-Hintergrund. [VFX-Initialisierung](../../../src/frame_forge/effects/vfx_studio.py#L121-L170) · [Relighting-Mix](../../../src/frame_forge/effects/vfx_studio.py#L553-L615)

## Quellen

- [OpenCV-Compositor und MODNet](../../../src/frame_forge/effects/blur.py)
- [CPU-Maske aus PP-HumanSeg](../../../src/frame_forge/effects/portable.py)
- [Studio Dim im VFX-Pfad](../../../src/frame_forge/effects/vfx_studio.py)
- [Effektkette](../../../src/frame_forge/effects/base.py)
- [Reihenfolge der Fallbacks](../../../src/frame_forge/effects/providers.py)
- [Modus und Werte in Presets](../../../src/frame_forge/presets.py)

[Zurück zum Inventar](../README.md)

## UI-Vorschlag

Erweitert dieselbe Box wie [Bokeh](bokeh-blur.md) um eine Zeile. Auch ohne Unschärfe nutzbar.

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| `blur_enabled` | QCheckBox „Hintergrund“ im Kopf | Schaltet beide Modi gemeinsam. Beim Ausschalten die Auswahl und Stärken behalten. |
| `blur_mode` | Zwei exklusive QToolButtons „Bokeh“ und „Studio Dim“ | Schreibt `bokeh` oder `studio_dim`. Beim Wechsel bleibt die gemeinsame Stärke erhalten. |
| `blur_strength` | QSlider + QSpinBox „Unschärfe“ | 0–100 %, Wert ÷ 100. Bei 0 und 1 % ist der Filter inaktiv. Keine zweite Stärke im [VFX-Backend](../vfx/BackgroundBlur.md). |
| `studio_dim_darkness` | QSlider + QSpinBox „Abdunklung“ | Nur bei Studio Dim. 0–85 %, Wert ÷ 100. Ab 2 % aktiv. Mit 0 % Unschärfe lässt sich allein abdunkeln. Entsättigung folgt automatisch. |

[Bedienkonzept](../bedienkonzept.md)
