"""Resolve the requested scope from student surfaces and existing math catalogs."""

from contextlib import closing
from pathlib import Path
import re

import math_mock_papers
import math_papers
from math_prestudy_sources import concepts, digest, file_hash, inside, read, ro


def ref(path, expected=None):
    path = Path(path).expanduser().resolve()
    actual = file_hash(path)
    if expected and actual != expected:
        raise ValueError("source_hash_mismatch:" + str(path))
    return {"path": str(path), "sha256": actual}


def queue_signature(path):
    doc = read(path)
    return digest(
        [
            doc["queue_id"],
            doc.get("validated_selection_sha256"),
            [
                [
                    r.get(k)
                    for k in (
                        "position",
                        "item_id",
                        "question_id",
                        "question_surface",
                        "question_sha256",
                        "formal_id",
                    )
                ]
                for r in doc["questions"]
            ],
        ]
    )


def material_hash(source):
    path = Path(source["path"])
    if source.get("projection") == "queue_membership":
        return queue_signature(path) if path.is_file() else None
    return file_hash(path)


def strings(values):
    if not isinstance(values, list) or any(not isinstance(v, str) or not v.strip() for v in values):
        raise ValueError("string_list_required")
    return list(dict.fromkeys(values))


def make_item(
    question,
    part="",
    *,
    labels=(),
    operation="",
    basis="",
    conditions=(),
    sources=(),
    formal=None,
    unresolved=None,
    aliases=(),
    prerequisites=(),
    statement="",
    public_image=None,
):
    if not isinstance(question, str) or not question.strip() or not isinstance(part, str):
        raise ValueError("question_and_part_required")
    return {
        "id": "I-" + digest([question, part])[:20],
        "question": question,
        "part": part,
        "formal_id": formal,
        "concepts": strings(list(labels)),
        "operation": operation,
        "basis": basis,
        "conditions": strings(list(conditions)),
        "aliases": strings(list(aliases)),
        "prerequisites": strings(list(prerequisites)),
        "sources": list(sources),
        "gap": unresolved,
        "statement": statement,
        "public_image": public_image,
    }


def align_annotations(root, rows):
    """Map literal catalog labels inside verified question annotations, retaining uncovered operations."""
    if not (root / concepts.INDEX).is_file():
        return rows
    with ro(root / concepts.INDEX) as c:
        labels = [
            (name, concepts.normalize(name))
            for (name,) in c.execute("select label from concepts order by length(label) desc,label")
        ]
    for row in rows:
        annotations = row["concepts"]
        terms = annotations or ([row["operation"]] if row["part"] else [])
        mapped = []
        missing = []
        matches = []
        for term in terms:
            normalized = concepts.normalize(term)
            found = []
            for name, token in labels:
                if (
                    len(token) < 2
                    or token not in normalized
                    or any(token in concepts.normalize(previous) for previous in found)
                ):
                    continue
                if (
                    len(token) == 2
                    and normalized != token
                    and token not in concepts.normalize(row["operation"])
                ):
                    continue
                found.append(name)
            if not found:
                missing.append(term)
            for name in found:
                if name not in mapped:
                    mapped.append(name)
                matches.append(
                    {"annotation": term, "catalog_label": name, "basis": "literal_in_registered_scope"}
                )
        row["mapped_annotations"] = matches
        row["unmapped_annotations"] = missing
        if mapped:
            row["concepts"] = mapped
            if row["part"] and row["gap"] == "subquestion_mapping_requires_original":
                row["gap"] = None
        row["aliases"] = list(dict.fromkeys([*row["aliases"], *annotations]))
    return rows


def exam_items(root, year, group):
    lib = root / "真题数据库"
    with closing(math_papers.connect(lib)) as c:
        if not c.execute("select 1 from papers where group_name=? and year=?",(group,year)).fetchone():
            from math_sprint import papers as sprint
            from math_sprint.common import BASE
            if (root/BASE/"index.sqlite3").is_file():
                atlas=sprint.current(root)
                for v in sprint.paper_plan(root,f"{group}-{year}"):
                    yield make_item(v["qid"],v["part"],labels=[atlas.nodes[i][0] for i in v["maps"]],
                        operation=v["first_operation"],sources=[ref(root/v["source"])],basis=v["source"],
                        statement=v["statement"],unresolved=v["gap"])
                return
        paper = math_papers.paper(c, group, year, root=lib)
        for q in paper["questions"]:
            qid = q["id"]
            row = math_papers.question(c, qid, teacher=False, root=lib)
            topics = [
                t[0]
                for t in c.execute(
                    "select t.name from question_topics qt join topics t using(topic_id) "
                    "where qt.question_id=? and qt.role='primary' order by t.name",
                    (qid,),
                )
            ]
            paths = [
                ref(lib / "catalog.json"),
                ref(lib / "papers.sqlite3"),
                ref(Path(row["student_path"])),
            ]
            if row.get("question_image"):
                paths.append(ref(Path(row["question_image"])))
            text = row.get("statement_md") or ""
            parts = split_parts(text)
            for part, action in parts:
                labels = topics if not part else []
                gap = (
                    "source_on_hold"
                    if not row.get("practice_eligible", True)
                    else "subquestion_mapping_requires_original"
                    if part and not labels
                    else "image_subquestions_require_inspection"
                    if not text.strip()
                    and q["question_type"]
                    not in ("single_choice", "choice", "fill_blank", "fill", "选择题", "填空题")
                    else None
                )
                yield make_item(
                    qid,
                    part,
                    labels=labels,
                    operation=action or "",
                    sources=paths,
                    basis="原卷题面及原题主题索引；整题主题仅作候选",
                    unresolved=gap,
                    statement=action,
                    public_image=row.get("question_image") if not part else None,
                )


def split_parts(text):
    markers = list(
        re.finditer(r"(?:^|[\s；;。])(?:\(([1-9]|I{1,3}|Ⅳ|Ⅰ|Ⅱ|Ⅲ)\)|（([一二三四1-9ⅠⅡⅢ]+)）)", text)
    )
    if not markers:
        return [("", text)]
    return [
        (
            m.group(1) or m.group(2),
            text[m.end() : markers[i + 1].start() if i + 1 < len(markers) else None].strip(),
        )
        for i, m in enumerate(markers)
    ]


def mock_items(root, number):
    lib = root / "套卷数据库"
    entry, rows = math_mock_papers.student_rows(number, lib)
    # Read topic annotations locally. Teacher text never enters the teaching payload.
    annotation = math_mock_papers.safe_path(lib, entry["teacher_json"])
    by_id = {q["question_id"]: q.get("topics", []) for q in read(annotation)["questions"]}
    for row in rows:
        topics = by_id.get(row["question_id"], [])
        labels = [
            s
            for t in topics
            if t.get("role") == "primary"
            for s in [*t.get("specific_points", []), t.get("path", "").split("/")[-1]]
            if s
        ]
        refs = [
            ref(math_mock_papers.safe_path(lib, path))
            for path in [entry["student_json"], row["student_path"], *row["student_assets"]]
        ]
        refs.append(ref(annotation))
        for p in row["subquestions"] or [{"label": "", "statement_md": row["statement_md"]}]:
            # Whole-question annotation does not assign one sibling's method to another.
            part = p["label"].strip("()（）")
            surface = p["statement_md"]
            if not part:
                surface += "".join(
                    "\n" + o["label"] + ". " + o["content_md"] for o in row.get("options", [])
                )
            yield make_item(
                row["question_id"],
                part,
                labels=[] if part else labels,
                operation=p["statement_md"],
                basis="已登记学生题面与原库标注",
                sources=refs,
                statement=surface,
                unresolved="source_on_hold"
                if row["readiness"] != "ready"
                else "subquestion_mapping_requires_original"
                if part
                else None,
            )


def supplied(raw, base, *, source=None):
    if not isinstance(raw, dict) or raw.get("subject", "math") != "math":
        raise ValueError("math_item_required")

    def material(p):
        path = Path(p["path"])
        return ref(path if path.is_absolute() else base / path, p.get("sha256"))

    refs = [material(r) for r in raw.get("sources", [])]
    if source:
        refs.append(source)
    row = make_item(
        raw["question"],
        raw.get("part", ""),
        labels=strings(raw.get("concepts", [])),
        operation=raw.get("operation", ""),
        conditions=strings(raw.get("conditions", [])),
        basis=raw.get("basis", ""),
        prerequisites=strings(raw.get("prerequisites", [])),
        aliases=strings(raw.get("aliases", [])),
        formal=raw.get("formal_id"),
        unresolved=raw.get("gap"),
        sources=refs,
        statement=raw.get("public_statement", ""),
    )
    if raw.get("prepared_lesson"):
        lesson = raw["prepared_lesson"]
        fields = ("prompt","conclusion","personal_evidence","teaching_style","source_version")
        if not all(isinstance(lesson.get(k), str) and lesson[k].strip() for k in fields):
            raise ValueError("incomplete_scoped_lesson")
        row["prepared_lesson"] = {k: lesson[k] for k in fields}
        row["prepared_lesson"]["binding"] = lesson_binding(row)
    return row


def lesson_binding(row):
    return digest([row[k] for k in ("question","part","concepts","operation","conditions","statement","sources")])


def resolve_scope(root, args):
    if args.scope_file:
        path = args.scope_file.resolve()
        doc = read(path)
        if doc.get("subject") != "math" or doc.get("kind") not in ("paper", "topic", "queue"):
            raise ValueError("math_scope_kind_required")
        original = ref(path)
        items = [supplied(v, path.parent, source=original) for v in doc["items"]]
        return doc["kind"], doc["title"], items, [original]
    if args.queue:
        qid = args.queue
        if not re.fullmatch(r"[\w.-]+", qid) or qid in (".", ".."):
            raise ValueError("invalid_queue")
        folder = root / "数学一回滚复习系统/当前学习队列" / qid
        doc = read(folder / "queue.json")
        if doc["queue_id"] != qid:
            raise ValueError("queue_identity_mismatch")
        items = []
        for row in doc["questions"]:
            surface = inside(folder, row["question_surface"])
            items.append(
                make_item(
                    row["question_id"],
                    formal=row.get("formal_id"),
                    sources=[ref(surface, row.get("question_sha256"))],
                    public_image=str(surface),
                    basis="原队列已验题面",
                    unresolved="confirm_operation_and_parts",
                )
            )
        queue_path = folder / "queue.json"
        return (
            "queue",
            qid,
            items,
            [
                {
                    "path": str(queue_path),
                    "projection": "queue_membership",
                    "sha256": queue_signature(queue_path),
                }
            ],
        )
    if args.mock:
        return (
            "paper",
            f"数学一预测8套卷·第{args.mock}套",
            align_annotations(root, list(mock_items(root, args.mock))),
            [],
        )
    if args.year:
        return (
            "paper",
            f"{args.year} 年{args.group}",
            align_annotations(root, list(exam_items(root, args.year, args.group))),
            [],
        )
    if args.topic:
        return (
            "topic",
            args.topic,
            [
                make_item(
                    "topic:" + args.topic,
                    labels=[args.topic],
                    operation=args.topic,
                    basis="用户指定板块",
                )
            ],
            [],
        )
    raise ValueError("exact_scope_required")


def route_request(args):
    """Resolve unambiguous declarations. An attachment is bound by its explicit scope file."""
    message = re.sub(r"\s+", "", args.request).strip("。！？!?，,")
    if re.search(r"独立复盘|项目[Bb]复盘|逐题测验", message):
        return {"status": "ordinary_skill", "skill": "kaoyan-independent-review"}
    if args.scope_file or args.queue or args.topic or args.year or args.mock:
        args.action = "prepare"
        return
    if message.startswith(("继续", "接着")):
        args.action = "resume"
        return
    if re.search(r"(?:选|推荐|备).{0,8}(?:五|5)题|晨练选题", message):
        return {"status": "ordinary_skill", "skill": "kaoyan-math-warmup"}
    years = re.findall(r"(?:19|20)\d\d", message)
    groups = re.findall(r"数(?:学)?([一二三])", message)
    if years and groups:
        if len(set(years)) != 1 or len(set(groups)) != 1:
            return {"status": "exact_paper_identity_required"}
        args.year, args.group, args.action = int(years[0]), "数学" + groups[0], "prepare"
        return
    mock = re.search(r"第([一二三四五六七八1-8])套", message)
    if mock and ("预测" in message or "8套卷" in message or "八套卷" in message):
        token = mock.group(1)
        args.mock = int(token) if token.isdigit() else "一二三四五六七八".index(token) + 1
        args.action = "prepare"
        return
    if "卷" in message or "题单" in message:
        return {"status": "exact_source_required", "accepted": ["已选原卷", "scope-file", "年份和卷种", "已验队列"]}
    match = re.fullmatch(r"(?:我)?(?:今天|今日)?(?:想|要)?(?:学习|学|复习|做)(.+?)(?:这个板块|这一板块|板块|专题)?", message)
    if match and match[1] not in ("数学","考研数学","习") and not re.search(r"这道题|这题|第.{1,4}题", match[1]):
        args.topic, args.action = match[1].strip("《》「」“”"), "prepare"
        return
    return {"status": "ordinary_skill", "skill": "kaoyan-math-question-worker"}
