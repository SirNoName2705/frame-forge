"""Shared processing choices for the live microphone and local samples."""

from dataclasses import dataclass

AFX_SAMPLE_RATES = (16_000, 48_000)


@dataclass(frozen=True, slots=True)
class AfxSettings:
    sample_rate: int = 48_000
    bypass: bool = True
    denoiser_version: int = 1
    strength: int = 100

    def __post_init__(self) -> None:
        if self.sample_rate not in AFX_SAMPLE_RATES:
            raise ValueError(f"Unsupported AFX sample rate: {self.sample_rate}")

        if self.denoiser_version not in (1, 2):
            raise ValueError(f'Unsupported Denoiser version: {self.denoiser_version}')
        if type(self.strength) is not int or not 0 <= self.strength <= 100:
            raise ValueError('AFX strength must be an integer from 0 to 100')

    @classmethod
    def from_mapping(cls, raw: object) -> "AfxSettings":
        if not isinstance(raw, dict):
            return cls()
        rate = raw.get("sample_rate")
        version = raw.get("denoiser_version")
        strength = raw.get("strength")
        return cls(
            sample_rate=rate if type(rate) is int and rate in AFX_SAMPLE_RATES else 48_000,
            bypass=raw.get("bypass") is not False,
            denoiser_version=version if type(version) is int and version in (1, 2) else 1,
            strength=strength if type(strength) is int and 0 <= strength <= 100 else 100,
        )
