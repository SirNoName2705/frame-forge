"""Declarative catalog and UI-independent filesystem checks for model & SDK packages."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from frame_forge import afx_packages
from frame_forge.config import AppPaths
from frame_forge.portable_model import model_path

# CUDA compute capabilities supported by native Maxine Linux TensorRT packages.
STUDIO_COMPUTE_CAPABILITIES: frozenset[tuple[int, int]] = frozenset(
    {(7, 5), (8, 6), (8, 9), (9, 0), (12, 0)}
)


@dataclass(frozen=True, slots=True)
class SdkCoreSpec:
    """Metadata for a native NVIDIA Maxine SDK core runtime."""

    family: str  # "vfx" | "ar" | "afx"
    title: str
    version: str
    ngc_resource: str
    sdk_subdir: str
    verify_relpath: str
    approx_size_label: str
    pipeline_integrated: bool


@dataclass(frozen=True, slots=True)
class FeaturePackageSpec:
    """Metadata for a downloadable model or Maxine SDK feature package."""

    id: str
    family: str  # "cpu" | "vfx" | "ar" | "afx"
    title: str
    description: str
    ngc_feature_id: str
    auto_dependencies: tuple[str, ...]
    model_globs: tuple[str, ...]
    recommended: bool
    pipeline_integrated: bool


SDK_CORES: dict[str, SdkCoreSpec] = {
    "vfx": SdkCoreSpec(
        family="vfx",
        title="NVIDIA Maxine Video Effects (VFX) Core",
        version="1.3.0.0",
        ngc_resource="nvidia/maxine/vfx_sdk_core:1.3.0.0_linux",
        sdk_subdir="vfxsdk",
        verify_relpath="lib/libVideoFXLocal.so.1",
        approx_size_label="~1.5 GB shared CUDA/TensorRT runtime + VFX core",
        pipeline_integrated=True,
    ),
    "ar": SdkCoreSpec(
        family="ar",
        title="NVIDIA Maxine Augmented Reality (AR) Core",
        version="1.2.0.0",
        ngc_resource="nvidia/maxine/ar_sdk_core:1.2.0.0_linux",
        sdk_subdir="arsdk",
        verify_relpath="lib/libnvARPoseLocal.so.1",
        approx_size_label="~45 MB AR core (shares CUDA/TensorRT external runtime)",
        pipeline_integrated=True,
    ),
    "afx": SdkCoreSpec(
        family="afx",
        title="NVIDIA Maxine Audio Effects (AFX) Core",
        version="3.0.0",
        ngc_resource=afx_packages.RESOURCE,
        sdk_subdir="afxsdk",
        verify_relpath=afx_packages.CORE_LIBRARY,
        approx_size_label="~1.4 GiB download · shared CUDA/TensorRT runtime",
        pipeline_integrated=False,
    ),
}

CPU_BACKGROUND_SPEC = FeaturePackageSpec(
    id="cpu_background_onnx",
    family="cpu",
    title="Standard / CPU Background Pack (ONNX)",
    description="Lightweight Background Blur & Studio Dim on CPU (~6 MB, no NVIDIA GPU or NGC key needed).",
    ngc_feature_id="",
    auto_dependencies=(),
    model_globs=(),
    recommended=True,
    pipeline_integrated=True,
)

FEATURE_PACKAGES: tuple[FeaturePackageSpec, ...] = (
    CPU_BACKGROUND_SPEC,
    # --- Video Effects (VFX 1.3.0.0) ---
    FeaturePackageSpec(
        id="vfx_greenscreen",
        family="vfx",
        title="AI Green Screen (Foreground Segmentation)",
        description="Real-time GPU person segmentation mask used by Background Blur, Studio Dim, and AI Relighting.",
        ngc_feature_id="nvvfxgreenscreen",
        auto_dependencies=(),
        model_globs=("AIGS_288x512_{sm}_m*.engine.trtpkg",),
        recommended=True,
        pipeline_integrated=True,
    ),
    FeaturePackageSpec(
        id="vfx_background_blur",
        family="vfx",
        title="GPU Background Blur",
        description="Hardware-accelerated bokeh background blur powered by the AI Green Screen mask.",
        ngc_feature_id="nvvfxbackgroundblur",
        auto_dependencies=("nvvfxgreenscreen",),
        model_globs=(),
        recommended=True,
        pipeline_integrated=True,
    ),
    FeaturePackageSpec(
        id="vfx_relighting",
        family="vfx",
        title="AI Video Relighting",
        description="HDRI environment relighting with directional light pan and subject brightness controls.",
        ngc_feature_id="nvvfxrelighting",
        auto_dependencies=("nvvfxgreenscreen",),
        model_globs=(
            "relight_0thframe_perf_{sm}.engine.trtpkg",
            "relight_nthframe_perf_{sm}.engine.trtpkg",
        ),
        recommended=True,
        pipeline_integrated=True,
    ),
    FeaturePackageSpec(
        id="vfx_aigs_relighting",
        family="vfx",
        title="Combined AI Green Screen + Relighting",
        description="Fused segmentation and relighting SDK plugin.",
        ngc_feature_id="nvvfxaigsrelighting",
        auto_dependencies=(),
        model_globs=(),
        recommended=False,
        pipeline_integrated=False,
    ),
    FeaturePackageSpec(
        id="vfx_denoising",
        family="vfx",
        title="Video Denoising",
        description="Temporal webcam denoising with conservative and aggressive strengths.",
        ngc_feature_id="nvvfxdenoising",
        auto_dependencies=(),
        model_globs=("Denoise-con-{sm}.engine.trtpkg", "Denoise-agg-{sm}.engine.trtpkg"),
        recommended=False,
        pipeline_integrated=True,
    ),
    FeaturePackageSpec(
        id="vfx_artifact_reduction",
        family="vfx",
        title="Artifact Reduction",
        description="Reduces compression blockiness on low-bitrate webcam streams.",
        ngc_feature_id="nvvfxartifactreduction",
        auto_dependencies=(),
        model_globs=(),
        recommended=False,
        pipeline_integrated=False,
    ),
    FeaturePackageSpec(
        id="vfx_upscale",
        family="vfx",
        title="Video Upscaling",
        description="Fast spatial sharpening and resolution upscaling on GPU.",
        ngc_feature_id="nvvfxupscale",
        auto_dependencies=(),
        model_globs=(),
        recommended=False,
        pipeline_integrated=False,
    ),
    FeaturePackageSpec(
        id="vfx_video_superres",
        family="vfx",
        title="AI Video Super Resolution",
        description="Deep-learning resolution enhancement for cropped or sub-HD video inputs.",
        ngc_feature_id="nvvfxvideosuperres",
        auto_dependencies=(),
        model_globs=(),
        recommended=False,
        pipeline_integrated=True,
    ),
    FeaturePackageSpec(
        id="vfx_frame_generation",
        family="vfx",
        title="AI Video Frame Generation",
        description="Optical-flow intermediate frame synthesis.",
        ngc_feature_id="nvvfxvideoframegeneration",
        auto_dependencies=(),
        model_globs=(),
        recommended=False,
        pipeline_integrated=False,
    ),
    FeaturePackageSpec(
        id="vfx_true_hdr",
        family="vfx",
        title="AI TrueHDR",
        description="SDR-to-HDR tone expansion plugin.",
        ngc_feature_id="nvvfxtruehdr",
        auto_dependencies=(),
        model_globs=(),
        recommended=False,
        pipeline_integrated=False,
    ),
    FeaturePackageSpec(
        id="vfx_transfer",
        family="vfx",
        title="Visual Appearance Transfer",
        description="Experimental Maxine VFX transfer feature package.",
        ngc_feature_id="nvvfxtransfer",
        auto_dependencies=(),
        model_globs=(),
        recommended=False,
        pipeline_integrated=False,
    ),
    # --- Eye Contact & Augmented Reality (AR 1.2.0.0) ---
    FeaturePackageSpec(
        id="ar_gaze_redirection",
        family="ar",
        title="Eye Contact (Gaze Redirection)",
        description="Redirects gaze naturally toward the camera with optional lookaway and speaking mic gate.",
        ngc_feature_id="nvargazeredirection",
        auto_dependencies=("nvarfaceboxdetection", "nvarlandmarkdetection"),
        model_globs=(
            "gazeredir_encoder_fp16_multiprofile_{sm}.engine.trtpkg",
            "gazeredir_decoder_fp16_multiprofile_{sm}.engine.trtpkg",
        ),
        recommended=True,
        pipeline_integrated=True,
    ),
    FeaturePackageSpec(
        id="ar_face_box_detection",
        family="ar",
        title="Face Box Detection",
        description="GPU face bounding-box detector (automatically installed with Eye Contact).",
        ngc_feature_id="nvarfaceboxdetection",
        auto_dependencies=(),
        model_globs=(
            "face_detection_multiprofile_{sm}.engine.trtpkg",
            "face_and_landmark_detector_119_fp32_{sm}.engine.trtpkg",
        ),
        recommended=False,
        pipeline_integrated=False,
    ),
    FeaturePackageSpec(
        id="ar_landmark_detection",
        family="ar",
        title="Face Landmark Tracking",
        description="68/126-point facial landmark tracker (automatically installed with Eye Contact).",
        ngc_feature_id="nvarlandmarkdetection",
        auto_dependencies=("nvarfaceboxdetection",),
        model_globs=(
            "faceland_fp16_multiprofile_68_mode0_{sm}.engine.trtpkg",
            "faceland_fp16_multiprofile_68_mode1_{sm}.engine.trtpkg",
            "faceland_fp16_multiprofile_126_mode0_{sm}.engine.trtpkg",
            "faceland_fp16_multiprofile_126_mode1_{sm}.engine.trtpkg",
        ),
        recommended=False,
        pipeline_integrated=False,
    ),
    FeaturePackageSpec(
        id="ar_face_expressions",
        family="ar",
        title="Face Expression Estimation",
        description="3D blendshape facial expression estimation from webcam video.",
        ngc_feature_id="nvarfaceexpressions",
        auto_dependencies=("nvarfaceboxdetection", "nvarlandmarkdetection"),
        model_globs=(),
        recommended=False,
        pipeline_integrated=False,
    ),
    FeaturePackageSpec(
        id="ar_body_detection",
        family="ar",
        title="Body Bounding-Box Detection",
        description="Multi-person body bounding-box detection on GPU.",
        ngc_feature_id="nvarbodydetection",
        auto_dependencies=(),
        model_globs=(),
        recommended=False,
        pipeline_integrated=False,
    ),
    FeaturePackageSpec(
        id="ar_body_pose",
        family="ar",
        title="2D / 3D Body Pose Estimation",
        description="Skeletal keypoint tracking from monocular video.",
        ngc_feature_id="nvarbodyposeestimation",
        auto_dependencies=("nvarbodydetection",),
        model_globs=(),
        recommended=False,
        pipeline_integrated=False,
    ),
    FeaturePackageSpec(
        id="ar_lip_sync",
        family="ar",
        title="AI Lip Sync",
        description="Audio-driven lip movement synchronization.",
        ngc_feature_id="nvarlipsync",
        auto_dependencies=(),
        model_globs=(),
        recommended=False,
        pipeline_integrated=False,
    ),
    # --- Audio Effects (AFX 3.0.0) ---
    FeaturePackageSpec(
        id="afx_studio_voice",
        family="afx",
        title="Studio Voice",
        description="Broadcast-grade microphone voice enhancement.",
        ngc_feature_id="studio_voice",
        auto_dependencies=(),
        model_globs=(),
        recommended=False,
        pipeline_integrated=False,
    ),
    FeaturePackageSpec(
        id="afx_denoiser",
        family="afx",
        title="Audio Noise Removal",
        description="Real-time suppression of fan, keyboard, and ambient background noise.",
        ngc_feature_id="denoiser",
        auto_dependencies=(),
        model_globs=(),
        recommended=False,
        pipeline_integrated=False,
    ),
    FeaturePackageSpec(
        id="afx_dereverb",
        family="afx",
        title="Room Echo Removal (Dereverb)",
        description="Suppresses room reverberation on untreated desk or webcam microphones.",
        ngc_feature_id="dereverb",
        auto_dependencies=(),
        model_globs=(),
        recommended=False,
        pipeline_integrated=False,
    ),
    FeaturePackageSpec(
        id="afx_dereverb_denoiser",
        family="afx",
        title="Combined Dereverb + Denoiser",
        description="Joint noise and room-echo suppression in a single real-time pass.",
        ngc_feature_id="dereverb_denoiser",
        auto_dependencies=(),
        model_globs=(),
        recommended=False,
        pipeline_integrated=False,
    ),
    FeaturePackageSpec(
        id="afx_superres",
        family="afx",
        title="Audio Super Resolution",
        description="Bandwidth extension from narrowband to wideband/fullband voice.",
        ngc_feature_id="superres",
        auto_dependencies=(),
        model_globs=(),
        recommended=False,
        pipeline_integrated=False,
    ),
    FeaturePackageSpec(
        id="afx_speaker_focus",
        family="afx",
        title="Speaker Focus",
        description="Isolates the primary speaker while attenuating secondary background voices.",
        ngc_feature_id="speaker_focus",
        auto_dependencies=(),
        model_globs=(),
        recommended=False,
        pipeline_integrated=False,
    ),
)

_FEATURES_BY_NGC_ID: dict[tuple[str, str], FeaturePackageSpec] = {
    (spec.family, spec.ngc_feature_id): spec
    for spec in FEATURE_PACKAGES
    if spec.ngc_feature_id
}


def features_for_family(family: str) -> tuple[FeaturePackageSpec, ...]:
    """Return all catalog feature specs belonging to the given family."""
    return tuple(spec for spec in FEATURE_PACKAGES if spec.family == family)


def format_sm(compute_cap: tuple[int, int] | None, family: str = "vfx") -> str | None:
    """Format a supported (major, minor) CUDA capability into its SM token (e.g. '89')."""
    if compute_cap is None:
        return None
    sm = f"{compute_cap[0]}{compute_cap[1]}"
    if family == "afx":
        return sm if sm in afx_packages.GPU_CODES else None
    return sm if compute_cap in STUDIO_COMPUTE_CAPABILITIES else None


def _nonempty_file(path: Path) -> bool:
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def sdk_root_for(paths: AppPaths, family: str) -> Path:
    """Resolve the Portable-First SDK root directory for a Maxine family."""
    if family == "vfx":
        return paths.vfxsdk_dir
    if family == "ar":
        return paths.arsdk_dir
    if family == "afx":
        return paths.afxsdk_dir
    spec = SDK_CORES[family]
    return paths.nvidia_dir / spec.sdk_subdir


def is_core_installed(paths: AppPaths, spec: SdkCoreSpec) -> bool:
    """Check whether a Maxine SDK core and its shared CUDA/TensorRT runtime exist on disk."""
    sdk = sdk_root_for(paths, spec.family)
    if not _nonempty_file(sdk / spec.verify_relpath):
        return False
    if spec.family == "afx":
        external = sdk / "external"
        return (
            external.is_symlink() and external.readlink() == Path("../external")
            and all(_nonempty_file(sdk / name) for name in afx_packages.CORE_FILES)
        )
    if spec.family in ("vfx", "ar"):
        required = [
            sdk / "features/install_feature.sh",
            sdk / "external/cuda/lib/libcudart.so.12",
            sdk / "external/tensorrt/lib/libnvinfer.so.10",
        ]
        if spec.family == "ar":
            required.append(sdk / "lib/models/face_model3.nvf")
        if not all(_nonempty_file(p) for p in required):
            return False
        ext = sdk / "external"
        try:
            if not (ext.is_symlink() and os.readlink(ext) == "../external"):
                return False
        except OSError:
            return False
    return True


def _is_single_ngc_feature_installed(
    sdk: Path,
    family: str,
    ngc_feature_id: str,
    model_globs: tuple[str, ...],
    sm: str,
) -> bool:
    lib_dir = sdk / "features" / ngc_feature_id / "lib"
    libs = list(lib_dir.glob("*.so*"))
    if not libs:
        return False
    for plugin in libs:
        linked = sdk / "lib" / plugin.name
        try:
            if not (_nonempty_file(plugin) and linked.is_file() and plugin.samefile(linked)):
                return False
        except OSError:
            return False

    models_dir = sdk / "lib/models"
    if model_globs:
        for pattern in model_globs:
            resolved_glob = pattern.format(sm=sm)
            if not any(_nonempty_file(candidate) for candidate in models_dir.glob(resolved_glob)):
                return False
        return True

    if (family, ngc_feature_id) == ("vfx", "nvvfxbackgroundblur"):
        return True

    manifest = sdk / "features" / ngc_feature_id / f".models-sm{sm}"
    if not manifest.is_file():
        return False
    try:
        recorded = [line.strip() for line in manifest.read_text(encoding="utf-8").splitlines() if line.strip()]
    except OSError:
        return False
    return all(_nonempty_file(models_dir / name) for name in recorded)


def is_feature_installed(
    paths: AppPaths,
    spec: FeaturePackageSpec,
    compute_cap: tuple[int, int] | None,
) -> bool:
    """Check whether a feature package (and any auto-dependencies) is installed for the active GPU."""
    if spec.family == "cpu":
        return model_path(paths.local_dir).is_file()

    core_spec = SDK_CORES.get(spec.family)
    if core_spec is None or not spec.ngc_feature_id:
        return False
    sm = format_sm(compute_cap, spec.family)
    if sm is None or not is_core_installed(paths, core_spec):
        return False

    sdk = sdk_root_for(paths, spec.family)
    if spec.family == "afx":
        return afx_packages.feature_ready(sdk, spec.ngc_feature_id, sm)
    if not _is_single_ngc_feature_installed(sdk, spec.family, spec.ngc_feature_id, spec.model_globs, sm):
        return False

    for dep_ngc_id in spec.auto_dependencies:
        dep_spec = _FEATURES_BY_NGC_ID.get((spec.family, dep_ngc_id))
        dep_globs = dep_spec.model_globs if dep_spec is not None else ()
        if not _is_single_ngc_feature_installed(sdk, spec.family, dep_ngc_id, dep_globs, sm):
            return False
    return True
