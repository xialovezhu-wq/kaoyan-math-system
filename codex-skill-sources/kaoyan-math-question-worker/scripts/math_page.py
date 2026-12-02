#!/usr/bin/env python3
"""Trusted local teaching entry. Browsers only read the resulting projection."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import subprocess
import sys

from display_state import PROTOCOL, SCOPE, Store, canon, home, meta, read_json

from math_detail_delivery import CONTRACT_HASH, display_manifest, mode_for


def present(request):
    ready=display_manifest()
    argv=ready["invocation"]["argv"]
    if not isinstance(argv,list) or not argv or not all(isinstance(x,str) for x in argv) or not Path(argv[0]).is_absolute():
        raise ValueError("invalid opener invocation")
    run=subprocess.run(argv,input=canon(request),capture_output=True,timeout=30)
    out=json.loads(run.stdout)
    if not isinstance(out,dict) or out.get("operation_id")!=request["operation_id"] or out.get("entity_key")!=request["entity_key"]:
        raise ValueError("invalid opener receipt")
    return out


def queue_opening(d):
    """Consume only the exact hash-verified public surface returned by save-next/queue."""
    info=d["next_question"]
    surface=info["question_surface"];version=info["question_sha256"]
    problem={"image":{"path":surface,"sha256":version,"alt":"完整原题"}}
    if info.get("chinese_translation"): problem["lines"]=[info["chinese_translation"]]
    return {**{k:v for k,v in d.items() if k!="next_question"},"kind":"question",
            "locator":info["display_locator"],"title":info["label"],"problem":problem,
            "source_version":version,"source_ref":info["display_locator"]}


def execute(action,d,mode=None,anchor=None,store=None):
    store=store or Store()
    if action=="detail-mode":
        from math_detail_delivery import modes, set_mode
        return (set_mode(store.root,d.get("entity_key"),d["mode"]) if "mode" in d else modes(store.root)),0
    if action=="details":
        from math_detail_delivery import delivery
        out=delivery(store.read(d["entity_key"]),d)
        return out,int(out["checks"]["served"]!="pass")
    if action == "present" and mode is None:
        mode = "present"
    if action == "upsert" and mode == "present" and anchor is None:
        anchor = d.get("section_id")
    if action=="queue": action,d="begin",queue_opening(d)
    if action=="lookup":
        key=store.lookup(d["kind"],d["locator"])
        if not (store.directory(key)/"current.json").is_file(): return {"entity_key":key,"exists":False},0
    elif action in ("present","status"): key=d["entity_key"]
    else:
        updated=store.operate(action,d);key=updated["entity_key"]
    st=store.read(key)
    if (action=="present" and st["kind"]=="question" and st["phase"]!="protected"
            and st["scope"]==d["expected_scope"]):
        op="formulas-"+d["operation_id"]
        prior=st["ops"].get(op,{}).get("result",{})
        if st["revision"] in (d["expected_revision"],prior.get("revision")):
            refreshed=store.operate("refresh-basic-formulas",{"entity_key":key,"expected_revision":d["expected_revision"],
                "expected_scope":d["expected_scope"],"operation_id":op})
            d={**d,"expected_revision":refreshed["revision"]}
            st=store.read(key)
    result=meta(st) if action in ("lookup","present","status") else updated
    req={"protocol":PROTOCOL,"subject":"math","entity_key":key,"relative_path":st["path"],
         "focus_anchor":anchor,"operation_id":"show-"+d.get("operation_id","read"),
         "expected_revision":result["revision"],"expected_scope":{k:result[k] for k in SCOPE},
         "present_mode":mode or "update_only"}
    if action=="present":
        req.update(operation_id=d["operation_id"],expected_revision=d["expected_revision"],expected_scope=d["expected_scope"])
    endpoint=home()/"endpoints/math.json"
    try:
        url=read_json(endpoint)["origin"]+st["path"]
    except (OSError,KeyError,ValueError,TypeError):
        url=None
    out={**result,"scope":{k:result[k] for k in SCOPE},"path":st["path"],"canonical_url":url,"presentation_request":req}
    if action=="upsert" and ("detail_ids" in d or mode_for(store.root,st)=="detail"):
        from math_detail_delivery import delivery
        from math_details import section_targets
        try:
            ids=d.get("detail_ids")
            if ids is None:
                ids=[key for key,_ in section_targets(st,st["sections"][d["section_id"]])]
            out["detail_delivery"]=delivery(st,{"expected_scope":out["scope"],"expected_revision":result["revision"],
                                                "detail_ids":ids})
        except (ValueError,KeyError,TypeError) as exc:
            out["detail_delivery"]={"status":"unavailable","detail_links":{},"error":str(exc)}
    ready_file=home()/"ready.json"
    if ready_file.exists() and (home()/"link-service.json").exists() and url:
        try:
            ready=read_json(ready_file)
            if ready.get("owner")=="global-browser-project" and ready.get("contract_hash")==CONTRACT_HASH and ready.get("link_argv"):
                link=subprocess.run([*ready["link_argv"],"link","math",key],capture_output=True,text=True,timeout=8)
                if link.returncode==0:out["chat_url"]=link.stdout.strip()
        except (ValueError,TypeError,OSError,subprocess.SubprocessError):
            out["chat_link_status"]="unavailable"
    if mode or action=="present":
        try: receipt=present(req)
        except (ValueError,KeyError,OSError,subprocess.SubprocessError) as exc:
            receipt={"protocol":PROTOCOL,"subject":"math","entity_key":key,"operation_id":req["operation_id"],
                     "canonical_url":url,"requested_revision":req["expected_revision"],"observed_revision":None,
                     "checks":{"saved":"pass","served":"not_checked","rendered":"not_checked","placed":"not_checked"},
                     "errors":["integration_pending"],"detail":str(exc)}
        out["presentation"]=receipt
        return out,int(bool(receipt["errors"]))
    return out,0


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action",choices=("begin","queue","lookup","status","authorize","upsert","alias","directory","present","details","detail-mode"))
    ap.add_argument("--input",type=Path,help="local trusted tutor input JSON; defaults to stdin")
    delivery = ap.add_mutually_exclusive_group()
    delivery.add_argument("--present-mode",choices=("update_only","present"))
    delivery.add_argument("--save-only",action="store_true",help="Stage a page without requesting a display")
    ap.add_argument("--focus-anchor")
    args=ap.parse_args()
    try:
        d=read_json(args.input) if args.input else json.load(sys.stdin)
        mode = args.present_mode
        if args.save_only and args.action == "present":
            raise ValueError("present requires a display intent")
        if mode is None and not args.save_only and args.action in ("begin", "queue", "upsert", "present"):
            mode = "present"
        out,status=execute(args.action,d,mode,args.focus_anchor)
    except (TypeError,KeyError,ValueError,OSError) as e:
        out,status={"status":"rejected","error":str(e)},2
    print(json.dumps(out,ensure_ascii=False))
    return status


if __name__=="__main__":raise SystemExit(main())
