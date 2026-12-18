"""Shared processing choices for the live microphone and local samples."""

from dataclasses import dataclass

AFX_SAMPLE_RATES = (16_000, 48_000)
STUDIO_VOICE_EFFECT = "studio_voice_low_latency"
MIC_PROFILES = ("Natural", "Bright", "Vibrant", "Flat", "Full", "Thin", "Warm")


@dataclass(frozen=True, slots=True)
class AfxSettings:
    sample_rate: int = 48_000
    noise_removal: bool = False
    room_echo_removal: bool = False
    denoiser_version: int = 1
    strength: int = 100
    studio_voice: bool = False
    mic_profile: int = -1

    def __post_init__(self) -> None:
        if self.sample_rate not in AFX_SAMPLE_RATES:
            raise ValueError(f"Unsupported AFX sample rate: {self.sample_rate}")

        if self.denoiser_version not in (1, 2):
            raise ValueError(f'Unsupported Denoiser version: {self.denoiser_version}')
        if type(self.strength) is not int or not 0 <= self.strength <= 100:
            raise ValueError('AFX strength must be an integer from 0 to 100')

        if type(self.mic_profile) is not int or not -1 <= self.mic_profile < len(MIC_PROFILES) - 1:
            raise ValueError(f"Unsupported microphone profile: {self.mic_profile}")
        if self.studio_voice and self.sample_rate != 48_000:
            raise ValueError("Studio Voice Low Latency requires 48 kHz")

    @property
    def bypass(self) -> bool:
        return not (self.cleanup_enabled or self.studio_voice)

    @property
    def cleanup_enabled(self) -> bool:
        return self.noise_removal or self.room_echo_removal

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
        profile = raw.get("mic_profile")
        return cls(
            sample_rate=rate if type(rate) is int and rate in AFX_SAMPLE_RATES else 48_000,
            noise_removal=raw.get("noise_removal", raw.get("bypass") is False) is True,
            room_echo_removal=raw.get("room_echo_removal") is True,
            denoiser_version=version if type(version) is int and version in (1, 2) else 1,
            studio_voice=rate != 16_000 and raw.get("studio_voice") is True,
            mic_profile=profile if type(profile) is int and -1 <= profile < len(MIC_PROFILES) - 1 else -1,
            strength=strength if type(strength) is int and 0 <= strength <= 100 else 100,
        )
