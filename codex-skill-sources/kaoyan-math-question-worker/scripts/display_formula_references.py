"""Typeset designated formulas and exact-item exam frequencies within a live grant."""
from html import escape
from html.parser import HTMLParser
from pathlib import Path
import re
import sqlite3
import sys

from math_entry import discover_repo
from math_typography import FormulaBatch


def study_module():
    root=discover_repo()
    script_dir=root/"错题知识网络/scripts"
    if str(script_dir) not in sys.path:
        sys.path.insert(0,str(script_dir))
    import math_basic_formulas as formulas
    return root,formulas


def reference_block(st, grant, payload, title):
    if (st["kind"]!="question" or grant.get("view") not in {"after_attempt","direct"}
            or grant["content_role"]!="assistant_explanation" or grant["area"] not in {"steps","notes"}
            or grant["kind"] not in {"formula","text","method"}):
        return ""
    explicit=payload.get("reference_ids")
    if explicit is not None and (not isinstance(explicit,list) or not all(isinstance(x,str) for x in explicit)):
        raise ValueError("reference_ids must contain exact designated or secondary formula IDs")
    if explicit==[]:
        return "<!--math-basic-skip-->"
    if grant["kind"]=="method" and explicit is None:
        # A method tree may have a narrower step grant. Match only authored public lines.
        return ""
    lines=payload.get("lines",[])
    text=" ".join([title,*[v if isinstance(v,str) else v.get("latex","") for v in lines]])
    try:
        root,formulas=study_module()
        catalog=formulas.catalog(root)
        scope,counts=formulas.frequencies(root)
    except (FileNotFoundError,ImportError,sqlite3.Error):
        return '<!--math-basic-start--><p class="formula-frequency">本条真题题数暂未载入。</p>' if grant["kind"]=="formula" else ""
    if explicit is None:
        ids=[k for k,_,_ in formulas.matches(catalog,text)]
        ids.extend(formulas.secondary_ids(root,text))
    else:
        ids=explicit
    ids=list(dict.fromkeys(ids))
    import math_handout_groups as handouts
    named = handouts.named_in_text(root,text) if explicit is None else ids
    groups = handouts.select(root, ids, named)
    if not ids and not groups:
        if grant["kind"]=="formula":
            return '<!--math-basic-start--><p class="formula-frequency">本条尚未定位到可核对的真题题数。</p>'
        return ""
    authored={re.sub(r"\s+","",v["latex"]) for v in lines if isinstance(v,dict) and "latex" in v}
    batch=FormulaBatch()
    rows=[]
    grouped = set()
    if groups:
        rows.append('<div class="handout-references" data-years="'+escape(scope["year_label"],quote=True)+'">')
        for group,used in groups:
            grouped.update(group["members"])
            grouped.add(group["id"])
            marker = escape(group["id"],quote=True)
            heading = escape(group["number"]+"．") if group["number"] else ""
            rows.append(f'<section class="source-handout" data-group="{marker}" data-order="{group["order"]}"><div class="handout-head">'
                        +'<h4>'+heading+group["heading_html"]+'</h4><span class="handout-page">'
                        +escape(handouts.source_label(group))+'</span></div>'+handouts.display_body(root, group)+'<div class="handout-uses">')
            for key in used:
                c=counts[key]["counts"]
                line='<b>'+escape(group["item_labels"][key])+'</b>　'+escape(f'数一 {c[0]} · 数二 {c[1]} · 数三 {c[2]} · 合计 {sum(c)}')
                use=payload.get("applications",{}).get(key,{})
                if use.get("text"): line+="　"+batch.prose(use["text"])
                if use.get("latex"): line+="　"+batch.mark(use["latex"],False)
                rows.append('<p class="handout-use" data-item="'+escape(key,quote=True)+'">'+line+'</p>')
            rows.append('</div><details class="handout-detail"><summary>本组各式的已核真题数（数一／数二／数三）</summary>')
            for member in group["members"]:
                if member not in counts:
                    continue
                c=counts[member]["counts"]
                rows.append("<p>"+escape(group["item_labels"][member])+f"　{c[0]}／{c[1]}／{c[2]}　合计 {sum(c)}</p>")
            rows.append('</details></section>')
        rows.append('</div>')
    for key in ids:
        if key in grouped:
            continue
        if key not in counts:
            if explicit is not None:
                raise ValueError("unknown reference_id: "+key)
            continue
        data=counts[key]
        basic=catalog.get(key)
        label="基本公式" if basic else "二级结论"
        name=basic["title"] if basic else data["title"]
        pieces=['<section class="specified-formula"><p><strong>'+label+" · "+escape(name)+"</strong></p>"]
        if basic:
            if re.sub(r"\s+","",basic["latex"]) not in authored:
                pieces.append('<div class="equation">'+batch.mark(basic["latex"])+'</div>')
            pieces.append("<p>"+escape(basic["condition"])+"</p>")
        application=payload.get("applications",{}).get(key,{})
        if application.get("text"):
            pieces.append("<p>"+batch.prose(application["text"])+"</p>")
        if application.get("latex"):
            pieces.append('<div class="equation">'+batch.mark(application["latex"])+'</div>')
        precision="本条各式去重" if len(data.get("variants",[]))>1 else "真题题数"
        parts=[escape(formulas.count_label(data["counts"],{"year_label":""}))]
        if basic:
            parts.append(escape(basic["source"]))
        pieces.append('<p class="formula-frequency"><strong>'+precision+"</strong>　"+" · ".join(parts)+"</p>")
        if len(data.get("variants",[]))>1:
            details="".join("<li>"+escape(v["title"])+"　"+escape(formulas.count_label(v["counts"],{"year_label":""}))+"</li>"
                            for v in data["variants"])
            pieces.append("<details><summary>各式分别计数</summary><ul>"+details+"</ul></details>")
        pieces.append("</section>")
        rows.append("".join(pieces))
    if not rows:
        return ""
    return batch.finish('<!--math-basic-start--><div class="specified-formulas">'+"".join(rows)+'<p class="formula-frequency">'+
                        escape(scope["year_label"])+"。同卷同题计一次，数字为已核下限。</p></div>")


class PublishedText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts=[]
    def handle_data(self, data):
        self.parts.append(data)


def refresh_visible(st, visible_ids):
    """Reopen legacy material strictly under its original unit grant."""
    if st["kind"]!="question" or st["phase"]=="protected":
        return False
    root,formulas=study_module()
    if not (root/formulas.INDEX).is_file():
        return False
    changed=False
    for sid in visible_ids:
        section=st["sections"][sid]
        grant=st["grants"].get(sid)
        if not grant or section.get("kind") not in ("formula","text") or grant["area"] not in ("notes","steps") or grant["content_role"]!="assistant_explanation":
            continue
        original=section["html"]
        if "<!--math-basic-skip-->" in original:
            continue
        base=original.partition("<!--math-basic-start-->")[0]
        lines=section.get("chat_lines")
        if lines is None:
            parser=PublishedText()
            parser.feed(base)
            lines=[" ".join(parser.parts)]
        content={"lines":lines,**st.get("formula_selections",{}).get(sid,{})}
        updated=base+reference_block(st,grant,content,section["title"])
        if updated!=original:
            section["html"]=updated
            section["version"]=st["revision"]+1
            changed=True
    return changed
