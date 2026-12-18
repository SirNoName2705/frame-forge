"""Shared processing choices for the live microphone and local samples."""

from dataclasses import dataclass

AFX_SAMPLE_RATES = (16_000, 48_000)


@dataclass(frozen=True, slots=True)
class AfxSettings:
    sample_rate: int = 48_000
    bypass: bool = True

    def __post_init__(self) -> None:
        if self.sample_rate not in AFX_SAMPLE_RATES:
            raise ValueError(f"Unsupported AFX sample rate: {self.sample_rate}")

    @classmethod
    def from_mapping(cls, raw: object) -> "AfxSettings":
        if not isinstance(raw, dict):
            return cls()
        rate = raw.get("sample_rate")
        return cls(
            sample_rate=rate if type(rate) is int and rate in AFX_SAMPLE_RATES else 48_000,
            bypass=raw.get("bypass") is not False,
        )
