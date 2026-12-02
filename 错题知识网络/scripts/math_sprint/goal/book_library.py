"""Indexed source navigation and immutable worked-example variants apart from learner attempt history."""
from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import closing
import fcntl
import hashlib
import json
from pathlib import Path
import sqlite3

from ..common import BASE,digest,encode,norm,read,ro
from .evidence import lines,sha
from .ledger import HOT,save

DB="book-library.sqlite3"
DDL="""
create table if not exists metadata(k text primary key,v text not null);
create table if not exists documents(id text primary key,kind text,book text,parent text,title text,page integer,last integer,version text,data text);
create index if not exists doc_parent on documents(parent,kind,id);
create index if not exists doc_book_page on documents(book,page,kind);
create table if not exists example_nodes(example text,node text,relation text,source text,primary key(example,node,relation));
create index if not exists en_node on example_nodes(node,relation);
create table if not exists worked(id text primary key,example text,personal text,version text,scope text,origin text,data text);
create index if not exists worked_ex on worked(example);
create index if not exists worked_personal on worked(personal);
create table if not exists steps(worked text,route text,part text,ordinal integer,id text unique,version text,data text,primary key(worked,route,part,ordinal));
create table if not exists relations(a text,b text,type text,state text,source text,reason text,primary key(a,b,type,source));
create index if not exists inverse_edges on relations(b,type);
create table if not exists batches(id text primary key,version text,source text,proof text);
"""


def home(root):
    return root/HOT


def bundle_root(root):
    return Path(read(home(root)/"workspace.json")["workspace"])/"math_exam_corpus_v1"


def register_printed_examples(root,file):
    """Add a printed example or formula missing from the supplied example index, without editing that index."""
    bundle=bundle_root(root);folder=home(root)
    file=Path(file).resolve()
    if not file.is_relative_to(bundle.parent/"batches"):raise ValueError("source dossier outside the review workspace")
    pages={};added=[]
    with (folder/"book-library.lock").open("a") as lock,closing(sqlite3.connect(folder/DB,timeout=40)) as db,db:
        fcntl.flock(lock,fcntl.LOCK_EX)
        for row in lines(file):
            key=row["id"];point=row["parent_id"];version=digest(row)
            if not key.startswith("ADDED-PRINT-") or row.get("record_type")!="printed_illustration":
                raise ValueError("missing provenance of a locally indexed printed illustration")
            if not db.execute("select 1 from documents where id=? and kind='source_node' and book=?",(point,row["book_id"])).fetchone():
                raise ValueError("unbound illustration parent")
            for anchor in row["source_refs"]:
                page=anchor["page_id"]
                if page not in pages:
                    raw=db.execute("select data from documents where id=? and kind='page' and book=?",(page,row["book_id"])).fetchone()
                    if not raw:raise ValueError("unbound illustration page")
                    p=json.loads(raw[0]);actual=sha(bundle/p["image_path"])
                    if actual!=p["image_sha256"]:raise ValueError("changed illustration source page")
                    pages[page]=actual
                if pages[page]!=anchor["image_sha256"] or not anchor.get("line_ids"):raise ValueError("missing printed anchor")
            old=db.execute("select kind,version from documents where id=?",(key,)).fetchone()
            if old and old!=("book_example",version):raise ValueError("illustration identity differs from prior edition")
            db.execute("insert or ignore into documents values(?,?,?,?,?,?,?,?,?)",(key,"book_example",row["book_id"],point,row["title"],
                       row["pdf_page_start"],row["pdf_page_end"],version,encode(row)))
            db.execute("insert or ignore into example_nodes values(?,?,?,?)",(key,point,"printed_illustration",str(file)))
            added.append(key)
        from .source_bindings import snapshot_update
        snapshot_update(db)
    return added


def string_list(value):
    return [value] if isinstance(value,str) else list(value or [])


def validate_worked(record,catalog):
    eid=record.get("source_example_id");pid=record.get("personal_problem_id")
    if bool(eid)==bool(pid):raise ValueError("source_example_id or personal_problem_id required: "+record["id"])
    if eid and eid not in catalog:raise ValueError("unregistered book example: "+eid)
    if not record.get("question") or not record.get("final_answer") or not record.get("steps"):raise ValueError("incomplete worked record")
    unique=set();lineids=set();counter=defaultdict(int);rows=[]
    for step in record["steps"]:
        sid=step["step_id"];part=str(step.get("subquestion_id") or "whole_question");route=step.get("route_id") or "main"
        if not sid or sid in unique:raise ValueError("duplicate or empty step id: "+sid)
        unique.add(sid)
        if not step.get("reasoning") or not step.get("calculation"):raise ValueError("unpaired step: "+sid)
        calcs=step["calculation"];records=step.get("line_records")
        if not records or len(calcs)!=len(records):raise ValueError("step/line count mismatch: "+sid)
        for expression,entry in zip(calcs,records):
            lid=entry["line_id"]
            if not lid or lid in lineids or not str(expression).strip():raise ValueError("invalid calculation line: "+sid)
            lineids.add(lid)
        counter[(route,part)]+=1
        rows.append((record["id"],route,part,counter[(route,part)],sid,digest(step),encode(step)))
    return rows


def put_worked(conn,record,origin,scope,catalog):
    sid=record["id"];ver=digest(record);old=conn.execute("select version,scope from worked where id=?",(sid,)).fetchone()
    if old and old[0]==ver and old[1]==scope:return
    if old and old[0]!=ver:raise ValueError("worked IDs are immutable; add a new revision ID for "+sid)
    step_rows=validate_worked(record,catalog)
    conn.execute("insert or replace into worked values(?,?,?,?,?,?,?)",(sid,record.get("source_example_id"),record.get("personal_problem_id"),ver,scope,str(origin),encode(record)))
    conn.execute("delete from steps where worked=?",(sid,))
    conn.executemany("insert into steps values(?,?,?,?,?,?,?)",step_rows)


def build(root):
    from .ledger import Ledger
    base=bundle_root(root);folder=home(root)
    with closing(Ledger(root)) as ledger:
        source_snapshot=ledger.get("snapshot")
    pg={p["page_id"]:p for p in lines(base/"index/pages.jsonl")}
    nodes={n["id"]:n for n in lines(base/"index/nodes.jsonl")}
    examples={q["id"]:q for q in lines(base/"index/examples.jsonl")}
    spans={r["node_id"]:r for r in lines(base/"enrichment/node_reading_spans.jsonl")}
    routes=list(lines(base/"enrichment/method_recipes.jsonl"))
    seed=list(lines(base/"enrichment/worked_examples.jsonl"))
    dbpath=folder/DB
    with (folder/"book-library.lock").open("a") as lock,closing(sqlite3.connect(dbpath,timeout=60)) as db:
        fcntl.flock(lock,fcntl.LOCK_EX);db.execute("pragma journal_mode=wal");db.executescript(DDL)
        with db:
            def document(id,kind,book,parent,title,start,end,doc):
                params=(id,kind,book,parent,title,start,end,digest(doc),encode(doc))
                db.execute("insert into documents values(?,?,?,?,?,?,?,?,?) on conflict(id) do update set "
                           "kind=excluded.kind,book=excluded.book,parent=excluded.parent,title=excluded.title,page=excluded.page,"
                           "last=excluded.last,version=excluded.version,data=excluded.data where version!=excluded.version",params)
            for p in pg.values():document(p["page_id"],"page",p["book_id"],None,p["page_id"],p["pdf_page"],p["pdf_page"],p)
            for n in nodes.values():
                owner=nodes[n["book_id"]]
                v={**n,"source_sha256":n.get("source_sha256") or owner["source_sha256"],
                   "source_filename":n.get("source_filename") or owner["source_filename"],"reading_span":spans[n["id"]]}
                document(n["id"],"source_node",n["book_id"],n.get("parent_id"),n["title"],n.get("pdf_page_start"),n.get("pdf_page_end"),v)
            for x in examples.values():
                document(x["id"],"book_example",x["book_id"],None,x["title"],x["pdf_page_start"],x.get("pdf_page_end"),x)
            for x in routes:
                ns=x["source_node_ids"]
                pages=[v["pdf_page"] for v in x.get("source_refs",[]) if isinstance(v,dict) and v.get("pdf_page")]
                document(x["id"],"recipe",x["book_id"],ns[0],x["title"],x.get("pdf_page_start") or min(pages),
                         x.get("pdf_page_end") or max(pages),x)
                for nid in ns:
                    db.execute("insert or replace into relations values(?,?,?,?,?,?)",(nid,x["id"],"recipe_for","package_recipe",x["id"],"有来源的方法动作"))
            for x in lines(base/"enrichment/method_entries.jsonl"):
                document(x["id"],"method_entry",x["book_id"],x["source_node_id"],x["title"],x.get("pdf_page_start"),x.get("pdf_page_end"),x)
            for e in lines(base/"index/source_edges.jsonl"):
                db.execute("insert or replace into relations values(?,?,?,?,?,?)",(
                    e["from_id"],e["to_id"],e["relation"],"source_structure",e["id"],"原书直接分组"))
            for e in lines(base/"index/cross_references.jsonl"):
                db.execute("insert or replace into relations values(?,?,?,?,?,?)",(
                    e["from_id"],e["to_id"],e["relation"],e.get("status") or e.get("verification") or "source_cross_reference",
                    e["id"],e.get("reason") or e.get("evidence_note") or e.get("evidence_excerpt") or e["provenance"]))
            for s in seed:
                put_worked(db,s,base/"enrichment/worked_examples.jsonl","received_source_reference",examples)
                if s.get("source_example_id"):
                    for nid in s.get("source_node_ids",[]):
                        db.execute("insert or replace into example_nodes values(?,?,?,?)",(
                            s["source_example_id"],nid,"package_worked_binding",s["id"]))
            for k,v in {"bundle_manifest":sha(base/"manifest.json"),"bundle_contract":sha(base/"GOAL_PROMPT.md"),
                        "source_snapshot":source_snapshot}.items():
                db.execute("insert or replace into metadata values(?,?)",(k,v))
            from .source_bindings import snapshot_update
            snapshot_update(db)
        integrity=db.execute("pragma quick_check").fetchone()[0]
        if integrity!="ok":raise ValueError(integrity)
        stats={k:n for k,n in db.execute("select kind,count(*) from documents group by kind")}
        stats.update(worked=db.execute("select count(*) from worked").fetchone()[0],
                     paired_steps=db.execute("select count(*) from steps").fetchone()[0],
                     source_edges=db.execute("select count(*) from relations where state='source_structure'").fetchone()[0],
                     source_snapshot=source_snapshot,receiving_only=True)
    dbpath.chmod(0o600)
    return stats


def register_batch(root,identity,source,proof):
    folder=home(root);source=Path(source).resolve();receipt=Path(proof).resolve()
    if not source.is_file() or not receipt.is_file():raise ValueError("authored source and proof required")
    bundle=bundle_root(root);cold=bundle.parent
    if not source.is_relative_to(cold/"batches") or not receipt.is_relative_to(cold/"batches"):
        raise ValueError("authored content must belong to the recorded batch workspace")
    data=list(lines(source));key=digest([sha(source),sha(receipt)])
    with (folder/"book-library.lock").open("a") as lock,closing(sqlite3.connect(folder/DB)) as db:
        fcntl.flock(lock,fcntl.LOCK_EX)
        prior=db.execute("select version from batches where id=?",(identity,)).fetchone()
        if prior and prior[0]!=key:raise ValueError("batch identity already used")
        catalog={r[0] for r in db.execute("select id from documents where kind='book_example'")}
        with db:
            for row in data:
                put_worked(db,row,source,"locally_authored_with_batch_proof",catalog)
                if row.get("source_example_id"):
                    for nid in row.get("source_node_ids",[]):
                        if not db.execute("select 1 from documents where id=? and kind='source_node'",(nid,)).fetchone():raise ValueError(nid)
                        db.execute("insert or replace into example_nodes values(?,?,?,?)",(row["source_example_id"],nid,"authored_worked_binding",row["id"]))
            db.execute("insert or ignore into batches values(?,?,?,?)",(identity,key,str(source),str(receipt)))
            from .source_bindings import snapshot_update
            snapshot_update(db)
    return {"batch":identity,"worked_records":len(data),"sha256":key}


def query(root,kind,value=""):
    with ro(home(root)/DB) as db:
        if kind=="roots":
            return [dict(r) for r in db.execute("select id,title,page,last,book from documents where kind='source_node' and parent is null order by id")]
        if kind=="search":
            if not value.strip():return []
            return [dict(r) for r in db.execute("select id,kind,book,title,page,last,parent from documents where kind!='page' and (instr(title,?)>0 or id=?) order by id",(value,value))]
        if kind=="node":
            r=db.execute("select data from documents where kind='source_node' and id=?",(value,)).fetchone()
            if not r:raise KeyError(value)
            n=json.loads(r[0]);parent=n["parent_id"]
            def children(p):
                return [dict(x) for x in db.execute("select id,title,page,last from documents where kind='source_node' and parent=? order by page,id",(p,))]
            neighbors=[dict(x) for x in db.execute("select * from relations where (a=? or b=?) and state!='source_structure' order by type,a,b",(value,value))]
            from .book_guides import guides
            recipes=guides(db,value)
            exemplars=[dict(x) for x in db.execute("select e.example,d.title,e.relation,e.source from example_nodes e join documents d on d.id=e.example where e.node=?",(value,))]
            return {"id":value,"book":n["book_id"],"title":n["title"],"ancestors":n["ancestor_ids"],
                    "ancestor_titles":n["ancestor_titles"],"parent":parent,"siblings":children(parent) if parent else [],
                    "children":children(value),"cross_references":neighbors,"recipes":recipes,"examples":exemplars,
                    "pdf_page_range":[n["pdf_page_start"],n["pdf_page_end"]],"verification":n["verification"],"source_sha256":n["source_sha256"],
                    "source_scope_tag":n.get("source_scope_tag")}
        if kind=="worked":
            r=db.execute("select data,scope,version,origin from worked where id=?",(value,)).fetchone()
            if not r:raise KeyError(value)
            return {"worked":json.loads(r[0]),"scope":r[1],"version":r[2],"origin":r[3]}
        raise ValueError("unknown lookup")


def main():
    p=argparse.ArgumentParser();p.add_argument("--repo",required=True,type=Path)
    s=p.add_subparsers(dest="action",required=True)
    for name in ("build","roots"):s.add_parser(name)
    for name in ("node","search","worked"):s.add_parser(name).add_argument("value")
    b=s.add_parser("import-worked");b.add_argument("--batch",required=True);b.add_argument("--source",type=Path,required=True);b.add_argument("--proof",type=Path,required=True)
    a=p.parse_args();root=a.repo.resolve()
    if a.action=="build":out=build(root)
    elif a.action=="import-worked":out=register_batch(root,a.batch,a.source,a.proof)
    else:out=query(root,a.action,getattr(a,"value",""))
    print(json.dumps(out,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
