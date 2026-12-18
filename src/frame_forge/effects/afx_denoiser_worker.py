"""Own the AFX SDK and its CUDA device on one worker thread."""

import ctypes
import json
import os
import socket
import sys
from contextlib import closing, suppress
from pathlib import Path

_FloatChannels = ctypes.POINTER(ctypes.POINTER(ctypes.c_float))
_AFX_ERRORS = {
    2: "invalid handle",
    3: "invalid parameter",
    4: "immutable parameter",
    6: "effect unavailable; check the feature library and its dependencies",
    8: "model could not be loaded",
    9: "model not loaded",
    10: "incompatible model",
    11: "unsupported GPU",
    12: "no supported GPU found",
    13: "wrong GPU",
    14: "CUDA operation failed",
    15: "invalid operation",
    16: "unsupported CUDA runtime",
}


def _check_afx(status: int, operation: str) -> None:
    if status:
        detail = _AFX_ERRORS.get(status, "operation failed")
        raise RuntimeError(f"{operation}: AFX status {status} ({detail})")


class _NativeDenoiser:
    def __init__(
        self, gpu_id: int, core_library: Path, feature_library: Path, runtime_lib_dir: Path,
        sample_rate: int = 48_000, denoiser_version: int = 1, effect: str = "denoiser",
    ) -> None:
        self._sample_rate = sample_rate
        self._version = denoiser_version
        self._effect = effect
        self._handle = ctypes.c_void_p()
        cuda = ctypes.CDLL(str(runtime_lib_dir / "libcudart.so.12"))
        cuda.cudaSetDevice.argtypes = [ctypes.c_int]
        cuda.cudaSetDevice.restype = ctypes.c_int
        cuda.cudaGetErrorString.argtypes = [ctypes.c_int]
        cuda.cudaGetErrorString.restype = ctypes.c_char_p
        if status := cuda.cudaSetDevice(gpu_id):
            message = cuda.cudaGetErrorString(status) or b"unknown CUDA error"
            raise RuntimeError(f"cudaSetDevice({gpu_id}): CUDA error {status} ({message.decode(errors='replace')})")
        self._cuda = cuda

        # The feature resolves TensorRT plugin symbols from the core's dependencies.
        self._core = ctypes.CDLL(str(core_library), mode=ctypes.RTLD_GLOBAL)
        handle, selector, u32 = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint
        for symbol, argtypes in (
            ("NvAFX_CreateEffect", [selector, ctypes.POINTER(handle)]),
            ("NvAFX_DestroyEffect", [handle]),
            ("NvAFX_SetU32", [handle, selector, u32]),
            ("NvAFX_SetFloat", [handle, selector, ctypes.c_float]),
            ("NvAFX_SetFloatList", [handle, selector, ctypes.POINTER(ctypes.c_float), u32]),
            ("NvAFX_SetString", [handle, selector, ctypes.c_char_p]),
            ("NvAFX_Load", [handle]),
            ("NvAFX_GetU32", [handle, selector, ctypes.POINTER(u32)]),
            ("NvAFX_Run", [handle, _FloatChannels, _FloatChannels, u32, u32]),
        ):
            function = getattr(self._core, symbol)
            function.argtypes = argtypes
            function.restype = ctypes.c_int
        # Resolve feature dependencies now so missing symbols surface as loader errors.
        self._feature = ctypes.CDLL(str(feature_library))

    def load(self, model: Path, mic_profile: int = -1, profile_model: Path | None = None) -> tuple[int, int]:
        _check_afx(
            self._core.NvAFX_CreateEffect(self._effect.encode(), ctypes.byref(self._handle)),
            "NvAFX_CreateEffect",
        )
        if not self._handle:
            raise RuntimeError("NvAFX_CreateEffect returned an empty handle")

        _check_afx(
            self._core.NvAFX_SetString(self._handle, b"model_path", os.fsencode(model)),
            f"NvAFX_SetString(model_path={model})",
        )
        for selector, value in ((b"input_sample_rate", self._sample_rate), (b"num_streams", 1)):
            _check_afx(
                self._core.NvAFX_SetU32(self._handle, selector, value),
                f"NvAFX_SetU32({selector.decode()}={value})",
            )
        if self._version == 2:
            _check_afx(
                self._core.NvAFX_SetU32(self._handle, b"effect_version", 2),
                "NvAFX_SetU32(effect_version=2)",
            )
        if mic_profile != -1:
            if profile_model is None:
                raise RuntimeError("Studio Voice microphone profile model missing")
            _check_afx(
                self._core.NvAFX_SetString(self._handle, b"mic_profile_model", os.fsencode(profile_model)),
                "NvAFX_SetString(mic_profile_model)",
            )
        _check_afx(self._core.NvAFX_Load(self._handle), f"NvAFX_Load({model})")
        if mic_profile != -1:
            _check_afx(
                self._core.NvAFX_SetU32(self._handle, b"mic_profile_id", mic_profile),
                f"NvAFX_SetU32(mic_profile_id={mic_profile})",
            )

        input_channels = self._get_u32(b"num_input_channels")
        output_channels = self._get_u32(b"num_output_channels")
        output_rate = self._get_u32(b"output_sample_rate")
        if (input_channels, output_channels, output_rate) != (1, 1, self._sample_rate):
            raise RuntimeError(
                f"Expected a {self._sample_rate} Hz mono {self._effect}; SDK reported {input_channels} input channels, "
                f"{output_channels} output channels and {output_rate} Hz output"
            )
        input_samples = self._get_u32(b"num_samples_per_input_frame")
        output_samples = self._get_u32(b"num_samples_per_output_frame")
        if not input_samples or input_samples != output_samples:
            raise RuntimeError(
                f"Expected matching non-empty AFX blocks, got {input_samples} in, {output_samples} out"
            )
        return input_samples, output_samples

    def set_strength(self, strength: int) -> None:
        ratio = ctypes.c_float(strength / 100)
        if self._version == 2:
            status = self._core.NvAFX_SetFloatList(self._handle, b"intensity_ratio", ctypes.byref(ratio), 1)
        else:
            status = self._core.NvAFX_SetFloat(self._handle, b"intensity_ratio", ratio)
        _check_afx(status, "Set intensity_ratio")

    def run(self, pcm: bytes, sample_count: int) -> ctypes.Array:
        buffer_type = ctypes.c_float * sample_count
        samples_in = buffer_type.from_buffer_copy(pcm)
        samples_out = buffer_type()
        channel_array = ctypes.POINTER(ctypes.c_float) * 1
        _check_afx(
            self._core.NvAFX_Run(
                self._handle, channel_array(samples_in), channel_array(samples_out), sample_count, 1,
            ),
            "NvAFX_Run",
        )
        return samples_out

    def _get_u32(self, selector: bytes) -> int:
        result = ctypes.c_uint()
        _check_afx(
            self._core.NvAFX_GetU32(self._handle, selector, ctypes.byref(result)),
            f"NvAFX_GetU32({selector.decode()})",
        )
        return result.value

    def close(self) -> None:
        if self._handle:
            handle = self._handle
            self._handle = ctypes.c_void_p()
            _check_afx(self._core.NvAFX_DestroyEffect(handle), "NvAFX_DestroyEffect")


def _send_response(connection: socket.socket, **values: str | int) -> None:
    connection.sendall(json.dumps(values).encode() + b"\n")


def _serve(
    connection: socket.socket,
    gpu_id: int,
    core_library: Path,
    feature_library: Path,
    runtime_lib_dir: Path,
    model: Path,
    sample_rate: int = 48_000, denoiser_version: int = 1, strength: int = 100, effect_name: str = "denoiser",
    mic_profile: int = -1, profile_model: Path | None = None,
) -> None:
    with connection.makefile("rb") as commands:
        try:
            with closing(_NativeDenoiser(
                gpu_id, core_library, feature_library, runtime_lib_dir, sample_rate, denoiser_version, effect_name,
            )) as effect:
                input_samples, output_samples = effect.load(model, mic_profile, profile_model)
                if strength != 100:
                    effect.set_strength(strength)
                _send_response(connection, input_samples=input_samples, output_samples=output_samples)
                block_bytes = input_samples * ctypes.sizeof(ctypes.c_float)
                while (command := commands.readline()) and command != b"close\n":
                    if command.startswith(b"strength "):
                        effect.set_strength(int(command.split()[1]))
                        _send_response(connection)
                        continue
                    if command != b"run\n":
                        raise RuntimeError("Unrecognized AFX worker command")
                    pcm = commands.read(block_bytes)
                    if len(pcm) != block_bytes:
                        raise RuntimeError("Incomplete PCM input from caller during NvAFX_Run")
                    output = effect.run(pcm, input_samples)
                    _send_response(connection)
                    connection.sendall(output)
            if command:
                _send_response(connection)
        except (AttributeError, OSError, RuntimeError) as exc:
            error = str(exc)
            if exc.__context__ is not None:
                error = f"{exc.__context__}; {error}"
            with suppress(OSError):
                _send_response(connection, error=error)


if __name__ == "__main__":
    fd, gpu, core, feature, runtime, model_path, rate, version, intensity, effect_name, profile, profile_path = sys.argv[1:]
    with socket.socket(fileno=int(fd)) as channel:
        _serve(
            channel, int(gpu), Path(core), Path(feature), Path(runtime), Path(model_path),
            int(rate), int(version), int(intensity), effect_name, int(profile),
            Path(profile_path) if profile_path else None,
        )
