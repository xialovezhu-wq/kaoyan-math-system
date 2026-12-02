"""Local rollout switch and exact served-target readback for the math tutor."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlencode, urlsplit

from display_state import KEY, PROTOCOL, atomic, canon, home, locked, read_json, sha
from math_details import DetailError, project, summary


CONFIG = "detail-mode.json"
REQUEST = "study-display-scoped-detail-links"
CAPABILITY = "study-display/math-detail-links/1"
CONTRACT_HASH = "dbf37fe39d50b60da5de048aa28e09dc4dd4bd6f25dfeb44781f0d8ddc852a7a"


def display_manifest():
    ready=read_json(home()/"ready.json")
    if (ready.get("protocol")!=PROTOCOL or ready.get("status")!="ready" or ready.get("owner")!="global-browser-project"
            or ready.get("contract_hash")!=CONTRACT_HASH or
            sha(canon(read_json(Path(ready.get("contract_path",home()/"contract.json")))))!=CONTRACT_HASH):
        raise ValueError("incompatible study-display contract")
    return ready


def signed_links(local, checked):
    ready = display_manifest()
    capability = ready.get("math_detail_links", {})
    launcher = ready.get("link_argv")
    if (capability.get("schema") != CAPABILITY or not isinstance(launcher,list) or not launcher
            or not all(isinstance(s,str) and s for s in launcher) or not Path(launcher[0]).is_absolute()
            or capability.get("argv") != [*launcher,"math-detail-links"]):
        raise ValueError("math_detail_issuer_unavailable")
    fields = ("detail_id","node_id","binding_hash","detail_hash","asset_hashes")
    req = {"entity_key":local["entity_key"], "expected_scope":local["scope"], "expected_revision":local["revision"],
           "targets":[{k:r[k] for k in fields} for r in checked]}
    process = subprocess.run(capability["argv"],input=canon(req),capture_output=True,timeout=15)
    reply = json.loads(process.stdout)
    if process.returncode:
        raise ValueError(",".join(reply.get("errors",[])) or "math_detail_issuer_unavailable")
    if (reply.get("schema") != CAPABILITY or any(reply.get(k)!=local[k] for k in ("entity_key","scope","revision"))
            or not isinstance(reply.get("links"),dict) or set(reply["links"])!={r["detail_id"] for r in checked}):
        raise ValueError("incorrect_math_link_receipt")
    origin = read_json(home()/"link-service.json")["origin"]
    if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]+",origin):
        raise ValueError("unregistered_link_origin")
    if any(not isinstance(url,str) or not re.fullmatch(re.escape(origin)+r"/open/[a-f0-9]{64}",url)
           for url in reply["links"].values()):
        raise ValueError("invalid_math_detail_link")
    return reply["links"]


def modes(root):
    path = root / CONFIG
    return read_json(path) if path.exists() else {"default": "classic", "entities": {}}


def mode_for(root, st):
    if st["kind"] not in ("synthetic", "question", "topic"):
        return "classic"
    settings = modes(root)
    return settings["entities"].get(st["entity_key"], settings["default"])


def set_mode(root, key, mode):
    if mode not in ("classic", "detail", "inherit") or (key is None and mode == "inherit"):
        raise ValueError("choose classic, detail or a per-entity inherit")
    if key is not None and (not isinstance(key, str) or not KEY.fullmatch(key)):
        raise ValueError("invalid display entity")
    with locked(root / "detail-mode.lock"):
        settings = modes(root)
        if key is None:
            settings["default"] = mode
        elif mode == "inherit":
            settings["entities"].pop(key, None)
        else:
            settings["entities"][key] = mode
        atomic(root / CONFIG, settings)
    return settings


def read_served(endpoint, path, params=None):
    origin = urlsplit(endpoint["origin"])
    if (endpoint.get("subject") != "math" or endpoint.get("protocol") != PROTOCOL or
            origin.scheme != "http" or origin.hostname != "127.0.0.1" or origin.username is not None
            or not origin.port or origin.path or origin.query or origin.fragment):
        raise ValueError("unregistered math origin")
    conn = http.client.HTTPConnection(origin.hostname, origin.port, timeout=3)
    try:
        conn.request("GET", path + ("?" + urlencode(params) if params else ""))
        response = conn.getresponse()
        if response.status != 200:
            raise DetailError("target_readback_failed", response.status)
        return json.loads(response.read())
    finally:
        conn.close()


def delivery(st, request):
    if request["expected_scope"] != st["scope"]:
        raise DetailError("scope_expired")
    local = project(st, revision=request["expected_revision"])
    key = st["entity_key"]
    index = {r["detail_id"]: r for r in local["targets"]}
    ids = request.get("detail_ids", list(index))
    if not isinstance(ids, list) or any(i not in index for i in ids):
        raise DetailError("detail_unavailable", 404)
    result = {"entity_key": key, "scope": st["scope"], "revision": st["revision"],
              "status": "integration_pending", "targets": [], "detail_links": {},
              "shared_change_request": REQUEST, "checks": {"saved": "pass", "served": "not_checked"}}
    try:
        endpoint = read_json(home() / "endpoints/math.json")
        path = "/math/details/" + key
        if read_served(endpoint, path) != local:
            raise DetailError("target_index_mismatch")
        checked = []
        for target in dict.fromkeys(ids):
            item = index[target]
            params = {**st["scope"], "id": target, "base": item["detail_hash"], "revision": st["revision"]}
            seen = read_served(endpoint, path, params)
            expected = project(st, target, scope=st["scope"], base=item["detail_hash"])
            if seen != expected:
                raise DetailError("target_content_mismatch")
            checked.append({**summary(seen), "mainline": seen["mainline"], "served": "pass"})
        # Recheck the complete revision after the last target and before returning the manifest.
        if read_served(endpoint, path) != local:
            raise DetailError("revision_conflict")
        result.update(targets=checked)
        result["checks"]["served"] = "pass"
    except (http.client.HTTPException, OSError, ValueError, KeyError) as exc:
        result.update(error=str(exc), status="service_unavailable")
        result["checks"]["served"] = "fail"
        return result
    try:
        links = signed_links(local,checked)
        if read_served(endpoint,path) != local:
            raise ValueError("revision_conflict")
        result.update(status="ready",detail_links=links)
        result.pop("shared_change_request")
    except (http.client.HTTPException,OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as exc:
        result["error"]=str(exc)
    return result
