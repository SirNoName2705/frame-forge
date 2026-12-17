"""Local WAV input for the AFX demo."""

import os
import stat
import wave
from collections.abc import Iterator
from contextlib import ExitStack, closing, contextmanager

import numpy as np
from numpy.typing import NDArray

_FORMAT = "48 kHz mono 16-bit PCM WAV"


class AfxWavError(RuntimeError):
    """The selected WAV file could not be opened or read by the demo."""


@contextmanager
def open_afx_wav(
    path: str | os.PathLike[str], *, block_frames: int = 480,
) -> Iterator[Iterator[NDArray[np.float32]]]:
    """Open one local clip and yield its normalized PCM blocks.

    The final block may be shorter than block_frames. Consume the iterator
    within the context, which also closes the file on early exit.
    """
    if block_frames <= 0:
        raise ValueError("WAV block size must be positive")

    with ExitStack() as resources:
        try:
            file = resources.enter_context(open(path, "rb", opener=_open_nonblocking))
            if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                raise AfxWavError("Choose a regular local WAV file")
            wav = resources.enter_context(wave.open(file, "rb"))
        except (OSError, ValueError) as exc:
            raise AfxWavError(f"Could not open WAV file: {exc}") from exc
        except EOFError as exc:
            raise AfxWavError(f"Incomplete WAV header. Choose a {_FORMAT} file") from exc
        except wave.Error as exc:
            raise AfxWavError(f"Choose a {_FORMAT} file ({exc})") from exc

        if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth(), wav.getcomptype()) != (
            48_000, 1, 2, "NONE",
        ):
            raise AfxWavError(f"Choose a {_FORMAT} file")

        yield resources.enter_context(closing(_read_blocks(wav, block_frames)))


def _open_nonblocking(path: str, flags: int) -> int:
    # Selecting a FIFO must not make the worker wait for a writer.
    return os.open(path, flags | os.O_NONBLOCK)


def _read_blocks(wav: wave.Wave_read, block_frames: int) -> Iterator[NDArray[np.float32]]:
    remaining = wav.getnframes()
    while True:
        try:
            raw = wav.readframes(block_frames)
        except (OSError, EOFError) as exc:
            raise AfxWavError(f"Could not read WAV audio: {exc}") from exc

        frames = min(block_frames, remaining)
        if len(raw) != frames * 2:
            raise AfxWavError("Incomplete WAV audio data")
        if not raw:
            return

        remaining -= frames
        # wave.readframes returns multi-byte samples in native byte order.
        yield np.frombuffer(raw, dtype=np.int16).astype(np.float32) / np.float32(32_768)
