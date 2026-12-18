from dataclasses import replace
from unittest.mock import Mock

import pytest

from frame_forge import afx_packages
from frame_forge.afx_status import AfxDenoiserState, detect_afx_denoiser, detect_studio_voice
from frame_forge.config import RuntimeConfig, resolve_paths


@pytest.mark.parametrize(
    ("device", "expected"),
    [
        (("", None), AfxDenoiserState.GPU_UNAVAILABLE),
        (("Unsupported GPU", (6, 1)), AfxDenoiserState.GPU_UNSUPPORTED),
    ],
)
def test_afx_status_uses_configured_cuda_device(tmp_path, monkeypatch, device, expected):
    probe = Mock(return_value=device)
    monkeypatch.setattr("frame_forge.afx_status.cuda_device", probe)
    config = RuntimeConfig(resolve_paths(tmp_path / "local"), gpu_id=2)

    status = detect_afx_denoiser(config)

    probe.assert_called_once_with(2)
    assert status.state is expected
    assert status.paths is None


def test_afx_status_rechecks_core_manifest_and_48k_model(tmp_path, monkeypatch):
    monkeypatch.setattr("frame_forge.afx_status.cuda_device", lambda _: ("Test GPU", (8, 9)))
    sdk = tmp_path / "custom" / "afxsdk"
    config = RuntimeConfig(replace(resolve_paths(tmp_path / "local"), afxsdk_dir=sdk))
    assert detect_afx_denoiser(config).state is AfxDenoiserState.CORE_MISSING

    def write_file(path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"installed")

    sdk.mkdir(parents=True)
    (sdk.parent / "external").mkdir()
    (sdk / "external").symlink_to("../external")
    for name in afx_packages.CORE_FILES:
        write_file(sdk / name)
    assert detect_afx_denoiser(config).state is AfxDenoiserState.DENOISER_MISSING

    feature = sdk / "features/denoiser"
    library = feature / "lib/libnv_audiofx_denoiser.so"
    other_model = feature / "models/sm_86/denoiser_48k.trtpkg"
    model = feature / "models/sm_89/denoiser_48k.trtpkg"
    payload = model.with_name("denoiser_48k_6656.trtpkg")
    for path in (library, other_model, payload):
        write_file(path)
    model.symlink_to(payload.name)
    record = "".join(f"{path.relative_to(feature)}\n" for path in (library, model, payload))
    (feature / ".installed-sm86").write_text(record)
    assert detect_afx_denoiser(config).state is AfxDenoiserState.DENOISER_MISSING

    manifest = feature / ".installed-sm89"
    manifest.write_text(f"{library.relative_to(feature)}\n{other_model.relative_to(feature)}\n")
    assert detect_afx_denoiser(config).state is AfxDenoiserState.DENOISER_MISSING

    manifest.write_text(record)
    status = detect_afx_denoiser(config)
    assert (status.state, status.sm) == (AfxDenoiserState.READY_ON_DISK, "89")
    assert status.paths is not None
    assert status.paths.core_library == sdk / afx_packages.CORE_LIBRARY
    assert status.paths.feature_library == library
    assert status.paths.runtime_lib_dir == sdk / "external/cuda/lib"
    assert status.paths.model == model

    payload.write_bytes(b"")
    assert detect_afx_denoiser(config).state is AfxDenoiserState.DENOISER_MISSING
    payload.unlink()
    assert detect_afx_denoiser(config).state is AfxDenoiserState.DENOISER_MISSING
    write_file(payload)
    model.unlink()
    model.symlink_to("../sm_86/denoiser_48k.trtpkg")
    assert detect_afx_denoiser(config).state is AfxDenoiserState.DENOISER_MISSING

    (sdk / "external").unlink()
    assert detect_afx_denoiser(config).state is AfxDenoiserState.CORE_MISSING


def test_studio_voice_base_and_mic_profile_are_checked_separately(tmp_path, monkeypatch):
    monkeypatch.setattr("frame_forge.afx_status.cuda_device", lambda _: ("Test GPU", (8, 9)))
    monkeypatch.setattr("frame_forge.afx_status.is_core_installed", lambda *_: True)
    config = RuntimeConfig(resolve_paths(tmp_path))
    feature = config.paths.afxsdk_dir / "features/studio_voice"
    library = feature / "lib/libnv_audiofx_studio_voice_low_latency.so"
    model = feature / "models/sm_89/studio_voice_low_latency_48k.trtpkg"
    companion = feature / "models/sm_89/studio_voice_mic_profile_48k.trtpkg"
    for path in (library, model, companion):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"installed")
    (feature / ".installed-sm89").write_text(
        "".join(f"{path.relative_to(feature)}\n" for path in (library, model, companion))
    )

    status = detect_studio_voice(config)
    assert status.paths is not None
    assert status.paths.profile_model == companion

    companion.unlink()
    status = detect_studio_voice(config)
    assert status.paths is not None
    assert status.paths.profile_model is None

    model.unlink()
    assert detect_studio_voice(config).paths is None
