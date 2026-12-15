"""Device-local VRAM checks for native NVIDIA SDK effect loads."""

import ctypes

_GIB = 1024**3
AR_MIN_FREE_VRAM = (6 * _GIB + 4) // 5  # 1.2 GiB rounded up to a whole byte
VFX_MIN_FREE_VRAM = _GIB


def require_free_vram(cudart: ctypes.CDLL, gpu_id: int, minimum_bytes: int, operation: str) -> None:
    """Raise before entering the SDK if free memory cannot be verified or is too low."""
    try:
        mem_get_info = cudart.cudaMemGetInfo
    except AttributeError as exc:
        raise RuntimeError(f"{operation}: cudaMemGetInfo is unavailable on CUDA device {gpu_id}") from exc
    mem_get_info.argtypes = [ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_size_t)]
    mem_get_info.restype = ctypes.c_int

    # CUDA's current device is thread-local and cudaMemGetInfo has no device argument.
    status = cudart.cudaSetDevice(gpu_id)
    if status != 0:
        raise RuntimeError(f"{operation}: cudaSetDevice({gpu_id}) failed with CUDA error {status}")
    free, total = ctypes.c_size_t(), ctypes.c_size_t()
    status = mem_get_info(ctypes.byref(free), ctypes.byref(total))
    if status != 0:
        raise RuntimeError(f"{operation}: cudaMemGetInfo on CUDA device {gpu_id} failed with CUDA error {status}")
    if free.value < minimum_bytes:
        raise RuntimeError(
            f"{operation}: CUDA device {gpu_id} has {free.value / _GIB:.2f} GiB free "
            f"({minimum_bytes / _GIB:.2f} GiB required)"
        )
