"""
The baseline's settings as a plain-language JSON file.

HSVParams uses the method's own names (s_low, h_high, ...). A person tuning
or checking the baseline should not need to know HSV, so the file written
here names each value by what it does, explains it in one line, and shows
the value the paper used beside it. load_settings() maps it back.

    {"ripe_colour": {"how_strong_the_colour": {"min_saturation": 0.6, ...}}}
      -> HSVParams(s_low=0.6, ...)
"""

from __future__ import annotations

import json
from dataclasses import asdict

from hsv_baseline import HSVParams

PAPER = HSVParams()


def _hue_text(p: HSVParams) -> str:
    if (p.h_low, p.h_high) == (0.0, 1.0):
        return "any colour counts (the paper did not limit this)"
    if p.h_low > p.h_high:
        return (f"only red to orange counts: from {p.h_low:.2f} round through red (0) "
                f"up to {p.h_high:.2f}")
    return f"only colours between {p.h_low:.2f} and {p.h_high:.2f} count"


def to_settings(p: HSVParams, about: str, calibration: dict | None = None) -> dict:
    """HSVParams -> the plain-language dict written to baseline_settings.json."""
    d = {
        "_about": about,
        "_how_to_use": ("Leave this file as it is to repeat the same test. To use the "
                        "paper's original values instead, run without a settings file "
                        "or press 'Back to the study's settings' in the app."),
        "ripe_colour": {
            "_explain": ("A pixel of the bunch counts as ripe-coloured only if it "
                         "passes all three checks below."),
            "which_colours": {
                "from_hue": round(p.h_low, 3), "to_hue": round(p.h_high, 3),
                "meaning": _hue_text(p),
                "explain": ("Hue is the colour itself on a 0-1 circle: 0 (and 1) = red, "
                            "0.08 = orange, 0.17 = yellow, 0.33 = green. If from_hue is "
                            "bigger than to_hue, the range wraps round through red."),
                "paper_value": "not given (any colour)"},
            "how_strong_the_colour": {
                "min_saturation": round(p.s_low, 3), "max_saturation": round(p.s_high, 3),
                "explain": ("0 = grey or washed out, 1 = vivid. Pale pixels below "
                            "min_saturation are not counted as ripe."),
                "paper_value": [PAPER.s_low, PAPER.s_high]},
            "how_bright": {
                "min_brightness": round(p.v_low, 3), "max_brightness": round(p.v_high, 3),
                "explain": ("0 = black, 1 = white. Shadows and very dark fruit below "
                            "min_brightness are not counted as ripe."),
                "paper_value": "not given (any brightness)"},
        },
        "grade_cut_offs": {
            "unripe_up_to_percent": round(p.unripe_max, 2),
            "under_ripe_up_to_percent": round(p.underripe_max, 2),
            "ripe_up_to_percent": round(p.ripe_max, 2),
            "explain": ("The ripe-area percentage is the share of the bunch that is "
                        "ripe-coloured. Above ripe_up_to_percent the bunch is overripe. "
                        "Two equal cut-offs mean the grade between them is never given."),
            "paper_value": [PAPER.unripe_max, PAPER.underripe_max, PAPER.ripe_max]},
        "finding_the_bunch": {
            "smoothing": p.morph_radius_frac,
            "ignore_specks_smaller_than": p.min_object_frac,
            "photo_long_edge_px": p.max_size,
            "explain": ("How the bunch is separated from the background. Smoothing is the "
                        "size of the clean-up brush as a share of the photo. "
                        "photo_long_edge_px shrinks big photos first (0 = full size)."),
        },
    }
    if calibration:
        d["calibration"] = calibration
    d["_exact_values"] = asdict(p)
    return d


def save_settings(path: str, p: HSVParams, about: str, calibration: dict | None = None):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(to_settings(p, about, calibration), f, indent=2)


def load_settings(path: str) -> HSVParams:
    """
    Read a settings file. The plain-language fields win, so a value someone
    edited by hand is the one used; _exact_values only fills anything missing.
    """
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    p = HSVParams(**{k: v for k, v in d.get("_exact_values", {}).items()
                     if k in HSVParams.__dataclass_fields__})
    c = d.get("ripe_colour", {})
    hue = c.get("which_colours", {})
    sat = c.get("how_strong_the_colour", {})
    val = c.get("how_bright", {})
    cut = d.get("grade_cut_offs", {})
    bunch = d.get("finding_the_bunch", {})
    for attr, src, key in [("h_low", hue, "from_hue"), ("h_high", hue, "to_hue"),
                           ("s_low", sat, "min_saturation"), ("s_high", sat, "max_saturation"),
                           ("v_low", val, "min_brightness"), ("v_high", val, "max_brightness"),
                           ("unripe_max", cut, "unripe_up_to_percent"),
                           ("underripe_max", cut, "under_ripe_up_to_percent"),
                           ("ripe_max", cut, "ripe_up_to_percent"),
                           ("morph_radius_frac", bunch, "smoothing"),
                           ("min_object_frac", bunch, "ignore_specks_smaller_than"),
                           ("max_size", bunch, "photo_long_edge_px")]:
        if key in src:
            setattr(p, attr, type(getattr(p, attr))(src[key]))
    return p
