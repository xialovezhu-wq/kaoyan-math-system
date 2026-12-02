"""Read the learner's closed list of basic formulas and their exam witnesses.

The matching patterns nominate references for a worked step. Exam counts use a
separate, reviewed evidence table and never use these patterns.
"""
from __future__ import annotations

import csv
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import unicodedata
import math_handout_groups as handouts

ROOT = Path(__file__).resolve().parents[2]
DATA = Path("错题知识网络/公式结论库/指定基本公式")
INDEX = Path(".private/math-prestudy/basic-formulas.sqlite3")
REGISTER = "math-specified-formulas/1"
CATALOG = ("Day1.tsv", "Day3.tsv", "Day4.tsv", "Day5.tsv")
OPEN_VIEWS = {"after_attempt", "direct"}


def stamp(path):
    stat = path.stat()
    return stat.st_ino, stat.st_size, stat.st_mtime_ns


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def read_only(file):
    connection = sqlite3.connect(file.resolve().as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only=ON")
    return connection


@lru_cache(maxsize=4)
def _catalog(directory, versions):
    entries = {}
    for name in CATALOG:
        with (directory / name).open(encoding="utf8", newline="") as stream:
            for row in csv.reader(stream, delimiter="\t", quoting=csv.QUOTE_NONE):
                key, pages, title, cue, latex, condition = row
                if not all(row) or key in entries:
                    raise ValueError("invalid specified formula " + key)
                sheet = name[:-4]
                source = ("配置指定" if pages == "U" else
                          f"{sheet} {'空白版' if pages.startswith('B') else '完整版'} PDF 第 "
                          + pages.lstrip("B").replace(",", "、") + " 页")
                entries[key] = dict(id=key, title=title, latex=latex, condition=condition,
                                    source=source, cue=re.compile(cue, re.I))
    return entries


def catalog(root):
    directory = Path(root) / DATA
    return _catalog(directory, tuple(stamp(directory / name) for name in CATALOG))


def normalized(text):
    return unicodedata.normalize("NFKC", text).replace("−", "-").replace("　", " ")


# Named and algebraic forms encountered in native worked solutions.
# Terms without a series context, negated suggestions and ambiguous identities
# cannot become exam evidence through this lookup.
SIGNATURES = {
    "USER-square-log": r"(?:∫|\\int).{0,18}(?:d[tux]|\\mathrm\{?d\}?[tux])\s*/\s*\(1-[tux]\^?2\)|平方差分母的(?:常用)?积分",
    "D3-34-geom": r"(?:几何|等比)(?:母)?级数|(?:\\sum|∑).{0,48}(?:q\^|x\^\{?2n).{0,14}=.{0,12}1[-−]",
    "D3-34-p": r"\\sum.{0,45}\\(?:d?frac)\s*\{?1\}?\s*\{?n\^\{?(?:p|2)\b",
    "D3-34-ratio": r"相邻(?:非零)?(?:两)?(?:通)?项.{0,5}比值",
    "D3-37-exp": r"(?:e\^|e[^(]{0,2}的|指数).{0,12}(?:泰勒|展开|母级数)|e\^.{1,20}?(?:=\s*1\s*\+|-\s*1.{0,8}(?:\\sim|∼|~))",
    "D3-37-sin": r"(?:\\sin|sin)\s*.{1,12}?(?:=\s*[txu]\s*-|\\sim|∼|~)",
    "D3-37-cos": r"(?:\\cos|cos)\s*[txu]\s*=\s*1\s*-|1\s*-\s*\\?cos.{1,20}?(?:\\sim|∼|~)",
    "D3-37-log": r"\\?ln\s*(?:\\(?:bigl|left|Bigl)\s*)?\(?\s*1\s*\+.{1,35}?(?:\\sim|∼|~|=\s*[txu]\s*[+-])",
    "D3-37-binomial": r"\(1\+[xtu]\)\^.{1,10}(?:展开|=\s*1[+＋])",
    "D3-31-gauss": r"Gauss公式|Gauss定理",
    "D3-26-first": r"第一[型种]曲线积分",
    "D3-26-second": r"第二[型种]曲线积分",
    "D3-28-surface": r"第一[型种]曲面积分",
    "D3-29-oriented": r"第二[型种]曲面积分",
    "D4-06-invert": r"可逆.{0,10}(行列式非零|秩为n)|可逆充要条件",
    "D4-17-eigen": r"不同.{0,3}特征值.{0,16}无关",
    "D4-18-similar": r"相似关系|[AB]\s*=\s*P(?:\^\{?-1\}?|⁻¹)[AB]P",
    "D4-17-trace": r"迹、行列式与特征值|迹.{0,6}(根之和|根的和)|特征根.{0,8}(乘积|之和)",
    "D4-17-map": r"谱映射|伴随谱|平移特征值",
    "D4-23-quadratic": r"配成.{0,12}平方和|二次型的对称矩阵表示",
    "D5-06-cdf": r"CDF.{0,6}(接点|定义|右连续)|F\(x\)\s*=\s*P",
    "D5-07-density": r"连续型密度与分布函数的微积分关系|密度的非负性、归一性|CDF.{0,6}(导数|求导)",
    "D5-08-binom": r"二项概率|第.{0,5}次.{0,6}命中|C\(n,k\).{0,15}p",
    "D5-09-cont": r"(变换|单调).{0,6}原像|CDF.{0,8}原像|分布函数法求变换分布",
    "D5-16-cont": r"函数期望总式|截断.{0,8}期望|绝对值期望.{0,8}积分",
    "D5-18-linear": r"期望.{0,9}平移|E\(Y-1\)\s*=\s*E\(Y\)-1",
    "D5-19-scale": r"方差.{0,9}平移|平移.{0,6}方差不变",
    "D5-25-order": r"最[大小]值.{0,12}(分布函数|生存函数)|首次失效|首件失效",
    "D5-12-condition": r"f_\{?[XY]\s*(?:\||\\mid)\s*[YX]",
}
SIGNATURES = {key: re.compile(pat, re.I) for key, pat in SIGNATURES.items()}
NEGATIVE = re.compile(r"(?:不可|不能|不宜|无需|不用|误用|误套|错误使用|没有使用|不满足).{0,9}$")


def matches(entries, text):
    value = normalized(text)
    from math_day1_formulas import integral_ids
    integral_keys = integral_ids(text)
    for key, row in entries.items():
        sig = SIGNATURES.get(key)
        for pat in (row["cue"], sig):
            if pat is None:
                continue
            hit = next((m for m in pat.finditer(value) if not NEGATIVE.search(value[max(0, m.start()-16):m.start()])), None)
            if hit is not None and applicable_context(key,value):
                yield key, hit.start(), hit.end()
                break
        else:
            if key in integral_keys and not re.search(r"(?:不能|不应|误用|并未使用).{0,8}(?:∫|\\int)",text):
                pos=max(0,value.find(r"\int") if r"\int" in value else value.find("∫"))
                yield key,pos,min(len(value),pos+32)


def applicable_context(key, text):
    if key=="D3-13-cart" and re.search(r"极坐标|参数方程|参数曲线|极径",text) and not re.search(r"直角坐标|1\s*\+\s*\[?f['′]",text):
        return False
    if key=="D3-50-reduce":
        return bool(re.search(r"微分方程|不显含|缺[少项]?[xy]|y''|y″|y\\prime|y\^\{?\\prime|二阶方程",text))
    if key=="D4-16-general":
        return not re.search(r"微分方程|y''|一阶线性|二阶线性|特征方程的根",text)
    if key=="D5-15-conv":
        return bool(re.search(r"密度|概率|随机变量|独立|分布|f_[XYZ]|X\s*\+\s*Y",text,re.I))
    if key=="D3-38-dirichlet":
        return bool(re.search(r"傅[里立]叶|周期|间断点|左右极限平均",text))
    if key=="D3-37-taylor":
        return bool(re.search(r"幂级数|泰勒级数|麦克劳[林伦]级数|任意阶|解析函数|展开系数|系数唯一",text))
    if key=="USER-square-log":
        return bool(re.search(r"积分|原函数|∫|\\int",text))
    if key=="D3-35-leibniz":
        return bool(re.search(r"交错|级数判别|莱布尼[兹茨]准则",text))
    if key in {"D3-34-limit","D3-34-compare","D3-34-p","D3-34-root","D3-34-ratio"}:
        return not re.search(r"反常积分|广义积分|无穷积分|瑕积分|概率比|似然比",text) or "级数" in text
    if key=="D3-25-sym":
        return bool(re.search(r"三重|积分体|轮换.{0,12}[xyz].{0,10}[xyz].{0,10}[xyz]|Ω|\\iiint|∭",text))
    if key=="D5-08-uniform" and re.search(r"二维|矩形|圆盘|区域.{0,8}均匀",text):
        return bool(re.search(r"一维|分量.*均匀|边缘.*均匀",text))
    if key=="D3-37-sin" or key=="D3-37-cos":
        return not re.search("傅里叶|傅立叶|半区间|延拓",text)
    if key=="D5-33-mean" or key=="D5-33-var":
        return not re.search("单侧|左侧|右侧|单尾|左尾|右尾|大样本近似",text) or "双侧" in text
    return True


def public_formula(row):
    return {k: v for k, v in row.items() if k != "cue"}


@lru_cache(maxsize=4)
def _stats(file, version):
    db = read_only(file)
    try:
        return (json.loads(db.execute("select value from meta where key='scope'").fetchone()[0]),
                {r["id"]: json.loads(r["data"]) for r in db.execute("select id,data from frequency")})
    finally:
        db.close()


def frequencies(root):
    file = Path(root) / INDEX
    return _stats(file, stamp(file))


def count_label(counts, scope):
    def cell(n):
        return "≥" + str(n) if n else "已核 0"
    years = scope.get("year_label", "")
    return " · ".join([f"{k} {cell(n)} 题" for k, n in zip(("数一", "数二", "数三"), counts)]
                      + [f"合计 {cell(sum(counts))} 题", years]).strip(" ·")


def frequency(root, item):
    scope, counts = frequencies(root)
    result = counts.get(item)
    if result is None:
        return {"status": "unbound", "text": "此条尚无已核真题统计"}
    c = result["counts"]
    return {"status": "lower_bound", "counts": c, "total": sum(c), "text": count_label(c, scope),
            "variants": result.get("variants", []), "years": scope["years"]}


def render_reference(root, row):
    ref = {**public_formula(row), "exam_frequency": frequency(root, row["id"])}
    group = handouts.load(root)[1].get(row["id"])
    if group:
        ref.update(handouts.reference_source(group, row["id"]))
    return ref


def query(root, *, view, question=None, part=None, step=None, text="", ids=(), all_parts=False):
    """part is a printed part, step is a worked step; only the requested focus is returned."""
    if view not in OPEN_VIEWS:
        return {"status": "protected", "formulas": [], "conclusions": [], "source_groups":[]}
    root = Path(root)
    try:
        entries = catalog(root)
        scope, counts = frequencies(root)
    except (FileNotFoundError, sqlite3.Error):
        return {"status": "unavailable", "formulas": [], "conclusions": []}
    if ids:
        refs, secondary = [], []
        for item in dict.fromkeys(ids):
            if item in entries:
                refs.append(render_reference(root, entries[item]))
            elif item in counts:
                secondary.append({"id": item, "title": counts[item]["title"],
                                  "exam_frequency": frequency(root, item)})
        groups = handouts.for_teaching(root, ids, ids, counts)
        return {"status": "ready" if refs or secondary or groups else "no_step_match",
                "formulas": refs, "conclusions": secondary,
                "source_groups":groups, "scope":scope["year_label"],
                "unresolved_ids":[k for k in ids if k not in counts and k not in handouts.load(root)[0]]}
    if view=="after_attempt" and not (step or text):
        return {"status":"focus_required","formulas":[],"conclusions":[]}
    known = {}
    record = None
    if question:
        db = read_only(root / INDEX)
        try:
            key = question.removeprefix("formal:").removeprefix("source:")
            row = db.execute("select * from questions where id=?", (key,)).fetchone()
            if row is None:
                bound = db.execute("select distinct qid from aliases where alias=?", (key,)).fetchall()
                if len(bound) == 1:
                    row = db.execute("select * from questions where id=?", (bound[0][0],)).fetchone()
                elif len(bound) > 1:
                    return {"status": "ambiguous_identity", "formulas": [], "conclusions": []}
            if row:
                record = json.loads(row["data"])
                if record.get("hold"):
                    return {"status": "identity_on_hold", "reason": record["hold"], "canonical":record.get("canonical"),
                            "formulas": [], "conclusions":[]}
                if record.get("card_sha256"):
                    f=root/record["sources"][0]
                    if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest()!=record["card_sha256"]:
                        return {"status":"source_changed","formulas":[],"conclusions":[]}
                parts = record.get("parts", [""])
                from math_sprint.common import part_no
                if part is not None:
                    part = part_no(part) or part
                    if part not in parts:
                        return {"status": "part_not_bound", "formulas": [], "conclusions": []}
                if len(parts) > 1 and part is None and not all_parts and not text:
                    return {"status": "choose_part", "parts": parts, "formulas": [], "conclusions": []}
                for f in [*record["uses"], *handouts.case_uses(root, row["id"], row["data"])]:
                    if f.get("part") is None and not all_parts:
                        continue
                    if part is not None and f["part"] != part:
                        continue
                    if len(parts) > 1 and part is None and not all_parts:
                        continue
                    if step and step != f.get("step"):
                        alternatives=[{**f,**w} for w in f.get("additional_steps",[]) if w["step"]==step]
                        if alternatives:
                            known.setdefault(f["id"],[]).extend(alternatives)
                        continue
                    known.setdefault(f["id"], []).append(f)
        finally:
            db.close()
    live = {k for k, _, _ in matches(entries, text)} if text else set()
    # A local question's old uses stay private when a single live step is requested.
    if text:
        selected = live | ({*known} if step else set())
    else:
        selected = set(known)
    refs = []
    for k in entries:
        if k not in selected:
            continue
        item = render_reference(root, entries[k])
        if k in known and view=="direct":
            item["question_steps"] = known[k]
        refs.append(item)
    conclusions = []
    if record and (step or part is not None or all_parts or len(record.get("parts", [])) == 1):
        for item in record.get("conclusions", []):
            if (part is not None and item["part"] != part) or (step and item.get("step") != step) or (text and not step):
                continue
            if item["id"] in counts:
                fields = item if view=="direct" else {"id":item["id"]}
                conclusions.append({**fields, "title": counts[item["id"]]["title"],
                                    "exam_frequency": frequency(root, item["id"])})
    if text:
        existing={v["id"] for v in conclusions}
        for key in secondary_ids(root,text):
            if key not in existing:
                conclusions.append({"id":key,"title":counts[key]["title"],"exam_frequency":frequency(root,key)})
    groups = handouts.for_teaching(root, selected, handouts.named_in_text(root, text), counts)
    return {"status": "ready" if refs or conclusions or groups else "no_step_match", "formulas": refs,
            "conclusions": conclusions, "source_groups":groups, "scope": scope["year_label"]}


def add_parser(sub):
    p = sub.add_parser("basic-formulas", help="查询指定基本公式、逐题依据及具体条目的真题次数")
    p.add_argument("--view", choices=("protected", "after_attempt", "direct"), default="protected")
    p.add_argument("--question")
    p.add_argument("--part")
    p.add_argument("--step")
    p.add_argument("--text", default="")
    p.add_argument("--id", action="append", default=[])
    p.add_argument("--all-parts", action="store_true")
    p.add_argument("--evidence", action="store_true", help="返回精确条目的真题题号与步骤")
    return p


def dispatch(root, args):
    result = query(root, view=args.view, question=args.question, part=args.part, step=args.step,
                   text=args.text, ids=args.id, all_parts=args.all_parts and args.view=="direct")
    if args.evidence and args.view in OPEN_VIEWS and args.id and result["status"]=="ready":
        db = read_only(Path(root) / INDEX)
        try:
            # The frequency lookup authorizes a list of occurrences, never
            # solutions to other exam questions in the same sample.
            cols="distinct qid,part"
            result["exam_witnesses"] = {k: [dict(row) for row in db.execute(
                f"select {cols} from witnesses where item=? order by qid,part,step", (k,))]
                for k in args.id}
        finally:
            db.close()
    return result


def attach_teaching(result, root, view, question, terms, *, budget, known_version=None, part=None):
    """Add references inside the existing byte and identity constraints."""
    if (view not in OPEN_VIEWS or not (Path(root)/INDEX).is_file()
            or result.get("status") not in {"available","source_based","ready","unknown_concept",
                                            "no_match","unknown_source_id","delivered","delivery_ready"}):
        return result
    context=" ".join(str(t) for t in terms if t)
    bundle=query(root,view=view,question=question,part=part,text=context)
    if question and view=="direct" and not bundle["formulas"] and bundle["status"]=="no_step_match":
        bundle=query(root,view=view,question=question,part=part)
    if bundle["status"] in {"identity_on_hold","ambiguous_identity","part_not_bound"}:
        return result
    rows=[{k:v for k,v in f.items() if k in (("id","title","source_group","source") if f.get("source_group") else
                                                ("id","title","latex","condition","source"))}
          | {"exam_counts":f["exam_frequency"]["counts"]}
          | ({"variants":f["exam_frequency"]["variants"]} if f["exam_frequency"]["variants"] else {})
          for f in bundle["formulas"]]
    conclusions={x["id"]:x["exam_frequency"]["counts"] for x in bundle["conclusions"]}
    _,counts=frequencies(root)
    for item in (result.get("recap") or {}).get("secondary_conclusions",[]):
        key=item.get("entry_id")
        if key in counts:
            conclusions[key]=counts[key]["counts"]
    groups=bundle.get("source_groups",[])
    full={"formulas":rows,"secondary_counts":conclusions,"years":bundle.get("scope"),
          "source_groups":groups,
          "count_unit":"数一、数二、数三的已核题数下限"}
    lookup={"reader":"basic-formulas","view":view}
    if question:
        lookup["question"]=question
    if part:
        lookup["part"]=part
    if context:
        lookup["text"]=context
    if groups:
        lookup["group_ids"]=[g["group_id"] for g in groups]
    slim={**lookup,"basic":{r["id"]:r["exam_counts"] for r in rows},"secondary":conclusions}
    statuses=[full,slim,{**lookup,"formula_ids":[f["id"] for f in rows],"secondary_ids":list(conclusions)},lookup]
    if not rows and not conclusions and not groups:
        statuses=[{**lookup,"status":"按当前题步核对公式表"}]
    for ref in statuses:
        value={**result,"specified_basic_formulas":ref}
        if "version" in value:
            value["version"]=hashlib.sha256(encode([result["version"],full,ref]).encode()).hexdigest()
        if budget and len(encode(value).encode())>budget and "teaching_inputs" in value:
            from math_tutoring_inputs import compact_before_omitting
            value=compact_before_omitting(value)
        if budget is None or len(encode(value).encode())<=budget:
            if value.get("version") and known_version==value["version"] and ref==full:
                from math_teaching_delivery import has_delivery_gap
                if not has_delivery_gap(value):
                    return {"status":"unchanged","view":view,"version":value["version"],
                            "source_version":value.get("source_version"),"identity":value.get("identity"),"records":[]}
            return value
    return result


def secondary_ids(root, text):
    """Only exact registered names or scoped, mathematically equivalent aliases."""
    if not text:
        return []
    _,items=frequencies(root)
    entries=catalog(root)
    named=[k for k,v in items.items() if k not in entries and len(v["title"])>=4 and v["title"] in text]
    power_context=re.search(r"幂级数|收敛半径|几何级数|\\sum|∑",text)
    if power_context:
        if re.search(r"逐项(?:求导|微分)|对.{0,6}(?:级数|几何和).{0,4}求导",text):
            named.append("FCE-A12-1011")
        if re.search("逐项积分",text):
            named.append("FCE-A12-1012")
        if re.search(r"阿贝尔.{0,9}连续|Abel.{0,9}连续|端点.{0,6}单侧连续",text,re.I):
            named.append("FCE-A12-1013")
    return list(dict.fromkeys(k for k in named if k in items))
