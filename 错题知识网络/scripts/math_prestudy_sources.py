"""Local preparation evidence. Only source locators and a rebuildable search index live here."""

from __future__ import annotations

from contextlib import closing
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

import math_concept_index as concepts
import math_memory_projection as projection
import math_memory_record_scopes as scopes
import math_memory_utterances as quotes
import math_runtime_paths
import study_personalization_math as personal

ROOT = math_runtime_paths.ROOT
NATIVE = Path("数学一回滚复习系统")
PRIVATE = Path(".private/math-prestudy")
CONTRACT = Path("codex-skill-sources/kaoyan-math-question-worker/references/prestudy.md")
LEDGER = NATIVE / "快速入库事件.jsonl"
VIEWS = ("protected", "after_attempt", "direct")


def canonical(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def stamp(path):
    try:
        s = path.stat()
        return (s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_ino)
    except FileNotFoundError:
        return None


@lru_cache(maxsize=8192)
def _file_hash(path, signature):
    if signature is None:
        return None
    with path.open("rb") as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def file_hash(path):
    return _file_hash(path, stamp(path))


def ro(path):
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))


def native_modules():
    scripts = str(ROOT / NATIVE / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import quick_intake

    return quick_intake


def generation(root):
    identity = personal.current_identity(root)
    hot = root / concepts.INDEX.parent
    teaching = Path("错题知识网络/scripts")
    files = [
        CONTRACT,
        teaching / "math_teaching_context.py",
        teaching / "math_study_session.py",
        teaching / "math_daily_prestudy.py",
        teaching / "math_learning_profiles.py",
        teaching / "math_personal_recall.py",
        teaching / "math_prestudy_sources.py",
        teaching / "math_prestudy_scope.py",
        teaching / "math_prestudy_closeout.py",
        teaching / "math_tutoring_inputs.py",
        teaching / "math_memory_context.py",
        Path("codex-skill-sources/kaoyan-math-question-worker/SKILL.md"),
        Path("AGENTS.md"),
        math_runtime_paths.codex_home() / "AGENTS.md",
        math_runtime_paths.codex_home() / "skills/kaoyan-math-question-worker" / "SKILL.md",
        math_runtime_paths.codex_home()
        / "skills/kaoyan-math-question-worker"
        / "references/prestudy.md",
    ]
    settings = [hot / "memory-backends/config.json", *sorted((hot / "教学偏好").glob("*.json"))]
    return {
        "formal": identity.get("formal_version"),
        "personal": identity.get("version"),
        "native_status": identity["status"],
        "raw_highwater": list(stamp(root / LEDGER) or ()),
        "review_highwater": list(stamp(root / NATIVE / "复习记录.jsonl") or ()),
        "utterance_version": file_hash(root / quotes.RECEIPT),
        "record_scopes_sha256": file_hash(root / scopes.OUTPUT),
        "contract": digest([(str(p), file_hash(root / p)) for p in files]),
        "settings": digest([(p.name, file_hash(p)) for p in settings]),
        "exam_material": file_hash(root / "真题数据库/catalog.json"),
    }


def point_keys(root, labels):
    if not (root / concepts.INDEX).is_file():
        return []
    with ro(root / concepts.INDEX) as c:
        bad = c.execute("select value from meta where key='alias_problems'").fetchone()
        ambiguous = {concepts.normalize(r["alias"]) for r in json.loads(bad[0])} if bad else set()
        result = []
        for label in labels:
            normalized = concepts.normalize(label)
            if normalized in ambiguous:
                continue
            rows = c.execute(
                "select key from concepts where key=? union select key from lookup where name=?",
                (label, normalized),
            ).fetchall()
            if len(rows) == 1 and rows[0][0] not in result:
                result.append(rows[0][0])
        return result


def selected_current(root, keys):
    if not (root / concepts.INDEX).is_file():
        return False
    with ro(root / concepts.INDEX) as c:
        guard = projection.check_query_dependencies(root, c, keys)
    return guard["status"] == "ready" and not guard["exam_changed"]


def inside(root, ref):
    p = Path(ref)
    if p.is_absolute() or ".." in p.parts:
        raise ValueError("invalid_native_source_locator")
    return root / p


def lookup_inventory(root):
    if not (root / concepts.INDEX).is_file():
        return {"status": "native_index_missing"}
    identity = personal.current_identity(root)
    version = identity.get("version")
    if identity["status"] != "ready":
        return {"status": identity["status"]}
    result = {}
    try:
        source_scope = scopes._load(root, version)
    except (OSError, ValueError):
        scopes.refresh(root, version)
        source_scope = scopes._load(root, version)
    result["record_scopes"] = {
        "version": source_scope["version"],
        "records": len(source_scope["records"]),
        "missing": len(source_scope.get("missing", [])),
    }

    def utterance_meta():
        with ro(root / quotes.INDEX) as c:
            return {
                k: json.loads(v)
                for k, v in c.execute(
                    "select key,value from meta where key in ('native_version','version','utterance_count','binding_count','excluded_count')"
                )
            }

    try:
        meta = utterance_meta()
        quotes._check_receipt(root, meta["version"])
        if meta["native_version"] != version:
            raise ValueError("accepted_utterance_index_stale")
    except (sqlite3.Error, KeyError, OSError, ValueError):
        quotes.refresh(root, version)
        meta = utterance_meta()
    result["user_utterances"] = meta
    with ro(root / concepts.INDEX) as c:
        result["native_sources"] = c.execute("select count(*) from sources").fetchone()[0]
        result["accepted_review_records"] = c.execute(
            "select count(*) from records where json_extract(payload,'$.kind')='concept_review'"
        ).fetchone()[0]
    return result


def refresh_sources(root):
    """Inventory accepted native packages, parsing only new or changed originals."""
    qi = native_modules()
    ledger = root / LEDGER
    highwater = stamp(ledger)
    replay = qi.replay(qi.load_jsonl(ledger))
    try:
        native_inventory = lookup_inventory(root)
    except (OSError, ValueError, KeyError, sqlite3.Error) as error:
        native_inventory = {"status": "partial", "reason": str(error)}
    db = root / PRIVATE / "source-index.sqlite3"
    db.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(db, timeout=60)) as c, c:
        c.executescript("""
          create table if not exists docs(cid text primary key, fingerprint text, manifest text,
            manifest_sha text, path text, sha text, status text, n integer);
          create table if not exists turns(cid text, sequence integer, role text, terms text,
            primary key(cid,sequence));
          create table if not exists meta(k text primary key, v text);
        """)
        c.execute("begin immediate")
        if stamp(ledger) != highwater:
            raise ValueError("source_ledger_advanced_retry")
        seen = set()
        for cid, event in replay["captures"].items():
            if cid not in replay["closed_by"]:
                continue
            seen.add(cid)
            bundle = qi.effective_source_bundle(event, replay["amendments"][cid]) or {}
            rel, sha = bundle.get("manifest_path"), bundle.get("manifest_hash")
            prev = c.execute("select fingerprint,path from docs where cid=?", (cid,)).fetchone()
            manifest = inside(root, rel) if rel else None

            def signature(path):
                return digest(
                    [
                        sha,
                        stamp(manifest) if manifest else None,
                        stamp(inside(root, path)) if path else None,
                        replay["closed_by"][cid],
                    ]
                )

            if prev and prev[0] == signature(prev[1]):
                continue
            path = raw_sha = None
            rows = []
            status = "original_conversation_not_declared"
            if manifest and file_hash(manifest) == sha and sha:
                data = read(manifest)
                files = data.get("files", {})
                ref = files.get("conversation", {}) if isinstance(files, dict) else {}
                if ref.get("path"):
                    path, raw_sha = ref["path"], ref["sha256"]
                    original = inside(root, path)
                    if file_hash(original) == raw_sha:
                        rows = [
                            (cid, t["sequence"], t["role"], t["text"].casefold())
                            for t in read(original).get("turns", [])
                            if isinstance(t.get("text"), str)
                        ]
                        status = "indexed" if rows else "conversation_empty"
                    else:
                        status = "original_missing_or_changed"
            elif rel:
                status = "manifest_missing_or_changed"
            c.execute("delete from turns where cid=?", (cid,))
            c.executemany("insert into turns values(?,?,?,?)", rows)
            c.execute(
                "insert or replace into docs values(?,?,?,?,?,?,?,?)",
                (cid, signature(path), rel, sha, path, raw_sha, status, len(rows)),
            )
        for (cid,) in c.execute("select cid from docs").fetchall():
            if cid not in seen:
                c.execute("delete from turns where cid=?", (cid,))
                c.execute("delete from docs where cid=?", (cid,))
        if stamp(ledger) != highwater:
            raise ValueError("source_ledger_advanced_retry")
        totals = dict(c.execute("select status,count(*) from docs group by status"))
        catalog = digest(c.execute("select cid,fingerprint,status from docs order by cid").fetchall())
        c.execute("insert or replace into meta values('catalog',?)", (catalog,))
        return {
            "catalog": catalog,
            "raw_highwater": list(highwater or ()),
            "accepted_captures": len(seen),
            "all_captures": len(replay["captures"]),
            "originals": totals,
            "turns": c.execute("select count(*) from turns").fetchone()[0],
            "pending_excluded": len(replay["captures"]) - len(seen),
            "native_indexes": native_inventory,
        }


def history(root, keys, terms, catalog):
    """Exhaust exact membership and term matches; candidates keep their roles, never imply mastery."""
    native_version = catalog["personal"]
    sources = {}
    gaps = []
    if keys and native_version:
        try:
            scope = scopes._load(root, native_version)
            for row in scope["records"]:
                if set(keys).intersection(row["concept_keys"]):
                    for b in row["bindings"]:
                        sources.setdefault(b["capture_id"], set())
            gaps.extend(scope.get("missing", []))
        except (OSError, ValueError) as exc:
            gaps.append(str(exc))
    if keys:
        marks = ",".join("?" for _ in keys)
        with ro(root / concepts.INDEX) as c:
            terms = [
                *terms,
                *(
                    name
                    for (name,) in c.execute(
                        "select distinct name from lookup where key in (" + marks + ")", keys
                    )
                ),
            ]
    accepted = []
    if keys and (root / quotes.INDEX).is_file():
        with ro(root / quotes.INDEX) as c:
            meta = dict(
                c.execute("select key,value from meta where key in ('version','native_version')")
            )
            try:
                quotes._check_receipt(root, json.loads(meta["version"]))
                valid = json.loads(meta["native_version"]) == native_version
            except (ValueError, OSError, KeyError):
                valid = False
            if valid:
                placeholders = ",".join("?" for _ in keys)
                for uid, payload in c.execute(
                    "select utterance_id,payload from bindings where concept_key in ("
                    + placeholders
                    + ") order by study_date,utterance_id",
                    keys,
                ):
                    b = json.loads(payload)
                    accepted.append(
                        {
                            "utterance": uid,
                            **{
                                k: b.get(k)
                                for k in (
                                    "capture_id",
                                    "concept_key",
                                    "role",
                                    "sequence",
                                    "study_date",
                                    "hint_sequences",
                                    "source_refs",
                                    "assessment_status",
                                )
                            },
                        }
                    )
                    if b.get("capture_id"):
                        sources.setdefault(b["capture_id"], set()).add(b["sequence"])
            else:
                gaps.append("utterance_generation_unavailable")
    raw = []
    with ro(root / PRIVATE / "source-index.sqlite3") as c:
        terms = list(
            dict.fromkeys(
                t.casefold() for t in terms if len(t.strip()) >= 2 and not t.startswith("MATH-CONCEPT-")
            )
        )
        for term in terms:
            for cid, seq in c.execute(
                "select cid,sequence from turns where role='user' and instr(terms,?)>0", (term,)
            ):
                sources.setdefault(cid, set()).add(seq)
        for cid in sorted(sources):
            doc = c.execute(
                "select path,sha,status,manifest,manifest_sha from docs where cid=?", (cid,)
            ).fetchone()
            if not doc or doc[2] != "indexed":
                gaps.append({"capture": cid, "reason": doc[2] if doc else "outside_raw_index"})
                continue
            raw.append(
                {
                    "capture": cid,
                    "path": doc[0],
                    "sha256": doc[1],
                    "manifest": doc[3],
                    "manifest_sha256": doc[4],
                    "sequences": sorted(sources[cid]),
                    "role": "candidate_original_not_adjudicated",
                }
            )
    return {
        "origin_kind": "prior_verified_evidence",
        "native_version": native_version,
        "keys": keys,
        "raw_candidates": raw,
        "accepted_bindings": accepted,
        "gaps": gaps,
        "coverage": "accepted_exact_bindings_and_literal_matches; semantic_coverage_requires_original_review",
    }


def original_window(root, candidate, sequence):
    path = inside(root, candidate["path"])
    if file_hash(path) != candidate["sha256"]:
        raise ValueError("original_missing_or_changed")
    turns = read(path)["turns"]
    for n, turn in enumerate(turns):
        if turn["sequence"] == sequence:
            return [
                {"role": t["role"], "sequence": t["sequence"], "text": t["text"]}
                for t in turns[max(0, n - 1) : n + 2]
            ]
    raise ValueError("sequence_missing")
