"""Public contracts for standard and collage generation requests/results."""

from __future__ import annotations

from dataclasses import replace

import pytest

from core.generation_contracts import (
    GenerationRequest,
    TemplateArtifact,
    TemplateRunManifest,
)


def _manifest() -> TemplateRunManifest:
    return TemplateRunManifest(
        product_id="focus-app",
        batch_stamp="20260814-120000",
        variant=2,
        engine="collage",
        source_pages=(3, 1),
        artifacts=(
            TemplateArtifact(1, "focus-app/collage/20260814-120000/v2/01.png", "done"),
            TemplateArtifact(
                2,
                "focus-app/collage/20260814-120000/v2/02.png",
                "error",
                {"code": "provider_timeout", "retryable": True},
            ),
            TemplateArtifact(3, "focus-app/collage/20260814-120000/v2/03.png", "done"),
        ),
        template_id="three-card-story",
        template_sha256="a" * 64,
        seed=73,
        options={"quality": "high", "nested": {"attempt": 1}},
        template_metadata={"label": "Three card story", "supports_batch": True},
        warnings=({"code": "title_fallback", "step_id": "title"},),
        status="done",
        capabilities={"rerun_set": True, "retry_artifact": False},
    )


def test_generation_request_rejects_unknown_engine():
    """Catches a dispatcher accepting an engine with no implementation."""
    with pytest.raises(ValueError, match="engine"):
        GenerationRequest(
            engine="experimental",
            product_id="focus-app",
            variants=1,
            source_pages=(1,),
            options={},
        )


def test_generation_request_rejects_invalid_generation_inputs():
    """Catches invalid values reaching runners and their output paths."""
    with pytest.raises(ValueError, match="product_id"):
        GenerationRequest("collage", "../focus-app", 1, (1,), {})
    with pytest.raises(ValueError, match="variants"):
        GenerationRequest("collage", "focus-app", 0, (1,), {})
    with pytest.raises(ValueError, match="source_pages"):
        GenerationRequest("collage", "focus-app", 1, (0,), {})


def test_template_run_manifest_round_trips_dynamic_artifacts_as_json_safe_data():
    """Catches dropped artifact positions/errors or non-JSON-safe tuple fields."""
    payload = _manifest().to_dict()

    assert payload["source_pages"] == [3, 1]
    assert [item["position"] for item in payload["artifacts"]] == [1, 2, 3]
    assert payload["artifacts"][1]["error"] == {
        "code": "provider_timeout",
        "retryable": True,
    }
    assert TemplateRunManifest.from_dict(payload) == _manifest()


def test_done_template_run_manifest_requires_an_artifact():
    """Catches a completed variant being persisted without a visible result."""
    with pytest.raises(ValueError, match="artifacts"):
        TemplateRunManifest(
            product_id="focus-app",
            batch_stamp="20260814-120000",
            variant=2,
            engine="collage",
            source_pages=(3, 1),
            artifacts=(),
            template_id="three-card-story",
            template_sha256="a" * 64,
            seed=73,
            options={},
            status="done",
        )


def test_error_template_run_manifest_allows_no_artifacts():
    """Preserves a failed variant manifest when no artifact was produced."""
    manifest = TemplateRunManifest(
        product_id="focus-app",
        batch_stamp="20260814-120000",
        variant=2,
        engine="collage",
        source_pages=(3, 1),
        artifacts=(),
        template_id="three-card-story",
        template_sha256="a" * 64,
        seed=73,
        options={},
        status="error",
    )

    assert manifest.artifacts == ()


def test_template_run_manifest_rejects_non_hex_template_sha256():
    """Catches a non-SHA-256 string being accepted solely because it has 64 characters."""
    with pytest.raises(ValueError, match="template_sha256"):
        replace(_manifest(), template_sha256="z" * 64)


def test_template_artifact_rejects_paths_outside_the_variant_directory():
    """Catches manifests that could name files outside their owned archive."""
    with pytest.raises(ValueError, match="rel_path"):
        TemplateArtifact(1, "focus-app/collage/run/v1/../secret.png", "done")
