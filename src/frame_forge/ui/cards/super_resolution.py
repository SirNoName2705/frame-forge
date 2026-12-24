"""Family and quality controls for live output scaling."""

from collections.abc import Sequence

from PySide6.QtWidgets import QLabel

from frame_forge.pipeline_spec import VSR_DENOISE_QUALITIES, VSR_SAME_SIZE_QUALITIES
from frame_forge.presets import EffectsSettings
from frame_forge.ui.cards.base import EffectCard, EffectOption, qualities
from frame_forge.ui.i18n import UiText, tr
from frame_forge.ui.widgets import ForgeChoiceRow

_LEVELS = {
    "bicubic": (0,),
    "standard": range(1, 5),
    "high_bitrate": range(16, 20),
    "streaming": (21, 23),
    "legacy_denoise": VSR_DENOISE_QUALITIES,
    "legacy_deblur": range(12, 16),
}
_DEFAULT_LEVEL = {
    "bicubic": 0,
    "standard": 3,
    "high_bitrate": 18,
    "streaming": 21,
    "legacy_denoise": 10,
    "legacy_deblur": 14,
}


def vsr_quality_choices(levels: Sequence[int]) -> list[tuple[UiText, int]]:
    return [(tr("Medium"), 21), (tr("Ultra"), 23)] if tuple(levels) == _LEVELS["streaming"] else qualities(levels)


class SuperResolutionCard(EffectCard):
    def __init__(self, width: int, height: int) -> None:
        super().__init__("super_resolution", tr("Super Resolution"), "vsr_enabled")
        self._target = width, height
        self._source = width, height
        self._vsr = False
        self._streaming = False
        self._debug = False
        self.profile = ForgeChoiceRow(tr("Profile"))
        self.profile.value_changed.connect(self._profile_changed)
        self.add_widget(self.profile)
        self.quality = ForgeChoiceRow(tr("Quality"))
        self.quality.value_changed.connect(lambda level: self.changed.emit({"vsr_quality": level}))
        self.add_widget(self.quality)
        self.strength = self.slider("vsr_strength", tr("Strength"), 0, 100, factor=100, suffix="%")
        self.scale = QLabel()
        self.scale.setWordWrap(True)
        self.add_widget(self.scale)
        positions = [(tr("Late"), "late"), (tr("Early"), "early")]
        self.position = self.choice("vsr_position", tr("Position"), positions, advanced=True)

    def sync(self, settings: EffectsSettings) -> None:
        self._settings = settings
        self._sync_controls(settings)
        self._refresh_options()

    def set_runtime(self, vsr: bool, streaming: bool, debug: bool) -> None:
        self._vsr, self._streaming, self._debug = vsr, streaming, debug
        self._refresh_options()

    def _live_profile(self) -> str:
        return next(key for key, levels in _LEVELS.items() if self._settings.vsr_quality in levels)

    def _available(self, profile: str) -> bool:
        if profile == "bicubic":
            return True
        if profile == "streaming":
            return self._streaming
        return self._vsr

    def _refresh_options(self) -> None:
        live_profile = self._live_profile()
        profile = live_profile
        if not self._settings.vsr_enabled and not self._available(profile):
            profile = "bicubic"
        options = [
            EffectOption(tr("Bicubic"), "bicubic"),
            EffectOption(tr("Standard AI"), "standard", available=self._vsr),
            EffectOption(tr("High Bitrate AI"), "high_bitrate", available=self._vsr),
            EffectOption(tr("AI Streaming Enhancer"), "streaming", available=self._streaming),
        ]
        if live_profile == "legacy_denoise":
            options.append(EffectOption(tr("Denoise (1:1)"), live_profile, available=self._vsr))
        elif live_profile == "legacy_deblur":
            options.append(EffectOption(tr("Deblur (1:1)"), live_profile, available=self._vsr))
        self.show_options(self.profile, options, profile, self._debug)
        chosen = self.profile.get_value()
        adjustable = chosen is not None and chosen != "bicubic"
        if adjustable:
            self.quality.set_choices(vsr_quality_choices(_LEVELS[chosen]))
            self.quality.set_value(self._settings.vsr_quality)
        self.quality.setVisible(adjustable)
        self.quality.setEnabled(adjustable and self._available(chosen))
        self.strength.setVisible(adjustable)
        self.strength.setEnabled(adjustable and self._available(chosen))
        self.set_active(self._settings.vsr_enabled)
        self.show_scale(*self._source)

    def _change_active(self, active: bool) -> None:
        profile = self.profile.get_value()
        if active and profile is not None and profile != self._live_profile():
            self.changed.emit({"vsr_enabled": True, "vsr_quality": _DEFAULT_LEVEL[profile]})
        else:
            super()._change_active(active)

    def _profile_changed(self, profile: str) -> None:
        if profile is not None and profile != self._live_profile():
            self.changed.emit({"vsr_quality": _DEFAULT_LEVEL[profile]})
        self._refresh_options()
        self.set_expanded(True)

    def show_scale(self, width: int, height: int) -> None:
        self._source = width, height
        out_width, out_height = self._target
        factor = min(out_width / width, out_height / height)
        if self._settings.vsr_quality in VSR_SAME_SIZE_QUALITIES:
            out_width, out_height, factor = width, height, 1.0
        self.scale.setText(
            tr("Scale: {source} → {target} ({factor:.2f}×)").format(
                source=f"{width}×{height}", target=f"{out_width}×{out_height}", factor=factor
            )
        )
