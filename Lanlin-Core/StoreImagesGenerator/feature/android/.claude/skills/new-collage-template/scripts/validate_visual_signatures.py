#!/usr/bin/env python3
"""Validate the required shape and normalized geometry of visual signatures."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def require(value, message: str) -> None:
    if not value:
        raise ValueError(message)


def confidence(value: object, where: str) -> None:
    require(isinstance(value, dict), f"{where}.confidence must be an object")
    score = value.get("score")
    require(isinstance(score, (int, float)) and not isinstance(score, bool),
            f"{where}.confidence.score must be numeric")
    require(0 <= score <= 1, f"{where}.confidence.score must be in 0..1")
    require(isinstance(value.get("uncertain"), list), f"{where}.confidence.uncertain must be a list")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("signatures", type=Path)
    parser.add_argument("--allow-unresolved", action="store_true")
    args = parser.parse_args()
    path = args.signatures
    data = json.loads(path.read_text(encoding="utf-8"))
    schema_version = data.get("schema_version")
    require(schema_version in {1, 2}, "schema_version must be 1 or 2")
    require(isinstance(data.get("template_id"), str) and data["template_id"].strip(),
            "template_id is required")
    require(isinstance(data.get("reference_images"), list) and data["reference_images"],
            "reference_images must be non-empty")

    bg = data.get("background")
    require(isinstance(bg, dict), "background is required")
    for key in ("fixed_structure", "creative_direction", "forbidden", "evidence"):
        require(bg.get(key), f"background.{key} must be non-empty")
    confidence(bg.get("confidence"), "background")
    if not args.allow_unresolved:
        require(bg["confidence"]["score"] >= 0.8 and not bg["confidence"]["uncertain"],
                "background has blocking low confidence or uncertainty")

    scenes = data.get("scenes")
    require(isinstance(scenes, list) and scenes, "scenes must be non-empty")
    scene_ids: set[str] = set()
    for si, scene in enumerate(scenes):
        where = f"scenes[{si}]"
        sid = scene.get("id")
        require(isinstance(sid, str) and sid and sid not in scene_ids, f"{where}.id invalid/duplicate")
        scene_ids.add(sid)
        require(scene.get("evidence_asset"), f"{where}.evidence_asset is required")
        groups = scene.get("groups")
        require(isinstance(groups, list) and groups, f"{where}.groups must be non-empty")
        group_ids: set[str] = set()
        for gi, group in enumerate(groups):
            gwhere = f"{where}.groups[{gi}]"
            gid = group.get("id")
            require(isinstance(gid, str) and gid and gid not in group_ids,
                    f"{gwhere}.id invalid/duplicate")
            group_ids.add(gid)
            require(group.get("priority") in {"P0", "P1"}, f"{gwhere}.priority must be P0/P1")
            for key in ("elements", "fixed_structure", "creative_direction", "forbidden", "evidence"):
                require(isinstance(group.get(key), list) and group[key], f"{gwhere}.{key} must be non-empty")
            confidence(group.get("confidence"), gwhere)
            if not args.allow_unresolved:
                require(group["confidence"]["score"] >= 0.8 and not group["confidence"]["uncertain"],
                        f"{gwhere} has blocking low confidence or uncertainty")
            element_ids: set[str] = set()
            for ei, element in enumerate(group["elements"]):
                ewhere = f"{gwhere}.elements[{ei}]"
                eid = element.get("id")
                require(isinstance(eid, str) and eid and eid not in element_ids,
                        f"{ewhere}.id invalid/duplicate")
                element_ids.add(eid)
                require(isinstance(element.get("type"), str) and element["type"], f"{ewhere}.type required")
                count = element.get("count")
                require(isinstance(count, int) and not isinstance(count, bool) and count > 0,
                        f"{ewhere}.count must be positive integer")
                fragments = element.get("visible_fragment_count")
                require(isinstance(fragments, int) and not isinstance(fragments, bool) and fragments > 0,
                        f"{ewhere}.visible_fragment_count must be positive integer")
                require(element.get("identity_basis") in {
                    "direct_visual_evidence", "cross_scene_continuity", "user_decision", "uncertain"
                }, f"{ewhere}.identity_basis invalid")
                bbox = element.get("bbox_norm")
                require(isinstance(bbox, list) and len(bbox) == 4 and
                        all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in bbox),
                        f"{ewhere}.bbox_norm must be four numbers")
                require(bbox[2] > 0 and bbox[3] > 0, f"{ewhere}.bbox_norm width/height must be positive")
                require(isinstance(element.get("rotation_deg_visual"), (int, float)),
                        f"{ewhere}.rotation_deg_visual required")
                require(isinstance(element.get("z_order"), int), f"{ewhere}.z_order required")
                require(isinstance(element.get("overflow_edges"), list), f"{ewhere}.overflow_edges must be list")
                if schema_version >= 2 and element.get("type") == "title":
                    visual = element.get("title_visual")
                    require(isinstance(visual, dict), f"{ewhere}.title_visual must be an object")
                    for key in (
                        "case_and_width", "weight", "serif", "shape", "hierarchy",
                        "line_count", "alignment", "fill", "stroke", "shadow_or_glow",
                        "backplate_or_decor", "color_relationship",
                    ):
                        value = visual.get(key)
                        require(value is not None and value != "", f"{ewhere}.title_visual.{key} required")
            for ri, relation in enumerate(group.get("relations", [])):
                rwhere = f"{gwhere}.relations[{ri}]"
                require(relation.get("type"), f"{rwhere}.type required")
                require(relation.get("source") in element_ids, f"{rwhere}.source must reference element")
                target = relation.get("target")
                require(target is None or target in element_ids, f"{rwhere}.target must reference element")
    print(f"OK {data['template_id']} {len(scenes)} scenes")


if __name__ == "__main__":
    main()
