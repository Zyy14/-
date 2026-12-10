#!/usr/bin/env python3
"""Compare two independent signature reads on machine-checkable critical facts."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path


def scene_facts(scene: dict) -> dict:
    elements = [element for group in scene.get("groups", []) for element in group.get("elements", [])]
    relations = [relation for group in scene.get("groups", []) for relation in group.get("relations", [])]
    return {
        "group_count": len(scene.get("groups", [])),
        "group_priorities": sorted(group.get("priority") for group in scene.get("groups", [])),
        "element_type_counts": dict(Counter(f"{e.get('id')}:{e.get('type')}:{e.get('count')}" for e in elements)),
        "visible_fragment_counts": sorted((e.get("id"), e.get("visible_fragment_count")) for e in elements),
        "overflow": sorted((e.get("id"), tuple(sorted(e.get("overflow_edges", [])))) for e in elements),
        "rotation_directions": sorted((e.get("id"), 0 if abs(e.get("rotation_deg_visual", 0)) < 0.5
                                       else 1 if e.get("rotation_deg_visual", 0) > 0 else -1) for e in elements),
        "relation_types": sorted(relation.get("type") for relation in relations),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("draft", type=Path)
    parser.add_argument("review", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    draft = json.loads(args.draft.read_text(encoding="utf-8"))
    review = json.loads(args.review.read_text(encoding="utf-8"))
    dscenes = {scene["id"]: scene for scene in draft.get("scenes", [])}
    rscenes = {scene["id"]: scene for scene in review.get("scenes", [])}
    conflicts = []
    for sid in sorted(set(dscenes) | set(rscenes)):
        if sid not in dscenes or sid not in rscenes:
            conflicts.append({"scene": sid, "field": "scene_presence", "blocking": True})
            continue
        df, rf = scene_facts(dscenes[sid]), scene_facts(rscenes[sid])
        for field in df:
            if df[field] != rf[field]:
                conflicts.append({"scene": sid, "field": field, "draft": df[field],
                                  "review": rf[field], "blocking": True})
    dcont = draft.get("background", {}).get("fixed_structure", {}).get("continuity")
    rcont = review.get("background", {}).get("fixed_structure", {}).get("continuity")
    if dcont != rcont:
        conflicts.append({"scene": "background", "field": "continuity", "draft": dcont,
                          "review": rcont, "blocking": True})
    payload = {"blocking_conflicts": len(conflicts), "conflicts": conflicts}
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{'PASS' if not conflicts else 'REVIEW'} {len(conflicts)} blocking conflicts")


if __name__ == "__main__":
    main()
