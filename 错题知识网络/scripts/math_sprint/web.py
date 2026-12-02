from __future__ import annotations

import json
import mimetypes
from pathlib import Path
import re
import secrets
import subprocess
import threading
from urllib.parse import parse_qs, urlencode, urlsplit

from .common import BASE, ENTITY, ENTRY, WIKI, digest, encode, read, today
from .integrals import MEAN
from .papers import blocked, plan_for
from .reader import current
from .goal import exam_review

ASSETS=Path(__file__).parent/"assets"
from functools import lru_cache

@lru_cache(maxsize=1)
def reader_template(stamps):
    return digest([(name,digest(Path(name).read_bytes())) for name,_ in stamps])

def template():
    from .goal.typesetting import SOURCE
    from .goal.focused_review import SOURCE as POINT_FORMS
    sources=[*sorted(ASSETS.iterdir()),SOURCE,SOURCE.with_name("typesetting.py"),POINT_FORMS,
             POINT_FORMS.with_name("focused_review.py"),*exam_review.SOURCES]
    return reader_template(tuple((str(p),p.stat().st_mtime_ns) for p in sources if p.is_file()))
SELECTION=threading.Lock()
PUBLIC={"/math/revision/"+ENTITY,ENTRY}
TRANSFER=re.compile(r"/math/(topic|revision)/topic-transfer-(\d{4}-\d{2}-\d{2})")


def matches(path):
    return path in PUBLIC or path.startswith("/math/sprint/") or bool(TRANSFER.fullmatch(path))


def env(root):
    atlas=current(root)
    selected=focus(root,atlas)
    day=selected.get("date") or today()
    owner=plan_for(root,day,selected["paper"]) if selected.get("paper") else None
    guard=blocked(root,atlas,owner)
    from .goal.source_bindings import book_epoch
    p=root/BASE/"learner-review/evidence.sqlite3"
    stamps=[(s.stat().st_size,s.stat().st_mtime_ns) for s in (p,Path(str(p)+"-wal")) if s.is_file()]
    from .daily_points import directory,stamp
    parent=directory(root,day).parent
    publishers=[parent/"current/index.json",*sorted((parent/"sprint").glob("**/*.json"))]
    published=[(str(f.relative_to(parent)),stamp(f)) for f in publishers]
    opened=exam_review.open_attempts(atlas,day,selected.get("paper"))
    signature=digest([atlas.rev,sorted(guard),book_epoch(root),stamps,day,published,opened])
    return atlas,guard,dict(entity_key=ENTITY,source_version=str(atlas.rev),attempt_id="review",
        access_epoch=signature[:32],content_hash=digest([signature,focus(root,atlas)["intent"]]),revision=atlas.rev,
        renderer_version="math-sprint/2",reader_template=template(),focus_anchors=[],exam_review_open=opened)


def cli_focus(root,node,form=None,*,day=None,paper=None):
    from math_study_session import atomic
    key=current(root).resolve(node)
    val={"node":key,"intent":secrets.token_hex(12)}
    if form:val["form"]=form
    if day:val["date"]=day
    if paper:val["paper"]=paper
    atomic(root/BASE/"focus.json",val)
    return val


def focus(root,atlas):
    p=root/BASE/"focus.json"
    return read(p) if p.is_file() else {"node":atlas.resolve(MEAN),"intent":"initial"}


def add_point_originals(atlas, graph, guard):
    """Attach current, scoped question images to already admitted review examples."""
    for form in graph["point_review"]["forms"]:
        problem = form.get("problem")
        if not problem or problem["qid"] in guard:
            continue
        qid, part = problem["qid"], problem["part"]
        question = atlas.question(qid)
        version = question.get("source_digest") if question["kind"] == "exam" else question.get("sha")
        if question.get("held") or not version or version != problem.get("source_version"):
            continue
        images = question.get("part_images", {}).get(part, []) if part else question.get("images", [])
        problem["original_images"] = [
            {"label": asset.get("label") or qid + " 原题图",
             "url": "/math/sprint/image?" + urlencode({"node": problem["node"], "qid": qid, "role": "question", "n": i})}
            for i, asset in enumerate(images) if asset.get("role") != "statement_figure"
        ]


def dispatch(handler,root):
    from math_study_session import atomic
    uri=urlsplit(handler.path)
    path=uri.path
    if not matches(path):return False
    def send(value,code=200):
        if code==200 and getattr(handler,"headers",{}).get("X-Math-Typesetting")=="review":
            from .goal.typesetting import presentation
            value=presentation(value)
        handler.respond(code,encode(value).encode())
        return True
    def file(p):
        if not p.is_file():return send({"error":"文件不存在"},404)
        handler.respond(200,p.read_bytes(),mimetypes.guess_type(p.name)[0] or "application/octet-stream")
        return True
    if match:=TRANSFER.fullmatch(path):
        from .transfer_plan import current as published, display_meta
        try:
            _,metadata=published(root,match[2])
        except (KeyError,ValueError,FileNotFoundError):
            return send({"error":"尚未发布这个日期的以点概面题单"},404)
        template_file=ASSETS/"transfer-review.html"
        if match[1]=="revision":return send(display_meta(metadata,digest(template_file.read_bytes())))
        return file(template_file)
    if path in (ENTRY,"/math/sprint/detail"):
        page=(ASSETS/("map.html" if path==ENTRY else "detail.html")).read_text()
        page=page.replace('<html lang="zh-CN">','<html lang="zh-CN" data-reader-template="'+template()+'">',1)
        handler.respond(200,page.encode(),"text/html; charset=utf-8")
        return True
    tail=path.removeprefix("/math/sprint/")
    if tail in ("transfer-review", "transfer-data", "transfer-image"):
        from .transfer_plan import current as published
        try:
            if handler.command not in ("GET", "HEAD"):return send({"error":"阅读页只接受读取"},405)
            args=parse_qs(uri.query,strict_parsing=True,max_num_fields=2)
            folder,metadata=published(root,args["date"][0])
            if tail=="transfer-review":return file(ASSETS/"transfer-review.html")
            from .transfer_plan import public_plan, display_meta
            plan = public_plan(read(folder/"plan.json"))
            if tail=="transfer-data":
                return send({"plan":plan,"summary":metadata,
                             "display":display_meta(metadata,digest((ASSETS/"transfer-review.html").read_bytes()))})
            ref=args["id"][0]
            if not re.fullmatch(r"[0-9a-f]{64}\.(?:png|jpe?g|webp)",ref):raise KeyError(ref)
            available = [*plan["questions"].values(), *(o["question"] for o in plan["origins"])]
            if not any(ref in q.get("images",[]) or any(ref in items for items in q.get("part_images",{}).values()) for q in available):raise KeyError(ref)
            return file(folder/ref)
        except (KeyError,ValueError,IndexError,FileNotFoundError):
            return send({"error":"当前日期没有这份已发布的复习材料"},404)
    if tail in ("map.css","map.js","detail.js","card.js","frequency.js","book.js","book.css","recovered-originals.js",
                "point-review.js","point-review.css"):
        return file(ASSETS/tail)
    katex=root/WIKI/"公式结论库/display/vendor/katex"
    if tail in ("katex.min.css","katex.min.js") or re.fullmatch(r"fonts/KaTeX_[a-zA-Z0-9-]+\.woff2",tail):
        return file(katex/tail)
    try:
        a,guard,meta=env(root)
        args={k:v[0] for k,v in parse_qs(uri.query,strict_parsing=True,max_num_fields=9).items() if len(v)==1}
        if handler.command=="POST":
            if path!="/math/sprint/open" or handler.headers.get("Origin")!=handler.server.origin or handler.headers.get_content_type()!="application/json":
                return send({"error":"无效的点选来源"},403)
            size=int(handler.headers.get("Content-Length",0))
            if not 0<size<3000:return send({"error":"无效的点选请求"},400)
            d=json.loads(handler.rfile.read(size))
            if d.get("epoch")!=meta["access_epoch"]:return send({"error":"地图已更新"},409)
            c=a.detail(d["node"],guard,d.get("qid"),d.get("route_id"))
            step=d.get("step_id") or next(iter(c.get("focus_step_ids",[])),None) or c["step_ids"][0]
            previous=c.get("previous_step_ids",{}).get(step)
            if previous and step not in c["step_ids"]:
                wanted=d.get("subquestion_id")
                step=next((s for s in previous if s in c["step_ids"] and
                           (not wanted or c["step_parts"][c["step_ids"].index(s)]==wanted)),None)
            if step not in c["step_ids"]:return send({"error":"当前解法未授权这一运算步"},409)
            subquestion=c["step_parts"][c["step_ids"].index(step)]
            if d.get("subquestion_id") and d["subquestion_id"]!=subquestion:return send({"error":"小问与步骤绑定不一致"},409)
            with SELECTION:
                selection={"node":c["node"],"qid":c["qid"],"part":c["part"],"epoch":meta["access_epoch"],
                           "route_id":c["route_id"],"step_id":step,"subquestion_id":subquestion,
                           "intent":secrets.token_hex(16)}
                atomic(root/BASE/"selection.json",selection)
            ready=read(Path.home()/"Library/Application Support/KaoyanStudyDisplay/ready.json")
            action=subprocess.run([*ready["browser_argv"],"math-sprint-companion"],input=encode(selection),
                                  capture_output=True,text=True,timeout=26)
            try:receipt=json.loads(action.stdout)
            except ValueError:receipt={"errors":["右屏展示入口不可用"],"detail":action.stderr[-250:]}
            return send({"selection":selection,"receipt":receipt},200 if not receipt.get("errors") else 503)
        if path=="/math/revision/"+ENTITY:return send(meta)
        if tail.startswith("book/"):
            from .goal import book_web
            action=tail.removeprefix("book/")
            if action=="syllabus-page":
                from .goal.syllabus import page
                handler.respond(200,page(root,args.get("page","")),"image/jpeg");return True
            if action=="page":
                handler.respond(200,book_web.page_asset(root,args["id"],guard),"image/jpeg");return True
            return send(book_web.index(root,action,args,guard))
        if tail=="focus":return send({**focus(root,a),"epoch":meta["access_epoch"],"template":meta["reader_template"]})
        if tail=="selection":
            p=root/BASE/"selection.json"
            selection=read(p) if p.is_file() else {}
            if selection.get("epoch")!=meta["access_epoch"]:return send({})
            card=a.detail(selection["node"],guard,selection["qid"],selection.get("route_id"))
            if selection.get("step_id") and selection["step_id"] not in card["step_ids"]:return send({})
            return send(selection)
        if tail=="graph":
            point=args.get("point") or focus(root,a)["node"]
            if args.get("scope")=="point":
                from .daily_points import cached
                from .goal.review_catalog import resolve
                from .goal.focused_review import project
                selected=focus(root,a)
                day=selected.get("date") or today()
                graph=cached(root,day,point,paper=selected.get("paper"),graph_only=True)
                if graph is None:
                    graph=project(a,a.graph(resolve(a,point),guard),guard)
                    graph["preparation"]={"source":"global","date":day}
                graph["requested_point"]=point
                add_point_originals(a,graph,guard)
                verified=exam_review.exam_map(a,graph["root"],guard,meta["exam_review_open"])
                if verified and verified["forms"]:
                    graph["point_review"]["exam_map"] = verified
            else:graph=a.graph(point,guard)
            return send({**graph,"meta":meta})
        if tail=="search":
            from .goal.recovered_originals import search
            term=args.get("q","")
            return send(search(root,term,guard)+a.search(term))
        if tail in ("recovered-original","recovered-original-image"):
            from .goal.recovered_originals import navigation,image
            if tail=="recovered-original":
                return send(navigation(a,args["qid"],guard))
            handler.respond(200,image(a,args["qid"],args["version"],guard),"image/png")
            return True
        if tail=="frequency-status":
            return send({"total":a.summary.get("frequency_nodes",0),"revision":a.rev})
        if tail=="frequency":
            from .frequency_view import table
            return send(table(a,args))
        if tail=="frequency-evidence":
            from .frequency_view import evidence
            return send(evidence(a,args["node"],guard))
        if tail=="frequency.csv":
            from .frequency_view import export
            handler.respond(200,export(a),"text/csv; charset=utf-8");return True
        if tail=="point":
            node=a.resolve(args["node"])
            if node.startswith("booknode-"):
                from .goal.book_library import query
                return send({"id":node,"label":query(root,"node",node[9:])["title"]})
            return send({"id":node,"label":a.nodes[node][0]})
        if tail=="point-trace":
            from .goal.point_trace import read_trace
            return send(read_trace(a,args["node"],guard))
        if tail=="concept-source-page":
            from .goal.concept_source_views import original_page
            payload,mime=original_page(a,args["point"],args["token"],int(args.get("index","0")),guard)
            handler.respond(200,payload,mime)
            return True
        if tail in ("occurrence","occurrence-image"):
            from .goal.point_trace import original_occurrence
            student,pictures=original_occurrence(a,args["node"],args["qid"],guard,recorded=args.get("origin")=="record")
            if tail=="occurrence":return send(student)
            n=int(args["n"])
            if not 0<=n<len(pictures):raise KeyError("卷内原图缺失")
            asset=pictures[n];p=(root/asset["path"]).resolve()
            if not p.is_relative_to(root) or digest(p.read_bytes())!=asset["sha"]:raise ValueError("卷内原图已换版")
            return file(p)
        if tail=="edge":return send(a.evidence(args["from"],args["to"],args["relation"],guard))
        if tail=="cards":
            ids=args.get("ids","").split(",")
            if len(ids)>90:return send({"error":"每次读取可视区的卡片"},400)
            return send([a.detail(k,guard) for k in ids if a.choice(k,guard)])
        if tail=="card":return send(a.detail(args["node"],guard,args.get("qid"),args.get("route")))
        if tail=="image":
            node=args["node"]; card=a.detail(node,guard,args["qid"])
            if card.get("practice_only"):
                raise PermissionError("次日题单只提供已登记的练习题面。")
            field={"question":"images","solution":"solution_images"}[args["role"]]
            n=int(args["n"]); raw=a.question(card["qid"]);images=raw.get(field,[])
            if field=="images" and card["part"]:images=raw.get("part_images",{}).get(card["part"],images)
            if not 0<=n<len(images):raise KeyError("题图缺失")
            asset=images[n]; p=(root/asset["path"]).resolve()
            if not p.is_relative_to(root) or digest(p.read_bytes())!=asset["sha"]:raise ValueError("原图已换版")
            return file(p)
        return send({"error":"入口不存在"},404)
    except PermissionError as e:return send({"error":str(e)},403)
    except (KeyError,ValueError,FileNotFoundError,IndexError,TypeError,subprocess.SubprocessError) as e:
        return send({"error":str(e)},409 if isinstance(e,ValueError) else 404)
