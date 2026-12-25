"""Regression cases for order-dependent Game Forge validation and processing."""

import numpy as np

from frame_forge.game.chain import Stage, validate_chain
from frame_forge.game.pipeline import _EffectChain


def test_chain_calculates_sizes_through_enabled_stages():
    crop = Stage("crop", params={"top": 4, "right": 8})
    denoise = Stage("denoise")
    deblur = Stage("deblur")
    vsr = Stage("vsr", params={"width": 1272, "height": 716})
    disabled = Stage("vfg", enabled=False)
    result = validate_chain((crop, denoise, deblur, vsr, disabled), (1280, 720), {"vfg": "Missing"})
    assert result.state == "Valid"
    assert [(s.source, s.target) for s in result.sizes] == [
        ((1280, 720), (1272, 716)),
        ((1272, 716), (1272, 716)),
        ((1272, 716), (1272, 716)),
        ((1272, 716), (1272, 716)),
    ]
    assert validate_chain((vsr, crop), (1280, 720), {}).state == "Error"
    assert validate_chain((denoise,), (640, 350), {}).state == "Warning"
    assert validate_chain((denoise,), (640, 360), {"denoise": "Missing"}).state == "Error"
    assert validate_chain((denoise,), None, {}).state == "Warning"
    assert validate_chain((denoise, denoise), None, {}).state == "Error"
    empty = Stage("crop", params={"left": 640})
    assert validate_chain((empty,), (640, 360), {}).state == "Error"


def test_frame_generation_sends_intermediate_frames_through_later_stages(tmp_path, monkeypatch):
    class Vfg:
        bypassed = False

        def __init__(self, path, gpu):
            pass

        def interpolate(self, previous, current, *, mode, multiplier):
            assert previous.shape == current.shape == (8, 8, 3)
            assert mode == 2 and multiplier == 2
            return (np.full_like(current, 64),)

        def reset(self):
            pass

    monkeypatch.setattr("frame_forge.game.pipeline.VideoFrameGeneration", Vfg)
    stages = (
        Stage("crop", params={"left": 2}),
        Stage("vfg", params={"frame_generation_mode": 2}),
        Stage("vsr", params={"quality": 0, "width": 16, "height": 16}),
        Stage("tune", params={"brightness": 20}),
    )
    checked = validate_chain(stages, (10, 8), {})
    assert checked.state == "Valid"
    chain = _EffectChain(checked.sizes, tmp_path, 0)
    try:
        original = np.zeros((8, 10, 3), dtype=np.uint8)
        assert len(chain.process(original)) == 1
        assert chain.comparison_originals[0] is original
        real, intermediate = chain.process(np.full((8, 10, 3), 128, dtype=np.uint8))
        assert real.shape == intermediate.shape == (16, 16, 3)
        assert np.all(real == 51) and np.all(intermediate == 115)
        assert all(before is original for before in chain.comparison_originals)
    finally:
        chain.close()


def test_black_borders_require_a_clear_boundary():
    from frame_forge.game.crop import black_borders

    frame = np.zeros((120, 160, 3), dtype=np.uint8)
    frame[8:-6, 11:-17] = 192
    assert black_borders(frame) == {"top": 8, "bottom": 6, "left": 11, "right": 17}
    frame[8:11, 11:-17] = 20  # Gradual transition at the top.
    assert black_borders(frame) is None
    frame[:] = 0  # Black fade.
    assert black_borders(frame) is None


def test_deinterlacing_requires_woven_size_and_precedes_frame_generation():
    deinterlace = Stage("deinterlace")
    assert validate_chain((deinterlace,), (720, 576), {}).state == "Warning"
    assert validate_chain((deinterlace,), (720, 575), {}).state == "Error"
    assert validate_chain((deinterlace,), (1080, 1920), {}).state == "Error"
    assert validate_chain((deinterlace,), (720, 480), {"deinterlace": "Install AI Video Deinterlacing"}).state == "Error"
    assert "before Frame Generation" in validate_chain((Stage("vfg"), deinterlace), (720, 480), {}).message
    assert validate_chain((deinterlace, Stage("vfg")), (720, 480), {}).state == "Warning"
