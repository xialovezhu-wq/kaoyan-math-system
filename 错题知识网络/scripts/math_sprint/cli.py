"""Native command surface for sprint review, paper preparation and coverage receipts."""
from __future__ import annotations

from collections import Counter
from datetime import timedelta, date
from pathlib import Path
import json
import subprocess

from .common import BASE, ENTITY, encode, read, ro, today
from . import papers
from .reader import current


def add_parser(subs):
    p=subs.add_parser("sprint",help="冲刺复盘图与逐卷备课").add_subparsers(dest="sprint_action",required=True)
    p.add_parser("build")
    p.add_parser("status")
    transfer=p.add_parser("review-plan",help="编制或读回按错点与考法组织的次日题单")
    transfer.add_argument("--part",help="只返回已选小问的公共题设与题面")
    transfer.add_argument("--date",required=True)
    transfer.add_argument("--input",help="已逐条核过原题、考法、题面与作答日期的本地材料")
    scope=transfer.add_mutually_exclusive_group()
    scope.add_argument("--topic",help="已授权按点复习时读该专题全部映射")
    scope.add_argument("--qid",help="按练习题 ID 仅读回独立作答题面")
    evidence=p.add_parser("review-evidence",help="编题时分开读原题和同版解答，按实际计算步找候选")
    evidence.add_argument("--question")
    evidence.add_argument("--part")
    evidence.add_argument("--term",action="append",default=[])
    evidence.add_argument("--view",choices=["direct"],required=True)
    p.add_parser("frequency",help="打开可排序的全考点真题考频表")
    p.add_parser("audit")
    for name in ("point","show"):
        cmd=p.add_parser(name);cmd.add_argument("--point",required=True)
        cmd.add_argument("--date",help="北京时间的原学习日期，默认今天")
        cmd.add_argument("--paper",help="限定当天已备卷，含备用卷")
        if name=="point":cmd.add_argument("--all-cases",action="store_true",help="读全部已核题步和其余错题卡索引依据")
        if name=="show":cmd.add_argument("--form",help="定位到这个知识点已登记的一种考试形式")
    prep=p.add_parser("prepare-paper")
    group=prep.add_mutually_exclusive_group(required=True)
    group.add_argument("--year",type=int);group.add_argument("--mock",type=int,choices=range(1,9))
    prep.add_argument("--group",choices=["数学一","数学二","数学三"],default="数学一")
    dates=prep.add_mutually_exclusive_group()
    dates.add_argument("--tomorrow",action="store_true");dates.add_argument("--date")
    prep.add_argument("--reserve",action="store_true",help="预备指定卷，保留当日正在学习的题单")
    item=p.add_parser("item")
    item.add_argument("--date");item.add_argument("--paper");item.add_argument("--question",required=True)
    item.add_argument("--point",help="direct 已授权时，读这个考点在本小问的具体表现、条件和出处")
    item.add_argument("--part");item.add_argument("--view",choices=("protected","after_attempt","direct"),default="protected")


def audit(root):
    atlas=current(root)
    with ro(root/BASE/"index.sqlite3") as c:
        qids=[(q,k,json.loads(raw)) for q,k,raw in c.execute("select id,kind,data from questions")]
        from collections import defaultdict
        uses=defaultdict(list)
        for q,n,p,r,s,src in c.execute("select * from uses"):
            uses[q].append({"node":n,"part":p,"relation":r,"step":s,"source":src})
        reps=Counter(r[0] for r in c.execute("select qid from examples"))
        frequency_refs=defaultdict(list)
        for node,qid,basis,source in c.execute("select * from frequency_evidence"):
            frequency_refs[node].append({"question":qid,"basis":basis,"source":source})
        from .frequency_view import frequency_index
        freq=frequency_index(root,atlas.rev)
        document={"summary":atlas.summary,
             "questions":[dict(id=q,kind=k,mappings=uses[q],represents_nodes=reps[q],parts=list(row["parts"]),
                               calculation_status=row.get("calculation_status"),source=row["source"],
                               subquestions_requiring_scope=[p for p in row["parts"] if p and not any(u["part"]==p for u in uses[q])])
                               for q,k,row in qids],
             "nodes":[dict(id=i,label=label,family=family,frequency=freq[i],frequency_evidence=frequency_refs[i],
                           representative_count=len(atlas.examples.get(i,())),
                           representative=(atlas.examples[i][0][1] if atlas.examples.get(i) else None),
                           gap=None if atlas.examples.get(i) else "暂无与此考法直接绑定的本人代表题")
                          for i,(label,family) in atlas.nodes.items()],
             "identities":[dict(r) for r in c.execute("select * from identities")],
             "source_gaps":[dict(r) for r in c.execute("select * from gaps")]}
    return document


def dispatch(root,args):
    if args.sprint_action=="review-evidence":
        from . import transfer_evidence
        return transfer_evidence.search(root,args.term,qid=args.question,part=args.part)
    if args.sprint_action=="review-plan":
        from . import transfer_plan
        if args.input:return transfer_plan.publish(root,args.input,args.date)
        return transfer_plan.lookup(root,args.date,topic=args.topic,qid=args.qid,part=args.part)
    if args.sprint_action=="build":
        from .build import build
        return build(root)
    if args.sprint_action=="status":return current(root).summary
    if args.sprint_action=="audit":return audit(root)
    if args.sprint_action=="frequency":
        ready=read(Path.home()/"Library/Application Support/KaoyanStudyDisplay/ready.json")
        link=subprocess.run([*ready["browser_argv"],"math-sprint-link"],input=encode({"node":"frequency"}),
                            capture_output=True,text=True,check=True,timeout=12)
        url=json.loads(link.stdout)["chat_url"]
        result=subprocess.run(ready["html_argv"],input=encode({"source":url}),capture_output=True,text=True,timeout=50)
        return json.loads(result.stdout)
    if args.sprint_action=="prepare-paper":
        day=(date.fromisoformat(today())+timedelta(days=1)).isoformat() if args.tomorrow else args.date or today()
        name=f"第{args.mock:02}套" if args.mock else f"{args.group}-{args.year}"
        return papers.prepare(root,name,day,activate=not args.reserve)
    if args.sprint_action=="item":return papers.lookup(root,args.date or today(),args.question,args.part,args.view,
                                                       paper=args.paper,point=args.point)
    from . import daily_points
    from .goal.focused_review import project
    from .goal.review_catalog import resolve
    day=args.date or today()
    full=getattr(args,"all_cases",False)
    payload=daily_points.cached(root,day,args.point,paper=args.paper,all_cases=full)
    if payload is None:
        atlas=current(root);point=resolve(atlas,args.point)
        owner=papers.plan_for(root,day,args.paper) if args.paper else None
        guard=papers.blocked(root,atlas,owner)
        g=project(atlas,atlas.graph(point,guard),guard,collect=full)
        from .frequency_view import frequency_index
        payload=daily_points.result(g,frequency_index(root,atlas.rev).get(point.removeprefix("booknode-")),
                                    atlas.summary["frequency_scope"],{"source":"global","date":day},full)
    if args.sprint_action=="point":return payload
    point=payload["point"]
    from .web import cli_focus
    form=getattr(args,"form",None)
    if form and not any(f["title"]==form for f in payload["point_review"]["forms"]):
        from .goal import exam_review
        atlas=current(root)
        owner=papers.plan_for(root,day,args.paper) if args.paper else None
        guard=papers.blocked(root,atlas,owner)
        opened=exam_review.open_attempts(atlas,day,args.paper)
        review=exam_review.exam_map(atlas,point,guard,opened)
        if not review or not any(f["title"]==form for f in review["forms"]):
            raise ValueError("本点没有这项已核考法")
    cli_focus(root,point,form,day=args.date,paper=args.paper)
    ready=read(Path.home()/"Library/Application Support/KaoyanStudyDisplay/ready.json")
    signed=subprocess.run([*ready["browser_argv"],"math-sprint-link"],input=encode({"node":point}),
                          capture_output=True,text=True,check=True,timeout=10)
    link=json.loads(signed.stdout)["chat_url"]
    p=subprocess.run(ready["html_argv"],input=encode({"source":link}),
                     capture_output=True,text=True,timeout=45)
    receipt={**json.loads(p.stdout),"chat_url":link}
    return {**receipt,"point":point,"label":payload["label"],"preparation":payload["preparation"]}
