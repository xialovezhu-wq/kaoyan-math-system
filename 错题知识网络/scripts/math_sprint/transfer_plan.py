"""Publish dated review plans and serve only the question surfaces admitted to them."""
from collections import defaultdict
from datetime import date
from pathlib import Path
import re
import shutil

from .common import BASE, digest, read, ro
from .goal.source_identity import WHOLE_IDENTITIES
from .goal.book_library import DB as BOOK_DB, home as book_home


def directory(root, day):
    if date.fromisoformat(day).isoformat() != day:
        raise ValueError("复习日期无效")
    return root / ".private/math-prestudy/days" / day / "transfer-review"


def current(root, day):
    folder = directory(root, day)
    metadata = read(folder / "current.json")
    version = metadata["version"]
    if not re.fullmatch("[0-9a-f]{64}", version):
        raise ValueError("题单版本无效")
    return folder / version, metadata


def display_meta(metadata, template_hash):
    day = metadata["date"]
    version = metadata["version"]
    return dict(subject="math",entity_key="topic-transfer-"+day, source_version=version, attempt_id="transfer-"+day,
                access_epoch=version[:32], content_hash=version, revision=metadata.get("revision",1),
                renderer_version="math-transfer-review/1", reader_template=template_hash, focus_anchors=[])


EXAM_ID = re.compile(r"MATH([123])-(\d{4})-.+")
SHARED_PARTS = {"shared_subquestion", "same_subquestion", "shared_subquestions", "same_subquestions",
                "same_printed_subquestion_1", "shared_subquestion_with_given_result", "same_calculation_permuted_options",
                "same_mathematical_demand_only", "question_contains_exam_calculation"}


def identity_links(root):
    whole, shared = defaultdict(set), defaultdict(list)

    def link(a, b, kind, pa, pb):
        if kind in WHOLE_IDENTITIES or kind in {"same_question", "same_mathematical_problem_permuted_options",
                                               "same_mathematical_problem_relabelled"}:
            whole[a].add(b)
            whole[b].add(a)
        elif kind in SHARED_PARTS:
            shared[a].append((pa, b))
            shared[b].append((pb, a))

    if root is not None:
        for path, table, cols in ((root/BASE/"index.sqlite3", "identities", "a,b,kind,parta,partb"),
                                  (book_home(root)/BOOK_DB, "source_overlap", "a,b,kind,pa,pb")):
            if path.is_file():
                with ro(path) as db:
                    if db.execute("select 1 from sqlite_master where name=?", (table,)).fetchone():
                        for row in db.execute(f"select {cols} from {table}"):
                            link(*row)
                    if table == "source_overlap" and db.execute("select 1 from sqlite_master where name='personal_binding'").fetchone():
                        for a,b in db.execute("select b.qid,w.example from personal_binding b join worked w on w.id=b.worked where b.part='' and w.example is not null"):
                            link(a,b,"same_question","","")
    return whole, shared


def family(ids, links):
    seen = set(ids)
    pending = list(seen)
    while pending:
        new = links.get(pending.pop(), set()) - seen
        seen.update(new)
        pending.extend(new)
    return seen


def check_exam_scope(qid, q, part, links):
    if qid != q["id"]:
        raise ValueError("题号与选题身份不符")
    declared = set(q["exam_identities"])
    if not all(isinstance(i,str) and EXAM_ID.fullmatch(i) for i in declared):
        raise ValueError("真题身份无效")
    whole, shared = links
    ids = family({qid, q["identity"], *declared}, whole)
    # Only a documented shared part propagates a restriction, not every other part of both questions.
    adjacent = set()
    for member in ids:
        for original_part, other in shared.get(member, []):
            marker = str(original_part or "")
            if not part or not re.fullmatch(r"[0-9]+(?:\.[a-z0-9]+)*", marker) or part == marker or part.startswith(marker+".") or marker.startswith(part+"."):
                adjacent.add(other)
    shared_exams = family(adjacent, whole)
    for identity in ids | shared_exams:
        match = EXAM_ID.fullmatch(identity)
        if not match:
            continue
        paper, year = match[1], int(match[2])
        if paper == "1" and year == 2024:
            raise ValueError("2024 数学一留卷，排除同题及共享小问：" + identity)
        if identity in ids and year < 2010:
            raise ValueError("真题年份或身份不符：" + identity)
        if paper == "1" and year > 2020 and identity not in q["proved_math1"]:
            raise ValueError("本年份数一缺本人作答：" + identity)


def selected_parts(plan):
    by_question = defaultdict(list)
    for forms in plan["topics"].values():
        for form in forms:
            part = form.get("part", "")
            parts = by_question[form["qid"]]
            if part not in parts:
                parts.append(part)
    return by_question


def student_surface(question, selected, part=None):
    """Project admitted text and images before returning any bytes to a student surface."""
    if not selected or (part is not None and part not in selected and "" not in selected):
        raise ValueError("小问未列入当前题单")
    parts = [part] if part is not None else selected
    if "" in parts:
        return {"statement": question["statement"], "images": question.get("images", []), "parts": parts}
    surfaces = question.get("part_surfaces", {})
    cropped = question.get("part_images", {})
    if any(not surfaces.get(p) for p in parts):
        from .corpus import scoped_parts
        surfaces = {**scoped_parts(question["statement"]), **surfaces}
    if any(not surfaces.get(p) for p in parts):
        raise ValueError("未取得本小问及其公共题设：" + question["id"])
    return {"statement": "\n\n".join(dict.fromkeys(surfaces[p] for p in parts)),
            "images": list(dict.fromkeys(i for p in parts for i in cropped.get(p, []))), "parts": parts}


def public_plan(plan):
    questions = {}
    for qid, selected in selected_parts(plan).items():
        q = plan["questions"][qid]
        display = student_surface(q, selected)
        allowed = q.get("part_surfaces", {}) if "" in selected else {
            p: student_surface(q, selected, p)["statement"] for p in selected}
        images = q.get("part_images", {})
        questions[qid] = {**q, **display, "part_surfaces": allowed,
                          "part_images": images if "" in selected else {p:images[p] for p in selected if p in images}}
    return {**plan, "questions": questions}


def validate(plan, root=None):
    links = identity_links(root)
    day = date.fromisoformat(plan["date"])
    questions = plan["questions"]
    if plan["schema"] != "math-transfer-review/1" or not plan["origins"]:
        raise ValueError("缺少复习来源")
    covered = set()
    for origin in plan["origins"]:
        if not origin["points"] or not origin["question"]:
            raise ValueError("缺少原题或个人断点")
        for point in origin["points"]:
            if not point["evidence"] or not point["topics"]:
                raise ValueError("个人断点缺证据或考法")
            for topic in point["topics"]:
                if not plan["topics"].get(topic):
                    raise ValueError("考法没有练习：" + topic)
                covered.add(topic)
    if covered != set(plan["topics"]):
        raise ValueError("部分题组没有个人来源")
    if set(plan.get("topic_order",plan["topics"])) != covered:
        raise ValueError("专题顺序与题单范围不一致")
    total = 0
    unique = set()
    for topic, forms in plan["topics"].items():
        titles = set()
        for form in forms:
            if form["title"] in titles or not form["match"]:
                raise ValueError("考法重复或缺少具体步骤：" + topic)
            titles.add(form["title"])
            q = questions[form["qid"]]
            if not q["statement"] or not q["source"] or not q["eligible"]:
                raise ValueError("代表题未通过题源或资格核验：" + q["id"])
            if q["last"] and (day - date.fromisoformat(q["last"])).days <= 7:
                raise ValueError("同题最近作答尚未超过七天：" + q["id"])
            part = form.get("part", "")
            check_exam_scope(form["qid"], q, part, links)
            if part and form.get("part_binding") != q["id"] + "/" + part:
                raise ValueError("缺少小问定位：" + q["id"])
            student_surface(q, [part])
            review = form.get("verification", {})
            if (review.get("qid") != q["id"] or review.get("part") != form.get("part","")
                    or not review.get("type")
                    or review.get("match_hash") != digest([q["id"],form.get("part",""),form["match"]])
                    or any(not re.fullmatch("[0-9a-f]{64}",review.get(k,""))
                           for k in ("problem_hash","answer_hash","receipt"))):
                raise ValueError("尚未分别核验本题面的来源和同一小问的解答：" + q["id"])
            unique.add(q["identity"])
            total += 1
    if "compression" in plan:
        short = plan["compression"]
        order = [form["qid"] for name in plan["topic_order"] for form in plan["topics"][name]]
        if (type(short["limit"]) is not int or short["limit"] != len(unique)
                or total != len(unique) or order != short["ordered_qids"] or set(order) != set(questions)):
            raise ValueError("精简题单的练习数、顺序与去重原题不一致")
        for origin in plan["origins"]:
            for point in origin["points"]:
                assigned = point.get("practice_ids", [])
                available = {f["qid"] for name in point["topics"] for f in plan["topics"][name]}
                if not assigned or not set(assigned) <= available:
                    raise ValueError("错步没有对应到本轮实际保留的练习")
    return dict(origins=len(plan["origins"]), topics=len(covered), forms=total, questions=len(unique))


def lookup(root, day, *, topic=None, qid=None, part=None):
    folder, meta = current(root, day)
    if not topic and not qid:
        return {**meta, "entity_key":"topic-transfer-"+day, "path":str(folder/"plan.json")}
    plan = read(folder/"plan.json")
    if topic:
        forms = plan["topics"][topic]
        return {"date":day, "topic":topic, "forms":forms,
                "sources":[o["question"]["id"] for o in plan["origins"]
                           if any(topic in p["topics"] for p in o["points"])]}
    question = plan["questions"][qid]
    surface = student_surface(question, selected_parts(plan).get(qid), part)
    return {"date":day, "view":"protected", "question":question["label"], "qid":qid,
            **surface, "images":[str(folder/i) for i in surface["images"]]}


def publish(root, packet, day):
    from math_study_session import atomic
    packet = Path(packet)
    plan = read(packet)
    if plan["date"] != day:
        raise ValueError("材料与目标题单日期不同")
    summary = validate(plan, root)
    images = {ref for q in [*plan["questions"].values(), *[o["question"] for o in plan["origins"]]]
              for ref in q.get("images", [])}
    images.update(ref for q in plan["questions"].values() for pics in q.get("part_images", {}).values() for ref in pics)
    version = digest(plan)
    folder = directory(root, day)
    target = folder / version
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    for ref in images:
        if not re.fullmatch(r"[0-9a-f]{64}\.(?:png|jpe?g|webp)", ref):
            raise ValueError("题图引用无效")
        original = packet.parent / "images" / ref
        if digest(original.read_bytes()) != ref.split(".")[0]:
            raise ValueError("题图版本已改变：" + ref)
        dest = target / ref
        if not dest.is_file() or digest(dest.read_bytes()) != ref.split(".")[0]:
            shutil.copyfile(original, dest)
    atomic(target / "plan.json", plan)
    previous = read(folder/"current.json") if (folder/"current.json").exists() else {}
    revision = previous.get("revision", int(bool(previous))) + int(previous.get("version") != version)
    metadata = dict(schema=plan["schema"], date=day, version=version, revision=revision,
                    state="prepared_not_studied", **summary)
    atomic(folder / "current.json", metadata)
    return metadata


def question_card(root, node, expected, route):
    _, day, locator = node.split(".", 2)
    key, _, part = locator.partition("~")
    folder, _ = current(root, day)
    plan = read(folder / "plan.json")
    q = plan["questions"][key]
    if expected != key or route not in (None, "main"):
        raise ValueError("题卡与已选题目不一致")
    surface = student_surface(q, selected_parts(plan).get(key), part or None)
    parts = surface["parts"]
    label = q["label"] + (" · 第 " + "、".join(parts) + " 问" if "" not in parts else "")
    return dict(node=node,qid=key,label=label,title=label,part=part,route_id="main",step_ids=["statement"],
                step_parts=[p or "whole_question" for p in parts],focus_step_ids=["statement"],practice_only=True,
                statement=surface["statement"],images=["/math/sprint/transfer-image?date="+day+"&id="+i for i in surface["images"]])
