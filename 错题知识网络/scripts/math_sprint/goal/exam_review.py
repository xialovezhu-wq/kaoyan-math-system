"""Publish verified exam-review examples through the native sprint reader."""

from base64 import b64encode
from pathlib import Path

from ..common import digest
from ..papers import Task, plan_for
# Reviewed private case bindings are supplied by the host.
REVIEWS = {}
SOURCES = [Path(__file__), *(Path(review.__file__) for review in REVIEWS.values())]
CURRENT_VERSIONS = {
    form["qid"]: form["version"]
    for review in REVIEWS.values() for form in review.FORMS if form.get("current_attempt")
}


def open_attempts(atlas, day, paper):
    plan = plan_for(atlas.root, day, paper)
    if not plan:
        return []
    task = Task(atlas.root, plan["session"])
    states = task.load()[0].get("items", {}) if task.pointer.is_file() else {}
    opened = []
    for item in plan["items"]:
        expected = CURRENT_VERSIONS.get(item["qid"])
        state = states.get(item["item"], {})
        if (expected and item["part"] == "" and item.get("source_digest") == expected
                and state.get("state") == "open" and state.get("view") in ("after_attempt", "direct")):
            opened.append(item["qid"])
    return sorted(opened)


def question_image(root, assets):
    for asset in assets:
        path = (root / asset["path"]).resolve()
        if not path.is_relative_to(root) or path.suffix != ".png" or not path.is_file():
            continue
        image = path.read_bytes()
        if digest(image) == asset["sha"]:
            return "data:image/png;base64," + b64encode(image).decode("ascii")
    return None


def exam_map(atlas, point, guard, opened):
    review = REVIEWS.get(point)
    if not review:
        return None
    forms = []
    for form in review.FORMS:
        qid = form["qid"]
        if qid in guard and qid not in opened:
            continue
        question = atlas.question(qid)
        version = question.get("source_digest") if question.get("kind") == "exam" else question.get("sha")
        if question.get("held") or not version or version != form["version"]:
            continue
        part = form.get("part")
        if part:
            statement = question.get("parts", {}).get(part)
            images = question.get("part_images", {}).get(part, [])
        else:
            statement = question["statement"]
            images = question.get("images", [])
        if not statement:
            continue
        photo = question_image(atlas.root, images)
        forms.append({**form, "statement": statement, "image": photo})
    result = {"title": review.TITLE, "forms": forms}
    if section_title := getattr(review, "SECTION_TITLE", None):
        result["section_title"] = section_title
    if concept_map := getattr(review, "CONCEPT_MAP", None):
        result["concept_map"] = concept_map
    return result
