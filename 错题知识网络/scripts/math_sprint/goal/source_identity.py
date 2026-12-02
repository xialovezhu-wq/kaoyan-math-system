"""Question identity is separate from source hierarchy, shared techniques and learner attempts."""
from collections import defaultdict
from contextlib import closing
from functools import lru_cache
from pathlib import Path
import sqlite3

from ..common import BASE,digest,encode,ro
from .book_library import DB,home,bundle_root
from .evidence import lines,sha
from .source_bindings import snapshot_update


def publish(root,source):
    source=Path(source).resolve()
    bundle=bundle_root(root)
    if not source.is_relative_to(bundle.parent/"batches"):raise ValueError("unregistered review folder")
    records=[]
    with ro(root/BASE/"index.sqlite3") as atlas,ro(home(root)/DB) as shelf:
        def known(key):
            return (atlas.execute("select 1 from questions where id=?",(key,)).fetchone()
                    or shelf.execute("select 1 from documents where id=? and kind='book_example'",(key,)).fetchone())
        for r in lines(source):
            if "left" in r:
                a,b=r["left"],r["right"];pa=r.get("left_part","");pb=r.get("right_part","")
                refs=[*r["source_left"],*r["source_right"]]
            else:
                a,b=r["source_example_id"],r["qid"];pa=r["book_part"];pb=r["personal_part"]
                refs=[{"path":root/r["question_image"]["path"],"sha256":r["question_image"]["sha"]},
                      {"path":root/r["card_source"],"sha256":r["card_sha256"]}]
                with ro(home(root)/DB) as db:
                    worked=db.execute("select example,version from worked where id=?",(r["worked_id"],)).fetchone()
                if not worked or worked[0]!=a or worked[1]!=r["worked_version"]:raise ValueError("unregistered worked part edition")
            if not known(a) or not known(b):raise ValueError("unknown exact question identity: "+a+" "+b)
            for ref in refs:
                path=Path(ref["path"]);path=path if path.is_absolute() else root/path
                if sha(path)!=ref["sha256"]:raise ValueError("identity evidence changed: "+str(path))
            records.append((a,b,r["relation"],pa,pb,digest(r),encode(r),str(source)))
    with closing(sqlite3.connect(home(root)/DB,timeout=30)) as db,db:
        db.execute("""create table if not exists source_overlap(a text,b text,kind text,pa text,pb text,version text,
              data text,origin text,primary key(a,b,kind,pa,pb))""")
        db.executemany("insert or replace into source_overlap values(?,?,?,?,?,?,?,?)",records)
        snapshot_update(db)
    return {"identities":len(records)}


def withdraw_bound_reference(root,source):
    """Keep the old signed decision but remove it from the active exact-question join."""
    source=Path(source).resolve();bundle=bundle_root(root)
    if not source.is_relative_to(bundle.parent/"batches"):raise ValueError("unregistered correction")
    rules=list(lines(source))
    with closing(sqlite3.connect(home(root)/DB,timeout=30)) as db,db:
        db.row_factory=sqlite3.Row
        db.execute("""create table if not exists withdrawn_personal_bindings(qid text,part text,worked text,card_hash text,
                  image_hash text,old_binding text,decision text,origin text,primary key(qid,part,worked,card_hash,image_hash))""")
        for r in rules:
            for v in r["source_refs"]:
                if sha(Path(v["path"]))!=v["sha256"]:raise ValueError("changed retraction source")
            key=(r["qid"],r["part"],r["worked"],r["card_hash"],r["image_hash"])
            sql=" where qid=? and part=? and worked=? and card_hash=? and image_hash=?"
            old=db.execute("select * from personal_binding"+sql,key).fetchone()
            if not old:
                prior=db.execute("select decision from withdrawn_personal_bindings"+sql,key).fetchone()
                if not prior or prior["decision"]!=encode(r):raise ValueError("no matching earlier binding")
                continue
            if not r["reason"] or db.execute("select version from worked where id=?",(r["worked"],)).fetchone()[0]!=r["worked_version"]:
                raise ValueError("different worked reference edition")
            db.execute("insert into withdrawn_personal_bindings values(?,?,?,?,?,?,?,?)",(*key,encode(dict(old)),encode(r),str(source)))
            db.execute("delete from personal_binding"+sql,key)
        snapshot_update(db)
    return {"withdrawn":len(rules)}


WHOLE_IDENTITIES={"same_complete_question","same_complete_question_relabelled"}
SHARED_CALCULATIONS={
    "same_mathematical_demand_only","same_subquestion","same_conditions_and_intermediate_steps",
    "same_calculation_permuted_options","same_integrand_different_condition","same_subquestions",
    "shared_subquestion","shared_subquestions","shared_component","same_printed_subquestion_1",
    "shared_subquestion_with_given_result","question_contains_exam_calculation",
    "same_calculation_different_question_format","same_calculation_modified_distractor",
    "same_mathematical_problem_permuted_options","same_mathematical_problem_relabelled",
    "printed_math3_variant_only",
}


@lru_cache(maxsize=4)
def relations(root,epoch):
    exact=defaultdict(set);partial=defaultdict(set)
    if not epoch:return exact,partial
    with ro(home(root)/DB) as db:
        if db.execute("select 1 from sqlite_master where name='source_overlap'").fetchone():
            for a,b,k in db.execute("select a,b,kind from source_overlap"):
                if k in WHOLE_IDENTITIES:dest=exact
                elif k in SHARED_CALCULATIONS:dest=partial
                else:continue
                dest[a].add(b);dest[b].add(a)
        if db.execute("select 1 from sqlite_master where name='personal_binding'").fetchone():
            for q,e in db.execute("select b.qid,w.example from personal_binding b join worked w on w.id=b.worked where w.example is not null and b.part=''"):
                exact[q].add(e);exact[e].add(q)
    return exact,partial
