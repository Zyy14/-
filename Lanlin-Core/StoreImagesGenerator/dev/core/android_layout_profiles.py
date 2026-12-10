"""Bounded layout profiles consumed by the Android collage planner."""

from __future__ import annotations

import copy


_PROFILES = {
    "clean_showcase": {
        "phone_anchor": "top",
        "phone_top_frac": 0.16,
        "phone_height_frac": 0.80,
        "phone_h_shift": 0.0,
        "tilt_angles": [0],
        "phone_overflow": False,
        "title_center": [0.50, 0.09],
        "title_position": "top",
        "safety_zones": {"title": [0.08, 0.18], "phone": [0.08, 0.98]},
    },
    "tilted_overflow": {
        "phone_anchor": "top",
        "phone_top_frac": 0.10,
        "phone_height_frac": 0.82,
        "phone_h_shift": 0.12,
        "tilt_angles": [-4, 4],
        "phone_overflow": True,
        "title_center": [0.50, 0.10],
        "title_position": "top",
        "safety_zones": {"title": [0.08, 0.20], "phone": [0.02, 0.99]},
    },
    "chat_focus": {
        "phone_anchor": "top",
        "phone_top_frac": 0.22,
        "phone_height_frac": 0.68,
        "phone_h_shift": -0.05,
        "tilt_angles": [-2, 2],
        "phone_overflow": False,
        "title_center": [0.50, 0.90],
        "title_position": "bottom",
        "safety_zones": {"title": [0.82, 0.97], "phone": [0.12, 0.93]},
    },
    "large_call": {
        "phone_anchor": "top",
        "phone_top_frac": 0.05,
        "phone_height_frac": 0.90,
        "phone_h_shift": 0.0,
        "tilt_angles": [0],
        "phone_overflow": True,
        "title_center": [0.50, 0.91],
        "title_position": "bottom",
        "safety_zones": {"title": [0.82, 0.98], "phone": [0.0, 1.0]},
    },
}


def all_profiles() -> tuple[str, ...]:
    """Return profile names in stable display order."""
    return tuple(_PROFILES)


def profile_params(name: str) -> dict:
    """Return an independent profile parameter dict, rejecting unknown names."""
    if not isinstance(name, str) or name not in _PROFILES:
        raise ValueError(f"unknown layout profile: {name!r}")
    return copy.deepcopy(_PROFILES[name])

