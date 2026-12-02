"""Math-owned, read-only detail projections over one authorized native question."""
from __future__ import annotations

import re

from display_state import canon, meta, sha


SCHEMA = "math-detail-presentation/1"
HASH = re.compile(r"[0-9a-f]{64}")
STEP = re.compile(r"[A-Za-z0-9_-]{1,64}")
OVERVIEW = "overview"


class DetailError(ValueError):
    def __init__(self, code, status=409):
        super().__init__(code)
        self.status = status


def permitted_method(node, steps):
    """A scoped branch must have a visible parent. Filter before typesetting or indexing."""
    if steps is None:
        return node
    if node.get("step_id") not in steps:
        raise ValueError("method root is outside its grant")
    return {**node, "children": [permitted_method(child, steps) for child in node.get("children", [])
                                 if child.get("step_id") in steps]}


def authorized_sections(st):
    for sid in st["order"]:
        sec = st["sections"][sid]
        grant = st["grants"].get(sid)
        if (grant and grant["kind"] == "visual" and grant["view"] == "after_attempt"
                and not (grant.get("allow_geometry") or grant.get("asset_sha256") or sec.get("given_visual"))):
            continue
        if sid == "problem" or (grant and st["phase"] != "protected"):
            yield sid, sec


def section_targets(st, sec):
    sid = sec["id"]
    kind = sec.get("kind") or st["grants"].get(sid, {}).get("kind")
    if sid == "problem" or (kind in ("text", "formula", "visual") and sec["content_role"] == "assistant_explanation"):
        yield "section:" + sid, {"title": sec["title"], "html": sec["html"],
                                 "mainline": sec.get("chat_lines"), "node_id": sid}
    if kind == "method":
        nodes = sec.get("detail_nodes", {})
        for step in sec.get("detail_order", nodes):
            yield "step:" + sid + ":" + step, {**nodes[step], "node_id": step}


def binding(st, sec, node_id):
    return sha(canon([st["entity_key"], st["scope"]["source_version"], sec["source_ref"],
                      sec["id"], sec["focus"], sec.get("kind"), node_id, sec.get("detail_generation",0)]))


def effective_targets(st):
    """Check pinned prerequisites against this same atomic revision, including earlier sections."""
    candidates = {}
    for _, sec in authorized_sections(st):
        for target, node in section_targets(st, sec):
            inputs = sec.get("detail_inputs", {}).get(target, {})
            kind = sec.get("kind") or st["grants"].get(sec["id"], {}).get("kind")
            assets = [sha(node["html"].encode())] if kind == "visual" else []
            if sec.get("source_image_sha256"):
                assets.append(sec["source_image_sha256"])
            elif sec["id"] == "problem" and "<img " in node["html"]:
                # Legacy originals already contain their verified image bytes, embedded in this surface.
                assets.append(sha(node["html"].encode()))
            bound = binding(st, sec, node["node_id"])
            digest = sha(canon([bound, node["title"], node["html"], node["mainline"], inputs, assets]))
            candidates[target] = {
                **node, "detail_id": target, "section_id": sec["id"], "focus": sec["focus"],
                "binding_hash": bound, "detail_hash": digest, "asset_hashes": assets,
                "prior_hashes": sec.get("detail_lineage", {}).get(target, []), "inputs": inputs,
            }

    # A missing or corrected prerequisite invalidates its consumers until a tutor rebinds them.
    valid = {}
    def resolve(key, visiting):
        if key in valid:
            return valid[key]
        row = candidates.get(key)
        if row is None or key in visiting:
            return None
        for dep, digest in row["inputs"].get("dependencies", {}).items():
            parent = resolve(dep, visiting | {key})
            if not parent or parent["detail_hash"] != digest:
                return None
            if dep == row["inputs"].get("visual"):
                row["asset_hashes"] = [*row["asset_hashes"], *parent["asset_hashes"]]
        valid[key] = row
        return row

    return {key: row for key in candidates if (row := resolve(key, set())) is not None}


def pin_inputs(st, sec, requested):
    """Trusted author supplies only the concrete dependencies and verified reference versions used."""
    if not isinstance(requested, dict):
        raise ValueError("detail_inputs requires an object")
    targets = dict(section_targets(st, sec))
    if requested.keys() - targets.keys():
        raise ValueError("detail inputs outside the published nodes")
    # Include this method's freshly rendered siblings. Dependencies within a method must be acyclic.
    staged = {**st, "sections": {**st["sections"], sec["id"]: sec},
              "order": list(dict.fromkeys([*st["order"], sec["id"]]))}
    done = set()
    def pin(target, visiting):
        if target in done:
            return
        if target in visiting:
            raise ValueError("cyclic detail prerequisite")
        spec = requested[target]
        if not isinstance(spec, dict) or spec.keys() - {"requires", "references", "visual"}:
            raise ValueError("unknown detail input")
        refs = spec.get("references", {})
        if not isinstance(refs, dict) or not all(isinstance(k, str) and k and isinstance(v, str) and v for k,v in refs.items()):
            raise ValueError("reference ids require exact verified versions")
        deps = spec.get("requires", [])
        if not isinstance(deps, list) or not all(isinstance(k, str) for k in deps):
            raise ValueError("detail prerequisites require exact target ids")
        visual = spec.get("visual")
        if visual is not None:
            deps = [*deps, visual]
            linked = st["sections"].get(visual.split(":",1)[-1]) if isinstance(visual, str) else None
            if (not linked or visual != "section:"+linked["id"] or linked.get("kind") != "visual"
                    or linked["focus"] != sec["focus"]):
                raise ValueError("visual must be an authorized scene for this focus")
        for dep in deps:
            if dep in requested:
                pin(dep, visiting | {target})
        current = effective_targets(staged)
        if any(dep == target or dep not in current for dep in deps):
            raise ValueError("detail prerequisite unavailable")
        sec.setdefault("detail_inputs", {})[target] = {
            "references": refs, "dependencies": {dep: current[dep]["detail_hash"] for dep in deps}, "visual": visual}
        done.add(target)

    for target in requested:
        pin(target, set())
    if requested and requested.keys() - effective_targets(staged).keys():
        raise ValueError("invalid or stale detail dependencies")


def record_revision(st, old, sec):
    if not old:
        return
    prior = effective_targets(st)
    old_ids = set(dict(section_targets(st, old)))
    new_ids = set(dict(section_targets(st, sec)))
    retired = set(old.get("retired_details", []))
    if retired & new_ids:
        raise ValueError("retired detail id requires a new semantic id")
    if retired or old_ids - new_ids:
        sec["retired_details"] = sorted(retired | (old_ids - new_ids))
    lineage = {}
    for target, node in section_targets(st, sec):
        previous = prior.get(target)
        if previous and previous["binding_hash"] == binding(st, sec, node["node_id"]):
            lineage[target] = list(dict.fromkeys([*previous["prior_hashes"], previous["detail_hash"]]))
    if lineage:
        sec["detail_lineage"] = lineage


def summary(row):
    fields = {k: row[k] for k in ("detail_id", "node_id", "section_id", "focus", "title",
                                  "binding_hash", "detail_hash", "asset_hashes")}
    return {**fields, "paint_anchor": "mdp-" + row["detail_hash"]}


def project(st, target=None, *, scope=None, base=None, revision=None):
    if st["kind"] not in ("synthetic", "question", "topic"):
        raise DetailError("not_a_teaching_page", 404)
    if target is not None and scope != st["scope"]:
        raise DetailError("scope_expired")
    if revision is not None and revision != st["revision"]:
        raise DetailError("revision_conflict")
    envelope = {**meta(st), "schema": SCHEMA, "scope": st["scope"], "title": st["title"]}
    rows = effective_targets(st)
    if target is None:
        return {**envelope, "targets": [summary(r) for r in rows.values()]}
    if target == OVERVIEW:
        # Superseded bodies and tutor evidence are never part of the active overview.
        sections = []
        for sid, s in authorized_sections(st):
            expected = dict(section_targets(st, s))
            if expected.keys() - rows.keys():
                continue
            sections.append({k: s[k] for k in ("id", "title", "html", "area")})
        return {**envelope, "detail_id": OVERVIEW, "sections": sections}
    row = rows.get(target)
    if row is None:
        raise DetailError("detail_unavailable", 404)
    updated = base is not None and base != row["detail_hash"]
    if updated and base not in row["prior_hashes"]:
        raise DetailError("detail_binding_changed")
    result = {**envelope, **summary(row), "html": row["html"], "mainline": row["mainline"], "updated": updated}
    visual = row["inputs"].get("visual")
    if visual:
        scene = rows[visual]
        result["scene_html"] = scene["html"]
    return result
