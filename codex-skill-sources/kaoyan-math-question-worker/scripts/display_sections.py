"""Render only material selected by the local tutor for the authorized unit."""
from __future__ import annotations
import base64
import hashlib
from html import escape
import json
from pathlib import Path
import re
import sys
import tempfile

from math_entry import discover_repo
from render_math_flow import render
from math_typography import FormulaBatch


ROLES={"original","user_first_answer","user_revision","assistant_explanation","status"}
KINDS={"text","formula","method","visual","review","links"}
AREAS={"question","steps","notes"}


def words(value):
    if not isinstance(value,str) or not value.strip(): raise ValueError("nonempty text required")
    return value


def paragraphs(block, *, authored=False):
    pieces=[]
    batch=FormulaBatch()
    for item in block.get("lines",[]):
        if isinstance(item,str):
            pieces.append("<p>"+batch.prose(words(item),authored=authored)+"</p>")
        elif isinstance(item,dict) and set(item)=={"latex"}:
            pieces.append('<div class="equation">'+batch.mark(words(item["latex"]))+'</div>')
        else: raise ValueError("each line must be text or a latex object")
    return batch.finish("".join(pieces))


def original(block):
    body=paragraphs(block)
    if "image" in block:
        img=block["image"];p=Path(img["path"]);raw=p.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=img["sha256"]: raise ValueError("source image hash mismatch")
        mime=None
        for header,kind in [(b"\x89PNG\r\n\x1a\n","png"),(b"\xff\xd8\xff","jpeg"),(b"GIF8","gif")]:
            if raw.startswith(header): mime=kind
        if raw.startswith(b"RIFF") and raw[8:12]==b"WEBP": mime="webp"
        if not mime: raise ValueError("unrecognized question raster image")
        body+='<img class="original" alt="'+escape(img.get("alt","原题"),quote=True)+'" src="data:image/'+mime+';base64,'+base64.b64encode(raw).decode()+'">'
    if not body: raise ValueError("original surface is empty")
    return body


def embedded(title,page):
    return ('<iframe sandbox="allow-scripts" referrerpolicy="no-referrer" title="'+escape(title,quote=True)+
            '" srcdoc="'+escape(page,quote=True)+'"></iframe>')


def compose(st, grant, d, store, *, detail_nodes=None):
    kind,role=grant["kind"],grant["content_role"]
    payload=d["content"]
    if role in ("user_first_answer","user_revision"):
        # Never let assistant-authored rows masquerade as the learner's words.
        if kind!="text" or set(payload)!={"quote"}: raise ValueError("user section requires the exact original quote")
        quote=words(payload["quote"])
        ref,verbatim=store.evidence(st,d["evidence"])
        if quote not in verbatim: raise ValueError("learner quote absent from bound user message")
        return "<blockquote>"+escape(quote)+"</blockquote>",ref
    if kind in ("text","formula"):
        body=paragraphs(payload,authored=True)
    elif kind=="method":
        from math_details import permitted_method
        method=permitted_method(payload["method"],grant.get("step_ids"))
        body=render({"id":"map-"+d["section_id"],"title":d["title"],"method":method},live=True,detail_nodes=detail_nodes)
    elif kind=="visual":
        if payload["scene"].get("kind")=="verified_local_figure":
            pinned=grant.get("asset_sha256","")
            if not re.fullmatch(r"[a-f0-9]{64}",pinned) or payload["scene"].get("sha256")!=pinned:
                raise ValueError("custom figure is not pinned to the authorized section")
            asset=store.directory(st["entity_key"])/"assets"/(pinned+".html")
            raw=asset.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=pinned: raise ValueError("custom figure changed")
            policy='<meta http-equiv="Content-Security-Policy" content="default-src &apos;none&apos;; script-src &apos;unsafe-inline&apos;; style-src &apos;unsafe-inline&apos;; img-src data:; form-action &apos;none&apos;; base-uri &apos;none&apos;">'
            return embedded(d["title"],policy+raw.decode("utf-8")),grant["evidence"]
        repo=discover_repo()
        native=str(repo/"错题知识网络/scripts")
        if native not in sys.path: sys.path.insert(0,native)
        import math_teaching_visual
        # Never accept a URL or arbitrary HTML/JS. The existing renderer verifies
        # local recipe versions/dependencies and compiles geometry for this view.
        with tempfile.TemporaryDirectory(dir=store.directory(st["entity_key"])) as folder:
            folder=str(Path(folder).resolve())
            output=Path(folder)/"scene.html"
            if payload["scene"].get("kind") in ("flow","sequence"):
                shared=math_teaching_visual.load_renderer()
                shared.validate_timeline(payload["scene"])
                binding="/".join((st["entity_key"],grant["focus"],grant["view"],st["scope"]["access_epoch"]))
                shared.write_visual(payload["scene"],"auto",output,Path(folder),scope=binding)
                return embedded(d["title"],output.read_text()),grant["evidence"]
            result=math_teaching_visual.render(payload["scene"],question=st["entity_key"],focus=grant["focus"],
                view=grant["view"],allow_geometry=grant.get("allow_geometry") is True,engine="auto",
                output=str(output),inline_root=folder)
            if result["status"]!="ready": raise ValueError("current view has no available scene")
            body=embedded(d["title"],output.read_text())
    elif kind=="links":
        if st["kind"] not in ("day","topic"): raise ValueError("directory links require a date or topic")
        body="<ul>"
        for link in payload["items"]:
            dest=store.read(link["entity_key"])
            body+='<li><a target="math-'+dest["entity_key"]+'" href="'+escape(dest["path"])+'">'+escape(words(link["label"]))+'</a></li>'
        body+="</ul>"
    elif kind=="review":
        if grant["view"]!="direct": raise ValueError("whole review card requires explicit direct scope")
        repo=discover_repo()
        review=Path(__file__).resolve().parents[2]/"kaoyan-math-visual-review/scripts"
        if str(review) not in sys.path: sys.path.insert(0,str(review))
        import render_review
        card=dict(payload["card"],id=st["entity_key"],title=d["title"],view="direct")
        # A recipe needs the live question/part/instance binding; publish it in its own section.
        card.pop("study_recipe",None)
        page=render_review.render({"date":payload["date"],"sections":[{"key":"current","title":d["title"],"cards":[card]}]},repo)
        if isinstance(page,tuple): page=page[0]
        body=embedded(d["title"],page)
    else: raise ValueError("unsupported content kind")
    if not body: raise ValueError("empty section")
    if kind in ("text","formula","method"):
        from display_formula_references import reference_block
        body+=reference_block(st,grant,payload,d["title"])
    return body,grant["evidence"]
