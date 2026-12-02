"""Worktree- and source-owned inventory. Source registration is distinct from semantic review."""
from __future__ import annotations

from collections import Counter
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess

from ..common import BASE, LIBRARY, PERSONAL, WIKI, digest, encode, read, ro

STUDY=Path("数学一回滚复习系统")
SUBJECTS={"GS18":"高数讲义","LA9":"线代讲义","PR30":"概率论讲义","SPRINT":"高数讲义"}
GATES={
 "inventory":"四书原件、当下个人库和卷题枚举、来源哈希与逐阶段任务分母",
 "source":"四书全部页、分支、具体例题和小问的原书核读及语义审查",
 "math":"所有展示步骤的数学条件、逐行推导、答案和来源修订",
 "network":"每一考法的上下级、并列、前置、跨题和整题身份均有独立证据",
 "breadth":"五个指定专题的全部分支逐项验收及其反向定位",
 "learner":"独立、提示后、自述、参考解、缺失原答的逐题逐步核验",
 "frequency":"三卷、三个窗口、角色和状态可回溯至逐题逐步骤依据",
 "scope":"目标考试配置与官方大纲版本或有据的考试适用性未知",
 "cards":"全部节点可以实际打开且上题下解、左右同步步号和权限有效",
 "screens":"三次不同真卡点选、题/问/路线/步骤、长公式和双屏位置绘制见证",
 "paper":"整卷全部题与小问跨会话实读，未答和跨卷同题权限隔离",
 "resume":"状态原子提交、断点读取及源变更仅使受影响结论失效",
}


def lines(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():yield json.loads(line)


def sha(path):
    with path.open("rb") as stream:return hashlib.file_digest(stream,"sha256").hexdigest()


class Inventory:
    def __init__(self,root,bundle):
        self.root=root;self.bundle=bundle
        self.files={};self.tasks={};self.counts={};self.records={};self.book_hashes={}
        self.gaps=[];self.personal=[]

    def file(self,p,role):
        p=Path(p).absolute()
        if str(p) not in self.files:
            if not p.is_file():
                self.files[str(p)]={"path":str(p),"status":"unavailable","roles":[role]}
            else:
                self.files[str(p)]={"path":str(p),"status":"available","sha256":sha(p),"bytes":p.stat().st_size,"roles":[role]}
        elif role not in self.files[str(p)]["roles"]:
            self.files[str(p)]["roles"].append(role)
        return self.files[str(p)]

    def task(self,tid,stage,obj,version,refs,action,*,deps=(),automatic=None):
        if tid in self.tasks:raise ValueError("duplicate work identity: "+tid)
        self.tasks[tid]=dict(task_id=tid,stage=stage,source_id=obj,source_version=version,
                             source_refs=list(refs),dependencies=list(deps),next_action=action,
                             machine_proof=automatic)

    def books(self):
        base=self.bundle
        policy=["CODEX_START_HERE.md","GOAL_PROMPT.md","README.md","REVISION_V2.md","SOURCE_AND_SCHEMA.md","QA_REPORT.md",
                "enrichment/contracts/DETAIL_AND_DISPLAY.md","enrichment/personalization/PERSONALIZATION_POLICY.md",
                "enrichment/frequency/README_口径.md","enrichment/progress/RECOVERY_CONTRACT.md"]
        for name in policy:self.file(base/name,"本轮来源与验收合同")
        checksum_file=self.file(base/"checksums.sha256","包内校验清单")
        output=subprocess.run(["/usr/local/bin/python3","-B",str(base/"tools/corpus.py"),"verify","--checksums"],
                              cwd=base,capture_output=True,text=True,check=True)
        integrity=json.loads(output.stdout)
        if not integrity["ok"]:raise ValueError("corpus structural verification failed")
        enriched=json.loads(subprocess.check_output(["/usr/local/bin/python3","-B",str(base/"tools/verify_enrichment.py")],cwd=base))
        if enriched["status"]!="PASS":raise ValueError("enrichment structural verification failed")
        self.records["package_checks"]={"checksum_manifest":checksum_file["sha256"],"integrity":integrity,"enrichment":enriched}
        manifest=read(base/"manifest.json");books=[]
        for row in manifest["books"]:
            bid=row["book_id"];path=self.root/SUBJECTS[bid]/row["source_filename"];info=self.file(path,"原书PDF")
            pages=None
            if info["status"]=="available":
                meta=subprocess.check_output(["pdfinfo",str(path)],text=True)
                pages=int(re.search(r"(?m)^Pages:\s*(\d+)",meta)[1])
            ok=(info.get("sha256")==row["source_sha256"] and pages==row["page_count"] and info.get("bytes")==row["source_size_bytes"])
            item=dict(id=bid,path=str(path),expected_sha256=row["source_sha256"],actual_sha256=info.get("sha256"),
                      pdf_pages=pages,expected_pages=row["page_count"],verified=ok)
            books.append(item);self.book_hashes[bid]=row["source_sha256"]
            self.task("BOOK-IDENTITY-"+bid,"book_identity",bid,digest(item),[str(path),str(base/"manifest.json")],
                      "核对同版原件、字节与物理页数",automatic=item if ok else None)
        self.records["books"]=books
        sources={}
        for name,typ,key,loc in [("index/pages.jsonl","page","page_id","image_path"),("index/nodes.jsonl","node","id","card_path"),
                                 ("index/examples.jsonl","example","id","page_image_path")]:
            self.file(base/name,"四书逐项来源清单")
            for v in lines(base/name):
                identity=v[key]
                sources[identity]=(typ,digest([v,self.book_hashes[v["book_id"]]]),name,v)
                if loc in v and v[loc]:self.file(base/v[loc],"四书"+typ+"定位")
                if typ=="page":
                    for k in ("initial_text_path","rapid_text_path","layout_path","rapid_layout_path"):
                        if v.get(k):self.file(base/v[k],"该页文字或版面层")
                if typ=="node":
                    self.task("BOOK-NAV-"+identity,"book_node_navigation",identity,sources[identity][1],
                              [str(base/name)+"#"+identity],"实际读取当前节点、上下级、同级、来源页以及可用参考")
                if typ=="example":
                    kind="source_reference_resolution" if v.get("record_type") in ("internal_reference","external_reference") else "textbook_example_calculation"
                    self.task("BOOK-CALC-"+identity,kind,identity,sources[identity][1],
                              [str(base/name)+"#"+identity],"确认题目身份和完整分问，逐行复算或核清引用/非独立题身份")
        for v in lines(base/"enrichment/progress/prepared_source_tasks.jsonl"):
            typ,version,name,record=sources[v["source_id"]]
            refs=v.get("source_refs") or [name+"#"+v["source_id"]]
            self.task(v["task_id"],v["stage"],v["source_id"],version,[str(base/r) for r in refs],v["next_action"])
        for spec,category,prefix in [("enrichment/method_recipes.jsonl","book_method_recipe","RECIPE-REVIEW-"),
                                     ("enrichment/method_entries.jsonl","book_method_entry","ENTRY-REVIEW-"),
                                     ("enrichment/worked_examples.jsonl","seed_worked_review","SEED-REVIEW-")]:
            self.file(base/spec,"既有逐步材料")
            for row in lines(base/spec):
                self.task(prefix+row["id"],category,row["id"],digest(row),[str(base/spec)+"#"+row["id"]],
                          "与源页核对、检查全部动作及其适用条件，接入获准视图")
                if category=="seed_worked_review":
                    for step in row["steps"]:
                        self.task("STEP-REVIEW-"+step["step_id"],"step_math_review",step["step_id"],digest(step),
                                  [str(base/spec)+"#"+step["step_id"]],"逐行核推导、条件与原题代入",deps=[prefix+row["id"]])
        self.gaps.append({"id":"SOURCE-SPRINT-PRINT-60","kind":"printed_page_absent_in_supplied_scan","source":"SPRINT",
                          "evidence":[str(base/"index/page_map.csv")+"#PDF67–68",str(base/"QA_REPORT.md")],
                          "next_action":"沿 PDF67→68 分段映射，另版原件取得前保留来源缺页。"})
        self.counts["package"]=enriched["counts"]
        sections=[]
        for bid in SUBJECTS:
            for part in sorted((base/"books"/bid/"chapters").glob("*.md")):
                item=self.file(part,"原书分章阅读材料");key=bid+"-"+part.stem
                sections.append({"id":key,"path":str(part),"sha256":item["sha256"]})
                self.task("CHAPTER-REVIEW-"+key,"chapter_reconciliation",key,
                          digest([item["sha256"],self.book_hashes[bid]]),[str(part)],"核该分节的全部页、方法、例题、分问及书内标签账")
        self.records["book_sections"]=sections;self.counts["book_reading_sections"]=len(sections)
        cache=self.root/BASE/"goal/book-library.sqlite3"
        if cache.is_file():
            with ro(cache) as c:
                grouped={}
                for wid,ex,pid,origin,raw in c.execute("select id,example,personal,origin,data from worked where scope='locally_authored_with_batch_proof'"):
                    v=json.loads(raw);owner=(ex if ex.startswith("ADDED-PRINT-") else "BOOK-CALC-"+ex) if ex else "CALC-REVIEW-"+pid
                    grouped[wid]=[s["step_id"] for s in v["steps"]]
                    for step in v["steps"]:
                        sid=step["step_id"];self.task("ADDED-STEP-"+sid,"step_math_review",sid,digest(step),
                              [origin+"#"+sid],"逐行核本书例或真实题的输入、代入、条件、输出",deps=[owner])
                self.records["local_reference_step_owners"]=grouped
                self.counts["locally_authored_routes"]=len(grouped)
                self.counts["locally_authored_steps"]=sum(map(len,grouped.values()))
                supplemental=[]
                for key,body in c.execute("select id,data from documents where kind='book_example' and id like 'ADDED-PRINT-%' order by id"):
                    r=json.loads(body);w=c.execute("select data,origin from worked where example=? order by rowid desc limit 1",(key,)).fetchone()
                    if not w:continue
                    ref=str(Path(w[1]).parent/"printed-illustrations.jsonl")
                    self.task(key,"supplementary_source_illustration",key,digest([r,json.loads(w[0])]),
                              [ref+"#"+key],"核印刷例示及补算",deps=["METHOD-INTEGRATE-"+r["parent_id"]])
                    supplemental.append({"id":key,"parent":r["parent_id"],"pages":[r["pdf_page_start"],r["pdf_page_end"]],"source":ref})
                self.records["additional_printed_illustrations"]=supplemental
        from .syllabus import for_node,material,reviewed_count
        data,decisions,_=material()
        scope_edition=base.parent/"batches/scope-official-original-r2"
        if (scope_edition/"edition-readback.json").is_file():
            self.file(scope_edition/"source.json","2027考试大纲书影与版次")
            self.file(Path(__file__).with_name("exam-outline-2027.json"),"三卷官方范围及具体页码")
            self.file(Path(__file__).with_name("exam-outline-node-decisions.json"),"细点大纲判定")
            decided=0
            for key,(typ,version,file,n) in sources.items():
                if typ!="node":continue
                fact=for_node(n,root=self.root)
                if key in decisions or fact.get("review_source"):decided+=1
                row={"id":key,"book_source_sha256":n.get("source_sha256") or self.book_hashes[n["book_id"]],
                     "book_page_range":[n["pdf_page_start"],n["pdf_page_end"]],"book_annotation":n.get("source_scope_tag"),
                     "edition":fact["edition"],"detail":fact["detail"],"volumes":fact["volumes"]}
                self.task("ADDED-SCOPE-2027-"+key,"fine_exam_syllabus_scope",key,digest([row,data["pdf_sha256"]]),
                          [fact.get("review_source") or str(scope_edition/"book-scope-readbacks.jsonl")+"#"+key,str(scope_edition/"source.json")],
                          "核本考法与三卷官方条款的关系",deps=["BOOK-NAV-"+key])
            self.counts["current_syllabus"]={"edition":2027,"target":"数学一","inferred_year":True,"sha256":data["pdf_sha256"],
                                           "topic_sections":len(data["sections"]),"original_decisions":len(decisions),
                                           "individually_decided":decided,"local_reviewed_decisions":reviewed_count(self.root)}

    def local(self):
        root=self.root;index=root/BASE/"index.sqlite3"
        from ..corpus import paper_sources
        exams,_,_=paper_sources(root)
        official_files={p.name.split("_",1)[0]:p for p in (root/WIKI/"错题卡").glob("*-*_*.md")
                        if re.fullmatch(r"(GS|LA|PR)-\d+",p.name.split("_",1)[0])}
        mocks={}
        for p in sorted((root/"套卷数据库").glob("第*套/student.json")):
            self.file(p,"套卷学生题面")
            mocks.update({q["question_id"]:q for q in read(p)["questions"]})
        for f,role in [(root/LIBRARY/"papers.sqlite3","真题主库"),(root/LIBRARY/"2026-supplement/records.json","补充卷"),
                       (root/LIBRARY/"verified-year-coverage.json","卷别年份核验"),
                       (root/PERSONAL/"index.sqlite3","个人知识点索引"),(root/PERSONAL/"按点调用/profiles.sqlite3","原生按点投影"),
                       (root/LIBRARY/".teacher/wording.sqlite3","题干表述与已核旧绑定"),
                       (root/PERSONAL/"做题方法/catalog.json","方法注册表"),(root/PERSONAL/"做题方法/bindings.json","原方法绑定")]:
            self.file(f,role)
        expected={"exam":set(exams),"wrong":set(official_files),"mock":set(mocks)}
        parts=Counter();question_count=Counter();images=Counter();sols=Counter();years={};card_versions={}
        file_by_q={};registered_steps=0
        with ro(index) as db:
            db.execute("begin")
            desc={k:v for k,v in db.execute("select key,value from meta")}
            self.records["atlas_revision"]=int(desc["revision"])
            for kind,ids in expected.items():
                got={v[0] for v in db.execute("select id from questions where kind=?",(kind,))}
                if got!=ids:raise ValueError("live inventory and derived projection differ for "+kind+"; refresh the derived projection then retry")
            for q,k,paper,ordinal,data in db.execute("select * from questions"):
                d=json.loads(data);question_count[k]+=1
                source=root/d["source"];sr=self.file(source,"正式错题卡" if k=="wrong" else "卷内原题")
                if k=="exam":
                    primary=exams[q];teacher=primary["teacher"]
                    digest_primary=digest(primary)
                    for field in ("reference_path","answers_image","analysis_image"):
                        if teacher.get(field):self.file(root/LIBRARY/teacher[field],"真题解析或原图")
                    years.setdefault(d["group"],Counter())[str(d["year"])]+=1
                elif k=="wrong":
                    digest_primary=sr.get("sha256")
                    if d["sha"]!=digest_primary:raise ValueError("formal source changed: "+q)
                    card_versions[q]=digest_primary
                else:digest_primary=digest(mocks[q])
                refs=[str(source)]
                for role in ("images","solution_images"):
                    for v in d.get(role,[]):
                        asset=self.file(root/v["path"],role)
                        if asset.get("sha256")!=v["sha"]:raise ValueError("registered image changed: "+v["path"])
                        images[(k,role)]+=1
                file_by_q[q]={"kind":k,"source":str(source),"source_sha256":sr.get("sha256"),"row_sha256":digest_primary,
                              "paper":paper,"ordinal":ordinal,"printed_part_candidates":list(d["parts"]),
                              "statement_status":d.get("quality"),"held":d.get("held",False),
                              "images":d.get("images",[]),"solution_images":d.get("solution_images",[])}
                self.task("QUESTION-REVIEW-"+q,"question_source_scope",q,digest_primary,refs,"核原题完整条件、选项/图像及全部分问身份")
                self.task("CALC-REVIEW-"+q,"question_complete_calculation",q,digest([digest_primary,d.get("solution"),d.get("worked")]),
                          refs,"逐行检查本题实际推导、全部分支、答案与来源",deps=["QUESTION-REVIEW-"+q])
                if k=="wrong":
                    self.task("CARD-PERSONAL-"+q,"personal_card_review",q,digest_primary,refs,
                              "绑定本人真实起手、提示先后、后续进步或确证缺失")
                    if d.get("held") or not(d["statement"] or d["images"]):
                        self.gaps.append({"id":"SOURCE-"+q,"kind":"existing_formal_source_or_identity_hold","source":q,
                                          "evidence":refs,"next_action":"按正式卡既有身份/题面缺口回查原件；核定前不新增作答或无条件解。"})
                for part,text in d["parts"].items():
                    parts[k]+=1;key=q+"#"+(part or "whole_question")
                    self.task("PART-REVIEW-"+key,"part_operation_binding",key,digest([text,digest_primary]),refs,
                              "核题面触发、直接考查、实际方法步骤、条件和书页",deps=["QUESTION-REVIEW-"+q])
                sols[k]+=int(bool(d.get("solution") or d.get("solution_images")))
                for name,lesson in (d.get("worked") or {}).items():
                    for i,pair in enumerate(lesson.get("rows",[]),1):
                        sid=q+"#"+(name or "whole_question")+"#"+str(i)
                        self.task("STEP-REVIEW-"+sid,"step_math_review",sid,digest([d.get("sha"),pair]),refs,"逐行核输入、实际代入、计算、条件、结论")
                        registered_steps+=1
            by_node={}
            for table,sql in [("edges","select parent,child,relation,ref,evidence from edges order by parent,child,relation,ref"),
                              ("examples","select node,qid,part,priority,step,source from examples order by node,qid,part"),
                              ("freq","select * from frequency_evidence order by node,qid")]:
                for values in db.execute(sql):
                    vals=tuple(values);by_node.setdefault(vals[0],{}).setdefault(table,[]).append(vals[1:])
                    if table=="edges":by_node.setdefault(vals[1],{}).setdefault("inverse",[]).append((vals[0],*vals[2:]))
            for n,raw in db.execute("select node,data from frequency"):
                by_node.setdefault(n,{})["published_frequency"]=digest(json.loads(raw))
            for n,q,raw in db.execute("select node,qid,data from frequency_steps order by node,qid"):
                by_node.setdefault(n,{}).setdefault("step_evidence",[]).append((q,digest(json.loads(raw))))
            scope=digest(sorted((q,v["row_sha256"]) for q,v in file_by_q.items() if v["kind"]=="exam"))
            card_editions={};source_views={}
            exam_refs=root/BASE/"goal/exam-work.sqlite3"
            if exam_refs.is_file():
                with ro(exam_refs) as exam_display:
                    if exam_display.execute("select 1 from sqlite_master where name='operation_sources'").fetchone():
                        reviewed=exam_display.execute("select s.qid,s.part,s.step,s.step_version,s.data from operation_sources s "
                            "join active a on (a.qid,a.part,a.version)=(s.qid,s.part,s.edition) order by 1,2,3")
                        self.records["paper_operation_sources"]=digest([tuple(r) for r in reviewed])
                        topic_rows=exam_display.execute("select qid,source_version,data from reviewed_topic_sources order by 1,2")
                        self.records["paper_topic_sources"]=digest([tuple(r) for r in topic_rows])
                    if exam_display.execute("select 1 from sqlite_master where name='archived_review_parts'").fetchone():
                        for q,p,article,proof,edition in exam_display.execute(
                            "select h.qid,h.part,h.source_version,h.source_sha,a.version from archived_review_parts h "
                            "join active a on a.qid=h.qid and a.part=h.part order by h.qid,h.part"):
                            card_editions.setdefault(q,[]).append(["archived_map_review",p,article,proof,edition])
            shelf=root/BASE/"goal/book-library.sqlite3"
            if shelf.is_file():
                with ro(shelf) as books:
                    tables={x[0] for x in books.execute("select name from sqlite_master where type='table'")}
                    if "approved_nodes" in tables:
                        source_views.update((n,[v]) for n,v in books.execute("select id,version from approved_nodes"))
                    if "legacy_term_origins" in tables:
                        for n,v in books.execute("select node,version from legacy_term_origins order by node"):
                            source_views.setdefault(n,[]).append(["original_term_record",v])
                    if "personal_binding" in tables:
                        for q,p,w,v,raw in books.execute("select b.qid,b.part,w.id,w.version,w.data from personal_binding b join worked w on w.id=b.worked order by b.rowid"):
                            card_editions.setdefault(q,[]).append([p,w,v])
                            for n in json.loads(raw).get("source_node_ids",[]):
                                source_views.setdefault(n,[]).append([q,p,w,v])
                    if "method_personal" in tables:
                        for n,q,p,v in books.execute("select node,qid,part,version from method_personal order by node,qid,part"):
                            source_views.setdefault(n,[]).append([q,p,v])
                    if "personal_step_map" in tables:
                        for n,q,p,w,s,v in books.execute("select node,qid,part,worked,step,version from personal_step_map order by 1,2,3,4,5"):
                            source_views.setdefault(n,[]).append([q,p,w,s,v])
            from .book_guides import FILE as guides_file
            for guide,rev in read(guides_file).items():
                for step,names in rev["step_sources"].items():
                    for n in names:
                        source_views.setdefault(n,[]).append([guide,step,rev["source_version"],rev.get("step_revisions",{}).get(step),
                                                              rev.get("conditions"),rev.get("errors")])
            from .face_cases import FILE as case_file
            for item in read(case_file):
                for n in (item["source_node"],item["local_node"]):
                    source_views.setdefault(n,[]).append(["local_case",digest(item)])
            concepts_db=root/BASE/"goal/native-concepts.sqlite3"
            if concepts_db.is_file():
                with ro(concepts_db) as concepts:
                    for p,v in concepts.execute("select point,edition from active order by point"):
                        source_views.setdefault(p,[]).append(["native_concept",v])
                    for p,v,n,s in concepts.execute("select l.point,l.edition,l.node,l.step from links l join active a using(point,edition) order by 1,3,4"):
                        source_views.setdefault(n,[]).append(["native_concept",p,v,s])
            atlas_tables={r[0] for r in db.execute("select name from sqlite_master where type='table'")}
            if "native_method_details" in atlas_tables:
                for n,data in db.execute("select id,data from native_method_details order by id"):
                    source_views.setdefault(n,[]).append(["registered_method",digest(json.loads(data))])
            if "native_method_operations" in atlas_tables:
                for n,data in db.execute("select node,data from native_method_operations order by node,qid,part,step"):
                    source_views.setdefault(n,[]).append(["registered_operation",digest(json.loads(data))])
            for n,label,typ in db.execute("select * from nodes"):
                basis=by_node.get(n,{})
                examples=basis.get("examples",[])
                visible_sources=[(row[0],file_by_q.get(row[0],{}).get("row_sha256"),card_editions.get(row[0])) for row in examples]
                version=digest([n,label,typ,basis.get("edges"),basis.get("inverse"),examples,visible_sources,source_views.get(n)])
                self.task("NODE-USABILITY-"+n,"node_usability",n,version,[str(index)+"#nodes/"+n],"核可用图、题卡或真实缺口、证明来源与阅读视图")
                self.task("FREQUENCY-REVIEW-"+n,"point_frequency",n,
                          digest([n,scope,basis.get("freq"),basis.get("edges"),basis.get("published_frequency"),basis.get("step_evidence")]),
                          [str(index)+"#frequency/"+n,str(index)+"#frequency_steps/"+n],"逐题核两类角色和并集、分母、范围与覆盖状态")
        self.records["questions"]=file_by_q
        exam_shelf=root/BASE/"goal"/"exam-work.sqlite3"
        if exam_shelf.is_file():
            with ro(exam_shelf) as editions:
                editions.execute("begin")
                for q,p,ver,raw,origin in editions.execute("select qid,part,version,content,origin from editions join active using(qid,part,version)"):
                    if q not in file_by_q:continue
                    data=json.loads(raw)
                    for step in data["steps"]:
                        sid=step["step_id"];prefix="MOCK-STEP-" if file_by_q[q]["kind"]=="mock" else "EXAM-STEP-"
                        tid=prefix+q+"#"+(p or "whole_question")+"#"+sid
                        self.task(tid,"step_math_review",sid,digest([q,p,step,data["source_question_version"]]),[origin+"#"+sid],
                                  "核该卷本问的每一步、条件、公式与原题版本",deps=["CALC-REVIEW-"+q])
            self.counts["published_exam_step_tasks"]=sum(k.startswith("EXAM-STEP-") for k in self.tasks)
            self.counts["published_mock_step_tasks"]=sum(k.startswith("MOCK-STEP-") for k in self.tasks)
        self.counts.update(questions=dict(question_count),identified_units=dict(parts),existing_worked_steps=registered_steps,
                           bound_question_images={k+"/"+r:n for (k,r),n in images.items()},source_solution_material=dict(sols),
                           years={g:dict(sorted(n.items())) for g,n in years.items()})
        with ro(root/PERSONAL/"index.sqlite3") as db:
            db.execute("begin")
            points=list(db.execute("select key,label,payload from concepts"))
            for key,label,raw in points:
                self.task("POINT-NET-"+key,"native_concept_semantics",key,digest(json.loads(raw)),
                          [str(root/PERSONAL/"index.sqlite3")+"#concepts/"+key],"确认目标、题形、上下级、同面、跨书和适用范围")
            self.counts["native_concepts"]=len(points)
        meth=read(root/PERSONAL/"做题方法/catalog.json")
        for x in meth["methods"]:
            key=x["method_id"];self.task("METHOD-REVIEW-"+key,"native_method_semantics",key,digest(x),
                [str(root/PERSONAL/"做题方法/catalog.json")+"#"+key],"核方法细度、失败条件与书中原位置")
        self.counts["registered_methods"]=len(meth["methods"])
        self.history(card_versions)

    def history(self,card_versions):
        root=self.root;profiles=root/PERSONAL/"按点调用/profiles.sqlite3"
        with ro(profiles) as db:
            db.execute("begin")
            for key,raw in db.execute("select key,payload from points"):
                d=json.loads(raw)
                self.task("PROFILE-REVIEW-"+key,"personal_profile",key,digest(d),[str(profiles)+"#points/"+key],
                          "核该点有效观测、正确前缀和迁移限制，疑义回原话")
            for key,raw in db.execute("select sha,payload from marks"):
                d=json.loads(raw);mid=d["mark_sha256"]
                self.task("OBS-REVIEW-"+mid,"personal_observation",mid,digest(d),[str(profiles)+"#marks/"+key],
                          "核说话人、学习日期、提示次序与最小可证操作")
                self.personal.append({"id":mid,"source_id":d.get("source_event"),"source_ref":str(profiles)+"#marks/"+key,
                    "record_sha256":digest(d),"question":d.get("question"),"point":d.get("concept_key"),"study_date":d.get("study_date"),
                    "outcome_recorded":d.get("outcome"),"attribution":d.get("attribution"),"role":"原生正式观测",
                    "user_sequences":d.get("user_sequences"),"hint_sequences":d.get("hint_sequences"),
                    "statement":d.get("detail"),"raw_source_refs":d.get("source_refs"),"current_project_review":"pending"})
        ledger=root/STUDY/"快速入库事件.jsonl";self.file(ledger,"原生事件账本")
        episode_file=root/BASE/"goal/source-episodes.json"
        reported={};current_resolutions={}
        if episode_file.is_file():
            from .source_episodes import resolutions
            self.file(episode_file,"按本人原话与提示顺序核实的快存学习记录")
            current_resolutions=resolutions(root)
            episodes=read(episode_file)["facts"]
            for fact in episodes:
                for capture in fact["captures"]:
                    reported.setdefault(capture["id"],[]).append(fact["id"])
                self.personal.append({"id":fact["id"],"question":fact["case"],"study_date":fact["study_date"],
                    "source_stage":"capture","operation_nodes":[x["id"] for x in fact["source_nodes"]],
                    "hint_status":fact["hint_status"],"preceding_explanation":fact["preceding_explanation"],
                    "user_quote":fact["quote"],"reviewer_assessment":fact["assessment"],"raw_source_refs":fact["captures"]})
            self.counts["source_stage_observations"]=len(episodes)
            self.counts["source_stage_capture_episodes"]=len(reported)
        events=Counter();captures={}
        for i,d in enumerate(lines(ledger),1):
            event=d["event_id"];kind=d["event_type"];events[kind]+=1
            if kind!="capture":continue
            ref=d.get("conversation_package") or d.get("source_bundle") or {}
            captures[event]={"line":i,"record_sha256":digest(d),"target":d.get("target"),"package_id":ref.get("package_id"),
                             "manifest_path":ref.get("manifest_path"),"conversation_sha256":ref.get("conversation_sha256"),
                             "study_date":d.get("study_date"),"thread_ref":d.get("thread_ref")}
            resolution=current_resolutions.get(event) if event in reported else None
            if event in reported and not resolution:
                self.gaps.append({"id":"FORMAL-INTAKE-"+event,"kind":"source_stage_only","source":event,
                                  "evidence":reported[event],"next_action":"本人原话已按快存范围核实，正式身份和评分沿原生入库结果更新。"})
            self.task("CAPTURE-REVIEW-"+event,"capture_history",event,digest([d,resolution]) if resolution else digest(d),[str(ledger)+"#L"+str(i)],
                      "核该次学习归属、原话原件与其正式裁决；需要时读取完整对话")
        archives=root/STUDY/"原始会话归档回执.jsonl";self.file(archives,"原始会话档案位置")
        archive_rows=list(lines(archives))
        self.records["captures"]=captures
        self.records["archive_locators"]=[{k:v for k,v in r.items() if k in ("receipt_id","raw_archive_relpath","archive_status",
            "conversation_complete","package_id","canonical_package","formal_ids","archive_tree_sha256","source_bundle_sha256")} for r in archive_rows]
        units=root/STUDY/"复习单元.json";self.file(units,"复习单元账本")
        for v in read(units):
            uid=v["复习单元ID"];self.task("UNIT-REVIEW-"+uid,"personal_review_unit",uid,digest(v),[str(units)+"#"+uid],
                       "核这条原生学习单元的时间、题目和表现适用范围")
        log=root/STUDY/"复习记录.jsonl";self.file(log,"复习事件")
        idx=Counter()
        for i,v in enumerate(lines(log),1):
            h=digest(v);idx[h]+=1;key=h+"."+str(idx[h])
            self.task("REVIEW-EVENT-"+key,"personal_review_event",key,h,[str(log)+"#L"+str(i)],"核原学习日及该次复做事实")
        self.counts.update(native_marks=len(self.personal),capture_events=len(captures),events_by_type=dict(events),
                           raw_archive_receipts=len(archive_rows),review_units=len(read(units)),review_events=sum(idx.values()))

    def scan(self):
        self.books();self.local()
        from .calculation_detail import FILE
        details=self.root/BASE/"goal"/FILE
        if details.is_file():
            for sid,row in read(details)["steps"].items():
                self.task("DISPLAY-CALC-"+sid,"rendered_calculation_expansion",sid,digest(row),
                          [str(details)+"#steps/"+sid,row["source"]["path"]+"#"+sid],
                          "核对原题与旧步骤，重算新增运算，并在获准版题卡读回。")
        required={
          "inventory":set(), "source":{"source_formula_review","semantic_method_integration","textbook_example_calculation"},
          "math":{"question_complete_calculation","textbook_example_calculation","step_math_review","rendered_calculation_expansion"},
          "network":{"part_operation_binding","native_concept_semantics","semantic_method_integration"},
          "breadth":{"semantic_method_integration","book_method_recipe"},"learner":{"personal_observation","personal_card_review","capture_history"},
          "frequency":{"point_frequency","part_operation_binding"},"scope":{"fine_exam_syllabus_scope"},
          "cards":{"node_usability","book_node_navigation"},"screens":{"node_usability"},"paper":{"part_operation_binding"},
          "resume":set()}
        base={k:(v["stage"],v["source_version"]) for k,v in self.tasks.items()}
        policy=self.file(self.bundle/"GOAL_PROMPT.md","验收合同")["sha256"]
        for gate,title in GATES.items():
            relevant=sorted((i,v) for i,(stage,v) in base.items() if not required[gate] or stage in required[gate])
            if gate in ("resume","screens"):
                scripts=Path(__file__).resolve().parents[1]
                owners=([scripts/"goal/ledger.py",scripts/"goal/recovery.py",scripts/"goal/batch_queue.py"] if gate=="resume"
                        else [scripts/"web.py",scripts/"goal/cards.py",*sorted((scripts/"assets").glob("*"))])
                relevant=[(p.name,sha(p)) for p in owners if p.is_file()]
                if gate=="screens":
                    ready=Path.home()/"Library/Application Support/KaoyanStudyDisplay/ready.json"
                    if ready.is_file():
                        view=read(ready);relevant.append(("published_display_release",view.get("release")))
            if gate in ("math","cards","paper","screens","resume") and "paper_operation_sources" in self.records:
                relevant.append(("paper_operation_sources",self.records["paper_operation_sources"]))
            if gate=="paper" and "paper_topic_sources" in self.records:
                relevant.append(("paper_topic_sources",self.records["paper_topic_sources"]))
            if gate=="paper":
                scripts=Path(__file__).resolve().parents[1]
                relevant.extend((p.name,sha(p)) for p in (scripts/"papers.py",scripts/"goal/paper_revision.py",
                                scripts/"goal/exam_work.py",scripts.parent/"math_prestudy_scope.py"))
            if gate in ("math","screens","cards"):
                from .typesetting import SOURCE
                relevant.extend((p.name,sha(p)) for p in (SOURCE,SOURCE.with_name("typesetting.py"),
                                SOURCE.with_name("calculation_detail.py")))
            self.task("ACCEPT-"+gate,"acceptance",gate,digest([policy,relevant]),
                      [str(self.bundle/"GOAL_PROMPT.md")],title)
        return self
