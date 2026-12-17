"""CUDA device lookup without initializing an SDK session."""

import ctypes


def cuda_device(index: int) -> tuple[str, tuple[int, int] | None]:
    """Resolve the same CUDA ordinal as the installer, including CUDA_VISIBLE_DEVICES."""
    try:
        cuda = ctypes.CDLL("libcuda.so.1")
        device = ctypes.c_int()
        major, minor = ctypes.c_int(), ctypes.c_int()
        name = ctypes.create_string_buffer(256)
        if (
            cuda.cuInit(0) == 0
            and cuda.cuDeviceGet(ctypes.byref(device), index) == 0
            and cuda.cuDeviceGetName(name, len(name), device) == 0
            and cuda.cuDeviceComputeCapability(ctypes.byref(major), ctypes.byref(minor), device) == 0
        ):
            return name.value.decode(errors="replace"), (major.value, minor.value)
    except (OSError, AttributeError):
        pass
    return "", None
