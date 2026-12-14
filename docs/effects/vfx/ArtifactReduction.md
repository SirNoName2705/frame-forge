# Artifact Reduction · Zukunftsoption

**Niedrige Priorität.** Laut [Changelog, Z. 23–26](../../../local/nvidia/vfxsdk/Changelog.txt#L23-L26) ab VFX 1.1.0.0 entfernt. In der lokalen Version 1.3.0.0 fehlt ein Feature-Paket. Das [Installationsskript, Z. 375](../../../local/nvidia/vfxsdk/features/install_feature.sh#L375) enthält noch einen Beispielnamen. Dieser belegt keine Verfügbarkeit.

## Runde 2 · Parameter

Für 1.3.0.0 gibt es hier keine belegten Selektoren, Datentypen, Wertebereiche oder Standardwerte. Falls NVIDIA den Filter wieder anbietet, die dann gültige API neu erfassen. Keine Parameter von [Denoising](Denoising.md) übernehmen.

## Runde 3 · Schnittstellen

Eingang, Ausgang, Modellbedarf und Abhängigkeiten sind für die Zielversion unbelegt. Im Linux-Inventar ist kein Anschluss vorgesehen. Bei einer späteren Rückkehr zuerst den Feature-Header und das Paketmanifest prüfen.

[Inventar](../README.md)

## UI-Vorschlag

Nachrangige Zukunftsoption. Kein Platzbedarf in der regulären Effektliste.

| Parameter | Bedienelement | Verhalten |
|---|---|---|
| Verfügbarkeit | Optionales QLabel „In dieser SDK-Version entfernt“ in der Diagnose | Für VFX 1.3 gibt es keine belegten Bedienparameter. Erst nach einer neuen API-Prüfung Regler entwerfen. |

[Bedienkonzept](../bedienkonzept.md)
