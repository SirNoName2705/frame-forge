"""Temporal and spatial denoise controls sharing a single effect toggle."""

from PySide6.QtWidgets import QHBoxLayout, QWidget

from frame_forge.pipeline_spec import VSR_DENOISE_QUALITIES
from frame_forge.presets import EffectsSettings
from frame_forge.ui.cards.base import EffectCard, EffectOption, qualities
from frame_forge.ui.i18n import tr
from frame_forge.ui.widgets import ForgeChoiceRow, apply_feature_availability


class DenoiseCard(EffectCard):
    def __init__(self) -> None:
        super().__init__("denoise", tr("Denoise"), "denoise_enabled")
        self.method = ForgeChoiceRow(tr("Filter"))
        self.method.value_changed.connect(self._method_changed)
        self.add_widget(self.method)
        self.temporal_strength = self.choice(
            "webcam_denoise_strength", tr("Strength"), [(tr("Mild"), 0), (tr("Strong"), 1)]
        )
        self._spatial_controls = QWidget()
        spatial_row = QHBoxLayout(self._spatial_controls)
        spatial_row.setContentsMargins(0, 0, 0, 0)
        self.spatial_quality = self.choice(
            "denoise_quality", tr("Quality"), qualities(VSR_DENOISE_QUALITIES), row_layout=spatial_row
        )
        self.spatial_strength = self.slider(
            "denoise_strength", tr("Strength"), 0, 100, factor=100, suffix="%", row_layout=spatial_row
        )
        self.add_widget(self._spatial_controls)
        self._temporal = False
        self._spatial = False
        self._debug = False

    def _change_active(self, active: bool) -> None:
        method = self.method.get_value()
        if active and method is not None:
            self.changed.emit({"denoise_enabled": True, "denoise_method": method})
        else:
            super()._change_active(active)

    def _method_changed(self, method: str) -> None:
        if method is not None:
            self.changed.emit({"denoise_method": method})

    def sync(self, settings: EffectsSettings) -> None:
        super().sync(settings)
        self._refresh_options()

    def set_runtime(self, temporal: bool, spatial: bool, debug: bool) -> None:
        self._temporal, self._spatial, self._debug = temporal, spatial, debug
        apply_feature_availability(
            self, available=temporal or spatial, show_unavailable_debug=debug
        )
        self._refresh_options()

    def _refresh_options(self) -> None:
        method = self._settings.denoise_method
        if not self._settings.denoise_enabled:
            if method == "vsr" and not self._spatial and self._temporal:
                method = "webcam"
            elif method == "webcam" and not self._temporal and self._spatial:
                method = "vsr"
        self.show_options(
            self.method,
            [
                EffectOption(tr("Webcam Denoise (Temporal)"), "webcam", available=self._temporal),
                EffectOption(tr("AI Denoise (Spatial 1:1)"), "vsr", available=self._spatial),
            ],
            method,
            self._debug,
        )
        if (
            self._settings.denoise_enabled
            and self.method.get_value() is None
            and (self._temporal or self._spatial)
        ):
            self.method.show()
        webcam = method == "webcam"
        self.temporal_strength.setVisible(webcam and (self._temporal or self._debug))
        self.temporal_strength.setEnabled(self._temporal)
        self._spatial_controls.setVisible(not webcam and (self._spatial or self._debug))
        self._spatial_controls.setEnabled(self._spatial)
