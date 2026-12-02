"""Use the skill's bundled KaTeX to create selectable, typeset MathML."""
from html import escape
import json
from pathlib import Path
import re
import subprocess

KATEX=Path(__file__).resolve().parents[1]/"assets/katex.min.js"
INLINE=re.compile(r"\\\((.+?)\\\)",re.S)
TOKEN=re.compile(r"<!--math:(\d+)-->")
FLAT=re.compile(r"√\s*\(|∫[₀-₉⁰-⁹ᵃᵇ]|[²³⁴]\s*/|[A-Za-z0-9)]\s*/\s*(?:√|\()")
NODE=r"""
const fs=require('node:fs'), katex=require(process.argv[1]);
const blocks=JSON.parse(fs.readFileSync(0,'utf8'));
try {
  const result=blocks.map(({latex,display})=>katex.renderToString(latex,{
    output:'mathml',displayMode:display,trust:false,throwOnError:true,strict:'error'
  }).replace(/<annotation\b[^>]*>[\s\S]*?<\/annotation>/g,''));
  process.stdout.write(JSON.stringify(result));
} catch(e){process.stderr.write(e.message);process.exitCode=1;}
"""


def typeset(blocks):
    if not blocks:return []
    result=subprocess.run(["node","-e",NODE,str(KATEX)],input=json.dumps(blocks),
                          capture_output=True,text=True,check=False)
    if result.returncode:raise ValueError("formula rendering failed: "+result.stderr.strip())
    return json.loads(result.stdout)


class FormulaBatch:
    def __init__(self):
        self.blocks=[]

    def mark(self,latex,display=True):
        self.blocks.append({"latex":latex,"display":display})
        return "<!--math:"+str(len(self.blocks)-1)+"-->"

    def prose(self,text,*,authored=False):
        parts=[];start=0
        def plain(part):
            if authored and (FLAT.search(part) or re.search(r"\\(?:frac|sqrt|int|partial)\b",part)):
                raise ValueError("use an inline math span or a latex block with a stacked fraction, radical or integral")
            safe=escape(part)
            return re.sub(r"\*\*([^*]+)\*\*",r"<strong>\1</strong>",safe) if authored else safe
        for m in INLINE.finditer(text):
            parts.extend((plain(text[start:m.start()]),self.mark(m[1],False)));start=m.end()
        return "".join(parts)+plain(text[start:])

    def finish(self,html):
        return self.finish_many([html])[0]

    def finish_many(self,fragments):
        rendered=typeset(self.blocks)
        return [TOKEN.sub(lambda m:rendered[int(m[1])],html) for html in fragments]
