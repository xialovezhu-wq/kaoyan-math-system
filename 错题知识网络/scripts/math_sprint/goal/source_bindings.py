from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import sqlite3

from ..common import BASE,digest,encode,read,ro,part_no
from .book_library import DB,home
from .evidence import lines,sha


def snapshot_update(db):
    stage=[]
    for table,cols in (("metadata","k,v"),("batches","id,version"),("personal_binding","qid,part,worked,card_hash,image_hash"),
                       ("approved_nodes","id,version"),("approved_pages","id,version"),("discovered_parts","qid,part,version"),
                       ("source_overlap","a,b,kind,pa,pb,version"),("method_personal","node,qid,part,version"),
                       ("display_revisions","original,original_sha,revised,revised_sha"),
                       ("personal_step_map","node,qid,part,worked,step,version"),("printed_text","qid,part,card_hash,version"),
                       ("book_citations","id,version"),("legacy_term_origins","node,version"),
                       ("book_personal_step_links","example,book_step,qid,personal_step,version"),
                       ("reference_step_cases","token,method,version")):
        if db.execute("select 1 from sqlite_master where name=?",(table,)).fetchone():
            where=" where k in ('bundle_manifest','bundle_contract')" if table=="metadata" else ""
            stage.append([table,[tuple(r) for r in db.execute("select "+cols+" from "+table+where+" order by 1,2")]])
    version=digest(stage)
    db.execute("insert or replace into metadata values('view_version',?)",(version,))
    return version


def book_epoch(root):
    f=home(root)/DB
    if not f.is_file():return None
    with ro(f) as c:
        r=c.execute("select v from metadata where k='view_version'").fetchone()
        return r[0] if r else None


def publish(root,nodes_file,pages_file,proof_file):
    workspace=Path(read(home(root)/"workspace.json")["workspace"])/"batches"
    if not all(Path(p).resolve().is_relative_to(workspace) for p in (nodes_file,pages_file,proof_file)):raise ValueError("wrong batch root")
    proof=sha(proof_file);nodes=list(lines(nodes_file));pages=list(lines(pages_file))
    with closing(sqlite3.connect(home(root)/DB,timeout=30)) as db:
        db.executescript("""
        create table if not exists approved_nodes(id text primary key,version text,data text,source text,proof text);
        create table if not exists approved_pages(id text primary key,version text,data text,source text,proof text);
        """)
        with db:
            for table,kind,rows,src in (("approved_nodes","source_node",nodes,nodes_file),("approved_pages","page",pages,pages_file)):
                for row in rows:
                    found=db.execute("select data from documents where id=? and kind=?",(row["id"],kind)).fetchone()
                    if not found:raise ValueError("unknown source identity "+row["id"])
                    original=json.loads(found[0])
                    supplied=row.get("source_sha256") or (row.get("source_pdf_sha256") if kind=="source_node" else None)
                    if not supplied or original.get("source_sha256",original.get("image_sha256"))!=supplied:
                        raise ValueError("source version changed "+row["id"])
                    db.execute("insert or replace into "+table+" values(?,?,?,?,?)",(
                        row["id"],digest(row),encode(row),str(src),proof))
            snapshot_update(db)
    return {"nodes":len(nodes),"pages":len(pages),"proof_sha256":proof}


def ordinal_part_projection(root):
    """Read only verified subdivisions; callers still bind data to the current question surface."""
    f=home(root)/DB
    if not f.is_file():return {}
    with ro(f) as db:
        if not db.execute("select 1 from sqlite_master where name='discovered_parts'").fetchone():return {}
        result={}
        for q,part,raw in db.execute("select qid,part,data from discovered_parts order by qid,rowid"):
            result.setdefault(q,{})["" if part=="whole_question" else part]=json.loads(raw)
        return result


_REQUESTED_QUANTITY_STRUCTURES = {"requested_quantities_in_single_sentence", "two_requested_parameters_in_single_sentence"}


def _is_requested_quantity(whole, child):
    return (whole.get("source_structure") in _REQUESTED_QUANTITY_STRUCTURES
            and child.get("part_role") == "requested_quantity_in_single_sentence"
            and child.get("source_sha256") == whole.get("source_sha256")
            and child.get("card_sha256") == whole.get("card_sha256"))


def reviewed_student_surface(root,qid,part):
    """Use an exact question-only projection even if an old teaching session cached the original photo."""
    if not qid:return None
    from .recovered_originals import student_surface
    recovered=student_surface(root,qid,part)
    if recovered:return recovered
    part=part_no(part) or part
    from .question_images import corrected_asset,printed_review
    correction=corrected_asset(root,qid)
    file=home(root)/DB
    if not file.is_file():return None
    with ro(file) as db:
        row=None;text_row=None
        if db.execute("select 1 from sqlite_master where name='discovered_parts'").fetchone():
            whole=db.execute("select data from discovered_parts where qid=? and part in ('','whole_question') order by rowid desc limit 1",(qid,)).fetchone()
            whole_data=json.loads(whole[0]) if whole else {}
            declared=whole_data.get("printed_subquestions")
            if not part or part=="whole_question":row=whole
            elif whole_data.get("source_structure") in _REQUESTED_QUANTITY_STRUCTURES:
                row=db.execute("select data from discovered_parts where qid=? and part=?",(qid,part)).fetchone()
                if not row or not _is_requested_quantity(whole_data,json.loads(row[0])):
                    return {"statement_status":"这项所求尚未绑定到本版题面"}
            elif declared==[]:row=whole
            elif declared is None or part in {part_no(p) or p for p in declared}:
                row=db.execute("select data from discovered_parts where qid=? and part=?",(qid,part)).fetchone()
                if not row and declared:return {"statement_status":"本小问的独立纯题面待核"}
            elif declared:return {"statement_status":"该序号不属于此版原题"}
        if not row and db.execute("select 1 from sqlite_master where name='printed_text'").fetchone():
            text_row=db.execute("select card_hash,proof from printed_text where qid=? and part=?",(qid,part or "")).fetchone()
    if not row and not correction and not text_row and not printed_review(qid):return None
    with ro(root/BASE/"index.sqlite3") as atlas:
        q=atlas.execute("select data from questions where id=?",(qid,)).fetchone()
        if not q:return {"statement_status":"原题版本待核"}
        q=json.loads(q[0])
    if not row:
        card=q.get("sha")
        if not card or sha(root/q["source"])!=card:return {"statement_status":"原卡已换版，需重新核对纯题面"}
        if text_row and text_row[0]==card:
            return {"question_statement":json.loads(text_row[1])["student_statement"]}
        if correction and correction["card_sha256"]==card:
            if correction.get("exclude_only"):return {"statement_status":"原卡题图错配，待核本题纯文字原件"}
            if part and correction.get("printed_parts"):
                from ..corpus import scoped_parts
                value=scoped_parts(correction["statement"]).get(part)
                return {"question_statement":value} if value else {"statement_status":"该小问题面待核"}
            return {"question_statement":correction["statement"],"question_image":str(root/correction["matched"]["path"])}
        if q.get("source_recovery") and not q.get("held"):
            return {"question_statement":q["statement"],"question_image":str(root/q["images"][0]["path"])}
        return None
    data=json.loads(row[0]);surface=data["protected_projection"]
    if q.get("sha")!=data["card_sha256"] or sha(root/q["source"])!=data["card_sha256"]:
        return {"statement_status":"原卡已换版，需重新核对纯题面"}
    result={"question_statement":surface["question_statement"]}
    if surface.get("question_image"):
        path=Path(surface["question_image"])
        if path.is_file() and sha(path)==surface["question_sha256"]:result["question_image"]=str(path)
    return result


def restore_subquestions(root,catalog):
    aliases = {}
    for qid,parts in ordinal_part_projection(root).items():
        q=catalog.q.get(qid)
        if not q or q.get("held"):continue
        if any(v["card_sha256"]!=q.get("sha") or not any(im["sha"]==v["source_sha256"] for im in q["images"]) for v in parts.values()):
            catalog.rows["gaps"][("原图分问",qid,"个人卡或原图换版，保留前批分问凭据待核")]=()
            continue
        original_parts=q["parts"]
        whole=parts.get("")
        declared=whole.get("printed_subquestions") if whole else None
        quantities={p for p,v in parts.items() if p and whole and _is_requested_quantity(whole,v)}
        if declared is not None:
            wanted={part_no(p) or p for p in declared}
            parts={p:v for p,v in parts.items() if not p or p in wanted or p in quantities}
        q["whole_question_locator"]=q["source"];q["parts"]={};q["part_images"]={};q["part_solutions"]={}
        for part,v in parts.items():
            student=v["protected_projection"]
            q["parts"][part]=student["question_statement"]
            if not part:q["statement"]=student["question_statement"]
            q["part_images"][part]=[]
            if student.get("question_image"):
                path=Path(student["question_image"]).resolve()
                if not path.is_relative_to(root) or sha(path)!=student["question_sha256"]:raise ValueError("verified student crop unavailable")
                q["part_images"][part]=[{"path":str(path.relative_to(root)),"sha":student["question_sha256"]}]
            steps=v.get("steps") or []
            if not steps:
                continue
            q["part_solutions"][part]="\n".join(line for s in steps for line in s["calculation"])
            for label in v.get("method_labels") or aliases.get((qid,part),()):
                catalog.usage(qid,catalog.node(label),steps[0]["reasoning"]+" "+steps[-1]["calculation"][-1],
                              v["source_ref"],part,"逐问核读",rank=82)
            for key in v.get("method_node_ids",()):
                if (key,) in catalog.rows["nodes"]:
                    catalog.usage(qid,key,steps[0]["reasoning"]+" "+steps[-1]["calculation"][-1],
                                  v["source_ref"],part,"来源步骤逐问核读",rank=91)
        if declared or quantities:
            q["parts"].pop("",None)
            from ..corpus import scoped_parts
            printed=scoped_parts(whole["protected_projection"]["question_statement"])
            for value in declared or ():
                p=part_no(value) or value
                if p not in q["parts"]:
                    q["parts"][p]=printed.get(p) or original_parts.get(p) or "该印刷小问的独立题面待核。"
                    catalog.rows["gaps"][("原图分问",qid,"待核独立投影 "+p)]=()
        old=catalog.rows["questions"][(qid,)];catalog.question(q,old[1],old[2])
