"""Durable, local derived math projections. The HTTP reader has no write API."""
from __future__ import annotations
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import uuid
from datetime import date

from display_sections import AREAS, KINDS, ROLES, compose, original, words
from math_entry import discover_repo


PROTOCOL="study-display/v1"
VERSION="math-page/1.1.0"
RENDERER="math-sheet/1.0.0"
SCOPE=("source_version","attempt_id","access_epoch")
KEY=re.compile(r"(?:q|topic|demo)-[a-f0-9]{32}|\d{4}-\d{2}-\d{2}")
SECTION=re.compile(r"[a-z][a-z0-9-]{0,79}")
RESERVED={"problem","sheet","heading","status","question","steps","notes","navigation","identity","phase","part","revision","columns","navlist"}
AREA_ID={"question","steps","notes"}


class Rejected(ValueError):
    pass


def canon(v): return json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
def sha(b): return hashlib.sha256(b).hexdigest()
def read_json(path): return json.loads(path.read_bytes())
def home(): return Path(os.environ.get("STUDY_DISPLAY_HOME") or Path.home()/"Library/Application Support/KaoyanStudyDisplay").expanduser().resolve()


def atomic(path,value):
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        try:
            f.write(canon(value)); f.flush(); os.fsync(f.fileno())
            os.replace(tmp,path)
        finally: tmp.unlink(missing_ok=True)


@contextlib.contextmanager
def locked(path):
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    with path.open("a+b") as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        yield


def entity(kind,locator):
    words(locator)
    if kind=="day":
        if date.fromisoformat(locator).isoformat()!=locator: raise ValueError("ISO date required")
        return locator
    prefix={"question":"q","topic":"topic","synthetic":"demo"}[kind]
    return prefix+"-"+sha(canon([kind,locator]))[:32]


def route(kind,k):
    segment={"question":"q","synthetic":"q","day":"day","topic":"topic"}[kind]
    return "/math/"+segment+"/"+k


def public(st):
    private={"detail_nodes","detail_order","detail_lineage","detail_inputs","retired_details","chat_lines","given_visual","detail_generation","source_image_sha256"}
    allowed=st["order"]
    if any(st["sections"][sid].get("detail_inputs") for sid in allowed):
        from math_details import effective_targets
        valid=effective_targets(st)
        allowed=[sid for sid in allowed if not (st["sections"][sid].get("detail_inputs",{}).keys()-valid.keys())]
    def visible(sid):
        sec=st["sections"][sid]
        # Keep previous versions in the local store. Removed nodes have no public history.
        omit=private | ({"replaced"} if sec.get("retired_details") or sec.get("detail_inputs") else set())
        return {k:v for k,v in sec.items() if k not in omit}
    return {"entity_key":st["entity_key"],**st["scope"],"revision":st["revision"],"title":st["title"],
            "path":st["path"],"phase":st["phase"],"current_part":st["current_part"],"kind":st["kind"],
            **({"layout":"saved-review"} if st.get("saved_review") else {}),
            "sections":[visible(sid) for sid in allowed],"renderer_version":RENDERER}


def meta(st):
    return {"entity_key":st["entity_key"],**st["scope"],"revision":st["revision"],"content_hash":st["content_hash"]}


def section_id(value):
    if not isinstance(value,str) or not SECTION.fullmatch(value) or value in RESERVED:
        raise ValueError("invalid or reserved section ID")
    return value


def review_order(store, st, items, package_id):
    """Reuse public units or typeset a tutor's recap under an existing part grant."""
    if not isinstance(items, list) or not items or items[0] != "problem":
        raise Rejected("review_requires_original_problem")
    boards = {"question": ("question", "text"), "formulas": ("notes", "formula"), "steps": ("steps", "text")}
    order = []
    changed = False
    for item in items:
        if isinstance(item, str):
            sid = item
            if sid not in st["sections"] or (sid != "problem" and sid not in st["grants"]):
                raise Rejected("review_requires_published_sections")
        else:
            sid = section_id(item["id"])
            basis = st["grants"].get(item["basis"])
            if (not sid.startswith("recap-") or st["phase"] == "protected" or not basis
                    or basis["content_role"] != "assistant_explanation"
                    or item["basis"] not in st["sections"]):
                raise Rejected("review_requires_published_teaching_basis")
            area, kind = boards[item["board"]]
            if "method" in item:
                if area != "steps" or "lines" in item:
                    raise ValueError("method requires a solution step")
                kind = "method"
                content = {"method": item["method"]}
            else:
                content = {"lines": item["lines"]}
            grant = {**basis, "section_id": sid, "area": area, "kind": kind}
            title = words(item["title"])
            body, ref = compose(st, grant, {"section_id": sid, "title": title, "content": content}, store)
            section = {"id": sid, "focus": grant["focus"], "title": title, "area": area, "kind": kind,
                       "content_role": "assistant_explanation", "html": body, "source_ref": package_id, "evidence": ref}
            old = st["sections"].get(sid)
            if old and any(old.get(k) != section[k] for k in ("content_role", "focus", "kind", "area")):
                raise Rejected("review_section_binding_conflict")
            if not old or any(old.get(k) != v for k, v in section.items()):
                if old:
                    prior = {k: old[k] for k in ("title", "html", "source_ref", "version")}
                    section["replaced"] = [*old.get("replaced", []), {**prior, "reason": "补全快存回顾"}]
                section["version"] = st["revision"] + 1
                st["sections"][sid] = section
                changed = True
            st["grants"][sid] = grant
        if sid in order:
            raise Rejected("duplicate_review_section")
        order.append(sid)
    return order, changed


class Store:
    def __init__(self,root=None):
        self.root=Path(root) if root else home()/"math"

    def directory(self,key):
        if not isinstance(key,str) or not KEY.fullmatch(key): raise Rejected("invalid_entity")
        return self.root/("synthetic" if key.startswith("demo-") else "entities")/key

    def read(self,key):
        return read_json(self.directory(key)/"current.json")

    def lookup(self,kind,locator):
        k=entity(kind,locator)
        alias=self.root/"aliases"/(k+".json")
        return read_json(alias)["entity_key"] if alias.is_file() else k

    def evidence(self,st,reference):
        """Only the trusted native tutor adjudicates meaning. Verify the referenced
        user turn, session, attempt boundary and verbatim bytes before accepting its grant."""
        session=st["session_id"]
        if reference.get("session_id")!=session: raise Rejected("scope_expired")
        line=reference["line"]
        if type(line) is not int or line<st["start_line"]: raise Rejected("out_of_attempt_message")
        proof=words(reference["quote"])
        if st["kind"]=="synthetic":
            if not re.fullmatch(r"[A-Za-z0-9_-]+",session): raise ValueError("bad fixture session")
            log=self.root/"synthetic-transcripts"/(session+".jsonl")
        else:
            repo=discover_repo()
            native=str(repo/"数学一回滚复习系统/scripts")
            if native not in sys.path: sys.path.insert(0,native)
            if st.get("provider")=="claude-code":
                from math_claude_session import ClaudeSessionIndex
                index=ClaudeSessionIndex(Path(st["rollout_path"]),session)
                exact=index.line_for_id(words(reference.get("message_id")))
                start=index.line_for_id(st["start_message_id"])
                if line!=exact or exact<start:raise Rejected("out_of_attempt_message")
                msg=index.visible.get(exact)
                if not msg or msg["role"]!="user":raise Rejected("expected_user_evidence")
                text="\n".join(b.get("text","") for b in msg["content"] if b.get("type")=="text")
                if proof not in text:raise Rejected("unverified_user_quote")
                return {"session_id":session,"message_id":msg["message_id"],"line":line,
                        "sha256":sha(index.raw_lines[line-1]),"role":"user"},text
            from capture_current_math import locate_rollout
            log=Path(st["rollout_path"]) if st.get("rollout_path") else locate_rollout(session)
        with log.open("rb") as f:
            first=json.loads(f.readline())
            if first.get("type")!="session_meta" or first.get("payload",{}).get("id")!=session:
                raise Rejected("source_session_mismatch")
            raw=next((r for n,r in enumerate(f,2) if n==line),None)
        if not raw: raise Rejected("missing_user_turn")
        row=json.loads(raw);msg=row.get("payload",{})
        if (row.get("type")!="response_item" or msg.get("type")!="message" or msg.get("role")!="user"
                or msg.get("recipient") not in ("all",None) or msg.get("channel") in ("analysis","reasoning")):
            raise Rejected("expected_user_evidence")
        text="\n".join(b.get("text","") for b in msg.get("content",[]) if b.get("type") in ("input_text","text"))
        if "\n## My request:\n" in text: text=text.rsplit("\n## My request:\n",1)[1]
        if proof not in text: raise Rejected("unverified_user_quote")
        return {"session_id":session,"line":line,"sha256":sha(raw),"role":"user"},text

    @staticmethod
    def check(st,d):
        if not st or d.get("expected_scope")!=st["scope"]: raise Rejected("scope_expired")

    def operate(self,action,d):
        op=words(d["operation_id"])
        # The registry lock is needed only while a root is created or aliased.
        registry=locked(self.root/"registry.lock") if action in ("begin","alias") else contextlib.nullcontext()
        with registry:
            k=self.lookup(d["kind"],d["locator"]) if action=="begin" else d["entity_key"]
            folder=self.directory(k)
            with locked(folder/"write.lock"):
                path=folder/"current.json"; st=read_json(path) if path.is_file() else None
                fingerprint=sha(canon([action,d]))
                if action=="begin":
                    if st and st["scope"]["attempt_id"]==d["attempt_id"] and st["scope"]["source_version"]==d["source_version"]:
                        if d.get("expected_scope") is not None and d["expected_scope"]!=st["scope"]:
                            raise Rejected("scope_expired")
                        if st["opening"]==fingerprint and st["phase"]=="protected":
                            return meta(st)
                        raise Rejected("attempt_already_started")
                    if st:
                        self.check(st,d)
                        if d["attempt_id"] in st["spent_attempts"]: raise Rejected("attempt_retired")
                    elif d.get("expected_scope") is not None: raise Rejected("scope_expired")
                else:
                    self.check(st,d)  # before any retry lookup, including alias/restart
                    old=st["ops"].get(op)
                    if old:
                        if old["fingerprint"]!=fingerprint: raise Rejected("operation_conflict")
                        return old["result"]
                if d.get("expected_revision")!=(st["revision"] if st else 0): raise Rejected("revision_conflict")
                if action=="begin":
                    kind=d["kind"]; body=original(d["problem"]);ref=words(d["source_ref"])
                    n=st["revision"] if st else 0
                    spent=st["spent_attempts"]+[st["scope"]["attempt_id"]] if st else []
                    if st and (d["attempt_id"]==st["scope"]["attempt_id"] or d["attempt_id"] in spent):
                        raise Rejected("attempt_retired")
                    scope={"source_version":words(d["source_version"]),"attempt_id":words(d["attempt_id"]),
                           "access_epoch":uuid.uuid4().hex}
                    if type(d["start_line"]) is not int or d["start_line"]<1: raise ValueError("invalid attempt boundary")
                    sec={"id":"problem","focus":"problem","title":"题面" if kind in ("question","synthetic") else "概览",
                         "area":"question","content_role":"original","html":body,"source_ref":ref,"version":n+1}
                    if "image" in d["problem"]:
                        sec["source_image_sha256"]=d["problem"]["image"]["sha256"]
                    provider=d.get("provider","codex")
                    if provider not in ("codex","claude-code"):raise ValueError("unsupported native transcript provider")
                    transcript=d.get("rollout_path")
                    if transcript and (not Path(transcript).is_absolute() or not Path(transcript).is_file()):
                        raise ValueError("exact native transcript path required")
                    if provider=="claude-code" and not (transcript and d.get("start_message_id")):
                        raise ValueError("Claude transcript and original start UUID required")
                    st={"provider":provider,"rollout_path":transcript,"start_message_id":d.get("start_message_id"),"kind":kind,"entity_key":k,"path":route(kind,k),"locator":d["locator"],"title":words(d["title"]),
                        "scope":scope,"session_id":words(d["session_id"]),"start_line":d["start_line"],
                        "phase":"protected","current_part":d.get("current_part","题面"),"grants":{},"ops":{},
                        "opening":fingerprint,"order":["problem"],"sections":{"problem":sec},"revision":n,
                        "spent_attempts":spent,"previous_sources":(st["previous_sources"]+[st["scope"]["source_version"]]) if st else []}
                elif action=="authorize":
                    ref,_=self.evidence(st,d["evidence"])
                    if d["view"] not in ("direct","after_attempt"): raise ValueError("unknown teaching view")
                    if not d["sections"]: raise ValueError("explicit section scope required")
                    narrow=d.get("replace_scope") is True or (st["phase"]=="direct" and d["view"]=="after_attempt")
                    # This token concerns reading position only. Every grant still rotates access_epoch.
                    previous_reader_epoch=st.get("reader_epoch",st["scope"]["access_epoch"])
                    carry_reader=not narrow and d["view"]==st["phase"]
                    if narrow:
                        retained={item["section_id"] for item in d["sections"]}
                        for sid in list(st["grants"]):
                            if sid not in retained or st["grants"][sid]["view"]!=d["view"]:
                                del st["grants"][sid]
                                if sid in st["sections"]:
                                    st.setdefault("withdrawn_versions",[]).append(st["sections"].pop(sid))
                                if sid in st["order"]:st["order"].remove(sid)
                    for item in d["sections"]:
                        sid=section_id(item["section_id"])
                        if (item["content_role"] not in ROLES-{"original"} or item["kind"] not in KINDS or
                                item["area"] not in AREAS or not SECTION.fullmatch(item["focus"])):
                            raise ValueError("bad scope for section")
                        new={**item,"view":d["view"],"evidence":ref}
                        if "allow_geometry" in item and (item["kind"]!="visual" or type(item["allow_geometry"]) is not bool):
                            raise ValueError("allow_geometry is a boolean visual grant")
                        if "step_ids" in item:
                            from math_details import STEP
                            ids=item["step_ids"]
                            if (item["kind"]!="method" or not isinstance(ids,list) or not ids or
                                    not all(isinstance(i,str) and STEP.fullmatch(i) for i in ids) or len(set(ids))!=len(ids)):
                                raise ValueError("explicit unique method step ids required")
                        old=st["grants"].get(sid)
                        if old and any(old[f]!=new[f] for f in ("area","focus","kind","content_role")):
                            raise Rejected("section_binding_conflict")
                        if old and old!={**new,"evidence":old["evidence"]}:
                            carry_reader=False
                            if sid in st["sections"]:
                                # Old projections may include a branch or figure no longer granted.
                                st.setdefault("withdrawn_versions",[]).append(st["sections"].pop(sid))
                                st["order"].remove(sid)
                        st["grants"][sid]=new
                    st["scope"]["access_epoch"]=uuid.uuid4().hex
                    st["reader_epoch"]=previous_reader_epoch if carry_reader else st["scope"]["access_epoch"]
                    st["ops"]={};st["phase"]=d["view"]
                elif action=="upsert":
                    if d.get("priority","support") not in ("primary","support"): raise ValueError("invalid priority")
                    if d.get("support_label") not in (None,"依据","适用条件","易错点","补充","计算细节"): raise ValueError("invalid support label")
                    sid=section_id(d["section_id"]); grant=st["grants"].get(sid)
                    if not grant or d["content_role"]!=grant["content_role"] or d["focus"]!=grant["focus"]:
                        raise Rejected("section_not_authorized")
                    from math_details import pin_inputs, record_revision, section_targets
                    nodes={}
                    body,ref=compose(st,grant,d,self,detail_nodes=nodes)
                    sec={"id":sid,"focus":d["focus"],"title":words(d["title"]),"area":grant["area"],
                         "content_role":d["content_role"],"kind":grant["kind"],"source_ref":d.get("source_ref",ref),"evidence":ref,
                         "html":body,"version":st["revision"]+1,"priority":d.get("priority","primary" if grant["area"]=="steps" else "support"),
                         "support_label":d.get("support_label")}
                    if nodes:
                        sec.update(detail_nodes=nodes, detail_order=list(nodes))
                    if grant["kind"]=="visual" and d["content"]["scene"].get("kind") in ("given","flow","sequence"):
                        sec["given_visual"]=True
                    if grant["kind"] in ("text","formula") and grant["content_role"]=="assistant_explanation":
                        sec["chat_lines"]=d["content"]["lines"]
                        selection={k:d["content"][k] for k in ("reference_ids","applications") if k in d["content"]}
                        if selection:
                            st.setdefault("formula_selections",{})[sid]=selection
                        else:
                            st.get("formula_selections",{}).pop(sid,None)
                    old=st["sections"].get(sid)
                    if old:
                        generation=old.get("detail_generation",0)+int(sec["source_ref"]!=old["source_ref"])
                        if generation:sec["detail_generation"]=generation
                    if old and old.get("detail_inputs") and "detail_inputs" not in d["content"]:
                        # A text-only correction cannot silently release a stale prerequisite.
                        retained=dict(section_targets(st,sec))
                        sec["detail_inputs"]={k:v for k,v in old["detail_inputs"].items() if k in retained}
                    else:
                        pin_inputs(st,sec,d["content"].get("detail_inputs",{}))
                    if old:
                        reason=words(d.get("correction_reason"))
                        record_revision(st,old,sec)
                        sec["replaced"]=old.get("replaced",[])+[{"title":old["title"],"html":old["html"],
                             "source_ref":old["source_ref"],"version":old["version"],"reason":reason}]
                    if sid not in st["order"]: st["order"].append(sid)
                    st["sections"][sid]=sec
                    if "current_part" in d and words(d["current_part"])!=st["current_part"]:
                        st["current_part"]=d["current_part"]
                        st["reader_epoch"]=uuid.uuid4().hex
                elif action=="refresh-basic-formulas":
                    from display_formula_references import refresh_visible
                    if not refresh_visible(st,[s["id"] for s in public(st)["sections"]]):
                        return meta(st)
                elif action=="saved-review":
                    # The native Capture caller verifies the durable receipt. This action only
                    # arranges material that the tutor has already published for this attempt.
                    binding=d["capture"]
                    if (st["kind"]!="question" or binding["session_id"]!=st["session_id"]
                            or binding["attempt_id"]!=st["scope"]["attempt_id"]
                            or binding["start_line"]!=st["start_line"]):
                        raise Rejected("capture_page_mismatch")
                    selection,edited=review_order(self,st,d.get("sections",st["order"]),binding["package_id"])
                    if not edited and st.get("saved_review")==binding and st["order"]==selection:
                        return meta(st)
                    st["saved_review"]=binding
                    st["order"]=selection
                    # Layout and order may change without a change in answer permissions.
                    st["full_since_revision"]=st["revision"]+1
                elif action=="directory":
                    if st["kind"]!="day" or d["section_id"] not in ("plan","review"): raise Rejected("invalid_directory")
                    sid=d["section_id"]
                    from html import escape
                    links=[]
                    for item in dict.fromkeys(d["entities"]):
                        entry=self.read(item)
                        links.append('<li><a target="math-'+item+'" href="'+entry["path"]+'">'+escape(entry["title"])+'</a></li>')
                    st["sections"][sid]={"id":sid,"title":"当日计划" if sid=="plan" else "当日复盘",
                        "focus":sid,"area":"steps","content_role":"status","html":"<ul>"+"".join(links)+"</ul>",
                        "source_ref":words(d["source_ref"]),"version":st["revision"]+1}
                    if sid not in st["order"]:st["order"].append(sid)
                    st["phase"]="directory";st["current_part"]="日期目录"
                elif action=="alias":
                    alias=entity("question",words(d["formal_locator"]))
                    dest=self.root/"aliases"/(alias+".json")
                    if alias!=k and ((self.directory(alias)/"current.json").exists() or
                            (dest.exists() and read_json(dest)["entity_key"]!=k)):
                        raise Rejected("alias_conflict")
                    if alias!=k: atomic(dest,{"entity_key":k})
                else: raise ValueError("unknown operation")
                st["revision"]+=1
                st["content_hash"]=sha(canon(public(st)))
                result=meta(st)
                st["ops"][op]={"fingerprint":fingerprint,"result":result}
                atomic(path,st)
                return result
