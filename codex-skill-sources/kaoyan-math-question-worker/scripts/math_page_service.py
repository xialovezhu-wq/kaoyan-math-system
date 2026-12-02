#!/usr/bin/env python3
"""Read-only loopback HTTP surface for authorized math projections."""
from __future__ import annotations
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import uuid
import sys
from functools import lru_cache
from urllib.parse import parse_qs, urlsplit

from display_state import (KEY, PROTOCOL, RENDERER, VERSION, Store, atomic, canon, home,
                           locked, meta, public, read_json, SCOPE)
from math_detail_delivery import mode_for
from math_details import DetailError, HASH, project

ASSETS=Path(__file__).resolve().parents[1]/"assets"
READER_ASSETS={"sheet.css":"text/css","sheet.js":"text/javascript",
               "method-mapping.css":"text/css","method-mapping.js":"text/javascript",
               "handout-groups.css":"text/css","handout-groups.js":"text/javascript"}
DETAIL_ASSETS={"detail-reader.js":"text/javascript","detail-reader.css":"text/css"}

@lru_cache(maxsize=1)
def sprint_reader():
    from math_entry import discover_repo
    repo=discover_repo()
    scripts=str(repo/"错题知识网络/scripts")
    if scripts not in sys.path:sys.path.insert(0,scripts)
    from math_sprint import web
    return repo,web

def question_template_hash(mode="classic"):
    """Identify the installed reader separately from the learner's content revision."""
    files=(("detail-reader.html",*READER_ASSETS,*DETAIL_ASSETS)
           if mode=="detail" else ("sheet.html",*READER_ASSETS))
    digests=[hashlib.sha256((ASSETS/name).read_bytes()).digest() for name in files]
    return hashlib.sha256(b"".join(digests)).hexdigest()


class Reader(BaseHTTPRequestHandler):
    server_version="MathStudyPage"
    def log_message(self,*args): pass

    def respond(self,code,body=b"",mime="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store, max-age=0")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-src 'self' about:; frame-ancestors 'none'; form-action 'none'; base-uri 'none'; worker-src 'none'")
        self.end_headers()
        if self.command!="HEAD":
            try: self.wfile.write(body)
            except (ConnectionError,BrokenPipeError): pass

    def do_POST(self):
        if self.path!="/math/sprint/open":return self.respond(405)
        if self.headers.get("Host")!=self.server.origin.removeprefix("http://") or self.headers.get("Origin")!=self.server.origin:
            return self.respond(403)
        root,web=sprint_reader()
        web.dispatch(self,root)
    def do_PUT(self): self.respond(405)
    do_DELETE=do_PUT
    do_OPTIONS=do_PUT
    def do_HEAD(self): self.do_GET()
    def do_GET(self):
        origin=self.server.origin
        if self.headers.get("Host")!=origin.removeprefix("http://") or self.headers.get("Origin",origin)!=origin:
            return self.respond(403)
        if self.headers.get("Sec-Fetch-Site")=="cross-site" and self.headers.get("Sec-Fetch-Mode")!="navigate":
            return self.respond(403)
        uri=urlsplit(self.path); parts=uri.path.strip("/").split("/")
        if (uri.path.startswith("/math/sprint/") or uri.path in ("/math/revision/topic-sprint-review","/math/topic/topic-sprint-review")
                or re.fullmatch(r"/math/(?:revision|topic)/topic-transfer-\d{4}-\d{2}-\d{2}",uri.path)):
            root,web=sprint_reader()
            web.dispatch(self,root)
            return
        if uri.path=="/math/health" and not uri.query: return self.respond(200,canon(self.server.health))
        assets=READER_ASSETS | DETAIL_ASSETS
        if len(parts)==3 and parts[:2]==["math","assets"] and parts[2] in assets and not uri.query:
            name=parts[2];return self.respond(200,(ASSETS/name).read_bytes(),assets[name]+"; charset=utf-8")
        if len(parts)!=3 or parts[0]!="math" or not KEY.fullmatch(parts[2]): return self.respond(404)
        mode=parts[1];key=parts[2]
        try: st=self.server.store.read(key)
        except FileNotFoundError: return self.respond(404)
        question=st["kind"] in ("question","synthetic")
        reader=mode_for(self.server.store.root,st)
        if uri.path==st["path"] and not uri.query:
            sheet=(ASSETS/("detail-reader.html" if reader=="detail" else "sheet.html")).read_bytes()
            if question or reader=="detail":
                sheet=sheet.replace(b"__QUESTION_TEMPLATE_SHA256__",question_template_hash(reader).encode("ascii"))
            return self.respond(200,sheet,"text/html; charset=utf-8")
        if mode=="revision" and not uri.query:
            revision={**meta(st),"focus_anchors":st["order"] if reader=="classic" else [],"reader_mode":reader}
            if reader=="detail": revision["detail_schema"]="math-detail-presentation/1"
            if question or reader=="detail": revision["reader_template"]=question_template_hash(reader)
            return self.respond(200,canon(revision))
        if mode=="details":
            try:
                params=parse_qs(uri.query,keep_blank_values=True,strict_parsing=True,max_num_fields=7)
                if not params:
                    return self.respond(200,canon(project(st)))
                if (not {"id",*SCOPE} <= params.keys() or params.keys()-{"id","base","revision","summary",*SCOPE}
                        or any(len(v)!=1 or not v[0] for v in params.values())):
                    raise ValueError("invalid_detail_request")
                q={k:v[0] for k,v in params.items()}
                if "summary" in q and (q["summary"]!="1" or q["id"]=="overview"):
                    raise ValueError("invalid_target_summary")
                if "base" in q and not HASH.fullmatch(q["base"]):raise ValueError("invalid_base")
                value=project(st,q["id"],scope={k:q[k] for k in SCOPE},base=q.get("base"),
                              revision=int(q["revision"]) if "revision" in q else None)
                if "summary" in q:
                    value={k:value[k] for k in ("schema","entity_key","scope","revision","content_hash",
                            "detail_id","node_id","binding_hash","detail_hash","asset_hashes","updated")}
                return self.respond(200,canon(value))
            except DetailError as exc:
                return self.respond(exc.status,canon({"error":str(exc)}))
            except ValueError:
                return self.respond(400,canon({"error":"invalid_detail_request"}))
        if mode!="state": return self.respond(404)
        params=parse_qs(uri.query)
        since=params.get("since",[""])[0]
        same=params.get("epoch",[None])[0]==st["scope"]["access_epoch"] and since.isdigit() and len(since)<16
        if same and int(since)==st["revision"]: return self.respond(204)
        payload=public(st)
        delta=same and st.get("full_since_revision",0)<=int(since)<st["revision"]
        if delta: payload["sections"]=[s for s in payload["sections"] if s["version"]>int(since)]
        payload.update(full=not delta,content_hash=st["content_hash"],
                       reader_epoch=st.get("reader_epoch",st["scope"]["access_epoch"]))
        return self.respond(200,canon(payload))


def serve():
    root=home();config=root/"math"/"service.json"
    with locked(root/"math"/"service.lock"):
        cfg=read_json(config) if config.exists() else {}
        # An assigned port is stable. A busy port fails without migrating previous URLs.
        with ThreadingHTTPServer(("127.0.0.1",cfg.get("port",0)),Reader) as server:
            port=server.server_port
            server.origin=f"http://127.0.0.1:{port}";server.store=Store()
            server.health={"protocol":PROTOCOL,"subject":"math","service_version":VERSION,
                           "renderer_version":RENDERER,"instance_id":uuid.uuid4().hex}
            ep={**server.health,"origin":server.origin,"entity_route_template":"/math/q/{entity_key}",
                "health_path":"/math/health","revision_path_template":"/math/revision/{entity_key}",
                "day_route_template":"/math/day/{entity_key}","topic_route_template":"/math/topic/{entity_key}",
                "detail_path_template":"/math/details/{entity_key}","detail_schema":"math-detail-presentation/1"}
            atomic(config,{"port":port})
            atomic(root/"endpoints/math.json",ep)
            server.serve_forever()


if __name__=="__main__": serve()
