"""Seeds and style to role colors, with measured WCAG 2 contrast (DESIGN D4 to D7, pairing table).

`resolve()` solves roles in the order given in DESIGN.md. `audit()` independently measures every
declared pair of a resolved variant; tests sweep seeds through both.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from .color import BLACK, WHITE, Rgba, contrast, delta_e_ok, oklch_of, oklch_to_rgb, over, parse_hex
from .model import Theme

TEXT = {"standard": 4.5, "more": 7.0}
UI = {"standard": 3.0, "more": 4.5}
STEP = 0.005
GLASS_MIN, GLASS_MAX = 0.60, 0.97
BLUR = "blur(18px) saturate(1.2)"
STATUS_HUES = {"danger": 25.0, "warning": 75.0, "success": 150.0, "info": 245.0}
TEXT_ROLES = ("text", "text-2", "text-3")

# Role names in emission order (also the set allowed in [light.roles] / [dark.roles]).
ROLES = (
    "bg",
    "glow-1",
    "glow-2",
    "panel",
    "panel-solid",
    "overlay",
    "overlay-solid",
    "raised",
    "raised-hover",
    "bar",
    "input",
    "text",
    "text-2",
    "text-3",
    "accent",
    "accent-hover",
    "on-accent",
    "accent-text",
    "accent-subtle",
    *[f"{s}{suffix}" for s in STATUS_HUES for suffix in ("", "-subtle")],
    "line",
    "outline",
    "control-border",
    "focus",
)


@dataclass
class Variant:
    mode: str
    contrast: str
    material: str
    roles: dict[str, str]
    warnings: list[str] = field(default_factory=list)
    accent_moved: float = 0.0

    def rgba(self, role: str) -> Rgba:
        return parse_hex(self.roles[role])


def _q(a: float) -> float:
    """Quantize alpha to 8 bits, as it is emitted (#rrggbbaa), so solving and auditing agree."""
    return round(a * 255) / 255


def _lch(L: float, c: float, h: float, a: float = 1.0) -> Rgba:
    color = oklch_to_rgb(L, c, h)
    return Rgba(color.r, color.g, color.b, _q(a)) if a < 1 else color


def _solve(make: Callable[[float], Rgba], L0: float, direction: int, ok: Callable[[Rgba], bool]) -> tuple[Rgba, bool]:
    """Move L from L0 in `direction` until ok(color); returns (color, met)."""
    L = L0
    while True:
        color = make(L)
        if ok(color):
            return color, True
        L += direction * STEP
        if not 0.0 <= L <= 1.0:
            return make(min(1.0, max(0.0, L))), False


def _min_ratio(fg: Rgba, bgs: list[Rgba]) -> float:
    return min(contrast(fg if fg.a >= 1 else over(fg, bg), bg) for bg in bgs)


def glow_cases(bg: Rgba, glow1: Rgba, glow2: Rgba) -> list[Rgba]:
    """The page backdrop with no glow, each glow at its peak, and both (glow-1 is painted on top)."""
    return [bg, over(glow1, bg), over(glow2, bg), over(glow1, over(glow2, bg))]


def resolve(theme: Theme, mode: str, level: str, material: str) -> Variant:
    dark = mode == "dark"
    seeds = theme.seeds_for(mode)
    _, sc, sh = oklch_of(parse_hex(seeds.surface))
    aL, ac, ah = oklch_of(parse_hex(seeds.accent))
    away = 1 if dark else -1  # direction that increases contrast against the surfaces
    t_text, t_ui = TEXT[level], UI[level]
    warnings: list[str] = []

    def surface(L: float, cap: float, a: float = 1.0) -> Rgba:
        return _lch(L, min(sc, cap), sh, a)

    # 1. Page and glow.
    bg = surface(0.183 if dark else 0.962, 0.012 if dark else 0.014)
    glow1 = _lch(0.82 if dark else 0.75, min(ac, 0.14), ah, 0.07 if dark else 0.14)
    glow2 = _lch(0.49 if dark else 0.70, min(sc, 0.074), sh, 0.16 if dark else 0.18)
    backdrop = glow_cases(bg, glow1, glow2)

    # 2. Opaque surfaces and translucent fills (measured over the solid panel).
    panel_solid = surface(0.216 if dark else 0.993, 0.015 if dark else 0.006)
    overlay_solid = surface(0.25 if dark else 0.99, 0.018 if dark else 0.008)
    tint = (0.9, 0.04) if dark else (0.35, 0.05)
    raised = surface(*tint, 0.06 if dark else 0.055)
    raised_hover = surface(*tint, 0.10 if dark else 0.095)
    bar = surface(*tint, 0.05)
    input_ = surface(0.14, 0.013, 0.55) if dark else surface(0.995, 0.006, 0.8)
    on_panel = [panel_solid] + [over(f, panel_solid) for f in (raised, raised_hover, bar, input_)]

    # 3. Text.
    starts = {
        "text": (0.945, 0.011, 0.24, 0.02),
        "text-2": (0.76, 0.024, 0.42, 0.025),
        "text-3": (0.64, 0.026, 0.50, 0.025),
    }
    roles: dict[str, Rgba] = {}
    for role in TEXT_ROLES:
        Ld, cd, Ll, cl = starts[role]
        L0, cap = (Ld, cd) if dark else (Ll, cl)
        bgs = backdrop + on_panel + [overlay_solid]
        color, met = _solve(
            lambda L, cap=cap: surface(L, cap), L0, away, lambda c, bgs=bgs: _min_ratio(c, bgs) >= t_text
        )
        if not met:
            warnings.append(f"{role}: could not reach {t_text}:1")
        roles[role] = color

    # 4. Accent.
    lo, hi = (0.55, 0.85) if dark else (0.35, 0.62)
    ac_fill = min(ac, 0.2)
    fill_bgs = backdrop + [panel_solid]
    accent, met = _solve(
        lambda L: _lch(L, ac_fill, ah), min(hi, max(lo, aL)), away, lambda c: _min_ratio(c, fill_bgs) >= t_ui
    )
    if not met:
        warnings.append(f"accent: could not reach {t_ui}:1 against the panel")
    hover_step = 0.05 * away

    def pick_on(fill: Rgba, hover: Rgba) -> tuple[Rgba, float]:
        return max(
            ((ink, min(contrast(ink, fill), contrast(ink, hover))) for ink in (BLACK, WHITE)), key=lambda x: x[1]
        )

    accent_L = oklch_of(accent)[0]
    hover = _lch(accent_L + hover_step, ac_fill, ah)
    on_accent, ratio = pick_on(accent, hover)
    if ratio < t_text:
        # Move the fill further from the surfaces (which keeps its own 3:1) and re-pick black or white
        # at each step; at the far end one of them always passes.
        L = accent_L
        while ratio < t_text and 0.0 <= L <= 1.0:
            L += away * STEP
            accent = _lch(L, ac_fill, ah)
            hover = _lch(L + hover_step, ac_fill, ah)
            on_accent, ratio = pick_on(accent, hover)
        if ratio < t_text:
            warnings.append(f"on-accent: could not reach {t_text}:1")
        if _min_ratio(accent, fill_bgs) < t_ui:
            warnings.append(
                f"accent: {t_ui}:1 against the panel and {t_text}:1 for its text cannot both hold for this seed"
            )
    roles.update({"accent": accent, "accent-hover": hover, "on-accent": on_accent})
    accent_subtle = Rgba(accent.r, accent.g, accent.b, _q(0.14 if dark else 0.12))
    text_accent_bgs = on_panel + [over(accent_subtle, panel_solid), overlay_solid]
    L0 = min(0.86, max(0.77, aL)) if dark else min(0.46, max(0.36, aL))
    accent_text, met = _solve(
        lambda L: _lch(L, min(ac, 0.14), ah), L0, away, lambda c: _min_ratio(c, text_accent_bgs) >= t_text
    )
    if not met:
        warnings.append(f"accent-text: could not reach {t_text}:1")
    roles.update({"accent-text": accent_text, "accent-subtle": accent_subtle})

    # 5. Status.
    for name, hue in STATUS_HUES.items():
        subtle = _lch(0.7 if dark else 0.5, 0.15, hue, 0.13)
        bgs = on_panel + [over(subtle, panel_solid)]
        color, met = _solve(
            lambda L, hue=hue: _lch(L, 0.15, hue),
            0.72 if dark else 0.5,
            away,
            lambda c, bgs=bgs: _min_ratio(c, bgs) >= t_text,
        )
        if not met:
            warnings.append(f"{name}: could not reach {t_text}:1")
        roles[name], roles[f"{name}-subtle"] = color, subtle

    # 6. Lines.
    line_L, line_c = (0.9, 0.04) if dark else (0.3, 0.05)
    line = surface(line_L, line_c, 0.09 if dark else 0.10)
    outline = {
        "none": Rgba(0, 0, 0, 0.0),
        "subtle": line,
        "strong": surface(line_L, line_c, 0.16 if dark else 0.20),
    }[theme.style.outline]
    border_bgs = backdrop + [panel_solid, over(input_, panel_solid), overlay_solid]
    alpha = 0.16
    control_border = surface(line_L, line_c, alpha)
    while _min_ratio(control_border, border_bgs) < t_ui and alpha < 1.0:
        alpha = min(1.0, alpha + 0.01)
        control_border = surface(line_L, line_c, alpha)
    if _min_ratio(control_border, border_bgs) < t_ui:
        control_border, met = _solve(
            lambda L: surface(L, line_c), line_L, away, lambda c: _min_ratio(c, border_bgs) >= t_ui
        )
        if not met:
            warnings.append(f"control-border: could not reach {t_ui}:1")
    focus_bgs = backdrop + [panel_solid, over(raised, panel_solid), overlay_solid]
    focus, met = _solve(
        lambda L: _lch(L, min(ac, 0.14), ah), oklch_of(accent_text)[0], away, lambda c: _min_ratio(c, focus_bgs) >= t_ui
    )
    if not met:
        warnings.append(f"focus: could not reach {t_ui}:1")
    roles.update({"line": line, "outline": outline, "control-border": control_border, "focus": focus})

    roles.update(
        {
            "bg": bg,
            "glow-1": glow1,
            "glow-2": glow2,
            "panel-solid": panel_solid,
            "overlay-solid": overlay_solid,
            "raised": raised,
            "raised-hover": raised_hover,
            "bar": bar,
            "input": input_,
        }
    )

    # 7. Glass panel alpha, 8. overlay alpha (solid material: both opaque).
    panel, overlay = panel_solid, overlay_solid
    if material == "glass":
        variant = _variant(roles, mode, level, "glass", panel_solid, overlay_solid)

        def most_translucent(role: str, solid: Rgba, hi: int) -> Rgba | None:
            """Smallest 8-bit alpha in [GLASS_MIN, hi/255] at which every pair on `role` passes.
            Passing is monotonic in alpha (more opaque approaches the solid color, which passes)."""
            lo_a, best = round(GLASS_MIN * 255), None
            while lo_a <= hi:
                mid = (lo_a + hi) // 2
                candidate = Rgba(solid.r, solid.g, solid.b, mid / 255) if mid < 255 else solid
                variant.roles[role] = candidate.hex()
                if _failures(variant, only=role):
                    lo_a = mid + 1
                else:
                    best, hi = candidate, mid - 1
            variant.roles[role] = (best or solid).hex()
            return best

        found = most_translucent("panel", panel_solid, round(GLASS_MAX * 255))
        if found is None:
            warnings.append("glass: panels would need to be nearly opaque for this theme; using solid panels")
        panel = found or panel_solid
        overlay = most_translucent("overlay", overlay_solid, 255) or overlay_solid
    result = _variant(roles, mode, level, material, panel, overlay)
    result.warnings = warnings
    result.accent_moved = delta_e_ok(Rgba(accent.r, accent.g, accent.b), parse_hex(seeds.accent))
    _apply_role_overrides(result, theme)
    return result


def _variant(roles: dict[str, Rgba], mode: str, level: str, material: str, panel: Rgba, overlay: Rgba) -> Variant:
    out = {**roles, "panel": panel, "overlay": overlay}
    return Variant(mode, level, material, {name: out[name].hex() for name in ROLES})


def _apply_role_overrides(variant: Variant, theme: Theme) -> None:
    block = theme.modes.get(variant.mode)
    if not block or not block.roles:
        return
    variant.roles.update(block.roles)
    for fg, bg, ratio, target in _failures(variant):
        variant.warnings.append(f"{fg} on {bg}: {ratio:.2f}:1 is below {target}:1 (set in the theme file)")


# Audit -------------------------------------------------------------------------------------------
def audit(v: Variant) -> list[tuple[str, str, float, float]]:
    """Every declared pair of DESIGN's pairing table: (foreground, background, ratio, target)."""
    t_text, t_ui = TEXT[v.contrast], UI[v.contrast]
    parsed = {name: parse_hex(value) for name, value in v.roles.items()}
    c = parsed.__getitem__
    dark = v.mode == "dark"
    backdrop = glow_cases(c("bg"), c("glow-1"), c("glow-2"))
    panels = [(f"panel/{i}", over(c("panel"), b)) for i, b in enumerate(backdrop)]
    fills = {
        name: [(f"{name}/{p}", over(c(name), pb)) for p, pb in panels]
        for name in ("raised", "raised-hover", "bar", "input")
    }
    worst = WHITE if dark else BLACK
    overlays = [("overlay/worst", over(c("overlay"), worst)), ("overlay/bg", over(c("overlay"), c("bg")))]
    page = [(f"bg/{i}", b) for i, b in enumerate(backdrop)]
    pairs: list[tuple[str, list[tuple[str, Rgba]], float]] = []
    on_surfaces = page + panels + [x for xs in fills.values() for x in xs]
    for role in TEXT_ROLES:
        pairs.append((role, on_surfaces + overlays, t_text))
    subtle = [(f"accent-subtle/{p}", over(c("accent-subtle"), pb)) for p, pb in panels]
    pairs.append(("accent-text", panels + fills["raised"] + subtle + overlays, t_text))
    for name in STATUS_HUES:
        pairs.append(
            (name, panels + [(f"{name}-subtle/{p}", over(c(f"{name}-subtle"), pb)) for p, pb in panels], t_text)
        )
    pairs.append(("on-accent", [("accent", c("accent")), ("accent-hover", c("accent-hover"))], t_text))
    pairs.append(("accent", panels + page, t_ui))
    pairs.append(("control-border", page + panels + fills["input"] + overlays, t_ui))
    pairs.append(("focus", page + panels + fills["raised"] + overlays, t_ui))
    results = []
    for fg, bgs, target in pairs:
        for bg_name, bg in bgs:
            color = c(fg)
            results.append((fg, bg_name, contrast(over(color, bg) if color.a < 1 else color, bg), target))
    return results


def _failures(v: Variant, only: str | None = None) -> list[tuple[str, str, float, float]]:
    out = []
    for fg, bg, ratio, target in audit(v):
        if only and not bg.startswith(only) and not (only == "panel" and "/panel/" in bg):
            continue
        if ratio < target:
            out.append((fg, bg, ratio, target))
    return out
