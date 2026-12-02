"""Look up printed problems and search the actual operations inside their worked answers."""
import json
import re
import unicodedata

from .common import BASE, LIBRARY, digest, read, ro


def normalize(text):
    return "".join(unicodedata.normalize("NFKC", text).lower().split())


def original_files(root, qid):
    with ro(root/LIBRARY/"papers.sqlite3") as conn:
        row = conn.execute("SELECT q.payload,t.payload FROM questions q JOIN teacher_material t "
                           "ON t.question_id=q.id WHERE q.id=?",(qid,)).fetchone()
    if row:
        question, teacher = (json.loads(value) for value in row)
    else:
        current = None
        for ref in read(root/LIBRARY/"verified-year-coverage.json").get("supplemental_records",[]):
            path=(root/ref["path"]).resolve()
            if not path.is_relative_to(root.resolve()) or digest(path.read_bytes())!=ref["sha256"]:
                raise ValueError("补充真题卷的登记与原件不同版")
            current=next((item for item in read(path)["records"] if item["question"]["id"]==qid),None)
            if current:
                break
        if current is None:
            raise KeyError("未找到这道原题")
        question,teacher=current["question"],current["teacher"]
    def verified(path, expected):
        target=(root/LIBRARY/path).resolve()
        if not target.is_relative_to((root/LIBRARY).resolve()) or not target.is_file():
            raise ValueError("缺少本科登记的原件")
        fingerprint=digest(target.read_bytes())
        if expected and fingerprint!=expected:
            raise ValueError("题面或解析原件已经换版")
        return {"path":str(target),"sha256":fingerprint}
    question_file=verified(question.get("question_image") or question["student_path"],
                           question.get("image_sha256"))
    references=[verified(teacher[key],teacher.get(sha_key)) for key,sha_key in (
        ("reference_path","reference_sha256"),("analysis_image","analysis_sha256"),("answers_image","answers_sha256"))
        if teacher.get(key)]
    return {"question":question_file,"answer":references}


def search(root, terms, *, qid=None, part=None):
    """One row per matching problem/part; locators are for the local lesson author."""
    needles = [normalize(t) for t in terms]
    if not qid and not needles:
        raise ValueError("请输入题号或要找的运算")
    if qid and re.fullmatch(r"(?:GS|LA|PR)-\d+",qid):
        from .reader import current
        q=current(root).question(qid)
        if q.get("held") or (part is not None and part not in q["parts"]):
            raise ValueError("错题身份或小问待核")
        scopes=[part] if part is not None else list(q["parts"])
        return {"view":"teacher","question":qid,"source":q["source"],"question_images":q.get("images",[]),
                "answer_images":q.get("solution_images",[]),
                "rows":[{"part":key,"statement":q["parts"][key],
                         "answer":q.get("part_solutions",{}).get(key) or (q.get("solution","") if not key else "")}
                        for key in scopes]}
    args = []
    query = ("SELECT qid,part,source_version,version,content FROM active "
             "JOIN editions USING(qid,part,version) WHERE qid GLOB 'MATH[123]-????-*' "
             "AND substr(qid,7,4)>='2010'")
    if qid:
        query += " AND qid=?"
        args.append(qid)
    if part is not None:
        query += " AND part=?"
        args.append(part)
    db = root/BASE/"goal/exam-work.sqlite3"
    rows = []
    with ro(db) as conn, ro(root/BASE/"index.sqlite3") as sources:
        for q, printed_part, source_version, edition, raw in conn.execute(query,args):
            detail = json.loads(raw)
            if detail.get("question") != q or detail.get("part") != printed_part:
                continue
            text = detail["statement"]
            found = []
            for step in detail["steps"]:
                fragments = [step["goal"],step.get("reasoning",""),*step.get("conditions",[]),
                             *step.get("calculation",[])]
                body = normalize(" ".join(fragments))
                matched = [term for term,needle in zip(terms,needles) if needle in body]
                if qid or matched:
                    found.append({"step":step["step_id"],"goal":step["goal"],"matched":matched,
                                  "conditions":step.get("conditions",[]),"calculation":step.get("calculation",[])})
            stem_hits = [term for term,needle in zip(terms,needles) if needle in normalize(text)]
            if not (qid or found or stem_hits):
                continue
            row = sources.execute("SELECT data FROM questions WHERE id=?",(q,)).fetchone()
            if not row or json.loads(row[0]).get("source_digest") != source_version:
                continue
            rows.append({"question":q,"part":printed_part,"statement":text,"statement_matches":stem_hits,
                         "source_version":source_version,"answer_edition":edition,"answer_steps":found})
    result={"schema":"math-transfer-printed-step-lookup/1","view":"teacher","rows":rows}
    if qid and rows:
        result["original_files"]=original_files(root,qid)
    return result
