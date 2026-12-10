import pytest

from core import android_layout_profiles


def test_profile_geometry_stays_inside_declared_safety_ranges():
    for profile in android_layout_profiles.all_profiles():
        geometry = android_layout_profiles.profile_params(profile)
        assert 0 <= geometry["title_center"][0] <= 1
        assert 0 <= geometry["title_center"][1] <= 1
        assert -0.15 <= geometry["phone_top_frac"] <= 1
        assert 0.45 <= geometry["phone_height_frac"] <= 0.95


def test_profile_params_rejects_unknown_profile():
    with pytest.raises(ValueError, match="layout profile"):
        android_layout_profiles.profile_params("missing")

