"""Typeset a bedtime reading map, or an explicitly requested pair of worksheets."""

import argparse
import json
from pathlib import Path
import re
import subprocess


PREAMBLE = r"""
\documentclass[11pt]{article}
\usepackage[a4paper,left=16mm,right=16mm,top=16mm,bottom=16mm,footskip=8mm]{geometry}
\usepackage{amsmath,amssymb,esint,fontspec,xeCJK,xcolor,fancyhdr,tikz}
\usetikzlibrary{arrows.meta,patterns}
\setmainfont{STIX Two Text}
\setCJKmainfont{Songti SC}
\setCJKsansfont{Heiti SC}
\definecolor{ink}{HTML}{183E45}
\definecolor{line}{gray}{.62}
\definecolor{wash}{gray}{.94}
\pagestyle{fancy}\fancyhf{}
\renewcommand{\headrulewidth}{0pt}
\renewcommand{\footrulewidth}{.3pt}
\setlength{\parindent}{0pt}
\setlength{\emergencystretch}{1.5em}
\setlength{\parskip}{1.5pt}
\setlength{\abovedisplayskip}{3pt}\setlength{\belowdisplayskip}{3pt}
\newcommand{\dd}{\,\mathrm d}
\newcommand{\vct}[1]{\boldsymbol{#1}}
\newcommand{\gap}[1]{\rule[-.8mm]{#1mm}{.42pt}}
\newcommand{\tagid}[1]{{\sffamily\bfseries\color{ink}[#1]}}
\newcommand{\stripbox}[1]{\par\noindent\colorbox{wash}{\parbox{\dimexpr\linewidth-2\fboxsep\relax}{#1}}\par}
\newcommand{\entry}[2]{\noindent\begin{minipage}[t]{.105\linewidth}\tagid{#1}\end{minipage}%
\begin{minipage}[t]{.89\linewidth}\raggedright #2\end{minipage}\par}
\newcommand{\workline}{\par\vspace{8mm}{\color{line}\hrule height .25pt}\vspace{.6mm}}
\raggedright
"""


def booklet(data, answers):
    edition = "逐空答案与详解" if answers else "主动回忆练习册"
    parts = [PREAMBLE, r"\lfoot{\sffamily\small " + data["date"] + "　数学晚间复盘　" + edition + "}",
             r"\rfoot{\sffamily\small 第 \thepage\ 页}", r"\begin{document}"]
    keys = []
    for index, page in enumerate(data["pages"]):
        if index:
            parts.append(r"\clearpage")
        parts.extend([r"{\sffamily\small " + edition + "　／　" + page["source"] + r"}\par\smallskip",
                      r"{\sffamily\bfseries\color{ink}\fontsize{19}{24}\selectfont " + page["title"] + r"}\par\medskip",
                      r"\stripbox{" + page["stem"] + "}"])
        figure = page.get("answer_figure" if answers else "figure")
        if figure:
            parts.append(r"\begin{center}" + figure + r"\end{center}")
        note = page.get("answer_note" if answers else "cue")
        if note:
            parts.append(r"\smallskip " + note + r"\par")
        for item in page["items"]:
            key = item["id"]
            if not re.fullmatch(r"[A-Z][0-9]{2}", key) or key in keys:
                raise ValueError(f"Duplicate or invalid recall ID {key}")
            keys.append(key)
            if not all(item.get(field, "").strip() for field in ("prompt", "answer", "why")):
                raise ValueError(f"Missing prompt, answer or working for {key}")
            if answers:
                body = r"{\bfseries " + item["answer"] + r"}\par\smallskip " + item["why"]
            else:
                body = item["prompt"] + r"\par " + r"\workline" * item.get("lines", 1)
            parts.extend([r"\vfill", r"\entry{" + key + "}{" + body + "}"])
        parts.append(r"\vfill")
        if answers and page.get("statnote"):
            parts.append(r"{\small\sffamily " + page["statnote"] + r"}\par")
    return "\n".join(parts + [r"\end{document}"]), keys


def print_reading_map(data, workdir):
    template = Path(__file__).resolve().parents[1] / "assets" / "bedtime-reading.tex"
    pages = data["pages"]
    if not pages or any(not page.get("title") or not page.get("body") for page in pages):
        raise ValueError("Each reading page needs a title and its authored diagram or text")
    parts = [template.read_text(), r"\begin{document}"]
    for index, page in enumerate(pages, 1):
        if index > 1:
            parts.append(r"\clearpage")
        parts.extend([r"\begin{readingpage}",
                      r"\runninghead{" + data["date"] + "}{" + str(index) + "}{" + str(len(pages)) + "}",
                      r"\pagetitle{" + page["title"] + "}", page["body"], r"\end{readingpage}"])
    source = workdir / "bedtime-review.tex"
    source.write_text("\n".join(parts + [r"\end{document}"]))
    subprocess.run(["tectonic", "--keep-logs", "--outdir", str(workdir), str(source)], check=True)
    pdf = source.with_suffix(".pdf")
    printed = subprocess.check_output(["pdftotext", "-layout", str(pdf), "-"]).decode()
    extracted = printed.rstrip("\f\n").split("\f")
    if len(extracted) != len(pages):
        raise ValueError("Check reading-map pagination")
    for page, text in zip(pages, extracted):
        if "".join(page["title"].split()) not in "".join(text.split()):
            raise ValueError("Check the printed title and reading order for " + page["title"])
    print(f"{pdf}: {len(pages)} reading pages")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manuscript", type=Path, help="Trusted local UTF-8 JSON with TeX fragments")
    parser.add_argument("workdir", type=Path, help="Verified subject work directory")
    args = parser.parse_args()
    data = json.loads(args.manuscript.read_text())
    args.workdir.mkdir(parents=True, exist_ok=True)
    # Older two-book manuscripts already have a question/answer schema.
    layout = data.get("layout")
    if layout is None:
        layout = "worksheet" if data["pages"] and all("items" in p for p in data["pages"]) else "memory_map"
    if layout == "memory_map":
        print_reading_map(data, args.workdir)
        return
    if layout != "worksheet":
        raise ValueError("Unknown print layout: " + str(layout))
    for name, answers in [("practice", False), ("answers", True)]:
        tex, keys = booklet(data, answers)
        source = args.workdir / (name + ".tex")
        source.write_text(tex)
        subprocess.run(["tectonic", "--keep-logs", "--outdir", str(args.workdir), str(source)], check=True)
        pdf = source.with_suffix(".pdf")
        printed = subprocess.check_output(["pdftotext", "-layout", str(pdf), "-"]).decode()
        pages = printed.rstrip("\f\n").split("\f")
        found = re.findall(r"\[\s*([A-Z][0-9]{2})\s*\]", printed)
        if found != keys or len(pages) != len(data["pages"]):
            raise ValueError(f"{name}: inspect page breaks and recall IDs before delivery")
        for page, text in zip(data["pages"], pages):
            if re.findall(r"\[\s*([A-Z][0-9]{2})\s*\]", text) != [item["id"] for item in page["items"]]:
                raise ValueError(f"{name}: recall items spilled off their intended page")
        print(f"{pdf}: {len(pages)} pages, {len(keys)} matched IDs")


if __name__ == "__main__":
    main()
