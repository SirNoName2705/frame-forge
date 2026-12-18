"""Run AFX on a 48 kHz transport using the selected model rate."""

from collections.abc import Iterable, Iterator
from contextlib import closing

import numpy as np
from numpy.typing import NDArray

from frame_forge.afx_settings import STUDIO_VOICE_EFFECT, AfxSettings
from frame_forge.config import RuntimeConfig
from frame_forge.effects.afx_denoiser import AfxDenoiserError, AfxDenoiserSession, _validate_pcm

# Windowed sinc at the Nyquist frequency of the 16 kHz model. The same
# low-pass filter prevents aliasing on decimation and images on interpolation.
_TAPS = np.sinc(np.arange(-45, 46) / 3) * np.hamming(91)
_TAPS /= _TAPS.sum()


class _LowPass:
    def __init__(self) -> None:
        self._history = np.zeros(_TAPS.size - 1, dtype=np.float32)

    def filter(self, block: NDArray[np.float32]) -> NDArray[np.float32]:
        if not block.size:
            return block
        samples = np.concatenate((self._history, block))
        self._history = samples[-self._history.size:].copy()
        return np.convolve(samples, _TAPS, mode="valid").astype(np.float32)


class AfxPipelineSession(AfxDenoiserSession):
    """Own the model and rate conversion state for one source stream."""

    def __init__(self, config: RuntimeConfig, settings: AfxSettings) -> None:
        if settings.studio_voice and settings.cleanup_enabled:
            raise AfxDenoiserError("Studio Voice and Audio Cleanup currently require separate use")
        effect = STUDIO_VOICE_EFFECT if settings.studio_voice else settings.cleanup_effect
        self._rate_ratio = 3 if not settings.bypass and settings.sample_rate == 16_000 else 1
        self._downsample = _LowPass()
        self._upsample = _LowPass()
        super().__init__(
            config, bypass=settings.bypass, sample_rate=settings.sample_rate,
            denoiser_version=settings.denoiser_version if effect == "denoiser" else 1,
            strength=settings.strength, effect=effect,
            mic_profile=settings.mic_profile if settings.studio_voice else -1,
        )

    @property
    def transport_block_samples(self) -> tuple[int | None, int | None]:
        if self.input_samples is None or self.output_samples is None:
            return None, None
        return self.input_samples * self._rate_ratio, self.output_samples * self._rate_ratio

    def process_blocks(
        self, chunks: Iterable[NDArray[np.float32]],
    ) -> Iterator[NDArray[np.float32]]:
        if self._rate_ratio == 1:
            yield from super().process_blocks(chunks)
            return

        consumed = emitted = 0

        def model_chunks() -> Iterator[NDArray[np.float32]]:
            nonlocal consumed
            for block in chunks:
                _validate_pcm(block)
                offset = (2 - consumed) % 3
                consumed += block.size
                yield np.clip(self._downsample.filter(block)[offset::3], -1, 1)
            if remainder := consumed % 3:
                tail = self._downsample.filter(np.zeros(3 - remainder, dtype=np.float32))
                yield np.clip(tail[-1:], -1, 1)

        with closing(super().process_blocks(model_chunks())) as processed:
            for block in processed:
                expanded = np.zeros(block.size * 3, dtype=np.float32)
                expanded[::3] = 3 * block
                count = min(expanded.size, consumed - emitted)
                emitted += count
                yield np.clip(self._upsample.filter(expanded)[:count], -1, 1)
