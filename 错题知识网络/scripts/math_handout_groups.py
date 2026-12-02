"""Read complete source sections while retaining the identities of the formulas used."""
from functools import lru_cache
import hashlib
from html import escape
import json
from pathlib import Path
import re


SOURCE = Path("错题知识网络/公式结论库/指定基本公式/讲义原组.json")
INVERSE = {"D4-06", "D4-07"}
DIRECTION_GROUP = "D3-23"
DIRECTION_ITEM = "D3-23-gradient~v1"
INLINE = re.compile(r"\\\((.+?)\\\)")


@lru_cache(maxsize=8)
def _read(path, version):
    doc = json.loads(path.read_bytes())
    groups = {group["id"]: group for group in doc["groups"]}
    return groups, {item: group for group in groups.values() for item in group["members"]}


def load(root):
    path = Path(root) / SOURCE
    try:
        stat = path.stat()
    except FileNotFoundError:
        return {}, {}
    return _read(path, (stat.st_ino, stat.st_size, stat.st_mtime_ns))


@lru_cache(maxsize=4)
def _cases(path, stamp):
    return json.loads(path.read_bytes())


def case_uses(root, question_id, record_json):
    path = Path(root) / SOURCE.with_name("讲义题步.json")
    try:
        stat = path.stat()
    except FileNotFoundError:
        return []
    item = _cases(path, (stat.st_ino, stat.st_size, stat.st_mtime_ns)).get(question_id)
    if item and item["question_sha256"] == hashlib.sha256(record_json.encode()).hexdigest():
        return item["uses"]
    return []


def source_label(group):
    if group["sheet"] == "补充":
        return group["source"]
    pages = group["pages"]
    where = str(pages[0]) if len(pages) == 1 else f"{pages[0]}–{pages[-1]}"
    return f"{group['sheet']} 完整版 PDF 第 {where} 页"


def citation(group):
    return (f"{group['sheet']} · {group['number']}．" if group["number"] else "本人补充 · ") + group["title"]


def reader_data(root):
    groups, _ = load(root)
    return {k: {f:g[f] for f in ("id","title","heading_html","sheet","number","order","members","item_labels")}
               | {"source":source_label(g), "body_html":display_body(root, g)} for k,g in groups.items()}


def source_rows(group):
    return [{k: v for k, v in row.items() if k in ("ids", "label", "cells")} for row in group["rows"]]


def select(root, items=(), named=()):
    groups, by_item = load(root)
    requested = {k for k in named if k in groups}
    items = set(items)
    requested.update(by_item[k]["id"] for k in items if k in by_item)
    if requested & (INVERSE | {"D4-08"}):
        requested.update(INVERSE)
    return [(g, [k for k in g["members"] if k in items]) for g in groups.values() if g["id"] in requested]


def for_teaching(root, items=(), named=(), frequencies=None):
    frequencies = frequencies or {}
    return [{"group_id": g["id"], "number": g["number"], "heading": g["heading"],
             "source": source_label(g), "used_ids": used, "item_labels": g["item_labels"],
             "exam_counts_by_id": {k:frequencies[k]["counts"] for k in g["members"] if k in frequencies},
             "rows": source_rows(g), **({"condition_note": g["note"]} if g.get("note") else {})}
            for g, used in select(root, items, named)]


def reference_source(group, item):
    matches = [(i,r) for i,r in enumerate(group["rows"],1) if item in r["ids"]]
    marked = re.compile(r"\\\((.+?)\\\)")
    best = next((r for _,r in matches if any(re.search(r"=|\\iff|\\sim|\\int|\\le|\\ge",m)
                       for cell in r["cells"] for m in marked.findall(cell))),matches[0][1])
    # Old clients consume one LaTeX field. Build it from an actual source row,
    # including its prose when that is needed to read the printed relation.
    def row_tex(cell):
        parts = re.split(r"(\\\(.*?\\\))",cell)
        return "".join(p[2:-2] if p.startswith(r"\(") else r"\text{"+p.replace("%",r"\%").replace("&",r"\&")+"}"
                       for p in parts if p and p.strip(" 。；，、"))
    return {"title":group["item_labels"][item],"source_group":group["id"],
            "source_row_numbers":[i for i,_ in matches],"source":source_label(group),
            "latex":r"\quad ".join(row_tex(cell) for cell in best["cells"]),"condition":group.get("note","")}


def named_in_text(root, text):
    if not text:
        return []
    groups, _ = load(root)
    compact = re.sub(r"[\s的]", "", text)
    named = [gid for gid,g in groups.items()
             if len(g["title"]) >= 4 and re.sub(r"[\s的]", "", g["title"]) in compact]
    if "D1-06" in groups and re.search(r"(?:常见|常用)不?定?积分公式|常见积分",compact):
        named.append("D1-06")
    if "D3-13" in groups and ("弧长公式" in compact or "平面曲线弧长" in compact):
        named.append("D3-13")
    if "D4-06" in groups and re.search(r"可逆.{0,6}(?:推出|性质|充要|充分必要)",compact):
        named.append("D4-06")
    return list(dict.fromkeys(named))


def render_body(group, rich, *, row_html=None):
    """Typeset the handout rows in order, keeping tables and equivalence chains intact."""
    out = ['<div class="handout-lines">']
    table = None
    headers = []
    pairs = set(group.get("paired_rows", []))
    for index, row in enumerate(group["rows"], 1):
        label = row["label"]
        columns = len(row["cells"])
        is_table = label in ("表", "表头")
        if table is not None and (not is_table or table != columns or label == "表头"):
            out.append("</tbody></table></div>")
            table = None
        attrs = f' data-row="{index}" data-items="{escape(" ".join(row["ids"]), quote=True)}"'
        if is_table:
            if table is None:
                out.append(f'<div class="handout-table-wrap"><table class="handout-table" data-columns="{columns}"><tbody>')
                table = columns
                headers = row["cells"] if label == "表头" else []
            tag = "th" if label == "表头" else "td"
            cells = []
            for j, value in enumerate(row["cells"]):
                mobile_head = (f'<span class="handout-mobile-head">{rich(headers[j])}</span>'
                               if tag == "td" and len(headers) >= 5 else "")
                cells.append(f"<{tag}>{mobile_head}{rich(value)}</{tag}>")
            out.append(f'<tr{attrs}>' + "".join(cells) + "</tr>")
        else:
            if index in pairs:
                out.append('<div class="handout-pair">')
            content = row_html[index] if row_html and index in row_html else rich(row["cells"][0])
            out.append(f'<div class="handout-line"{attrs}><span class="handout-mark">{rich(label)}</span>'
                       + '<div class="handout-text">' + content + "</div></div>")
            if index-1 in pairs:
                out.append('</div>')
    if table is not None:
        out.append("</tbody></table></div>")
    out.append("</div>")
    if group.get("note"):
        out.append('<p class="handout-note"><b>使用条件</b>　' + rich(group["note"]) + "</p>")
    return "".join(out)


@lru_cache(maxsize=8)
def _direction_math(root, requests):
    from math_formula_cards import compile_math

    rendered = compile_math(root, requests)
    if not all(rendered.values()):
        raise ValueError("direction derivative formulas did not render")
    return rendered


def direction_presentation(root, group):
    """Keep the printed expansion available while foregrounding the calculation."""
    direction, dot = (
        r"\boldsymbol e=\frac{\boldsymbol v}{\lVert\boldsymbol v\rVert}",
        r"D_{\boldsymbol e}f(P)=\nabla f(P)\cdot\boldsymbol e",
    )
    instruction = r"先求点 \(P\) 处的梯度，再与单位方向向量点乘。"
    condition = r"函数 \(f\) 在 \(P\) 处可微，题给方向向量 \(\boldsymbol v\ne\boldsymbol 0\)。"
    source_cells = [cell for row in group["rows"] for cell in row["cells"]]
    requests = tuple((latex, False) for line in [instruction, condition, *source_cells, group.get("note","")]
                     for latex in INLINE.findall(line)) + ((direction, True), (dot, True))
    rendered = _direction_math(Path(root).resolve(), requests)

    def rich(text):
        return "".join(
            '<span class="handout-run">'+rendered[(part,False)]+'</span>' if i % 2 else escape(part)
            for i, part in enumerate(INLINE.split(text))
        )

    equations = "".join(
        '<span class="handout-mathline"><span class="handout-run">'+rendered[(latex,True)]+'</span></span>'
        for latex in (direction,dot)
    )
    primary = ("<div>"+rich(instruction)+'</div><div class="handout-math">'+equations+"</div>"
               +'<p class="handout-note">'+rich(condition)+"</p>")
    original = rich(group["rows"][0]["cells"][0])
    body = render_body(group, rich, row_html={1:"方向导数"+primary})
    body += '<details class="handout-detail"><summary>讲义展开式</summary><div class="handout-text">'+original+"</div></details>"
    return primary, body


def display_body(root, group):
    if group["id"] == DIRECTION_GROUP:
        return direction_presentation(root, group)[1]
    return group["body_html"]
