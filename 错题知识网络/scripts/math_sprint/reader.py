"""Serving reads only precompiled material. Browser requests can select eligible review cards."""
from __future__ import annotations

from collections import defaultdict, deque
from functools import lru_cache
import json
import re
import gzip
import os
import tempfile
from .common import BASE, ENTITY, digest, markup_lines, norm, part_no, ro
from pathlib import Path

HIERARCHY={"下级专题","所属专题","同一考点","同面考法","具体考法","函数形式","几何量","原册上级","原册题卡","应用场景"}
FACES={"同面考法","函数形式","几何量","具体考法"}


class Atlas:
    def __init__(self, root, revision):
        self.root=root; self.rev=revision
        self.graph_version=digest(Path(__file__).read_bytes())[:16]
        with ro(root/BASE/"index.sqlite3") as db:
            self.nodes={i:(label,kind) for i,label,kind in db.execute("select * from nodes")}
            method_versions=(dict(db.execute("select id,json_extract(data,'$.version') from native_method_details"))
                if db.execute("select 1 from sqlite_master where name='native_method_details'").fetchone() else {})
            self.registered_methods=set(method_versions)
            self.alias=defaultdict(list)
            for n,i in db.execute("select name,id from aliases"):self.alias[n].append(i)
            self.forward=defaultdict(dict); self.back=defaultdict(dict)
            from .goal.native_method_links import registered_conclusion_links
            from itertools import chain
            for a,b,k,ref,why in chain(db.execute("select * from edges"),registered_conclusion_links(root,self.nodes,method_versions)):
                edges=self.forward[a].setdefault((b,k),[])
                edges.append((ref,why))
                self.back[b][(a,k)]=edges
            self.examples=defaultdict(list); self.question_meta={}
            for q,kind,exams,person,statement,images,sol,solimg,year,grp,held,calc in db.execute(
                "select id,kind,json_extract(data,'$.exam_ids'),json_extract(data,'$.personal'),"
                "length(json_extract(data,'$.statement')),json_array_length(data,'$.images'),"
                "length(json_extract(data,'$.solution')),json_array_length(data,'$.solution_images'),"
                "json_extract(data,'$.year'),json_extract(data,'$.group'),json_extract(data,'$.held'),json_extract(data,'$.calculation_status') from questions"):
                self.question_meta[q]=(json.loads(exams) if exams else [], bool(person), year,grp,calc)
                if kind=="wrong" and (held or not (statement or images)):
                    self.question_meta[q]=None
            for node,q,part,rank,step,src in db.execute("select * from examples"):
                meta=self.question_meta.get(q)
                if meta is None:continue
                exams,personal,year,grp,calc=meta
                incomplete=calc in ("原解含待补步骤","原件缺详细演算")
                self.examples[node].append(((-int(bool(exams or year)),incomplete,-rank,-int(personal),q,part),q,part,step,src))
            for node in self.examples:self.examples[node].sort()
            self.ids=defaultdict(set);self.shared=defaultdict(set)
            for a,b,kind in db.execute("select a,b,kind from identities"):
                dest=self.ids if kind=="same_question" else self.shared
                dest[a].add(b);dest[b].add(a)
            self.summary=json.loads(db.execute("select value from meta where key='summary'").fetchone()[0])

    def resolve(self,name):
        if name.startswith("formula-topic-"):
            from .goal.formula_graph import index
            if name not in index(self.root)[1]:raise KeyError(name)
            return name
        if name.startswith("booknode-"):
            from .goal.book_graph import catalog
            from .goal.source_bindings import book_epoch
            if name[9:] not in catalog(self.root,book_epoch(self.root))[0]:raise KeyError(name)
            return name
        if name in self.nodes:return name
        options=self.alias.get(norm(name),[])
        if not options:
            from .goal.book_graph import ENTRYPOINTS
            from .goal.book_library import DB,home
            if name in ENTRYPOINTS and (home(self.root)/DB).is_file():return "booknode-"+ENTRYPOINTS[name]
            raise KeyError("没有该知识点："+name)
        def weight(k):
            return (0 if k.startswith("MATH-CONCEPT") else 1 if self.nodes[k][0]==name else 2,
                    -sum(t in FACES for _,t in self.forward.get(k,{})),k)
        return min(options,key=weight)

    def search(self,value):
        token=norm(value)
        if not token:return []
        hits={i for a,ids in self.alias.items() if token in a for i in ids}
        return [dict(id=k,label=self.nodes[k][0],kind=self.nodes[k][1]) for k in sorted(
            hits,key=lambda k:(norm(self.nodes[k][0])!=token,len(self.nodes[k][0]),k))[:40]]

    def protected_ids(self,qids):
        if not qids:return set()
        from .goal.source_identity import relations
        from .goal.source_bindings import book_epoch
        shelf=getattr(self,"root",None)
        exact,partial=relations(shelf,book_epoch(shelf)) if shelf else ({},{})
        def whole(ids):
            found=set(ids); queue=list(ids)
            while queue:
                current=queue.pop()
                for other in (*self.ids.get(current,()),*exact.get(current,())):
                    if other not in found:found.add(other);queue.append(other)
            return found
        base=whole(qids)
        return whole(base|{n for q in base for n in (*self.shared.get(q,()),*partial.get(q,()))})

    def choice(self,node,blocked):
        from .goal.face_cases import current_case
        exact=current_case(self,node,blocked)
        if exact:return (0,exact["qid"],exact["part"],exact["why"],exact["source_node"])
        if node.startswith("booknode-"):
            from .goal.book_graph import pick
            matched=pick(self,node[9:],blocked)
            return ((),matched[0],matched[1],matched[2],"原书与本题核对") if matched else None
        from .common import part_no
        for rank,qid,part,step,source in self.examples.get(node,()):
            if qid in blocked:continue
            if part:
                known=self.question(qid)["parts"]
                if part not in known:
                    part=part_no(part)
                    if not part or part not in known:continue
            return rank,qid,part,step,source
        return None

    def graph(self,name,blocked=frozenset(),*,prepare=False):
        root=self.resolve(name)
        from .goal import formula_graph
        if root.startswith(formula_graph.PREFIX):
            return formula_graph.graph(self,root,blocked)
        if root.split("-",1)[0] in ("GS18","LA9","PR30","SPRINT"):
            from .goal.book_graph import catalog
            from .goal.source_bindings import book_epoch
            epoch=book_epoch(self.root)
            if epoch and root in catalog(self.root,epoch)[0]:root="booknode-"+root
        if root.startswith("booknode-"):
            from .goal.book_graph import graph as book_graph
            return book_graph(self,root[9:],blocked)
        path=self.root/BASE/"maps"/str(self.rev)/self.graph_version/(digest([root,sorted(blocked)])+".json.gz")
        from .goal.book_graph import attach_to_map
        cached=path.is_file()
        if cached:
            with gzip.open(path,"rt",encoding="utf-8") as f:g=json.load(f)
        else:g=self._graph(root,blocked)
        if prepare and not cached:
            path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
                tmp=f.name
                try:
                    with gzip.GzipFile(fileobj=f,mode="wb",compresslevel=2,mtime=0) as out:
                        out.write(json.dumps(g,ensure_ascii=False,separators=(",",":")).encode())
                    f.flush();os.fsync(f.fileno());os.replace(tmp,path)
                finally:
                    if os.path.exists(tmp):os.unlink(tmp)
        g=attach_to_map(self,g,blocked)
        if root.startswith("FCE-"):return formula_graph.graph(self,root,blocked,g)
        return g

    def _graph(self,name,blocked):
        from .frequency_view import frequency_index
        freq=frequency_index(self.root,self.rev)
        root=self.resolve(name)
        parents={a for a,k in self.back.get(root,{}) if k in HIERARCHY}
        core={root,*parents}; queue=list(core)
        while queue:
            cur=queue.pop()
            for child,k in self.forward.get(cur,{}):
                if k in HIERARCHY and child not in core:
                    core.add(child);queue.append(child)
        selected=set(core)
        for k in core:
            selected.update(n for n,t in self.forward.get(k,{}) if t not in HIERARCHY)
        # Incoming applications of the focal method show every context in which it is used.
        selected.update(n for n,_ in self.back.get(root,{}))
        queue=list(core); seen=set(core)
        while queue:
            n=queue.pop()
            for a,k in self.back.get(n,{}):
                if k in HIERARCHY and a not in seen:
                    seen.add(a);selected.add(a);queue.append(a)
        lines=[];adj=defaultdict(list)
        for a in sorted(selected):
            for (b,k),refs in self.forward.get(a,{}).items():
                if b not in selected or not any(ref not in blocked for ref,_ in refs):continue
                lines.append([a,b,k]);adj[a].append((b,k));adj[b].append((a,k))
        def priority(x):
            n,k=x
            return (0 if k=="具体考法" else 1 if k in FACES else 2 if k in HIERARCHY else 3,
                    self.nodes[n][0],n)
        layer={root:0}; order=[root]; queue=deque([root])
        while queue:
            a=queue.popleft()
            for b,k in sorted(adj[a],key=priority):
                if b in layer:continue
                layer[b]=layer[a]+(-1 if a==root and (b in parents or k=="所属专题") else -1 if layer[a]<0 else 1)
                queue.append(b);order.append(b)
        order.extend(sorted(selected-set(order)));levels=defaultdict(int);cards=[]
        for k in order:
            depth=layer.get(k,1)
            pos=levels[depth];levels[depth]+=1
            y=(pos+1)//2*(1 if pos%2 else -1)
            pick=self.choice(k,blocked)
            from .frequency_view import five
            f=freq[k]; counts=five(f)
            grade=f["ten"]["groups"][0][3]
            cards.append(dict(id=k,label=self.nodes[k][0],kind=self.nodes[k][1],depth=depth,slot=y,registered_method=k in self.registered_methods,
                              frequency=counts,grade=grade,qid=pick[1] if pick else None,part=pick[2] if pick else ""))
        return dict(root=root,nodes=cards,edges=lines,revision=self.rev)

    @lru_cache(maxsize=512)
    def question(self,qid):
        with ro(self.root/BASE/"index.sqlite3") as db:
            row=db.execute("select data from questions where id=?",(qid,)).fetchone()
        if not row:raise KeyError("原题未登记")
        return json.loads(row[0])

    def detail(self,node,blocked,expected=None,route=None):
        if node.startswith("transfer."):
            from .transfer_plan import question_card
            return question_card(self.root,node,expected,route)
        if node.startswith("attemptpaper."):
            from .goal.focused_review import paper_detail
            return paper_detail(self,node,blocked,expected,route)
        if node.startswith("attemptcase."):
            from .goal.focused_review import personal_detail
            return personal_detail(self,node,blocked,expected,route)
        from .goal import face_cases
        exact=face_cases.current_case(self,node,blocked)
        if exact:return face_cases.detail(self,exact,blocked,expected,route)
        if node.startswith("bookcase:"):
            from .goal.reference_steps import exam_detail
            return exam_detail(self,node,blocked,expected,route)
        if node.startswith("nativeuse:"):
            from .goal.native_method_links import method_detail
            return method_detail(self,node,blocked,expected,route)
        if node.startswith("booknode-"):
            from .goal.book_graph import detail as book_detail
            return book_detail(self,node[9:],blocked,expected,route)
        if node.startswith("bookref-"):
            from .goal import book_web
            return book_web.detail(self.root,self,node,blocked,expected,route)
        choice=self.choice(node,blocked)
        if not choice:raise KeyError("该考法暂缺可展示的已做代表题")
        _,qid,part,step,source=choice
        if expected and qid!=expected:raise ValueError("代表题已更新，请刷新地图")
        return self.question_detail(node,self.nodes[node][0],qid,part,step,source,blocked,route)

    def question_detail(self,node,label,qid,part,step,source,blocked,route=None):
        if qid in blocked:raise PermissionError("当前练习范围内，本题的参考解尚未开放。")
        d=self.question(qid)
        if d.get("held"):raise KeyError("题面身份待核")
        lessons=d.get("worked",{})
        lesson=lessons.get(part) or {}
        if part and part not in d["parts"]:raise KeyError("本问原题尚未定位")
        statement=d["parts"].get(part) or d["statement"]
        scoped=d.get("part_solutions",{}).get(part)
        rows=lesson.get("rows") or teaching_rows({} if part else d,step,label,scoped)
        formulas=list(lesson.get("formulas",[])); conclusions=[]
        with ro(self.root/BASE/"index.sqlite3") as db:
            refs=[qid,*d.get("exam_ids",[])]
            for fid in refs:
                for r,raw,p in db.execute("select u.node,r.data,u.part from uses u join rules r on r.id=u.node "
                         "where u.qid=? order by u.node",(fid,)):
                    if part and p!=part:continue
                    rule=json.loads(raw)
                    if rule["kind"] in ("solution_methods","choice_technique","choice_review","wrong_card_reference"):continue
                    conditions=rule["conditions"]
                    try:conditions=" ".join(json.loads(conditions))
                    except (ValueError,TypeError):pass
                    line=[rule["name"],rule["statement"]+("\n"+conditions if conditions else "")]
                    dest=conclusions if "conclusion" in rule["kind"] else formulas
                    if line not in dest:dest.append(line)
        if not part and not formulas and d.get("formula_text"):formulas.append(["本题公式",d["formula_text"]])
        if not part and not formulas:
            formulas.extend(formula for formula in applied_formulas(d,label))
        answer=lesson.get("answer") or scoped or ("" if part else d.get("answer") or d.get("review") or d.get("solution") or "")
        if not conclusions:conclusions.append([label,step])
        detail=dict(node=node,label=label,qid=qid,part=part,title=d["title"],statement=statement,
                    personal=d.get("personal",""),personal_label=d.get("personal_label") or "原思路未留存",
                    images=len(d.get("part_images",{}).get(part,[] if part else d.get("images",[]))),solution_images=0 if part else len(d.get("solution_images",[])),
                    rows=rows,formulas=formulas,conclusions=conclusions,answer=answer,focus=step,
                    source=d["source"],binding_source=source,exam_ids=d.get("exam_ids",[]),
                    solution=(None if lesson else scoped or (None if part else d.get("solution"))),revision=self.rev,
                    calculation_status=d.get("calculation_status","原解有运算正文"))
        from .frequency_view import frequency_index
        detail["figure_labels"]=[im.get("label","") for im in d.get("part_images",{}).get(part,[] if part else d.get("images",[]))]
        detail["frequency"]=frequency_index(self.root,self.rev).get(node.removeprefix("booknode-"))
        from .goal.cards import enrich
        return enrich(self.root,detail,d,blocked,route)

    def evidence(self,a,b,relation,guard):
        from .goal import formula_graph
        if relation in (formula_graph.GROUP,formula_graph.DEPENDENCY,formula_graph.ALIAS):
            return formula_graph.evidence(self,a,b,relation,guard)
        if a in self.registered_methods and b.startswith("booknode-"):
            from .goal.book_graph import METHOD_BOOK_RELATIONS,native_book_evidence
            if relation in METHOD_BOOK_RELATIONS.values():
                return native_book_evidence(self,a,b[9:],relation,guard)
        if relation=="本库实题考法" and a.startswith("booknode-"):
            from .goal import face_cases
            r=face_cases.index(self)[1].get(b)
            if r and r["source_node"]==a[9:] and face_cases.allowed(self,r,guard):
                return face_cases.evidence(self,r)
            return []
        if a.startswith("MATH-CONCEPT-") and b.startswith("booknode-") and not guard:
            from .goal.native_concepts import lookup
            from .goal.book_graph import CONCEPT_RELATIONS
            concept=lookup(self.root,a,teacher=True) or {}
            items=[dict(ref=x.get("qid") or x.get("example") or x["worked"],part=x["part"],
                        step=x["decision"]+"　"+x["condition"],source=x["node"]+" · "+x["step"])
                   for x in concept.get("book_links",[]) if x["node"]==b[9:] and CONCEPT_RELATIONS[x["role"]]==relation]
            if items:return items
        if relation=="原书定位" and b.startswith("booknode-"):
            from .goal.book_library import query
            src=query(self.root,"node",b[9:])
            return [{"ref":src["book"]+" · PDF "+str(src["pdf_page_range"][0]),"part":"","step":src["title"],"source":src["id"]}]
        if a.startswith("booknode-") and b.startswith("booknode-"):
            from .goal.book_graph import evidence
            return evidence(self,a[9:],b[9:],relation,guard)
        refs=self.forward.get(a,{}).get((b,relation),[])
        if relation=="登记方法关联结论" and guard:
            return [dict(ref="登记方法目录",part="",step="登记方法列出的结论。",source=ref) for ref,_ in refs]
        result=[]
        with ro(self.root/BASE/"index.sqlite3") as db:
            for ref,why in refs:
                if ref in guard:continue
                if ref in self.question_meta:
                    q=self.question(ref)
                    if q["kind"]!="wrong" and not q.get("attempted"):
                        result.append(dict(ref="本地卷内题目",part="",step="卷内已有对应考法，具体题目受作答范围保护。"))
                        continue
                    exact=db.execute("select part,step,source from uses where qid=? and node=? order by length(part) desc",(ref,b)).fetchall()
                    if exact:
                        result.extend(dict(ref=ref,part=p,step=s,source=src) for p,s,src in exact);continue
                    result.append(dict(ref=ref,part="",step=why,source=q["source"]))
                else:result.append(dict(ref=ref,part="",step=why,source=ref))
        return result


def teaching_rows(q,focus,label,scoped=None):
    source=scoped or q.get("solution") or q.get("review") or q.get("answer") or ""
    bits=markup_lines(source)
    merged=[]
    for b in bits:
        if merged and (b.startswith(("$$",r"\[")) or merged[-1].endswith(("：",":"))):
            merged[-1]+="\n"+b
        else:merged.append(b)
    rows=[]
    for i,body in enumerate(merged):
        lead=re.split(r"(?=\\\(|\$\$?|\n)|[，：:]",body,1)[0].strip(" #*-")
        if len(lead)<4 or len(lead)>65:
            lead=focus if i==0 else step_label(body,label)
        rows.append([lead,body])
    return rows or [[label,focus]]


def step_label(body,label):
    for pattern,name in [
        ("上下限|上限|下限|端点","同步换算端点并代入"),
        ("分部积分","写出分部积分的两项"),
        ("令|换元|代换","写新变量与原变量的关系"),
        (r"展开|\\sum|级数","逐项展开并比较相应项"),
        ("求导|偏导|导数","计算导数并在所给点取值"),
        (r"\\lim|趋于|极限","代入极限并判断存在性"),
        (r"\\int|积分","按题设范围计算积分"),
        ("系数|联立","解本步的系数关系"),
        ("符号|不等式|放缩|单调","核对不等式的方向和成立范围"),
        ("矩阵|行列式|向量","完成本步矩阵或向量运算"),
    ]:
        if re.search(pattern,body):return name
    return "核对"+label+"在本步给出的关系"


def applied_formulas(q,label):
    # Equation and its preceding assumption are kept together; these are case-specific formula uses.
    paragraphs=markup_lines(q.get("solution") or q.get("answer") or "")
    for i,line in enumerate(paragraphs):
        if "=" not in line or not any(mark in line for mark in ("$",r"\(",r"\[","∫","∑","lim")):continue
        before=paragraphs[i-1] if i and line.lstrip().startswith(("$$",r"\[")) else ""
        yield ["本题用式",before+"\n"+line if before else line]
        return


@lru_cache(maxsize=2)
def loaded(root,revision):
    return Atlas(root,revision)


def current(root):
    with ro(root/BASE/"index.sqlite3") as db:
        v=int(db.execute("select value from meta where key='revision'").fetchone()[0])
    return loaded(root,v)
