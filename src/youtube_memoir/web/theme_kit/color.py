"""Color math: OKLab/OKLCH <-> sRGB, gamut mapping, compositing, WCAG 2 contrast, deltaE OK.

Formulas:
- OKLab: Bjorn Ottosson, https://bottosson.github.io/posts/oklab/ (matrices as in CSS Color 4).
- sRGB transfer and WCAG relative luminance: WCAG 2.2 definition of relative luminance
  (threshold 0.04045, https://www.w3.org/TR/WCAG22/#dfn-relative-luminance).
- Gamut mapping: chroma reduction at constant L and h by binary search, then clipping. Simpler than
  the CSS Color 4 algorithm (which also clips within a JND); output is checked by contrast anyway.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

RGB = tuple[float, float, float]  # sRGB, gamma-encoded, 0..1


@dataclass(frozen=True)
class Rgba:
    """An 8-bit sRGB color with optional alpha (0..1)."""

    r: int
    g: int
    b: int
    a: float = 1.0

    @property
    def rgb(self) -> RGB:
        return (self.r / 255, self.g / 255, self.b / 255)

    def hex(self) -> str:
        base = f"#{self.r:02x}{self.g:02x}{self.b:02x}"
        return base if self.a >= 1 else f"{base}{round(self.a * 255):02x}"


def parse_hex(value: str) -> Rgba:
    v = value.strip().lstrip("#")
    if len(v) not in (6, 8) or any(c not in "0123456789abcdefABCDEF" for c in v):
        raise ValueError(f"not a #rrggbb or #rrggbbaa color: {value!r}")
    a = int(v[6:8], 16) / 255 if len(v) == 8 else 1.0
    return Rgba(int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16), a)


def to_8bit(rgb: RGB, a: float = 1.0) -> Rgba:
    r, g, b = (min(255, max(0, round(c * 255))) for c in rgb)
    return Rgba(r, g, b, a)


# sRGB transfer ---------------------------------------------------------------------------------
def to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def from_linear(c: float) -> float:
    return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1 / 2.4)) - 0.055


# OKLab -----------------------------------------------------------------------------------------
def srgb_to_oklab(rgb: RGB) -> tuple[float, float, float]:
    r, g, b = (to_linear(c) for c in rgb)
    l_ = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m_ = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s_ = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = (math.copysign(abs(x) ** (1 / 3), x) for x in (l_, m_, s_))
    return (
        0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
        1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
        0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_,
    )


def oklab_to_linear(lab: tuple[float, float, float]) -> RGB:
    L, a, b = lab
    l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (
        4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
        -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
        -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_,
    )


def oklab_to_srgb(lab: tuple[float, float, float]) -> RGB:
    r, g, b = (from_linear(c) if c >= 0 else -from_linear(-c) for c in oklab_to_linear(lab))
    return (r, g, b)


def srgb_to_oklch(rgb: RGB) -> tuple[float, float, float]:
    L, a, b = srgb_to_oklab(rgb)
    c = math.hypot(a, b)
    h = math.degrees(math.atan2(b, a)) % 360 if c > 1e-6 else 0.0
    return (L, c, h)


def oklch_to_oklab(lch: tuple[float, float, float]) -> tuple[float, float, float]:
    L, c, h = lch
    return (L, c * math.cos(math.radians(h)), c * math.sin(math.radians(h)))


def _in_gamut(rgb: RGB, eps: float = 1e-6) -> bool:
    return all(-eps <= c <= 1 + eps for c in rgb)


def oklch_to_rgb(L: float, c: float, h: float) -> Rgba:
    """OKLCH to 8-bit sRGB, reducing chroma at constant L and h until in gamut."""
    L = min(1.0, max(0.0, L))
    rgb = oklab_to_srgb(oklch_to_oklab((L, c, h)))
    if not _in_gamut(rgb):
        lo, hi = 0.0, c
        for _ in range(24):
            mid = (lo + hi) / 2
            if _in_gamut(oklab_to_srgb(oklch_to_oklab((L, mid, h)))):
                lo = mid
            else:
                hi = mid
        rgb = oklab_to_srgb(oklch_to_oklab((L, lo, h)))
    return to_8bit(tuple(min(1.0, max(0.0, x)) for x in rgb))  # type: ignore[arg-type]


def oklch_of(color: Rgba) -> tuple[float, float, float]:
    return srgb_to_oklch(color.rgb)


# Compositing and contrast ------------------------------------------------------------------------
def over(fg: Rgba, bg: Rgba) -> Rgba:
    """Source-over composite of fg (with alpha) on an opaque bg, in gamma-encoded sRGB as browsers do."""
    a = fg.a
    return to_8bit(tuple(f * a + b * (1 - a) for f, b in zip(fg.rgb, bg.rgb, strict=True)))  # type: ignore[arg-type]


def luminance(color: Rgba) -> float:
    r, g, b = (to_linear(c) for c in color.rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: Rgba, b: Rgba) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def delta_e_ok(a: Rgba, b: Rgba) -> float:
    return math.dist(srgb_to_oklab(a.rgb), srgb_to_oklab(b.rgb))


BLACK = Rgba(0, 0, 0)
WHITE = Rgba(255, 255, 255)
