"""Shared processing choices for the live microphone and local samples."""

from dataclasses import dataclass

AFX_SAMPLE_RATES = (16_000, 48_000)


@dataclass(frozen=True, slots=True)
class AfxSettings:
    sample_rate: int = 48_000
    noise_removal: bool = False
    room_echo_removal: bool = False
    denoiser_version: int = 1
    strength: int = 100

    def __post_init__(self) -> None:
        if self.sample_rate not in AFX_SAMPLE_RATES:
            raise ValueError(f"Unsupported AFX sample rate: {self.sample_rate}")

        if self.denoiser_version not in (1, 2):
            raise ValueError(f'Unsupported Denoiser version: {self.denoiser_version}')
        if type(self.strength) is not int or not 0 <= self.strength <= 100:
            raise ValueError('AFX strength must be an integer from 0 to 100')

    @property
    def bypass(self) -> bool:
        return not (self.noise_removal or self.room_echo_removal)

    @property
    def cleanup_effect(self) -> str:
        if self.room_echo_removal:
            return "dereverb_denoiser" if self.noise_removal else "dereverb"
        return "denoiser"

    @classmethod
    def from_mapping(cls, raw: object) -> "AfxSettings":
        if not isinstance(raw, dict):
            return cls()
        rate = raw.get("sample_rate")
        version = raw.get("denoiser_version")
        strength = raw.get("strength")
        return cls(
            sample_rate=rate if type(rate) is int and rate in AFX_SAMPLE_RATES else 48_000,
            noise_removal=raw.get("noise_removal", raw.get("bypass") is False) is True,
            room_echo_removal=raw.get("room_echo_removal") is True,
            denoiser_version=version if type(version) is int and version in (1, 2) else 1,
            strength=strength if type(strength) is int and 0 <= strength <= 100 else 100,
        )
