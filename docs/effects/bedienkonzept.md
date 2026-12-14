# Bedienkonzept für die Effektparameter

[Inventar](README.md) · [Datenfluss und Assets](datenfluss.md) · Entwurf für Qt 6 / PySide6 unter Linux

Jede Effektseite endet mit einer Tabelle „UI-Vorschlag“. Die Tabellen beschreiben eine mögliche Bedienung. Die Recherche darüber dokumentiert, was SDK und FrameForge heute unterstützen.

## Platzbedarf für einen ersten Entwurf

Als Einheit dient eine Zeile mit Beschriftung und Eingabe. Ein Regler samt Zahlenfeld zählt zusammen als eine Zeile. Der Titel mit Aktivierung, aufgeklappte Details, Fehlermeldungen und die zentrale Videovorschau kommen separat hinzu. Die Angaben sind Planungswerte.

| Bereich | Offene Hauptansicht | Zeilen | Bei Bedarf |
|---|---|---:|---|
| [Blickkontakt](ar/gaze-redirection.md#ui-vorschlag) | Korrekturstärke, natürliches Wegschauen, Mikrofonsteuerung | 3 | Audioquelle und Schwellwerte nur bei aktivierter Mikrofonsteuerung. Grenzen und Tracking unter Details. |
| [Hintergrund](native/bokeh-blur.md#ui-vorschlag) | Modus, Unschärfe | 2–3 | [Studio Dim](native/studio-dim.md#ui-vorschlag) ergänzt Abdunklung. [NVIDIA Blur](vfx/BackgroundBlur.md#ui-vorschlag) nutzt dieselbe Stärke. |
| [Licht](vfx/Relighting.md#ui-vorschlag) | HDRI-Miniatur, Lichtrichtung, Motivhelligkeit, Lichtanteil | 4–5 | Miniatur ggf. doppelt hoch. Asset-Browser außerhalb der Box. |
| [Freistellung](vfx/GreenScreen.md#ui-vorschlag) | Qualität, Stühle im Vordergrund | 2 | Gemeinsames aufklappbares Detail für Licht und Hintergrund. Maskenprüfung in der Vorschau. |
| [Bildkorrektur](native/image-tune.md#ui-vorschlag) | Schatten, Farbtemperatur, Schärfe | 3 | Jeweils neutral auf null zurücksetzen. |
| [Kamerastörung](native/kaputt.md#ui-vorschlag) | Modus, Intensität, Bildwechsel | 2–3 | Beim Standbild entfällt die stufenlose Intensität. Ausstieg sichtbar halten. |
| [Entrauschen](vfx/Denoising.md#ui-vorschlag) | Zwei Wirkungsstufen | 1 | Getrennt von einer Entrauschung im Skalierer kennzeichnen. |
| [Skalierung](vfx/Upscale.md#ui-vorschlag) oder [VSR](vfx/VideoSuperRes.md#ui-vorschlag) | Verfahren, passende Stufe bzw. Faktor, Stärke, Ergebnisgröße | 3–4 | Nur für die jeweilige Variante gültige Optionen zeigen. |
| [HDR-Ausgabe](vfx/TrueHDR.md#ui-vorschlag) | Kontrast, Sättigung, Mittelgrau, Spitzenleuchtdichte | 4 | Nur bei durchgängigem HDR-Ausgabepfad. |
| [Zwischenbilder](vfx/VideoFrameGeneration.md#ui-vorschlag) | Qualität, Faktor, resultierende Bildrate | 3 | Nur bei passender GPU und einem Ausgang, der die Bildrate nutzen kann. |

### Was in die Vorschau oder in Details passt

- [Gesichtsrahmen](ar/face-box-detection.md#ui-vorschlag), [Gesichtspunkte](ar/landmark-detection.md#ui-vorschlag) und [Mimik](ar/face-expressions.md#ui-vorschlag) zunächst über Vorschau-Overlays prüfen. Eine lange Liste laufender Messwerte gehört in eine eigene Diagnoseansicht.
- [Personenerkennung](ar/body-detection.md#ui-vorschlag), [Legacy-Pose](ar/body-pose-estimation.md#ui-vorschlag) und [neue 3D-Pose](ar/body-pose-3d.md#ui-vorschlag) liefern Daten. Erst bei einem konkreten Abnehmer braucht es dauerhaft sichtbare Einstellungen. In der Vorschau lassen sich Personenrahmen und Skelett getrennt einblenden.
- [Sprechererkennung](ar/active-speaker-detection.md#ui-vorschlag) und [LipSync](ar/lip-sync.md#ui-vorschlag) benötigen synchronisierte Medien. Sie bleiben bis zur passenden lokalen Installation und einem geeigneten Audioeingang außerhalb der Standardansicht.
- Für [Transfer](vfx/Transfer.md#ui-vorschlag), [AIGS Relighting](vfx/AIGSRelighting.md#ui-vorschlag) und [Artifact Reduction](vfx/ArtifactReduction.md#ui-vorschlag) keine eigene Hauptbox reservieren. Gründe sind automatische Konvertierung, ungeklärte Anschlüsse bzw. ein entferntes Feature.

## Auswahlregeln für Bedienelemente

| Fall | Vorauswahl | Begründung |
|---|---|---|
| Sichtbare, kontinuierliche Wirkung | QSlider mit QSpinBox oder QDoubleSpinBox | Beim Ziehen das Bild beurteilen, per Tastatur exakt nachstellen. Beide greifen auf denselben Wert zu. |
| Genaue Größe mit Einheit | QSpinBox für Ganzzahlen, QDoubleSpinBox für Dezimalzahlen | Begrenzung, Einheit und Pfeiltasten sind direkt verfügbar. Ein freies Textfeld bleibt Namen und Suchbegriffen vorbehalten. |
| Zwei klar benannte Modi | Exklusive QToolButtons mit Text | Beide Möglichkeiten bleiben sichtbar. Ein einzelnes Ja/Nein-Merkmal erhält eine QCheckBox. |
| Mehrere diskrete Modi | QComboBox mit verständlichen Namen und stabilen internen IDs | Lücken in einer SDK-Aufzählung erzeugen keine ungültigen Zwischenwerte. |
| Asset | Miniatur und Name, lokale Auswahl, separater Browser | Schneller Wechsel im Gespräch. Suchen, Auflösung wählen und Herunterladen bekommen mehr Platz. |
| Rückgabewert | QLabel, Pegelanzeige oder Overlay | Messwerte und Frames erfordern keine editierbaren Eingaben. |

## Verhalten beim Ausprobieren

1. **Vorschau schützen.** Testvideo, Masken, Trackingpunkte und Vorher-nachher-Vergleich bleiben lokal. Im virtuellen Kamerabild erscheinen keine Diagnosehilfen.
2. **Werte erhalten.** Ausschalten oder Zuklappen ändert keine gespeicherten Werte. Geladene Dezimalwerte erst bei einer Benutzereingabe runden. „Zurücksetzen“ stellt die geladene Preset-Einstellung wieder her. „Neutral“ setzt eine einzelne Korrektur auf ihre wirkungslose Position.
3. **Teure Änderungen bündeln.** Bei bestätigter Live-Verstellung sofort aktualisieren. Falls ein Modell neu geladen werden muss, alle betroffenen Änderungen gemeinsam über „Übernehmen“ auslösen. Bei einem Fehler den letzten funktionierenden Stand anzeigen.
4. **Abhängigkeiten erklären.** Ein gemeinsam genutzter Wert hat genau eine Eingabe. Andere Boxen verlinken dorthin. Bei fehlenden Modellen oder unpassendem Format den Grund neben der betroffenen Funktion nennen. Unbekannte SDK-Grenzen bleiben bis zur Klärung ohne frei bedienbaren Regler.
