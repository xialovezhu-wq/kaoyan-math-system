"""Compile only existing formal cards, paper sources and their reviewed bindings."""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import re
import json

from wrongnet import split_front_matter
from .common import LIBRARY, PERSONAL, WIKI, digest, markup_lines, part_no, pick, read, sections, split_problem, strings


def paper_sources(root):
    import sys
    path = str(root / "数学一回滚复习系统/scripts")
    if path not in sys.path:
        sys.path.insert(0, path)
    from math_examstyle_five import read_sources, verified_identity_relations
    records, coverage, refs = read_sources(root)
    return records, verified_identity_relations(root, records), refs


def scoped_parts(statement, question_type="", printed=None):
    if printed:
        return {str(p.get("label") or p.get("part") or i): str(p.get("content_md") or p.get("statement_md") or p.get("text") or "")
                for i,p in enumerate(printed,1)}
    if question_type in ("选择题","填空题","single_choice","fill_blank"):
        return {"": statement}
    common, parts = split_problem(statement)
    result = {}
    for key,text in parts.items():
        inner = list(re.finditer(r"[（(](i{1,3})[）)]", text))
        if key and len(inner)>1 and [m[1] for m in inner] == ["i","ii","iii"][:len(inner)]:
            for j,m in enumerate(inner):
                result[key+"."+m[1]] = "\n".join(x for x in (common,text[:inner[0].start()].strip(),
                    text[m.end():inner[j+1].start() if j+1<len(inner) else None].strip()) if x)
        else:
            result[key] = (common+"\n"+text).strip()
    return result


def reviewed_step(detail):
    if detail.startswith("{"):
        try:
            d=json.loads(detail)
            if isinstance(d,dict):
                return "\n".join([*strings(d.get("conditions_checked")), *strings(d.get("use_step"))]) or detail
        except ValueError:
            pass
    return detail


def image_ref(root, value, sha=None):
    if not value:
        return None
    p=(root/value).resolve()
    if not p.is_relative_to(root) or not p.is_file() or p.suffix.lower() not in (".png",".jpg",".jpeg",".webp"):
        return None
    return {"path":str(p.relative_to(root)), "sha":sha or digest(p.read_bytes())}


def personal_text(meta, blocks):
    gap=meta.get("method_gap") or {}
    for head in ("本轮真实表现与边界","本人证据与提示次序","当前证据状态","真实首答与提示后表现","本人首答"):
        if blocks.get(head):
            s = blocks[head].split("\n##")[0]
            clean=[l for l in s.splitlines() if not any(t in l for t in ("event_","verified：","trajectory：","terminal："))]
            if clean: return "作答记录"," ".join(clean).strip(" -\n")
    scores=strings(meta.get("mastery_history"))
    self_report=[s for s in scores if "用户评分" in s and len(s)>30]
    if self_report:
        return "旧卡记载",self_report[-1]
    if isinstance(gap,dict) and gap.get("evidence_origin") in ("user_confirmed","current_complete_capture","user_original"):
        return "旧卡记载",pick(blocks,"具体错点","我的错解") or str(meta.get("wrong_point") or "")
    return "原思路未留存",""


def card(root, file, doc):
    raw=file.read_bytes()
    meta,body=split_front_matter(raw.decode())
    fid=file.name.split("_",1)[0]
    current_body=re.split(r"(?m)^## (?:本次更新前|前版保留|历史正文|原卡保留)",body,1)[0]
    blocks=sections(current_body)
    statement=pick(blocks,"题目摘要","完整题面","原题","题目","题干","题面")
    fresh_doc = doc and doc['sha256']==digest(raw)
    if not statement and fresh_doc:
        statement=doc["text"]
    assets=sorted((root/WIKI/"assets/visual_wrong_questions"/fid).glob("question_*"))
    images=[image_ref(root,p) for p in assets]
    if not images and fresh_doc and doc['image']:
        images=[image_ref(root,doc["image"],doc["image_sha256"])]
    images=[a for a in images if a]
    image_folder=root/WIKI/"assets/visual_wrong_questions"/fid
    actual_images=sorted({*image_folder.glob("explanation_*"),*image_folder.glob("solution_*")})
    solutions=[image_ref(root,p) for p in actual_images if p.is_file()]
    hold=meta.get("quality_hold") or {}
    held=(meta.get("status")=="quality_hold" or str(meta.get("atomic_problem_status","")).startswith(("missing","non_atomic"))
          or (isinstance(hold,dict) and hold.get("status")=="active" and
              (hold.get("answer_generation_blocked") or hold.get("code")=="visual_question_mismatch"))
          or any(x in statement for x in ("真实题面尚未恢复","正确高数题面与标准答案均缺失","没有可独立作答的","不能生成无条件答案")))
    canonical=(meta.get("identity_hold") or {}).get("canonical_id") if isinstance(meta.get("identity_hold"),dict) else None
    if meta.get("status")=="identity_alias" or "重复占位卡" in statement:held=True
    conflict=""
    wrong_image=meta.get("visual_evidence_status")=="mismatched_question_excluded" or "与本卡正式题面不符" in statement
    if wrong_image:
        images=[];solutions=[]
    answer=pick(blocks,"标准答案","标准答案与关键过程","答案","参考答案") or str(meta.get("answer") or "")
    if answer.lower() in ("null","none","待补","未记录"):answer=""
    specific=pick(blocks,"卷面写法","正确入口与卷面写法","卷面解答","标准答案与关键过程","可复算解法","解题过程","完整增强讲解","正确解法","正确入口")
    if not specific:
        relevant=[v for h,v in blocks.items() if re.search("计算|思路|具体步骤|解法|解题|推导|关键过程|化简|切片",h) and v]
        specific="\n\n".join(relevant) or answer
    tag,personal=personal_text(meta,blocks)
    gap=meta.get("method_gap") if isinstance(meta.get("method_gap"),dict) else {}
    steps=markup_lines(specific)
    return dict(id=fid,kind="wrong",title=str(meta.get("title") or fid),subject=str(meta.get("subject") or ""),
                chapter=str(meta.get("chapter") or ""),statement=statement,images=images,
                solution_images=[a for a in solutions if a],answer=answer,solution=specific,steps=steps,
                personal=personal,personal_label=tag,first=str(gap.get("expected_first_action") or pick(blocks,"正确第一步")),
                concepts=strings(meta.get("knowledge")),methods=strings(meta.get("methods")),
                formula_text=pick(blocks,"基本公式","基础公式","二级结论与基础公式"),
                parts=scoped_parts(statement),source=str(file.relative_to(root)),sha=digest(raw),
                source_id=str(meta.get("source_question_id") or ""),source_name=str(meta.get("source") or ""),
                held=bool(held),wrong_image=bool(wrong_image),canonical=canonical,conflict=conflict)


@lru_cache(maxsize=2)
def _exam_figure_reviews(path, stamp):
    return read(path)


def exam_figures(root, q):
    registry = Path(__file__).with_name("reviewed-exam-figures.json")
    decision = _exam_figure_reviews(registry, registry.stat().st_mtime_ns).get(q["id"])
    if not decision or decision["statement_sha256"] != q.get("statement_sha256"):
        return []
    figures = []
    for entry in decision["figures"]:
        ref = image_ref(root, LIBRARY / entry["path"])
        if not ref or ref["sha"] != entry["sha256"]:
            raise ValueError("已核对的卷内附图已换版：" + q["id"])
        figures.append({**ref, "label": entry["label"], "role": "statement_figure"})
    return figures


def exam(root, q,t,doc,review):
    qid=q["id"]
    image=image_ref(root, LIBRARY/q["question_image"],q.get("image_sha256")) if q.get("question_image") else None
    figures=exam_figures(root,q)
    statement=q.get("statement_md") or (doc["text"] if doc else "")
    if figures or qid=="MATH1-1999-S09":
        statement=re.sub(r"!\[[^\]]*\]\([^\n)]*\)", "", statement)
    teacher=t.get("solution_md") or ""
    ref=t.get("reference_path")
    if ref and "2026-supplement" in ref:
        page=(root/LIBRARY/ref).read_text()
        teacher=page.split("## 来源")[0].split("\n",1)[-1].strip()
    note=review.get("review_note","") if review else ""
    if not teacher:
        teacher=note
    result=dict(id=qid,kind="exam",title=f"{q['year']} {q['group']} · {q['original_label']}",
                year=q["year"],group=q["group"],number=q["display_order"],statement=statement,
                images=([image] if image else [])+figures,parts=scoped_parts(statement,q.get("question_type")),
                source=str(LIBRARY/q["student_path"]),teacher_source=str(LIBRARY/ref) if ref else "",
                solution=teacher,answer=t.get("answer") or "",review=note,topic_paths=strings(q.get("source_topic")),
                question_type=q.get("question_type"),
                readiness=q.get("readiness"),issues=q.get("issues",[]),quality=doc["quality"] if doc else q.get("source_quality"),
                original_label=q["original_label"],source_digest=digest([q,t,review]))
    return result


def mocks(root):
    for paper in sorted((root/"套卷数据库").glob("第*套")):
        students={q["question_id"]:q for q in read(paper/"student.json")["questions"]}
        for q in read(paper/".teacher/questions.json")["questions"]:
            sid=q["question_id"]; s=students[sid]; tm=q["teacher_material"]
            common=s["statement_md"]
            stmt=common
            for opt in s.get("options") or []:
                stmt+="\n"+opt["label"]+"　"+opt["content_md"]
            parts=scoped_parts(stmt,s["question_type"],s.get("subquestions"))
            if s.get("subquestions"):
                parts={str(part_no(k) or k):common+"\n"+v for k,v in parts.items()}
            source=(root/"套卷数据库"/s["student_path"]).relative_to(root)
            images=[]
            for declared in s.get("student_assets",[]):
                location=(root/"套卷数据库"/declared).resolve()
                if not location.is_relative_to((paper/"assets/student").resolve()):
                    raise ValueError("预测卷学生题图来源不符："+sid)
                img=image_ref(root,location)
                if not img:raise ValueError("预测卷学生题图不可读："+sid)
                images.append(img)
            # This original diagram contains the common network only. The individual printed questions have their own text.
            shared = []  # Provide a verified per-part image binding in the host.
            yield dict(id=sid,kind="mock",title=f"{paper.name} · 第{s['number']}题",paper=paper.name,
                       number=s["number"],statement=stmt,parts=parts,source=str(source),topics=q["topics"],
                       solution=tm.get("solution_md",""),answer=tm.get("answer_md",""),images=images,
                       part_images={p:shared for p in parts if p and shared},
                       source_digest=digest([s,q]),quality="reviewed",readiness=q.get("readiness"))
