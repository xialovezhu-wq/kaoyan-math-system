"""Date-addressable paper plans. Actual view grants come only from the native study session."""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import re
import tempfile
from datetime import date
from .common import BASE, LIBRARY, digest, norm, part_no, read, ro, today
from .reader import current
from math_study_session import Task, atomic

# Explicitly checked against the bound 2026 student and teacher pages. Nested printed items retain identity.
EXACT = {
 ("MATH1-2026-Q18","1"):("全微分存在条件","由全微分的两个系数分别求交叉偏导，按题给正则性令其相等。"),
 ("MATH1-2026-Q18","2"):("二阶常系数非齐次方程","把第一问的常数关系乘回 u，用三个初值先定常数，再解常系数方程。"),
 ("MATH1-2026-Q20","1"):("积分不等式","将正半轴区间与负半轴区间反射配对，用严格单调性和总积分为零比较。"),
 ("MATH1-2026-Q20","2"):("连续两次Rolle","核对辅助函数的三个等值点，在相邻区间用罗尔定理，再对导数使用一次。"),
 ("MATH1-2026-Q21","1"):("极大线性无关组","先证所给两列无关，再把其余两列表示为这两列的线性组合。"),
 ("MATH1-2026-Q21","2"):("满秩分解降阶","把列坐标组成 H，以 A 的分解将矩阵幂降为计算 HG 的幂。"),
 ("MATH1-2026-Q22","1.i"):("指数分布","最小值超过 t 等价于各元件均超过 t。由独立性先算生存概率再求密度。"),
 ("MATH1-2026-Q22","1.ii"):("无偏估计","利用最小值的均值定缩放系数，再按方差的平方缩放规则求方差。"),
 ("MATH1-2026-Q22","2"):("定数截尾最大似然","对题给似然函数取对数，求驻点并检查单调性和参数范围。"),
}


def folder(root,day):
    return root/".private/math-prestudy/days"/date.fromisoformat(day).isoformat()/"sprint"


def by_name(atlas,label):
    try:return atlas.resolve(label)
    except KeyError:return None


def study_map(point):
    if point.split("-",1)[0] in {"GS18","LA9","PR30","SPRINT"} and not re.fullmatch(r"GS18-\d+",point):
        return "booknode-"+point
    return point


def paper_plan(root,paper):
    atlas=current(root)
    from .goal.exam_work import locators
    from .goal.focused_review import verified_mapping
    from .goal.review_catalog import paper_points
    from .goal import review_catalog
    supplements=read(review_catalog.SOURCE.with_name("reviewed-paper-operations.json"))
    with ro(root/BASE/"index.sqlite3") as c:
        records=list(c.execute("select id,data from questions where paper=? order by ordinal",(paper,)))
        if not records:raise ValueError("本地没有这张试卷："+paper)
        worked=locators(root,qids=[r[0] for r in records],with_operations=True)
        verified_parts={}
        for (qid,part),ref in worked.items():verified_parts.setdefault(qid,{})[part]=ref
        items=[]
        for qid,raw in records:
            q=json.loads(raw)
            uses=list(c.execute("select u.node,u.part,u.step,u.relation,n.label from uses u join nodes n on n.id=u.node where u.qid=?",(qid,)))
            reviewed=verified_parts.get(qid,{})
            evidence={}
            for node,raw_steps in c.execute("select node,data from frequency_steps where qid=?",(qid,)):
                for m in json.loads(raw_steps):
                    if (not verified_mapping(m,node,qid) or m["question_source_version"]!=q.get("source_digest")):
                        continue
                    pk="" if m["subquestion_id"]=="whole_question" else m["subquestion_id"]
                    evidence.setdefault(pk,{}).setdefault(node,[]).append({
                        "step":m["step_id"],"role":m["relation_type"],"operation":m["evidence_text"],
                        "conditions":m.get("conditions_checked",[]),"source":m.get("input_ref") or m["source_ref"]})
            exclusions={point for ref in reviewed.values() if ref["source_version"]==q.get("source_digest")
                        for point in ref.get("topic_source",{}).get("excluded_source_labels",[])}
            uses=[r for r in uses if r[0] not in exclusions]
            if reviewed and all(ref["source_version"]==q.get("source_digest") for ref in reviewed.values()):
                statements={p:ref["student_statement"] for p,ref in reviewed.items()}
            else:statements=q["parts"]
            for part,statement in statements.items():
                exact=EXACT.get((qid,part))
                witnessed=evidence.get(part,{}).copy()
                matches=[(n,step) for n,p,step,rel,label in uses if (p==part and (part or rel!="来源考点"))
                         and (rel!="小问所求" or not reviewed or n in witnessed or label in statement)]
                if exact:
                    point=by_name(atlas,exact[0])
                    if point:matches.insert(0,(point,exact[1]))
                # An unscoped tag is not evidence for assigning it to all subquestions.
                if not matches:
                    terms=[(n,step) for n,p,step,_,label in uses if not p and label and (not part or label in statement)]
                    matches.extend(terms)
                whole=list(dict.fromkeys(n for n,p,_,_,_ in uses if not p))
                if not part and not matches:matches=[(n,atlas.nodes[n][0]) for n in whole]
                binding=worked.get((qid,part))
                if binding and binding["source_version"]!=q.get("source_digest"):binding=None
                if binding:
                    precise=[(b["point"],s["goal"]) for s in binding["operations"]
                             for b in s["bindings"] if b["point"] in atlas.nodes]
                    matches=precise+matches
                maps=list(dict.fromkeys(n for n,_ in matches))
                operations={s["step"]:s["goal"] for s in (binding or {}).get("operations",[])}
                for s in (binding or {}).get("operations",[]):
                    for b in s["bindings"]:
                        if not any(e.get("step")==s["step"] and e["role"]==b["role"] for e in witnessed.get(b["point"],())):
                            witnessed.setdefault(b["point"],[]).append({"step":s["step"],"role":b["role"],
                                "operation":s["goal"],"source":q.get("teacher_source") or q["source"]})
                for extra in supplements.get(qid,[]):
                    if (binding and extra["source_version"]==q["source_digest"] and extra["part"]==part
                            and any(s["step"]==extra["step"] for s in binding["operations"])):
                        for n in extra["points"]:
                            witnessed.setdefault(n,[]).append({"step":extra["step"],"role":"method_call",
                                "operation":operations[extra["step"]],"source":q["teacher_source"]})
                leaf_labels={path.split("/")[-1] for path in q.get("topic_paths",[])}
                review_ids=[n for n in dict.fromkeys([*maps,*witnessed,*(binding or {}).get("nodes",[])])
                            if n in atlas.nodes and n not in exclusions and (not n.startswith("topic-")
                            or n in maps or atlas.nodes[n][0] in leaf_labels)]
                point_sources={}
                for n in review_ids:
                    if n not in witnessed:
                        refs=[{"role":rel,"operation":step,"source":src} for node,p,step,rel,src in c.execute(
                              "select node,part,step,relation,source from uses where node=? and qid=?",(n,qid))
                              if p==part and (p or rel!="来源考点")]
                        witnessed[n]=refs or [{"role":"source_topic","operation":next((s for node,s in matches if node==n),atlas.nodes[n][0]),
                                               "source":q.get("teacher_source") or q["source"]}]
                    for point in paper_points(atlas,[n]):
                        point_sources.setdefault(point,[]).append(n)
                scoped=list(dict.fromkeys(s for _,s in matches))
                locator={k:v for k,v in binding.items() if k!="student_statement"} if binding else None
                goals=list(dict.fromkeys(s["goal"] for s in (binding or {}).get("operations",[])))
                prompts=[*goals,*scoped,*(atlas.nodes[i][0] for i in maps)]
                first=next((s for s in prompts if s and len(s)<=1000),"核对题目给定的对象、约束与所求量。")
                items.append(dict(qid=qid,number=q["number"],original_label=q.get("original_label") or q.get("title",""),part=part,statement=statement,teacher_locator=locator,
                                  maps=maps,review_points=list(point_sources),point_sources=point_sources,point_evidence=witnessed,
                                  context=whole,steps=scoped,first_operation=first,source=q["source"],
                                  source_digest=q.get("source_digest"),images=q.get("images",[]),
                                  public_figures=[im for im in (q.get("part_images",{}).get(part,[]) if part else q.get("images",[]))
                                                  if q["kind"]=="mock" or im.get("role")=="statement_figure"],
                                  gap=None if maps else "原卷有题级考点，本小问仍待逐步核定"))
    return items


def prepare(root,paper,day,*,activate=True):
    """Use native session/part IDs; a check build may live in a separate private test root."""
    import math_prestudy_scope as scope
    import math_prestudy_sources as sources
    import math_study_session as study
    from .goal.paper_revision import reconcile,surface
    items=paper_plan(root,paper)
    atlas=current(root)
    version=sources.generation(root)["personal"]
    rows=[]
    for v in items:
        source=root/v["source"]
        ref=scope.ref(source)
        ids=v["maps"]
        names=list(dict.fromkeys(atlas.nodes[i][0] for i in ids))
        native=[n for n in names if sources.point_keys(root,[n])]
        for i in ids:
            if not native:
                native.extend(atlas.nodes[a][0] for a,_ in atlas.back.get(i,()) if a.startswith("MATH-CONCEPT-"))
        point_names=list(dict.fromkeys(native)) or names
        first=v["first_operation"]
        pictures=v.get("public_figures") or ([] if v["part"] else v["images"])
        image=pictures[0] if pictures else None
        references=[ref,*[scope.ref(root/pic["path"],pic["sha"]) for pic in v.get("public_figures",[])]]
        row=scope.make_item(v["qid"],v["part"],labels=point_names,operation=first,basis=v["source"],
                            sources=references,statement=v["statement"] or "按本题绑定的原始题图阅读。",
                            public_image=str(root/image["path"]) if image else None,unresolved=v["gap"])
        row["prepared_lesson"]={"prompt":"先写出本小问所求的对象并核对题设条件。","conclusion":first,
                "personal_evidence":"按本小问已核考点读取冲刺图中的个人代表卡。",
                "teaching_style":"由本题条件接到原有做法，按已授权范围定位题卡。","source_version":str(version)}
        row["prepared_lesson"]["binding"]=scope.lesson_binding(row)
        row["sprint_student_surface"]=surface(v)
        v["item"]=row["id"]
        rows.append(row)
    directory=folder(root,day);directory.mkdir(parents=True,exist_ok=True)
    with (directory/"prepare.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        existing=plan_for(root,day,paper)
        sid=existing["session"] if existing else "MPS-SPRINT-"+day+"-"+digest(paper)[:18]
        task=Task(root,sid)
        if not task.pointer.is_file():
            study.prepare(task,"paper",paper,rows,[],{"exam":paper,"status":"user_selected_scope"},"sprint-paper")
        else:
            reconcile(task,paper,rows,existing)
        from . import daily_points
        snapshot=dict(schema="math-sprint-paper/2",day=day,paper=paper,revision=atlas.rev,session=sid,items=items)
        units={(v["qid"],v["part"]):v["review_points"] for v in items}
        review=daily_points.build(root,day,paper,units,atlas,owner=snapshot)
        snapshot.update(point_review=review,prepared_maps=review["points"],
                        protected_digest=digest(sorted(blocked(root,atlas,snapshot))))
        active_path=directory/(digest(paper)[:18]+".json")
        path=active_path if activate or active_path.is_file() else directory/"备用"/active_path.name
        atomic(path,snapshot)
        if activate:
            atomic(directory/"current.json",{"paper":paper,"file":path.name})
            dest=daily_points.directory(root,day)/review["file"]
            with tempfile.TemporaryDirectory(dir=directory) as staging:
                link=Path(staging)/"当前考法目录.md"
                link.symlink_to(os.path.relpath(dest.parent/"考法目录.md",directory))
                os.replace(link,directory/link.name)
    return dict(date=day,paper=paper,questions=len({v["qid"] for v in items}),parts=len(items),
                exact_parts=sum(bool(v["maps"]) for v in items),session=sid,revision=atlas.rev,
                readback=read(path)["session"]==sid,active=activate,prepared_maps=review["points"],
                point_review=daily_points.summary(review),source="本机逐题备课")


def plan_for(root,day,paper=None):
    d=folder(root,day)
    if paper:
        p=d/(digest(paper)[:18]+".json")
        if not p.is_file():p=d/"备用"/p.name
    else:
        ptr=d/"current.json"
        if not ptr.is_file():return None
        p=d/read(ptr)["file"]
    return read(p) if p.is_file() else None


def lookup(root,day,question,part,view="protected",*,paper=None,budget=4500,point=None):
    from math_study_session import resolve
    from .goal.paper_revision import surface
    plan=plan_for(root,day,paper)
    if not plan:return {"status":"question_not_prepared"}
    v=re.fullmatch(r"(?:第)?0*(\d+)(?:题)?",question.strip())
    def printed_label(s):
        return re.sub(r"[、.。\s]", "", norm(s))
    requested_label=printed_label(question)
    found=[r for r in plan["items"] if r["qid"]==question or (v and r["number"]==int(v[1]))
           or requested_label and requested_label==printed_label(r.get("original_label",""))]
    if not found:return {"status":"question_not_prepared"}
    if part is not None:
        found=[r for r in found if r["part"]==str(part) or (part_no(part) and part_no(part)==r["part"])]
    if len(found)!=1:return {"status":"choose_exact_part","parts":[r["part"] for r in found]}
    val=found[0];task=Task(root,plan["session"])
    states=task.load(active=True)[0]["items"]
    bound=states.get(val["item"])
    if not bound or bound["map"].get("sprint_student_surface",surface(val))!=surface(val):
        return {"status":"prepared_scope_changed","question":val["qid"],"part":val["part"]}
    atlas=current(root)
    if atlas.question(val["qid"]).get("source_digest")!=val.get("source_digest"):
        return {"status":"prepared_map_stale","question":val["qid"],"part":val["part"]}
    from .goal.exam_work import public_parts,read_granted_part
    active_parts=public_parts(root,val["qid"])
    link=active_parts.get(val["part"])
    if active_parts and (not link or link["source_version"]!=val["source_digest"] or link["statement"]!=val["statement"]):
        return {"status":"prepared_scope_changed","question":val["qid"],"part":val["part"]}
    scoped=None
    if view=="direct":
        if states[val["item"]]["view"]=="direct":
            scoped=read_granted_part(root,val["qid"],val["part"],link) if link else None
            if link and scoped is None:
                return {"status":"prepared_teacher_revision_changed","question":val["qid"],"part":val["part"]}
            grants={entry["map"]["part"] for entry in states.values()
                    if entry["map"]["question"]==val["qid"] and entry["view"]=="direct"}
            missing={p for s in (scoped or {}).get("steps",[]) for p in s.get("requires_part_answers",[]) if p not in grants}
            if missing:
                student=resolve(task,val["item"],"protected",budget,question=val["qid"])
                state=task.load(active=True)[0]["items"][val["item"]]
                if state["view"]!="direct" or student.get("status")!="protected":return student
                prefix=[]
                for s in scoped["steps"]:
                    if set(s.get("requires_part_answers",[]))-grants:break
                    prefix.append(s)
                return {"status":"prior_part_protected","view":view,"question":val["qid"],"part":val["part"],
                        "session":task.sid,"item":val["item"],"question_statement":scoped["statement"],
                        "required_parts":sorted(missing),"independent_steps":prefix}
    native=resolve(task,val["item"],view,budget,question=val["qid"])
    out={**native,"source":"sprint_daily_cache","date":day,"session":task.sid,"item":val["item"],
         "question":val["qid"],"part":val["part"],"native":native,"status":native.get("status","ready")}
    if val.get("public_figures") and native.get("status") not in {"source_missing_or_changed","source_on_hold"}:
        out["public_figures"]=[{"path":str(root/v["path"]),"sha256":v["sha"],**({"label":v["label"]} if v.get("label") else {})}
                               for v in val["public_figures"]]
    states=task.load()[0]["items"]
    state=states[val["item"]]
    if (view!="direct" or state["view"]!="direct" or native.get("status") in
        {"source_missing_or_changed","source_on_hold","scope_changed_reauthorize_item","native_generation_unavailable"}):
        return out
    out["maps"]=[{"id":i,"label":atlas.nodes[i][0]} for i in val["maps"] if i in atlas.nodes]
    out["gap"]=val["gap"]
    if plan.get("point_review"):
        from .daily_points import inputs
        from .goal.review_catalog import catalog,resolve as resolve_point
        families=catalog()[0]
        valid=plan["point_review"].get("inputs")==inputs(root)
        out["prepared_points_status"]="daily" if valid else "prepared_map_stale"
        if valid:
            out["prepared_points"]=[{"id":n,"label":families.get(n,{}).get("title") or atlas.nodes[n.removeprefix("booknode-")][0]}
                                    for n in val.get("review_points",[]) if n.removeprefix("booknode-") in atlas.nodes]
        if point and valid:
            key=resolve_point(atlas,point)
            out["point_applications"]=[{"source_point":n,**e} for n in val.get("point_sources",{}).get(key,[])
                                       for e in val["point_evidence"][n]]
    if scoped:
        out["worked_reference"]=scoped
        from .goal.exam_work import study_bindings
        matches=list(dict.fromkeys(study_map(b["point"]) for s in scoped["steps"]
                                   for b in study_bindings(s,scoped["operation_sources"])))
        out["book_maps"]=[n for n in matches if n.startswith("booknode-")]
        out["review_maps"]=matches
    return out


def declared_questions(root, extra=None):
    """Read native grants without opening the global point index."""
    directory=root/".private/math-prestudy/days"
    ids=set()
    plans=[read(path) for path in directory.glob("*/sprint/*.json") if path.name!="current.json"]
    if extra:
        plans=[p for p in plans if p["session"]!=extra["session"]]+[extra]
    for plan in plans:
        if plan["day"]>today(): # Tomorrow's declared paper also deserves protection today.
            ids.update(v["qid"] for v in plan["items"]);continue
        task=Task(root,plan["session"])
        doc=task.load()[0] if task.pointer.is_file() else {}
        for v in plan["items"]:
            item=doc.get("items",{}).get(v["item"],{})
            if item.get("view")!="direct":ids.add(v["qid"])
    return ids


def blocked(root,atlas,extra=None):
    """Withhold a whole-question solution while any of its printed parts is still protected."""
    return atlas.protected_ids(declared_questions(root,extra))
