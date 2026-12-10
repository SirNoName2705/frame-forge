import pytest

from frame_forge.effects.base import EffectCapabilities
from frame_forge.effects.providers import Provider
from frame_forge.showcase import SHOWCASE, active_providers, parse_overrides


def test_full_studio_provider_selection():
    native = EffectCapabilities(True, True, True, True, Provider.NVIDIA_VFX)
    portable = EffectCapabilities(False, True, False, False, Provider.PORTABLE_CPU_ONNX)
    settings = SHOWCASE["full_studio"]
    assert active_providers(settings, native) == {
        "eye_contact": "nvidia_ar",
        "background": "nvidia_vfx",
        "relighting": "nvidia_vfx",
        "image_tune": "cpu",
    }
    assert active_providers(settings, portable) == {
        "background": "portable_cpu_onnx",
        "image_tune": "cpu",
    }


def test_showcase_lighting_defaults():
    for hdr in ("glasshouse", "street_night"):
        settings = SHOWCASE[f"relight_{hdr}"]
        assert settings.relight_enabled and settings.relight_hdr == hdr
        assert settings.relight_alpha == 0.85 and settings.relight_pan_deg == 0
    assert SHOWCASE["full_studio"].relight_hdr == "glasshouse"
    assert SHOWCASE["full_studio"].relight_pan_deg == 0


@pytest.mark.parametrize(
    "bad",
    [
        "blur_strength",
        "unknown=1",
        "blur_strength=NaN",
        "blur_strength=1.1",
        "relight_hdr=typo",
        "relight_pan_deg=2.5",
        "blur_enabled=maybe",
    ],
)
def test_bad_override(bad):
    with pytest.raises(ValueError, match="--set"):
        parse_overrides([bad])


def test_override_order_and_literal_string():
    assert parse_overrides(
        ["relight_pan_deg=-4", "relight_pan_deg=25", "eye_contact_mic_source=a=b"]
    ) == {
        "relight_pan_deg": 25,
        "eye_contact_mic_source": "a=b",
    }
