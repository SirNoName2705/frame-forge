from frame_forge.effects.base import EffectCapabilities
from frame_forge.effects.providers import Provider
from frame_forge.showcase import SHOWCASE, active_providers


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
