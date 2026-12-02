#!/usr/bin/env python3
"""Render the math solution outline from short, already-authorized data."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
from html import escape
import json
from pathlib import Path
import re
import sys
import time

from math_sidebar import standalone, write_page


ASSETS = Path(__file__).resolve().parents[1] / "assets"
from math_typography import FormulaBatch, typeset


def required_text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonempty string")
    return value


def render_formulas(formulas):
    return typeset([{"latex":latex, "display":True} for latex in formulas])


def fill_template(name, values):
    template = (ASSETS / name).read_text()
    return re.sub(r"__([A-Z_]+)__", lambda match: values[match[1]], template)


def method_structure(method):
    """Keyless paths are valid only while the ordered method tree can be identified."""
    explicit = set()

    def signature(node):
        label = required_text(node.get("label"), "method.label")
        key = node.get("step_id")
        if key is not None:
            if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key) or key in explicit:
                raise ValueError("method.step_id must be a unique identifier within this method")
            explicit.add(key)
        children = node.get("children", [])
        if not isinstance(children, list):
            raise ValueError("method.children must be a list")
        # Equal, unnamed siblings cannot be distinguished by label after a reorder.
        counts = Counter(c.get("label") for c in children if c.get("step_id") is None)
        branches = [(signature(c), c if c.get("step_id") is None and counts[c["label"]] > 1 else None)
                    for c in children]
        return key, label, branches

    raw = json.dumps(signature(method), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def render_method_mapping(flow_id, title, method, *, live=False, detail_nodes=None):
    batch = FormulaBatch()
    structure = method_structure(method)
    cards = {}

    def render_item(item, field):
        label = item.get("label", "")
        latex = item.get("latex", "")
        if not isinstance(label, str) or not isinstance(latex, str) or not (label.strip() or latex.strip()):
            raise ValueError(f"{field} must contain a label or a formula")
        text = f'<span class="mapping-text">{batch.prose(label)}</span>' if label.strip() else ""
        if not latex.strip():
            return text
        token = batch.mark(latex)
        return f'{text}<span class="mapping-equation">{token}</span>'

    def render_node(node, path="0", depth=0):
        step_key = "id-" + node["step_id"] if node.get("step_id") else f"tree-{structure}-{path}"
        label = batch.prose(required_text(node.get("label"), "method.label"))
        preview = render_item(node["process"], "method.process")
        sections = []
        for key, heading in (("calculation", "计算细节"), ("formulas", "基本公式"), ("conclusions", "二级结论")):
            items = node.get(key, [])
            if not isinstance(items, list) or (key == "calculation" and not items):
                raise ValueError(f"method.{key} must be a list with the calculation or check for this step")
            if items:
                body = "".join(f'<p>{render_item(item, key)}</p>' for item in items)
                sections.append(f'<div class="mapping-section"><h3>{heading}</h3>{body}</div>')

        details = "".join(sections)
        if detail_nodes is not None and node.get("step_id"):
            # The overview and the focused calculation share the actual typeset items.
            def item_data(item):
                return {k: item[k] for k in ("label", "latex") if k in item}
            raw = {"process": item_data(node["process"])}
            raw.update({k: [item_data(item) for item in node[k]]
                        for k in ("calculation", "formulas", "conclusions") if k in node})
            cards[node["step_id"]] = {"title": node["label"], "mainline": raw,
                                      "html": '<div class="mapping-preview">'+preview+'</div>'+details}
        children = node.get("children", [])
        branches = ""
        if children:
            branches = '<ul role="list">' + "".join(
                render_node(child, f"{path}-{i}", depth + 1) for i, child in enumerate(children)
            ) + "</ul>"
        return (
            f'<li style="--depth:{depth}"><div class="mapping-row" data-step-key="{step_key}">'
            f'<div class="mapping-method"><span class="mapping-label">{label}</span></div>'
            '<span class="mapping-arrow" aria-hidden="true"></span>'
            '<details class="mapping-process"><summary class="cursor-interaction">'
            f'<span class="mapping-preview">{preview}</span>'
            '<span class="mapping-chevron" aria-hidden="true"></span></summary>'
            f'<div class="mapping-detail">{details}</div></details></div>{branches}</li>'
        )

    rows = render_node(method)
    rows, *bodies = batch.finish_many([rows, *(card["html"] for card in cards.values())])
    for (step, card), body in zip(cards.items(), bodies):
        detail_nodes[step] = {**card, "html": body}
    fragment = fill_template("method-mapping.html", {"FLOW_ID": flow_id, "TITLE": escape(title), "ROWS": rows})
    if live:
        return fragment
    # File exports also work offline. The live reader loads each asset once per document.
    style = (ASSETS / "method-mapping.css").read_text()
    script = (ASSETS / "method-mapping.js").read_text()
    return f"{fragment}\n<style>{style}</style>\n<script>{script}</script>"


def render(data, *, live=False, detail_nodes=None):
    flow_id = required_text(data.get("id"), "id")
    if not re.fullmatch(r"[a-z][a-z0-9-]*", flow_id):
        raise ValueError("id must use lowercase ASCII letters, digits and hyphens")
    title = required_text(data.get("title"), "title")
    if "method" in data:
        if "steps" in data:
            raise ValueError("provide either method or steps")
        return render_method_mapping(flow_id, title, data["method"], live=live, detail_nodes=detail_nodes)
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a nonempty list")

    formulas = []
    for step in steps:
        required_text(step.get("label"), "step.label")
        required_text(step.get("title", step["label"]), "step.title")
        blocks = step.get("formulas", [])
        if not isinstance(blocks, list):
            raise ValueError("step.formulas must be a list")
        for block in blocks:
            formulas.append(required_text(block.get("latex"), "formula.latex"))
            if not isinstance(block.get("label", ""), str):
                raise ValueError("formula.label must be a string")
        if not isinstance(step.get("note", ""), str):
            raise ValueError("step.note must be a string")

    rendered = iter(render_formulas(formulas))
    bodies = []
    buttons = []
    panels = []
    for index, step in enumerate(steps):
        blocks = []
        for block in step.get("formulas", []):
            label = escape(block.get("label", ""))
            heading = f'<div class="text-small">{label}</div>' if label else ""
            blocks.append(f'<div class="formula-group">{heading}{next(rendered)}</div>')
        note = escape(step.get("note", ""))
        if note:
            blocks.append(f'<div class="flow-note text-small">{note}</div>')
        body = "\n".join(blocks)
        bodies.append(body)
        pressed = str(index == 0).lower()
        label = escape(step["label"])
        step_title = escape(step.get("title", step["label"]))
        buttons.append(
            f'<button class="btn btn-block" type="button" aria-pressed="{pressed}" '
            f'aria-controls="{flow_id}-detail">{label}</button>'
        )
        panels.append(f'<template data-title="{step_title}">{body}</template>')

    values = {
        "FLOW_ID": flow_id,
        "TITLE": escape(title),
        "BUTTONS": '<span class="flow-arrow" aria-hidden="true">→</span>'.join(buttons),
        "COLUMNS": " auto ".join(["minmax(0, 1fr)"] * len(steps)),
        "FIRST_TITLE": escape(steps[0].get("title", steps[0]["label"])),
        "FIRST_BODY": bodies[0],
        "PANELS": "\n".join(panels),
    }
    return fill_template("horizontal-math-flow.html", values)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="-", help="JSON file or - for stdin")
    parser.add_argument("--output", type=Path, help="Explicit standalone file export")
    parser.add_argument("--present-mode",choices=("update_only","present"),default="present")
    parser.add_argument("--figure", type=Path, help="Optional local math-renderer fragment approved for this same question and stage")
    args = parser.parse_args()
    started = time.perf_counter()
    try:
        source = sys.stdin.read() if args.input == "-" else Path(args.input).read_text()
        data = json.loads(source)
        if args.output is None:
            if args.figure:
                raise ValueError("publish a scope-bound visual section for a live figure")
            from math_page import execute
            result, status = execute("upsert", data, args.present_mode)
            print(json.dumps(result, ensure_ascii=False))
            return status
        fragment = render(data)
        if args.figure:
            fragment += "\n" + args.figure.read_text(encoding="utf-8")
        output = args.output.expanduser().resolve()
        write_page(output, standalone(data["title"], fragment))
        print(json.dumps({
            "status": "rendered", "path": str(output), "delivery": "file_export",
            "elapsed_ms": round((time.perf_counter() - started) * 1000),
        }, ensure_ascii=False))
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as error:
        print(json.dumps({"status": "error", "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
