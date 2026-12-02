"""Check personal performance attributions against the owner's typed evidence.

Free text is authored during review. These checks catch common contradictory
attributions; they never create an observation or infer a learner's outcome.
"""
import re

INDEPENDENT = "independent_correct"
HINTED = "corrected_after_hint"
EXERCISE = re.compile(r"(?<![A-Za-z0-9])(?:MATH[123]-[0-9]{4}-Q[0-9]+|Q[0-9]+|(?:GS|LA|PR)-[0-9]+)(?![A-Za-z0-9])")
INDEPENDENT_WORDS = re.compile(
    r"(?:无提示|未经提示|无需提示|没有提示|不经提示|"
    r"独立(?=(?:地|就|先|直接|已|能|做|作|完|算|答|求|选|写|推|得|验|检|找|判|识|使|启|迁|代|取|证|给|建|列|运|"
    r"说|解题|解出|化简|计算|指出|读|把|用|开始|画|尝试|转))|"
    r"自行(?:完成|得出|算出|写出)|(?:首答|首次作答|第一遍|一开始)(?:就|已|已经|时就|便)?"
    r"(?:正确|做对|答对|写对|写出|写全|完成|算对|算出))")
HINT_WORDS = re.compile(r"(?:提示|提醒|点拨)(?:之?后|下|才)|经(?:过)?(?:提示|提醒)")
NON_ASSERTION = re.compile(
    r"尚未|未(?:能|经验证|见|观察|确认|证明|展示|核实|验证)|没有(?:展示|证据|观察|确认)|"
    r"(?:不能|不可|不足以)(?:据此)?(?:判断|证明|说明|认定|算作|确认|视为)|"
    r"待(?:核|查|验|确认)|仍需(?:核|验|检)|(?:检查|检验|核对|确认|观察)能否|是否|能否|下次|下一题|尚待|还需验证")
NEGATIVE_END = re.compile(r"(?:尚?未|没能|没有|不能|无法|并非|并未|不算|不代表|不等于|不是)(?:能|算|视为|证明|说明|做到|完成|完全)?$")
AFTER_NEGATIVE = re.compile(r"(?:尚未|未能|仍待|待核|待验|尚待|不成立|有待|未验证|仍缺证据|错误)")
SEGMENTS = re.compile(r"[，,；;。！？!?\n]+")
LATER = re.compile(r"后来|另(?:一)?(?:题|次)|换题|后一次|后续同类题|再次")
COMPLETE = re.compile(r"(?:完整|全(?:部|链|程)|整(?:题|个|套))")


def clauses(summary):
    return [s.strip() for s in SEGMENTS.split(summary) if s.strip()]


def attribution(text):
    """Recognize affirmative learner attributions only, never mathematical independence."""
    for match in INDEPENDENT_WORDS.finditer(text):
        before, after = text[:match.start()], text[match.end():]
        if NON_ASSERTION.search(before) or NEGATIVE_END.search(before) or AFTER_NEGATIVE.search(after):
            continue
        # A hint followed by the learner's own calculation is still a prompted action.
        if HINT_WORDS.search(before) and match.group(0) in {"独立", "自行完成", "自行得出", "自行算出", "自行写出"}:
            return HINTED
        return INDEPENDENT
    for match in HINT_WORDS.finditer(text):
        if not NON_ASSERTION.search(text[:match.start()]) and not NEGATIVE_END.search(text[:match.start()]):
            return HINTED
    return None


def needs_check(row, field):
    return bool(row.get(field) or any(attribution(p) for p in clauses(row["short_summary"])))


# Strip attribution words before comparing operations. A shared “独立完成” must
# never be sufficient to pair two different mathematical actions.
GENERIC = re.compile(r"首答|第一次|这一次|另一次|本次|本题|这题|同类|后来|用户|学习者|已经|可以|能够|独立|"
                     r"没有提示|无提示|提示前|提示后|提醒后|之前|之后|本步|整题|全程|完整|正确|算完|检查|"
                     r"先查了?|核对|证明了?|写[全出对了]|算[出对了]|求[出对得]|得出|补[全上]|改正|订正|完成|得到了?")
TOKEN = re.compile(r"[一-龥]+|[A-Za-z][A-Za-z0-9_]+")
def operation_terms(text):
    cleaned = GENERIC.sub(" ", EXERCISE.sub(" ", text))
    words = TOKEN.findall(cleaned)
    return {word[i:i+2] for word in words if len(word) >= 2 for i in range(len(word)-1)}


def observation_candidates(observations, conversation):
    candidates = []
    for value in observations:
        if (not isinstance(value.get("question_ref"), str) or not isinstance(value.get("observation_id"), str)
                or not isinstance(value.get("user_turn_indices", []), list) or not isinstance(value.get("error_detail", ""), str)
                or not isinstance(value.get("related_formal_ids", []), list) or "outcome" not in value):
            raise ValueError("invalid_observation_fields")
        texts = [value.get("error_detail", "")]
        texts.extend(conversation[i]["text"] for i in value.get("user_turn_indices", [])
                     if type(i) is int and 0 <= i < len(conversation) and conversation[i]["role"] == "user")
        candidates.append({"id": value["observation_id"], "state": value["outcome"], "target": value["question_ref"],
                           "texts": texts, "coverage": None, "aliases": value.get("related_formal_ids", [])})
    return candidates


def check(row, candidates, *, prior="", field="summary_evidence"):
    """Bind each changed attribution to evidence for this point and this episode."""
    parts = clauses(row["short_summary"])
    bindings = row.get(field, [])
    if not isinstance(bindings, list):
        raise ValueError("summary_evidence_must_be_array")
    by_text = {}
    for binding in bindings:
        if (not isinstance(binding, dict) or not {"text", "evidence_id", "outcome"} <= set(binding)
                or set(binding) - {"text", "evidence_id", "outcome", "operation"}
                or binding["text"] not in parts or binding["text"] in by_text
                or binding["outcome"] not in {INDEPENDENT, HINTED, "wrong", "unresolved"}):
            raise ValueError("invalid_summary_evidence_binding")
        by_text[binding["text"]] = binding
    for part in parts:
        binding = by_text.get(part)
        state = attribution(part)
        if not binding and (not state or part in clauses(prior)):
            continue
        if binding:
            if state and state != binding["outcome"]:
                raise ValueError("summary_evidence_outcome_conflict:" + part)
            state = binding["outcome"]
        def names(candidate):
            return {candidate["target"], *candidate.get("aliases", [])} - {""}
        mentioned = set(EXERCISE.findall(part))
        named = {name for c in candidates for name in names(c) if
                 re.search(r"(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])", part)}
        if mentioned - named:
            raise ValueError("summary_evidence_question_mismatch:" + part)
        pool = [c for c in candidates if not named or names(c) & named]
        matches = [c for c in pool if c["state"] == state]
        if binding:
            matches = [c for c in matches if c["id"] == binding["evidence_id"]]
        else:
            # Mixed exercises or different operations cannot lend their outcome to this one.
            exact = [c for c in matches if part in c["texts"]]
            if exact:
                matches = exact
            elif len(pool) != 1:
                # In a legacy summary of two attempts the later success must share its
                # exact operation with the prompted attempt. Other steps stay separate.
                independent = [c for c in pool if c["state"] == INDEPENDENT]
                paired = (len(independent) == 1
                          and any(c["state"] == HINTED and c["target"] == independent[0]["target"] for c in pool)
                          and any(LATER.search(p) and attribution(p) == INDEPENDENT for p in parts))
                if paired and (state == HINTED or LATER.search(part)):
                    matches = [c for c in matches if c["target"] == independent[0]["target"]]
                else:
                    matches = []
        if len(matches) == 1:
            candidate = matches[0]
            terms = operation_terms(part)
            terms_by_id = {c["id"]: set().union(*(operation_terms(t) for t in c["texts"])) for c in pool}
            support = terms & terms_by_id[candidate["id"]]
            also = [terms & terms_by_id[c["id"]] for c in pool if c["state"] != state]
            operation = binding.get("operation") if binding else None
            if operation is not None:
                if (not isinstance(operation, str) or not operation_terms(operation) or operation not in part
                        or not any(operation in t for t in candidate["texts"])):
                    raise ValueError("summary_operation_not_in_source:" + part)
            if terms and (not support or any(support < peers for peers in also)):
                raise ValueError("summary_operation_not_in_source:" + part)
        if len(matches) != 1 or (matches[0]["coverage"] == "partial_operation" and COMPLETE.search(part)):
            raise ValueError("summary_requires_matching_evidence:" + part)



def check_review(updates, observations, conversation=()):
    if not all(isinstance(value, dict) for value in observations):
        raise ValueError("invalid_observation_fields")
    for row in updates:
        if not isinstance(row.get("short_summary"), str):
            raise ValueError("profile_text_required:short_summary")
        owned = [v for v in observations if v.get("concept_key") == row["concept_key"]]
        check(row, observation_candidates(owned, conversation), field="review_summary_evidence")


def check_maintenance(root, row, old, corrections, record_versions):
    import math_learning_profiles as profiles
    import math_memory_lifecycle as memory

    old = old or {}
    same_basis = (row.get("step_evidence", []) == old.get("step_evidence", [])
                  and old.get("evidence_record_versions") == record_versions
                  and row["source_refs"] == old.get("source_refs", [])
                  and not corrections)
    prior = old.get("short_summary", "") if same_basis else ""
    if (not row.get("summary_evidence") and not any(
            attribution(p) and p not in clauses(prior) for p in clauses(row["short_summary"]))):
        return
    candidates = []
    for step in row.get("step_evidence", []):
        state = INDEPENDENT if step["state"] == "independent_performed" else step["state"]
        texts = [step["scope"], *step["step_ids"]]
        user = step.get("user_evidence")
        if isinstance(user, list):
            texts.extend(atom["quote"] if isinstance(atom, dict) else atom for atom in user)
        elif isinstance(user, str):
            texts.append(user)
        candidates.append({"id": "step:" + profiles.digest(step), "state": state,
                           "target": "/".join(sorted(step["step_ids"])), "texts": texts,
                           "coverage": step.get("coverage")})
    key = row["concept_key"]
    cited = {(s["path"], s["sha256"]) for s in row["source_refs"]}
    pending = {tuple(c["target"].get(k) for k in ("event_id", "observation_sha256"))
               for c in corrections if c["concept_key"] == key and c["target_kind"] == "observation"}
    for item in memory._indexed_observations(root, [key]):
        oid = (item["event_id"], item["observation_sha256"])
        if oid in pending or not any((s["path"], s["sha256"]) in cited for s in item["source_refs"]):
            continue
        event = {"event_id": oid[0], "observations": [item["observation"]]}
        for observation in memory.apply_observation_corrections(root, [event], concept_key=key)[0]["observations"]:
            candidates.append({"id": "observation:" + ":".join(oid), "state": observation["outcome"],
                               "target": observation.get("question_ref") or observation.get("capture_event_id") or oid[0],
                               "texts": [observation.get("error_detail", ""), *(v["quote"] for v in item["user_evidence"] if isinstance(v, dict) and v.get("quote"))], "coverage": None})
    check(row, candidates, prior=prior)
