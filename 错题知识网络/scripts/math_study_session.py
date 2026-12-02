"""Math-only study sessions. Immutable derived revisions reference the existing native writers."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import tempfile
from zoneinfo import ZoneInfo
from time import perf_counter

import math_prestudy_sources as src
import math_prestudy_scope as scope

SCHEMA = "math-prestudy-v1"
CONFIG = Path("数学一回滚复习系统/指定范围备课配置.json")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}\Z")
BUDGET = 4500


def require(test, message):
    if not test:
        raise ValueError(message)


def checked(value):
    require(isinstance(value, str) and ID.fullmatch(value), "invalid_study_identifier")
    return value


def now():
    return datetime.now(timezone.utc).isoformat()


def atomic(path, value):
    data = src.canonical(value)
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def config(root):
    path = root / CONFIG
    value = src.read(path) if path.is_file() else {}
    return {
        "enabled": value.get("enabled") is True and os.getenv("MATH_PRESTUDY", "1") != "0",
        "physical_auto_delete": False,
        "schema": SCHEMA,
    }


class Task:
    def __init__(self, root, sid):
        self.root = Path(root).resolve()
        self.sid = checked(sid)
        self.folder = self.root / src.PRIVATE / "sessions" / self.sid
        self.pointer = self.folder / "current.json"

    @contextmanager
    def lock(self):
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (self.folder / "session.lock").open("a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            yield

    def put(self, value):
        key = src.digest(value)
        path = self.folder / "objects" / (key + ".json")
        if not path.exists():
            atomic(path, value)
        require(src.file_hash(path) == key, "derived_object_corrupt")
        return key

    def get(self, key):
        require(isinstance(key, str) and re.fullmatch("[0-9a-f]{64}", key), "bad_object_ref")
        path = self.folder / "objects" / (key + ".json")
        data = path.read_bytes()
        import hashlib

        require(hashlib.sha256(data).hexdigest() == key, "derived_object_corrupt")
        return json.loads(data)

    def load(self, active=False):
        pointer = src.read(self.pointer)
        doc = self.get(pointer["revision"])
        require(doc["session"] == self.sid and doc["subject"] == "math", "session_identity_changed")
        if active:
            require(pointer["active"], "study_session_retired")
        return doc, pointer["revision"]

    def publish(self, doc, previous):
        actual = src.read(self.pointer)["revision"] if self.pointer.exists() else None
        require(actual == previous, "study_revision_changed_retry")
        doc["previous"] = previous
        rev = self.put(doc)
        atomic(self.pointer, {"revision": rev, "active": doc["state"] == "active", "session": self.sid})
        return rev


def state_summary(task):
    doc, rev = task.load()
    items = doc["items"]
    pending = [k for k in doc["order"] if items[k]["state"] == "open"]
    return {
        "schema": SCHEMA,
        "status": doc["state"],
        "session": task.sid,
        "revision": rev,
        "scope": doc["title"],
        "scope_kind": doc["kind"],
        "question_count": len(
            {
                v["map"]["question"]
                for v in items.values()
                if doc["kind"] != "topic" or not v["map"]["question"].startswith("topic:")
            }
        ),
        "item_count": len(items),
        "remaining": len(pending),
        "closed": sum(v["state"] == "closed" for v in items.values()),
        "ready": sum(
            bool(v["keys"]) and not v["gap"] and v["generation"] == doc["generation"]
            for v in items.values()
        ),
        "protected": sum(v["view"] == "protected" for v in items.values()),
        "partial": sum(bool(v["keys"]) and bool(v["gap"]) for v in items.values()),
        "unresolved": sum(not v["keys"] for v in items.values()),
        "coverage": {
            "listed_items": len(items),
            "point_searches_with_candidates": sum(v["candidate_count"] > 0 for v in items.values()),
            "indexed_original_conversations": doc["inventory"]["originals"].get("indexed", 0),
            "verified_original_spans": sum(len(v.get("original_reads", {})) for v in items.values()),
            "semantically_reviewed_items": sum(bool(v["reviews"]) for v in items.values()),
            "current_native_profile_items": sum(
                bool(v["keys"]) and not v["gap"] and v["generation"] == doc["generation"]
                for v in items.values()
            ),
        },
        "gaps": [{"item": k, "reason": v["gap"]} for k, v in items.items() if v["gap"]],
        "source_inventory": doc["inventory"],
        "syllabus": doc["syllabus"],
        "continue": {"session": task.sid, "item": pending[0]}
        if pending and doc["state"] == "active"
        else None,
        "items": [
            {
                "item": k,
                "question": items[k]["map"]["question"],
                "part": items[k]["map"]["part"],
                "state": items[k]["state"],
            }
            for k in doc["order"]
        ],
    }


def material_ok(refs):
    return all(r["sha256"] and scope.material_hash(r) == r["sha256"] for r in refs)


def point_snapshot(task, key, generation, shared):
    ident = ("point", key, generation["personal"])
    if ident not in shared:
        native = src.concepts.point_history(task.root, [key])
        points = native.get("points", [])
        point = points[0] if points else {}
        facts = []
        for event in point.get("events", []):
            facts.append(
                {
                    k: event.get(k)
                    for k in (
                        "event_id",
                        "event_type",
                        "study_date",
                        "related_formal_ids",
                        "observations",
                        "source_refs",
                        "recorded_at",
                    )
                }
            )
        shared[ident] = task.put(
            {
                "origin_kind": "prior_verified_evidence",
                "concept_key": key,
                "source_version": native.get("version"),
                "point_version": point.get("point_source_version"),
                "status": native.get("status"),
                "facts": facts,
                "gaps": point.get("history_gaps", []),
                "scope": "accepted_point_observations_with_native_corrections",
            }
        )
    return shared[ident]


def history_slice(task, row, generation, shared):
    keys = src.point_keys(task.root, row["concepts"])
    terms = [*row["concepts"], *row["aliases"], *row["prerequisites"]]
    if row["operation"] and len(row["operation"]) <= 80:
        terms.append(row["operation"])
    identity = src.digest([keys, terms, generation])
    if identity not in shared:
        value = src.history(task.root, keys, terms, generation)
        value["point_snapshots"] = {k: point_snapshot(task, k, generation, shared) for k in keys}
        shared[identity] = task.put(value)
    return keys, shared[identity]


def build_item(task, row, gen, shared):
    keys, evidence = history_slice(task, row, gen, shared)
    gap = row["gap"]
    if not material_ok(row["sources"]):
        gap = "source_missing_or_changed"
    elif gen["native_status"] != "ready":
        gap = "native_generation_unavailable"
    elif not keys:
        gap = gap or "fine_point_unresolved"
    unresolved_labels = [label for label in row["concepts"] if not src.point_keys(task.root, [label])]
    if keys and (unresolved_labels or row.get("unmapped_annotations")):
        gap = gap or "some_points_unresolved"
    entry = {
        "unresolved_labels": unresolved_labels,
        "map": row,
        "keys": keys,
        "history": evidence,
        "generation": gen,
        "view": "protected",
        "state": "open",
        "gap": gap,
        "cache": {},
        "captures": {},
        "deliveries": {},
        "reviews": {},
        "closeouts": {},
        "candidate_count": len(task.get(evidence)["raw_candidates"]),
        "original_reads": {},
    }
    entry["variants"] = {}
    entry["dependency_guard"] = dependency_guard(task, entry)
    # Background materialization never registers a delivery. Private variants stay on disk.
    if keys and gap in (None, "some_points_unresolved"):
        for view in src.VIEWS:
            packed = compile_body(task, entry, view, BUDGET, [])
            if qualified(packed, entry, view, []):
                entry["cache"][cache_key(view, BUDGET, [])] = task.put(packed)
    return entry


def retain_sources(task, refs):
    """Preserve the actual paper/attachment bytes independently of a later Capture boundary."""
    from math_workflow_storage import ensure_workspace, register_cold_artifact, WORK_ROOT
    import shutil

    files = {}
    missing = []
    for ref in refs:
        name = ref["path"]
        if name in files:
            continue
        if not ref.get("sha256") or scope.material_hash(ref) != ref["sha256"]:
            missing.append(name)
            continue
        files[name] = {"sha256": src.file_hash(Path(name)), "scope_version": ref["sha256"]}
    if not files:
        return {"files": {}, "missing": missing}
    identity = src.digest(files)
    dest = ensure_workspace(WORK_ROOT / "指定范围备课归档" / task.sid / "原始资料" / identity)
    for name, meta in files.items():
        target = dest / meta["sha256"]
        if not target.exists():
            with tempfile.NamedTemporaryFile(dir=dest, delete=False) as f:
                tmp = Path(f.name)
            try:
                shutil.copyfile(name, tmp)
                require(src.file_hash(tmp) == meta["sha256"], "original_changed_during_copy")
                os.replace(tmp, target)
            finally:
                tmp.unlink(missing_ok=True)
        require(src.file_hash(target) == meta["sha256"], "original_archive_hash_mismatch")
    index_path = dest / "sources.json"
    if not index_path.exists():
        atomic(index_path, files)
    require(src.file_hash(index_path) == identity, "source_archive_manifest_mismatch")
    register_cold_artifact(dest, purpose="数学指定范围原件与题面版本保全")
    return {"files": files, "directory": str(dest), "manifest_sha256": identity, "missing": missing}


def prepare(task, kind, title, rows, refs, syllabus, owner):
    require(rows and len({r["id"] for r in rows}) == len(rows), "empty_or_duplicate_question_part")
    intent = src.digest([kind, title, rows, refs, syllabus, owner])
    if task.pointer.exists():
        doc, _ = task.load(active=True)
        require(intent == doc.get("scope_identity", doc["initial_scope"]), "session_already_bound_to_other_scope")
        return refresh(task)
    inventory = src.refresh_sources(task.root)
    gen = src.generation(task.root)
    require(inventory["raw_highwater"] == gen["raw_highwater"], "source_ledger_advanced_retry")
    shared = {}
    items = {row["id"]: build_item(task, row, gen, shared) for row in rows}
    originals = retain_sources(task, [*refs, *(r for row in rows for r in row["sources"])])
    doc = {
        "schema": SCHEMA,
        "original_archives": [originals],
        "subject": "math",
        "session": task.sid,
        "kind": kind,
        "title": title,
        "owner": owner,
        "initial_scope": intent,
        "created_at": now(),
        "state": "active",
        "sources": refs,
        "syllabus": syllabus,
        "order": [r["id"] for r in rows],
        "items": items,
        "generation": gen,
        "inventory": inventory,
    }
    with task.lock():
        require(
            src.generation(task.root) == gen and material_ok(refs), "preparation_sources_changed_retry"
        )
        for item in items.values():
            if item["gap"] != "source_missing_or_changed":
                require(material_ok(item["map"]["sources"]), "preparation_sources_changed_retry")
        if task.pointer.exists():
            existing, _ = task.load(active=True)
            require(existing.get("scope_identity", existing["initial_scope"]) == intent, "session_creation_conflict")
        else:
            task.publish(doc, None)
    return state_summary(task)


def dependency_guard(task, item):
    paths = set()
    history = task.get(item["history"])
    for source in history["raw_candidates"]:
        paths.add(source["path"])
    if item["keys"] and (task.root / src.concepts.INDEX).is_file():
        with src.ro(task.root / src.concepts.INDEX) as c:
            for key in item["keys"]:
                paths.update(
                    row[0]
                    for row in c.execute(
                        "select path from profile_dependencies where key=? or key=?",
                        (key, "__correction__:" + key),
                    )
                )
    return src.digest([(p, src.stamp(src.inside(task.root, p))) for p in sorted(paths)])


def cache_key(view, budget, fields):
    return src.digest([view, budget, fields])


def field_at(obj, field):
    values = [obj]
    for key in field.split("."):
        values = [
            v[key]
            for value in values
            for v in (value if isinstance(value, list) else [value])
            if isinstance(v, dict) and key in v
        ]
    return any(
        value not in (None, {}, [], "") and not (isinstance(value, dict) and value.get("omitted"))
        for value in values
    )


def qualified(body, item, view, fields):
    if (
        item["gap"] not in (None, "some_points_unresolved")
        or body.get("unknown")
        or body.get("ambiguous")
        or body.get("status") not in ("available", "protected")
    ):
        return False
    if (
        view != "protected"
        and item["map"]["part"]
        and not (
            body.get("study", {}).get("prepared_lesson")
            or body.get("study", {}).get("reviewed")
            or any(r.get("prior_outcomes") for r in body.get("records", []))
        )
    ):
        return False
    if view != "protected" and not (body.get("records") or body.get("study", {}).get("reviewed")):
        return False
    return all(field_at(body, f) for f in fields)


def compile_body(task, item, view, budget, fields):
    from math_teaching_context import resolve_teaching_concepts

    row = item["map"]
    info = {
        "session": task.sid,
        "item": row["id"],
        "question": row["question"],
        "part": row["part"],
        "view": view,
    }
    if view == "protected":
        # Even a concept label or a filename can reveal the intended method.
        body = {"schema": SCHEMA, "status": "protected", "view": view, "study": info, "records": []}
        if row.get("statement"):
            body["question_statement"] = row["statement"]
        if row.get("public_image"):
            body["question_image"] = row["public_image"]
        if len(src.canonical(body)) > budget - 85:
            body.pop("question_statement", None)
            body["statement_status"] = "expand_current_student_surface"
        return body
    info["history_ref"] = item["history"]
    lesson = row.get("prepared_lesson")
    if (lesson and not item["gap"] and lesson["binding"] == scope.lesson_binding(row)
            and lesson["source_version"] == item["generation"]["personal"]):
        # Only the exact reviewed subquestion enters this delivery. The actual view
        # grant, source checks, revision and receipt remain owned by resolve().
        fields_for_view = ("prompt",) if view == "after_attempt" else (
            "conclusion","personal_evidence","teaching_style","prompt")
        prepared = {k: lesson[k] for k in fields_for_view}
        packet = {"schema": SCHEMA, "status": "available", "view": view,
                  "records": [{"concept_key": k} for k in item["keys"]],
                  "study": {**info, "prepared_lesson": prepared}}
        if all(field_at(packet, key) for key in fields) and len(src.canonical(packet)) <= budget - 85:
            return packet
    if item["gap"]:
        info["gap"] = item["gap"]
    info["operation"] = row["operation"]
    if row["conditions"]:
        info["conditions"] = row["conditions"]
    if item["captures"]:
        info["pending_capture_refs"] = [k for k in item["captures"] if k not in item["closeouts"]]
    if view in item["reviews"]:
        info["reviewed"] = task.get(item["reviews"][view])["teaching_note"]
    info["expand"] = {"command": "study evidence", "session": task.sid, "item": row["id"]}
    fixed = {"study": info}
    if len(src.canonical(fixed)) > budget - 512:
        info = {
            k: v for k, v in info.items() if k in ("session", "item", "view", "history_ref", "expand")
        }
        info["omitted"] = "complete_scope_fields"
    native_budget = budget - len(src.canonical({"study": info})) - 48
    require(native_budget >= 128, "teaching_budget_too_small")
    args = {
        "view": view,
        "max_bytes": native_budget,
        "operation": row["operation"] or None,
        "teaching_turn": True,
    }
    if not row["part"] and not row["question"].startswith("topic:"):
        args.update(formal_id=row["formal_id"], source_id=None if row["formal_id"] else row["question"])
    native = resolve_teaching_concepts(task.root, item["keys"] or row["concepts"], **args)
    if row["part"]:
        # An exact-card summary/history can describe multiple siblings. Only a reviewed
        # same-part excerpt can supply free text for a split question.
        native = {k: native[k] for k in ("status", "version", "source_version", "view") if k in native}
        native["records"] = []
        history = task.get(item["history"])
        for key, handle in history["point_snapshots"].items():
            facts = task.get(handle)["facts"]
            # General outcomes carry no solutions. Only attach prose if it was
            # checked for this exact subquestion and view in this session.
            native["records"].append(
                {
                    "concept_key": key,
                    "prior_outcomes": [
                        {"date": ev["study_date"], "event": ev["event_id"], "outcome": ob.get("outcome")}
                        for ev in facts[-2:]
                        for ob in (ev.get("observations") or [])[-1:]
                    ],
                    "source_handle": handle,
                }
            )
        info["scope_restriction"] = (
            "part_specific_evidence_required" if "reviewed" not in info else "reviewed_part_only"
        )
    if fields and not row["part"] and any(not field_at(native, f) for f in fields):
        # Select complete fields from the same authorized native read. More space
        # inside the native object never increases the delivered teaching budget.
        full = resolve_teaching_concepts(
            task.root, item["keys"] or row["concepts"], **{**args, "max_bytes": BUDGET}
        )
        if (
            full.get("source_version") == native.get("source_version")
            and full.get("status") == "available"
        ):
            material = {k: full[k] for k in ("status", "view", "version", "source_version") if k in full}
            record_fields = {
                f.split(".")[1] for f in fields if f.startswith("records.") and len(f.split(".")) >= 2
            }
            material["records"] = [
                {
                    k: v
                    for k, v in r.items()
                    if k in record_fields | {"concept_key", "concept_name", "status"}
                }
                for r in full.get("records", [])
            ]
            for field in fields:
                top = field.split(".")[0]
                if top != "records" and top in full:
                    material[top] = full[top]
            if (
                all(field_at(material, f) for f in fields)
                and len(src.canonical({**material, "study": info})) <= budget
            ):
                native = material
    body = {**native, "study": info}
    if len(src.canonical(body)) > budget:
        body = {
            "status": "budget_omitted",
            "view": view,
            "records": [],
            "study": {
                "session": task.sid,
                "item": row["id"],
                "history_ref": item["history"],
                "expand": "study evidence",
            },
        }
    return body


def refresh(task, item_id=None, *, affected_keys=None):
    doc, prev = task.load(active=True)
    inventory = src.refresh_sources(task.root)
    gen = src.generation(task.root)
    require(inventory["raw_highwater"] == gen["raw_highwater"], "source_ledger_advanced_retry")
    dirty = inventory != doc["inventory"] or gen != doc["generation"]
    shared = {}
    for k, item in doc["items"].items():
        if item["state"] != "open" or item_id and k != item_id:
            continue
        if affected_keys is not None and not affected_keys.intersection(
            item["keys"] or src.point_keys(task.root, item["map"]["concepts"])
        ):
            continue
        current = material_ok(item["map"]["sources"]) and material_ok(doc["sources"])
        if (
            current
            and inventory == doc["inventory"]
            and item["generation"] == gen
            and item["gap"] != "source_missing_or_changed"
            and src.selected_current(task.root, item["keys"])
            and dependency_guard(task, item) == item["dependency_guard"]
        ):
            continue
        new = build_item(task, item["map"], gen, shared)
        if not current:
            new.update(gap="source_missing_or_changed", cache={})
        for f in ("view", "deliveries", "captures", "closeouts", "original_reads"):
            new[f] = item[f]
        if new["history"] == item["history"] and current and gen == item["generation"]:
            new["reviews"] = item["reviews"]
            if new["reviews"]:
                new["cache"] = {}
        if new != item:
            doc["items"][k] = new
            dirty = True
    if dirty:
        doc.update(generation=gen, inventory=inventory)
        with task.lock():
            require(src.generation(task.root) == gen, "refresh_generation_changed_retry")
            task.publish(doc, prev)
    return state_summary(task)


def edit(task, item_id, *, row=None, grant=None):
    doc, prev = task.load(active=True)
    existing = doc["items"].get(item_id)
    if grant:
        require(existing and existing["state"] == "open", "open_item_required")
        require(
            src.VIEWS.index(grant) >= src.VIEWS.index(existing["view"]),
            "use_protected_read_for_lower_view",
        )
        if existing["view"] == grant:
            return {"item": item_id, "view": grant}
        existing["view"] = grant
    else:
        require(row and row["id"] == item_id, "question_part_identity_required")
        require(not existing or existing["state"] == "open", "closed_item_immutable")
        require(
            existing
            or doc["kind"] == "topic"
            or any(i["map"]["question"] == row["question"] for i in doc["items"].values()),
            "question_outside_declared_scope",
        )
        gen = src.generation(task.root)
        if existing and not row["sources"]:
            row["sources"] = existing["map"]["sources"]
        if not existing and not row["sources"]:
            parent = next(
                (i["map"] for i in doc["items"].values() if i["map"]["question"] == row["question"]),
                None,
            )
            row["sources"] = parent["sources"] if parent else doc["sources"]
        require(
            row["sources"] or row["question"].startswith("topic:"),
            "new_question_requires_original_source",
        )
        retained = {
            meta["scope_version"]
            for a in doc.get("original_archives", [])
            for meta in a["files"].values()
        }
        new_sources = [r for r in row["sources"] if r.get("sha256") not in retained]
        if new_sources:
            doc.setdefault("original_archives", []).append(retain_sources(task, new_sources))
        signature = src.digest(row)
        prior_variants = dict(existing.get("variants", {})) if existing else {}
        variant = task.get(prior_variants[signature]) if signature in prior_variants else None
        if (
            variant
            and variant["generation"] == gen
            and dependency_guard(task, variant) == variant["dependency_guard"]
        ):
            updated = variant
        else:
            updated = build_item(task, row, gen, {})
        if existing:
            prior_variants[src.digest(existing["map"])] = task.put(
                {
                    k: v
                    for k, v in existing.items()
                    if k not in ("variants", "captures", "deliveries", "closeouts", "original_reads")
                }
            )
        updated["variants"] = prior_variants
        if existing:
            for k in ("captures", "deliveries", "closeouts", "original_reads"):
                updated[k] = existing[k]
            if (
                existing["map"]["sources"] == row["sources"]
                and existing["map"]["formal_id"] == row["formal_id"]
            ):
                updated["view"] = existing["view"]
        else:
            doc["order"].append(item_id)
        doc["items"][item_id] = updated
    with task.lock():
        if row:
            require(gen == src.generation(task.root), "mapping_generation_changed_retry")
        task.publish(doc, prev)
    return {
        "status": "view_bound" if grant else "mapping_updated",
        "session": task.sid,
        "item": item_id,
        "view": doc["items"][item_id]["view"],
        "gap": doc["items"][item_id]["gap"],
    }


def resolve(
    task,
    item_id,
    view,
    budget,
    *,
    labels=(),
    operation=None,
    formal=None,
    question=None,
    fields=(),
    pending=None,
):
    began = perf_counter()
    doc, prev = task.load(active=True)
    item = doc["items"].get(item_id)
    require(item and item["state"] == "open", "open_item_required")
    row = item["map"]
    require(not question or question == row["question"], "study_question_mismatch")
    require(not formal or formal == row["formal_id"], "study_formal_id_mismatch")
    require(src.VIEWS.index(view) <= src.VIEWS.index(item["view"]), "study_view_not_authorized_for_item")
    require(512 <= budget <= BUDGET, "study_budget_outside_teaching_contract")
    if not config(task.root)["enabled"]:
        from math_teaching_context import resolve_teaching_concepts

        native = resolve_teaching_concepts(
            task.root,
            list(labels) or item["keys"],
            view,
            budget,
            operation=operation or row["operation"],
            formal_id=formal or row["formal_id"],
            source_id=question
            or (None if row["question"].startswith("topic:") or row["formal_id"] else row["question"]),
            teaching_turn=True,
        )
        if view == "protected" or row["part"]:
            return {
                "status": "protected" if view == "protected" else "part_specific_native_read_required",
                "view": view,
                "source_version": native.get("source_version"),
                "records": [],
            }
        return native
    repair_reason = None
    # A new point or operation is a scoped revision, not a new personal fact.
    if (labels and list(labels) != row["concepts"] and list(labels) != item["keys"]) or (
        operation and operation != row["operation"]
    ):
        row = {
            **row,
            "concepts": list(labels) or row["concepts"],
            "operation": operation or row["operation"],
            "gap": row["gap"] if row["gap"] == "source_on_hold" else None,
            "basis": "current scoped teaching request",
        }
        edit(task, item_id, row=row)
        repair_reason = "current_mapping_repaired"
        doc, prev = task.load(active=True)
        item = doc["items"][item_id]
        # A repair cannot grant a view by changing the mapping.
        if src.VIEWS.index(view) > src.VIEWS.index(item["view"]):
            return {
                "status": "scope_changed_reauthorize_item",
                "session": task.sid,
                "item": item_id,
                "records": [],
            }
    gen = src.generation(task.root)
    sources = [*doc["sources"], *item["map"]["sources"]]
    if not material_ok(sources):
        return {
            "status": "source_missing_or_changed",
            "session": task.sid,
            "item": item_id,
            "records": [],
            "recovery": "inspect original and map its new version",
        }
    if item["gap"] == "source_on_hold":
        return {"status": "source_on_hold", "records": []}
    if gen["native_status"] != "ready":
        return {
            "status": "stale",
            "records": [],
            "reason": "native_generation_unavailable",
            "recovery": "refresh native projection",
        }
    if (
        gen != item["generation"]
        or not src.selected_current(task.root, item["keys"])
        or dependency_guard(task, item) != item["dependency_guard"]
    ):
        refresh(task, item_id)
        repair_reason = "dependency_refresh"
        doc, prev = task.load(active=True)
        item = doc["items"][item_id]
    fields = list(fields)
    if view != "protected" and not src.selected_current(task.root, item["keys"]):
        return {"status": "stale", "records": [], "reason": "selected_native_sources_changed"}
    overlay = None
    if pending:
        import math_memory_pending

        cid = pending["capture_id"]
        require(
            cid in item["captures"] and cid not in item["closeouts"],
            "pending_capture_not_bound_to_this_item",
        )
        require(view != "protected", "pending_evidence_protected")
        if item["map"]["part"]:
            require(
                pending.get("spans")
                and not any(pending.get(k) for k in ("sequences", "hint_sequences", "whole_capture")),
                "mixed_capture_requires_exact_part_span",
            )
        overlay = math_memory_pending.query_pending(
            task.root, view=view, limit=1, max_bytes=min(1500, budget // 2), **pending
        )
    effective_budget = (
        budget - 96 - (len(src.canonical({"pending_evidence": overlay})) + 4 if overlay else 0)
    )
    require(effective_budget >= 384, "complete_pending_field_requires_larger_budget")
    key = cache_key(view, budget, fields)
    hit = overlay is None and key in item["cache"] and src.selected_current(task.root, item["keys"])
    body = (
        task.get(item["cache"][key]) if hit else compile_body(task, item, view, effective_budget, fields)
    )
    if view=="protected":
        from math_sprint.goal.source_bindings import reviewed_student_surface
        surface=reviewed_student_surface(task.root,row.get("formal_id") or row["question"],row.get("part"))
        if surface is not None:
            for hidden in ("question_statement","question_image","statement_status"):body.pop(hidden,None)
            body.update(surface)
    if view != "protected" and not item["gap"]:
        import math_basic_formulas as specified
        lesson=body.get("study",{}).get("prepared_lesson",{})
        terms=[row.get("operation",""),lesson.get("prompt","")]
        if view=="direct":
            terms.append(lesson.get("conclusion",""))
        body=specified.attach_teaching(body,task.root,view,row.get("formal_id") or row["question"],
                                      terms,budget=effective_budget,part=row.get("part") or None)
    if overlay is not None:
        body["pending_evidence"] = overlay
    hit = hit and qualified(body, item, view, fields)
    route = repair_reason or ("prepared_hit" if hit else "current_point_native_fallback")
    if not hit and not qualified(body, item, view, fields):
        body["study"]["gap"] = item["gap"] or "required_field_or_evidence_missing"
        body["study"]["missing_fields"] = [f for f in fields if not field_at(body, f)]
    # The output receipt is inside the same maximum, and excludes its own hash.
    receipt = src.digest([task.sid, item_id, view, gen, prev, body])

    def wrap(value):
        return {**value, "delivery": receipt}

    if len(src.canonical(wrap(body))) > budget:
        body = compile_body(task, item, view, effective_budget, fields)
        if overlay is not None:
            body["pending_evidence"] = overlay
        if not qualified(body, item, view, fields):
            body["study"]["gap"] = "scoped_expansion_required"
        receipt = src.digest([task.sid, item_id, view, gen, prev, body])
    payload = wrap(body)
    require(len(src.canonical(payload)) <= budget, "combined_teaching_budget_exceeded")
    with task.lock():
        require(
            src.generation(task.root) == gen and material_ok(sources),
            "delivery_dependency_changed_retry",
        )
        obj = task.put(payload)
        if overlay is None and qualified(body, item, view, fields):
            item["cache"][key] = task.put(body)
        item["deliveries"][receipt] = {
            "payload": obj,
            "history": item["history"],
            "view": view,
            "revision": prev,
            "route": route,
            "acknowledged": False,
            "bytes": len(src.canonical(payload)),
            "elapsed_ms": round((perf_counter() - began) * 1000, 3),
        }
        task.publish(doc, prev)
    return payload


def rebind(task, kind, title, rows, refs, syllabus):
    doc, prev = task.load(active=True)
    require(kind == doc["kind"] and title == doc["title"], "different_scope_requires_another_session")
    by_id = {r["id"]: r for r in rows}
    require(
        len(by_id) == len(rows) and set(by_id) == set(doc["order"]),
        "rebind_requires_same_question_and_part_set",
    )
    inventory = src.refresh_sources(task.root)
    gen = src.generation(task.root)
    require(inventory["raw_highwater"] == gen["raw_highwater"], "source_ledger_advanced_retry")
    shared = {}
    for key, item in list(doc["items"].items()):
        if item["state"] != "open":
            continue
        require(not item["captures"] or item["map"] == by_id[key], "saved_original_cannot_be_rebound")
        new = build_item(task, by_id[key], gen, shared)
        for field in ("captures", "deliveries", "closeouts", "original_reads"):
            new[field] = item[field]
        doc["items"][key] = new
    originals = retain_sources(task, [*refs, *(r for row in rows for r in row["sources"])])
    doc.setdefault("original_archives", []).append(originals)
    doc["scope_identity"] = src.digest([kind, title, rows, refs, syllabus, doc["owner"]])
    doc.update(sources=refs, syllabus=syllabus, generation=gen, inventory=inventory)
    with task.lock():
        require(
            src.generation(task.root) == gen
            and material_ok(refs)
            and all(material_ok(row["sources"]) for row in rows),
            "rebind_source_changed",
        )
        task.publish(doc, prev)
    return state_summary(task)


def split_item(task, mapping, base):
    doc, prev = task.load(active=True)
    q = mapping["question"]
    parent_id = scope.make_item(q)["id"]
    parent = doc["items"].get(parent_id)
    require(
        parent and parent["state"] == "open" and not parent["captures"],
        "uncommitted_parent_item_required",
    )
    parts = [scope.supplied({**mapping, **v, "question": q}, base) for v in mapping["parts"]]
    require(
        parts and len({v["id"] for v in parts}) == len(parts) and all(v["part"] for v in parts),
        "unique_subquestions_required",
    )
    gen = src.generation(task.root)
    shared = {}
    for row in parts:
        require(row["id"] not in doc["items"], "subquestion_already_mapped")
        if not row["sources"]:
            row["sources"] = parent["map"]["sources"]
        doc["items"][row["id"]] = build_item(task, row, gen, shared)
    retained = {
        meta["scope_version"] for a in doc.get("original_archives", []) for meta in a["files"].values()
    }
    additions = [r for row in parts for r in row["sources"] if r.get("sha256") not in retained]
    if additions:
        doc.setdefault("original_archives", []).append(retain_sources(task, additions))
    index = doc["order"].index(parent_id) + 1
    doc["order"][index:index] = [r["id"] for r in parts]
    parent["state"] = "expanded"
    with task.lock():
        require(gen == src.generation(task.root), "mapping_generation_changed_retry")
        task.publish(doc, prev)
    return state_summary(task)


def acknowledge(task, item_id, receipt):
    with task.lock():
        doc, prev = task.load(active=True)
        d = doc["items"][item_id]["deliveries"][receipt]
        require(task.get(d["payload"])["delivery"] == receipt, "delivery_mismatch")
        if not d["acknowledged"]:
            d["acknowledged"] = True
            task.publish(doc, prev)
    return {"status": "acknowledged", "receipt": receipt, **d}


def evidence(task, a):
    doc, _ = task.load(active=True)
    item = doc["items"][a.item]
    require(item["state"] == "open", "open_item_required")
    require(
        item["generation"] == src.generation(task.root) and material_ok(item["map"]["sources"]),
        "refresh_current_item_before_evidence_read",
    )
    history = task.get(item["history"])
    refs = history["raw_candidates"]
    result = {
        "history": item["history"],
        "candidate_total": len(refs),
        "accepted_bindings": len(history["accepted_bindings"]),
        "gaps": len(history["gaps"]),
        "view": item["view"],
        "offset": a.offset,
        "semantic_complete": False,
    }
    if item["view"] == "protected":
        require(not a.capture and not a.note, "original_withheld_in_protected_view")
        return {**result, "status": "protected"}
    require(a.offset >= 0, "negative_cursor")
    page = refs[a.offset : a.offset + 12]
    result["candidates"] = [
        {"capture": r["capture"], "sequences": r["sequences"], "sha256": r["sha256"]} for r in page
    ]
    result["next_offset"] = a.offset + len(page) if a.offset + len(page) < len(refs) else None
    if not a.capture:
        return result
    require(
        item["view"] == "direct" and a.sequence is not None and a.role and a.span,
        "exact_direct_original_sequence_role_span_required",
    )
    candidate = next((r for r in refs if r["capture"] == a.capture), None)
    require(candidate, "capture_outside_point_candidates")
    turns = src.original_window(task.root, candidate, a.sequence)
    turn = next(t for t in turns if t["sequence"] == a.sequence)
    first, last = a.span
    require(
        turn["role"] == a.role and 0 <= first < last <= len(turn["text"]),
        "invalid_original_role_or_span",
    )
    quote = turn["text"][first:last]
    require(len(quote.encode()) <= 2400, "request_one_smaller_complete_evidence_span")
    result = {
        "origin_kind": "retrieval_feedback",
        "status": "original_span_verified",
        "role": a.role,
        "sequence": a.sequence,
        "span": a.span,
        "text": quote,
        "sha256": candidate["sha256"],
        "capture": a.capture,
        "neighbor_roles": [[t["sequence"], t["role"]] for t in turns],
    }
    with task.lock():
        doc, prev = task.load(active=True)
        current = doc["items"][a.item]
        require(
            current["history"] == item["history"] and current["view"] == "direct", "review_scope_changed"
        )
        original_sha = task.put(result)
        current["original_reads"][original_sha] = item["history"]
        if a.note:
            require(0 < len(a.note.encode()) <= 1000, "review_note_outside_teaching_budget")
            current["reviews"]["direct"] = task.put(
                {
                    "origin_kind": "preparation_inference",
                    "teaching_note": a.note,
                    "history": item["history"],
                    "item": a.item,
                    "original": result,
                }
            )
            current["cache"] = {}
        task.publish(doc, prev)
    return result


def add_parser(commands):
    p = commands.add_parser(
        "study", help="Prepare or continue a specified paper/topic in the normal math reader"
    )
    actions = p.add_subparsers(dest="action", required=True)
    for name in (
        "start",
        "prepare",
        "rebind",
        "status",
        "resume",
        "refresh",
        "map",
        "authorize",
        "ack",
        "evidence",
        "link-capture",
        "finalize",
        "cancel",
        "end",
        "config",
    ):
        s = actions.add_parser(name)
        if name not in ("config", "link-capture", "finalize"):
            s.add_argument("--session")
        if name == "start":
            s.add_argument("request")
        if name in ("start", "prepare", "rebind"):
            group = s.add_mutually_exclusive_group(required=name != "start")
            group.add_argument("--topic")
            group.add_argument("--mock", type=int)
            group.add_argument("--year", type=int)
            group.add_argument("--queue")
            group.add_argument("--scope-file", type=Path)
            s.add_argument("--group", choices=["数学一", "数学二", "数学三"], default="数学一")
            s.add_argument(
                "--syllabus", type=Path, help="Verified official syllabus for the declared exam and year"
            )
            s.add_argument("--exam-year", type=int, default=2027)
        if name in ("authorize", "ack", "evidence"):
            s.add_argument("--item", required=True)
        if name == "refresh":
            s.add_argument("--item")
        if name == "map":
            s.add_argument("--mapping", type=Path, required=True)
        if name == "authorize":
            s.add_argument("--view", choices=src.VIEWS, required=True)
        if name == "ack":
            s.add_argument("--delivery", required=True)
        if name == "evidence":
            s.add_argument("--offset", type=int, default=0)
            s.add_argument("--capture")
            s.add_argument("--sequence", type=int)
            s.add_argument("--role", choices=("assistant", "user"))
            s.add_argument("--span", nargs=2, type=int)
            s.add_argument("--note")
        if name == "link-capture":
            s.add_argument("--capture", required=True)
        if name == "finalize":
            s.add_argument("--workspace", type=Path, required=True)
        if name == "config":
            s.add_argument("--set", choices=("on", "off"))


def dispatch(root, a):
    root = Path(root).resolve()
    if a.action == "start":
        routed = scope.route_request(a)
        if routed is not None:
            return routed
    if a.action == "config":
        if a.set:
            atomic(
                root / CONFIG,
                {"schema": SCHEMA, "enabled": a.set == "on", "physical_auto_delete": False},
            )
        return config(root)
    if a.action in ("finalize", "link-capture"):
        import math_prestudy_closeout as close

        return (
            close.after_reconcile(root, a.workspace.resolve())
            if a.action == "finalize"
            else close.bind_capture(root, a.capture)
        )
    owner = os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SESSION_ID") or "local-cli"
    if a.action in ("prepare", "rebind"):
        require(config(root)["enabled"], "prestudy_priority_disabled")
        kind, title, items, refs = scope.resolve_scope(root, a)
        syllabus = {"exam": a.group, "year": a.exam_year, "status": "unverified"}
        if a.syllabus:
            orig = scope.ref(a.syllabus)
            require(orig["sha256"], "syllabus_source_missing")
            syllabus.update(source=orig, status="operator_verified_official_source")
            refs.append(orig)
        day = datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
        routing = [owner, day, kind, title, refs]
        task = Task(root, a.session or "MPS-" + src.digest(routing)[:24])
        while not a.session and task.pointer.is_file():
            old, rev = task.load()
            if old["state"] == "active":
                break
            task = Task(root, "MPS-" + src.digest([routing, rev])[:24])
        if a.action == "rebind":
            require(a.session, "exact_session_required_to_rebind")
            return rebind(task, kind, title, items, refs, syllabus)
        return prepare(task, kind, title, items, refs, syllabus, owner)
    if not a.session:
        found = []
        for pointer in sorted((root / src.PRIVATE / "sessions").glob("*/current.json")):
            task = Task(root, pointer.parent.name)
            doc, _ = task.load()
            if doc["state"] == "active":
                found.append((task.sid, doc["owner"]))
        same = [sid for sid, o in found if o == owner]
        pool = same or [sid for sid, _ in found]
        if len(pool) != 1:
            return {
                "status": "choose_existing_session" if pool else "no_active_session",
                "sessions": pool,
            }
        a.session = pool[0]
    task = Task(root, a.session)
    if a.action == "status":
        return state_summary(task)
    if a.action in ("refresh", "resume"):
        return refresh(task, getattr(a, "item", None))
    if a.action == "map":
        mapping = src.read(a.mapping)
        if "parts" in mapping:
            return split_item(task, mapping, a.mapping.resolve().parent)
        row = scope.supplied(src.read(a.mapping), a.mapping.resolve().parent)
        return edit(task, row["id"], row=row)
    if a.action == "authorize":
        return edit(task, a.item, grant=a.view)
    if a.action == "ack":
        return acknowledge(task, a.item, a.delivery)
    if a.action == "evidence":
        return evidence(task, a)
    from math_prestudy_closeout import retire

    return retire(task, "cancelled" if a.action == "cancel" else "ended")
