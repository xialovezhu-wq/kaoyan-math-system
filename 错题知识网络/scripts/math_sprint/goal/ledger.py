"""One local task ledger, with immutable review receipts and atomically published human-readable snapshots."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing,contextmanager
from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
from zoneinfo import ZoneInfo

from ..common import BASE,digest,encode,read,ro
from .evidence import Inventory,GATES,sha

HOT=BASE/"goal"
STATUSES={"pending","working","verified","needs_review","blocked"}
EXPORTS=("PROJECT_STATE.json","TASKS.jsonl","SOURCE_MANIFEST.json","PERSONALIZATION_EVIDENCE.jsonl","DECISIONS.md",
         "GAPS.jsonl","NEXT_ACTIONS.md","ACCEPTANCE_REPORT.md")


def now():
    return datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(timespec="seconds")


def save(p,obj):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        name=Path(f.name)
        try:
            f.write(obj.encode() if isinstance(obj,str) else (json.dumps(obj,ensure_ascii=False,indent=2)+"\n").encode())
            f.flush();os.fsync(f.fileno());os.replace(name,p)
        finally:name.unlink(missing_ok=True)


def symlink(p,target):
    if p.is_symlink() and os.readlink(p)==target:return
    if p.exists() and not p.is_symlink():raise ValueError("existing non-link: "+str(p))
    temp=p.with_name("."+p.name+"."+os.urandom(5).hex())
    temp.symlink_to(target);os.replace(temp,p)


class Ledger:
    def __init__(self,root,cold=None):
        self.root=Path(root).resolve();self.hot=self.root/HOT;self.hot.mkdir(parents=True,exist_ok=True)
        config=self.hot/"workspace.json"
        self.cold=Path(cold or read(config)["workspace"]).resolve()
        self.bundle=self.cold/"math_exam_corpus_v1"
        if not self.bundle.joinpath("GOAL_PROMPT.md").is_file():raise ValueError("registered goal source unavailable: "+str(self.bundle))
        if config.exists() and Path(read(config)["workspace"]).resolve()!=self.cold:raise ValueError("goal workspace differs from existing local binding")
        if not config.exists():save(config,{"workspace":str(self.cold),"contract":str(self.bundle/"GOAL_PROMPT.md"),"database":"ledger.sqlite3"})
        self.db=sqlite3.connect(self.hot/"ledger.sqlite3",timeout=45);self.db.row_factory=sqlite3.Row
        self.db.execute("pragma journal_mode=wal")
        self.db.executescript("""
          create table if not exists tasks(id text primary key,stage text,source text,version text,refs text,deps text,
            status text,outputs text,proof text,action text,blocker text,ts text,active integer not null default 1);
          create index if not exists status_stage on tasks(active,status,stage);
          create table if not exists meta(k text primary key,v text not null);
          create table if not exists receipts(id text primary key,sha text,path text,ts text);
          create table if not exists revisions(n integer primary key,task text,old text,ts text,reason text);
        """)

    def close(self):self.db.close()

    @contextmanager
    def lock(self):
        with (self.hot/"state.lock").open("a") as f:
            fcntl.flock(f,fcntl.LOCK_EX);yield

    def get(self,k,default=None):
        row=self.db.execute("select v from meta where k=?",(k,)).fetchone()
        return json.loads(row[0]) if row else default

    def put(self,k,v):
        self.db.execute("insert into meta values(?,?) on conflict(k) do update set v=excluded.v",(k,encode(v)))

    def remember(self,row,reason):
        self.db.execute("insert into revisions(task,old,ts,reason) values(?,?,?,?)",(row["id"],encode(dict(row)),now(),reason))

    def baseline(self):
        asset=Inventory(self.root,self.bundle).scan()
        for tid,group,ref,proof in [
            ("INPUT-CORPUS","package_structural_integrity",str(self.bundle/"checksums.sha256"),asset.records["package_checks"]),
            ("INPUT-GOAL","goal_contract_identity",str(self.bundle/"GOAL_PROMPT.md"),
             {"same_bytes_as_attached_goal":(self.cold/"输入原件/math_review_goal_prompt.md").read_bytes()==(self.bundle/"GOAL_PROMPT.md").read_bytes()})]:
            if not all(proof.values()):raise ValueError("input verification failed")
            asset.task(tid,group,tid,digest(proof),[ref],"复核上游版本及本地原件",automatic=proof)
        manifest={"generated":now(),"root":str(self.root),"package":str(self.bundle),"counts":asset.counts,
            "source_files":list(asset.files.values()),"records":asset.records,
            "coverage_note":"书例定位、物理页、已识别小问、步骤、原生观测与个人掌握分别计数。"}
        snap=digest({"files":[(k,v.get("sha256")) for k,v in sorted(asset.files.items())],
                     "tasks":[(k,x["source_version"]) for k,x in sorted(asset.tasks.items())]})
        baselines=self.cold/"inventory"/snap
        if not (baselines/"SOURCE_MANIFEST.json").is_file():
            baselines.mkdir(parents=True,exist_ok=True)
            save(baselines/"SOURCE_MANIFEST.json",manifest)
            save(baselines/"PROFILE_SOURCE_ROWS.jsonl","".join(encode(v)+"\n" for v in asset.personal))
            save(baselines/"SOURCE_GAPS.jsonl","".join(encode(v)+"\n" for v in asset.gaps))
        db=self.db; old={r["id"]:r for r in db.execute("select * from tasks")}
        stale=set();ts=now()
        with db:
            for tid,t in asset.tasks.items():
                row=old.get(tid);ver=t["source_version"]
                if row and row["version"]==ver:
                    if row["stage"]!=t["stage"]:self.remember(row,"source role corrected")
                    db.execute("update tasks set active=1,stage=?,refs=?,deps=? where id=?",(t["stage"],encode(t["source_refs"]),encode(t["dependencies"]),tid))
                    continue
                if row:self.remember(row,"owning source version changed");stale.add(tid)
                auto=t["machine_proof"];proof=[];outputs=[];status="pending"
                if auto:
                    proof=[auto];outputs=[str(baselines/"SOURCE_MANIFEST.json")+"#"+t["source_id"]];status="verified"
                db.execute("insert or replace into tasks values(?,?,?,?,?,?,?,?,?,?,?,?,1)",(
                    tid,t["stage"],t["source_id"],ver,encode(t["source_refs"]),encode(t["dependencies"]),status,
                    encode(outputs),encode(proof),t["next_action"],None,ts))
            for tid,r in old.items():
                if tid not in asset.tasks and r["active"] and not tid.startswith("ADDED-"):
                    self.remember(r,"source left the active inventory");db.execute("update tasks set active=0 where id=?",(tid,));stale.add(tid)
            while stale:
                changed=set()
                for row in db.execute("select * from tasks where active=1 and status in ('verified','working') and deps!='[]'").fetchall():
                    if stale.intersection(json.loads(row["deps"])):
                        self.remember(row,"dependent source invalidated");changed.add(row["id"])
                        db.execute("update tasks set status='needs_review',proof='[]',outputs='[]',ts=? where id=?",(ts,row["id"]))
                stale=changed
            self.put("snapshot",snap);self.put("inventory_path",str(baselines));self.put("counts",asset.counts)
            self.put("contract_sha256",sha(self.bundle/"GOAL_PROMPT.md"));self.put("updated",ts)
        return self.export()

    def apply(self,path):
        obj=read(path);bid=obj["batch_id"]
        if not isinstance(bid,str) or not bid or not obj.get("tasks"):raise ValueError("a real batch and task list are required")
        fingerprint=sha(path);prior=self.db.execute("select * from receipts where id=?",(bid,)).fetchone()
        if prior:
            if prior["sha"]!=fingerprint:raise ValueError("batch identity conflict")
            return self.export()
        additions={}
        for t in obj.get("new_tasks",[]):
            tid=t["task_id"]
            if not tid.startswith("ADDED-") or not t.get("dependencies") or not t.get("source_refs"):raise ValueError("new atomic work must name its owning parent and source: "+tid)
            if tid in additions:raise ValueError("duplicate atomic work identity")
            existing=self.db.execute("select version from tasks where id=?",(tid,)).fetchone()
            if existing and existing[0]!=t["source_version"]:raise ValueError("new revision ID required for changed output: "+tid)
            if not all(self.db.execute("select 1 from tasks where active=1 and id=?",(p,)).fetchone() for p in t["dependencies"]):
                raise ValueError("atomic work has an unregistered parent")
            additions[tid]=t
        verified_assets=set()
        for row in obj["tasks"]:
            item=self.db.execute("select * from tasks where active=1 and id=?",(row["task_id"],)).fetchone()
            version=item["version"] if item else additions.get(row["task_id"],{}).get("source_version")
            if not version or version!=row["source_version"]:raise ValueError("stale or unknown task: "+row["task_id"])
            if row["status"] not in STATUSES:raise ValueError("invalid review status")
            if row["status"]=="verified":
                if not row.get("outputs") or not row.get("acceptance_evidence"):raise ValueError("missing deliverable or proof")
                for ref in row["outputs"]:
                    file=Path(ref["path"]);token=(str(file),ref["sha256"])
                    if token not in verified_assets:
                        if not file.is_file() or sha(file)!=token[1]:raise ValueError("changed result artifact: "+str(file))
                        verified_assets.add(token)
            if row["status"]=="blocked" and not row.get("blocker"):raise ValueError("missing specific external dependency")
        with self.db:
            for tid,t in additions.items():
                self.db.execute("insert or ignore into tasks values(?,?,?,?,?,?,'pending','[]','[]',?,null,?,1)",(
                    tid,t["stage"],t["source_id"],t["source_version"],encode(t["source_refs"]),encode(t["dependencies"]),t["next_action"],now()))
            for row in obj["tasks"]:
                item=self.db.execute("select * from tasks where id=?",(row["task_id"],)).fetchone()
                self.remember(item,"review batch "+bid)
                self.db.execute("update tasks set status=?,outputs=?,proof=?,action=?,blocker=?,ts=? where id=?",(
                    row["status"],encode(row.get("outputs",[])),encode(row.get("acceptance_evidence",[])),
                    row["next_action"],row.get("blocker"),now(),row["task_id"]))
            self.db.execute("insert into receipts values(?,?,?,?)",(bid,fingerprint,str(path),now()))
            self.put("updated",now())
        return self.export()

    def export(self):
        snap=self.get("snapshot")
        if not snap:raise ValueError("source inventory not initialized")
        inv=Path(self.get("inventory_path"));counts=self.get("counts")
        bystage={}
        for stage,s,n in self.db.execute("select stage,status,count(*) from tasks where active=1 group by stage,status"):
            bystage.setdefault(stage,{})[s]=n
        totals=Counter()
        for g in bystage.values():totals.update(g)
        receipts=[dict(v) for v in self.db.execute("select * from receipts order by ts,id")]
        complete=(set(totals)=={"verified"} and bystage.get("acceptance",{}).get("verified")==len(GATES))
        state={"schema":"math-review-goal-state/v2","overall_status":"completed" if complete else "in_progress","is_complete":complete,
               "contract_sha256":self.get("contract_sha256"),"source_snapshot":snap,"source_counts":counts,
               "required_tasks":sum(totals.values()),"status_counts":dict(totals),"stages":bystage,
               "batches":receipts,"updated":self.get("updated"),"local_ledger":str(self.hot/"ledger.sqlite3")}
        coverage={
            "verified_unique_book_examples":bystage.get("textbook_example_calculation",{}).get("verified",0),
            "verified_source_method_nodes":bystage.get("semantic_method_integration",{}).get("verified",0),
            "verified_original_pages_math":bystage.get("source_formula_review",{}).get("verified",0),
            "verified_source_navigation":bystage.get("book_node_navigation",{}).get("verified",0),
            "complete_question_calculations_by_corpus":{},"reviewed_occurrence_dispositions_by_corpus":{},
        }
        formal_roles={q:json.loads(proof)[0] for q,proof in self.db.execute(
            "select source,proof from tasks where active=1 and stage='formal_source_role_review' and status='verified'") if json.loads(proof)}
        coverage["formal_source_roles"]=dict(Counter(formal_roles.values()))
        for q, in self.db.execute("select source from tasks where active=1 and stage='question_complete_calculation' and status='verified'"):
            kind="exam" if q.startswith("MATH") else "wrong" if q.startswith(("GS-","LA-","PR-")) else "other"
            seen=coverage["reviewed_occurrence_dispositions_by_corpus"];seen[kind]=seen.get(kind,0)+1
            if formal_roles.get(q) in {"confirmed_alias","source_outline_only","atomic_missing_source","printed_condition_conflict","source_subject_conflict"}:continue
            bucket=coverage["complete_question_calculations_by_corpus"];bucket[kind]=bucket.get(kind,0)+1
        shelf=self.hot/"book-library.sqlite3"
        if shelf.is_file():
            with ro(shelf) as view:
                coverage["stored_worked_versions"]=view.execute("select count(*) from worked").fetchone()[0]
                coverage["versioned_step_rows"]=view.execute("select count(*) from steps").fetchone()[0]
                if view.execute("select 1 from sqlite_master where name='method_personal'").fetchone():
                    mapped={n for n, in view.execute("select distinct node from method_personal")}
                    if view.execute("select 1 from sqlite_master where name='personal_step_map'").fetchone():
                        exact={n for n, in view.execute("select distinct node from personal_step_map")}
                        coverage["source_nodes_with_signed_personal_operation"]=len(exact)
                        mapped.update(exact)
                    coverage["source_nodes_with_individually_matched_personal_card"]=len(mapped)
                if view.execute("select 1 from sqlite_master where name='personal_binding'").fetchone():
                    coverage["distinct_formal_cards_with_published_reference"]=view.execute("select count(distinct qid) from personal_binding").fetchone()[0]
        exam=self.hot/"exam-work.sqlite3"
        if exam.is_file():
            with ro(exam) as view:
                e=view.execute("select count(distinct qid),count(*) from active where qid not like 'MOCK-%'").fetchone()
                coverage["published_exam_questions"]=e[0];coverage["published_exam_answer_units"]=e[1]
                m=view.execute("select count(distinct qid),count(*) from active where qid like 'MOCK-%'").fetchone()
                coverage["published_mock_questions"]=m[0];coverage["published_mock_answer_units"]=m[1]
        state["review_coverage"]=coverage
        rev=digest(["live-coverage-v3",state,self.db.execute("select count(*) from revisions").fetchone()[0]])[:20]
        parent=self.cold/"state-versions";parent.mkdir(parents=True,exist_ok=True);version=parent/rev
        if not version.is_dir():
            with tempfile.TemporaryDirectory(dir=parent) as temp:
                stage=Path(temp)/"publish";stage.mkdir()
                save(stage/"PROJECT_STATE.json",state)
                with (stage/"TASKS.jsonl").open("w") as f:
                    for r in self.db.execute("select * from tasks where active=1 order by stage,id"):
                        d={"task_id":r["id"],"stage":r["stage"],"source_id":r["source"],"source_version":r["version"],
                           "source_refs":json.loads(r["refs"]),"dependencies":json.loads(r["deps"]),"status":r["status"],
                           "outputs":json.loads(r["outputs"]),"acceptance_evidence":json.loads(r["proof"]),
                           "last_updated":r["ts"],"next_action":r["action"],"blocker":r["blocker"]}
                        f.write(encode(d)+"\n")
                (stage/"SOURCE_MANIFEST.json").symlink_to(inv/"SOURCE_MANIFEST.json")
                # Preserve the historic observation verbatim, then attach the scope of the current audit.
                observed={r["source"]:r for r in self.db.execute("select source,status,outputs,proof from tasks where active=1 and stage='personal_observation'")}
                with (stage/"PERSONALIZATION_EVIDENCE.jsonl").open("w") as out,(inv/"PROFILE_SOURCE_ROWS.jsonl").open() as inp:
                    for l in inp:
                        row=json.loads(l);decision=observed.get(row["id"])
                        if decision:
                            row.update(current_project_review=decision["status"],review_outputs=json.loads(decision["outputs"]),
                                       review_evidence=json.loads(decision["proof"]))
                        out.write(encode(row)+"\n")
                gaps=(inv/"SOURCE_GAPS.jsonl").read_text()
                for v in self.db.execute("select id,status,blocker,proof,action from tasks where active=1 and status in ('blocked','needs_review') order by id"):
                    gaps+=encode({**dict(v),"proof":json.loads(v["proof"])})+"\n"
                save(stage/"GAPS.jsonl",gaps)
                decisions = ["# 处理依据", "按当前输入的证据与来源版本核验。"]
                save(stage/"DECISIONS.md","\n\n".join(decisions)+"\n")
                nexts=["# 接续工作","",f"来源快照 {snap}。", ""]
                for group in ("acceptance","source_formula_review","semantic_method_integration","source_example_detail_and_mapping",
                              "seed_worked_review","question_complete_calculation","personal_observation","part_operation_binding","point_frequency"):
                    out=self.db.execute("select id,action from tasks where active=1 and stage=? and status in ('working','pending','needs_review') order by status='working' desc,id limit 3",(group,)).fetchall()
                    if out:nexts+=["## "+group,"",*["- "+r["id"]+"　"+r["action"] for r in out],""]
                save(stage/"NEXT_ACTIONS.md","\n".join(nexts)+"\n")
                report=["# 必需验收状态","",f"来源快照 `{snap}`。当前 {sum(totals.values())} 项必需任务中，已核 {totals.get('verified',0)} 项。"+
                        ("必需验收已通过。" if complete else "其余项目继续按原任务号推进。"),"",
                        f"四书已核 {coverage['verified_original_pages_math']} 个物理页、{coverage['verified_source_navigation']} 个原书节点，以及 "
                        f"{coverage['verified_unique_book_examples']} 个教材例题或练习。原书出处、操作步骤和本人证据各自保留。",""]
                if "published_exam_questions" in coverage:
                    report.extend([f"真题教师入口已发布 {coverage['published_exam_questions']} 个卷内题号、{coverage['published_exam_answer_units']} 个作答单元。"
                       f"预测卷另有 {coverage['published_mock_questions']} 题、{coverage['published_mock_answer_units']} 个单元。",""])
                if "distinct_formal_cards_with_published_reference" in coverage:
                    report.extend([f"已有 {coverage['distinct_formal_cards_with_published_reference']} 个个人题号绑定参考解，"
                              f"{coverage.get('source_nodes_with_signed_personal_operation',0)} 个原书节点能按已签的小问与运算步回到个人题。",""])
                report.extend([
                        "| 验收项 | 状态 | 当前证据 |","|---|---|---|"]
                )
                for k,v in GATES.items():
                    r=self.db.execute("select status,proof,outputs from tasks where id=?",("ACCEPT-"+k,)).fetchone()
                    proof=json.loads(r[1]);files=json.loads(r[2])
                    note=next((x for x in proof if isinstance(x,str) and x.strip()),"待按完整分母验回")
                    note=note.replace("|","／").replace("\n"," ")
                    if files:note+=" [核验记录](<"+str(files[0]["path"])+">)"
                    report.append("| "+v+" | "+r[0]+" | "+note+" |")
                report+=["","来源缺页、旧题身份和未处理内容保留各自状态。每批详见 PROJECT_STATE.json 的批次路径。"]
                save(stage/"ACCEPTANCE_REPORT.md","\n".join(report)+"\n")
                os.replace(stage,version)
        symlink(self.cold/"current-state",str(version.relative_to(self.cold)))
        for n in EXPORTS:symlink(self.cold/n,"current-state/"+n)
        save(self.hot/"PROJECT_STATE.json",state)
        return {k:state[k] for k in ("source_snapshot","required_tasks","status_counts","overall_status","is_complete")}


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--repo",type=Path,required=True);p.add_argument("--workspace",type=Path)
    cmds=p.add_subparsers(dest="action",required=True)
    for n in ("inventory","status","export"):cmds.add_parser(n)
    b=cmds.add_parser("apply");b.add_argument("receipt",type=Path)
    a=p.parse_args()
    with closing(Ledger(a.repo,a.workspace)) as ledger,ledger.lock():
        if a.action=="inventory":result=ledger.baseline()
        elif a.action=="apply":result=ledger.apply(a.receipt.resolve())
        elif a.action=="export":result=ledger.export()
        else:result=read(ledger.hot/"PROJECT_STATE.json")
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
