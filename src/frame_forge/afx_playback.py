"""Playback of the AFX demo PCM stream on the default PipeWire output."""

import os
import select
import shutil
import subprocess
from collections.abc import Iterable
from tempfile import TemporaryFile
from threading import Event
from time import monotonic
from typing import BinaryIO

import numpy as np
from numpy.typing import NDArray

_POLL_INTERVAL = 0.05
_PLAYBACK_TIMEOUT = 5.0
_TERMINATE_TIMEOUT = 0.5


class AfxPlaybackError(RuntimeError):
    """The demo could not play on the default desktop audio output."""


def play_afx_blocks(chunks: Iterable[NDArray[np.float32]], *, stop_event: Event) -> bool:
    """Play 48 kHz mono float32 blocks, returning False if stopped or True after drain.

    Call from the demo worker while the source and AFX session are open. The
    caller owns those resources and can set stop_event from another thread.
    Playback failures raise AfxPlaybackError. Errors from chunks propagate.
    """
    if stop_event.is_set():
        return False
    executable = shutil.which("pw-play")
    if executable is None:
        raise AfxPlaybackError("pw-play is required for demo playback but was not found")

    # Capture diagnostics without a second pipe that can block the player.
    with TemporaryFile() as diagnostics:
        try:
            player = subprocess.Popen(
                [executable, "--raw", "--rate", "48000", "--channels", "1", "--format", "f32", "-"],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=diagnostics, bufsize=0,
            )
        except OSError as exc:
            raise AfxPlaybackError(f"Could not start pw-play: {exc}") from exc

        with player:
            try:
                return _play(player, diagnostics, chunks, stop_event)
            finally:
                _reap_player(player)


def _play(
    player: subprocess.Popen[bytes], diagnostics: BinaryIO,
    chunks: Iterable[NDArray[np.float32]], stop_event: Event,
) -> bool:
    assert player.stdin is not None
    pipe = player.stdin.fileno()
    try:
        os.set_blocking(pipe, False)
        ready = select.poll()
        ready.register(pipe, select.POLLOUT)
    except OSError as exc:
        raise AfxPlaybackError(f"Could not prepare pw-play input: {exc}") from exc

    blocks = iter(chunks)
    while not stop_event.is_set():
        status = player.poll()
        if status is not None:
            raise _player_error(f"pw-play exited before end of audio (status {status})", diagnostics)
        samples = next(blocks, None)
        if samples is None:
            player.stdin.close()
            return _wait_for_drain(player, diagnostics, stop_event)

        # AFX output can be read-only and the last block can be short.
        pending = memoryview(samples.tobytes())
        deadline = monotonic() + _PLAYBACK_TIMEOUT
        while pending and not stop_event.is_set():
            try:
                written = os.write(pipe, pending)
            except BlockingIOError:
                if monotonic() >= deadline:
                    raise _player_error("Timed out writing to the default audio output", diagnostics)
                ready.poll(int(_POLL_INTERVAL * 1000))
            except OSError as exc:
                raise _player_error(f"Could not send audio to pw-play: {exc}", diagnostics) from exc
            else:
                pending = pending[written:]
                deadline = monotonic() + _PLAYBACK_TIMEOUT

    return False


def _wait_for_drain(
    player: subprocess.Popen[bytes], diagnostics: BinaryIO, stop_event: Event,
) -> bool:
    deadline = monotonic() + _PLAYBACK_TIMEOUT
    while not stop_event.is_set():
        status = player.poll()
        if status == 0:
            return True
        if status is not None:
            raise _player_error(f"pw-play failed (status {status})", diagnostics)
        if monotonic() >= deadline:
            raise _player_error("Timed out waiting for the default audio output", diagnostics)
        stop_event.wait(_POLL_INTERVAL)
    return False


def _player_error(message: str, diagnostics: BinaryIO) -> AfxPlaybackError:
    detail = os.pread(diagnostics.fileno(), 4096, 0).decode(errors="replace").strip()
    return AfxPlaybackError(f"{message}: {detail}" if detail else message)


def _reap_player(player: subprocess.Popen[bytes]) -> None:
    if player.poll() is None:
        player.terminate()
        # Also unblock pw-play if it is waiting for PCM on stdin.
        if player.stdin is not None:
            player.stdin.close()
        try:
            player.wait(timeout=_TERMINATE_TIMEOUT)
        except subprocess.TimeoutExpired:
            player.kill()
            player.wait()
