"""Read one reviewed objective route; never infer a route or learner ability.

The maintenance owner materializes this cache. Runtime validates hot question
content and files, while source_refs retain the immutable review provenance.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import re

SCHEMA = 'math-question-short-routes-v1'
CACHE = Path('错题知识网络/个人知识点索引/选填技巧/已核逐题路线.json')
QUESTION_FIELDS = {
    'exam_corpus': ('id', 'group_name', 'year', 'original_label', 'question_type',
        'score', 'statement_md', 'question_image', 'student_path', 'source_provider',
        'source_quality', 'readiness', 'source_variant_notice'),
    'mock_papers': ('question_id', 'paper_id', 'number', 'display_order',
        'original_label', 'question_type', 'score', 'statement_md', 'options',
        'subquestions', 'student_path', 'student_assets', 'student_md', 'readiness',
        'source_locator'),
}
BLOCKED_GATES = {'native_hold', 'format_source_blocked', 'identity_alias', 'source_hold',
    'source_blocked', 'blocked_source'}
REF_FIELDS = ('path', 'sha256', 'role', 'json_pointer', 'source_json_path',
    'source_json_sha256', 'snapshot_path')
IDENTITY_FIELDS = ('identity_key', 'selected_version_id', 'source_json_path',
    'source_json_sha256', 'snapshot_path', 'json_pointer')
ROUTE_STRATEGIES = {'technique_first', 'normal_solution', 'normal_solution_first',
    'native_solution', 'standard_solution', 'direct_solution', 'technique', 'normal'}
PROCESS_FIELDS = ('full_process_md', 'solution_md', 'process_md', 'route_md', 'process', 'steps')
CONDITION_FIELDS = ('conditions', 'condition_checks', 'conditions_checked',
    'conditions_matched', 'condition_matching', 'condition_match_and_reason', 'applicability')
CHECK_FIELDS = ('solution_md', 'process_md', 'independent_solution_md', 'calculation',
    'steps', 'verified_conclusion', 'certainty_basis')
TEST_CHECK_FIELDS = ('determinacy_proof_md', 'uniqueness_proof_md', 'deterministic_uniqueness_md',
    'uniqueness_reason', 'uniqueness_proof', 'determinacy_basis', 'determinacy_proof', 'quick_check')
STOP_FIELDS = ('stop_loss_and_boundaries', 'stop_loss_or_failure_boundary',
    'boundary_and_stop_loss', 'stop_loss', 'scope_limitations', 'boundary')


def question_sha256(source, student_result):
    """Hash exactly the public question fields returned with teacher=False.

Use this helper when materializing source_guards; do not duplicate its encoding.
Teacher fields, personal history and this route reference never enter the hash.
"""
    value = {'source': source, 'question': {key: student_result[key]
        for key in QUESTION_FIELDS[source] if key in student_result}}
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(raw).hexdigest()


def _text(value, nonempty=False):
    valid = isinstance(value, str) or (isinstance(value, list)
        and all(isinstance(item, str) for item in value))
    return valid and (not nonempty or bool(value and any(str(item).strip()
        for item in ([value] if isinstance(value, str) else value))))


def _sha(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def _source_identity(row):
    refs = row.get('source_refs', [])
    if not isinstance(refs, list) or not refs or any(not isinstance(ref, dict)
            or not isinstance(ref.get('path'), str) or not _sha(ref.get('sha256')) for ref in refs):
        raise ValueError('review_source_refs_invalid')
    identity = row.get('review_identity', {})
    if not isinstance(identity, dict):
        raise ValueError('review_identity_invalid')
    return {'source_refs': [{key: copy.deepcopy(ref[key]) for key in REF_FIELDS if key in ref}
                           for ref in refs],
            'review_identity': {key: copy.deepcopy(identity[key]) for key in IDENTITY_FIELDS if key in identity}}


def _texts(value):
    """Copy authored text atoms intact; structured conditions keep every field."""
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [text for item in value for text in _texts(item)]
    if isinstance(value, dict) and value:
        return [json.dumps(value, ensure_ascii=False, separators=(',', ':'))]
    return []


def _unique(values):
    return list(dict.fromkeys(values))


def _concrete_route(value):
    # A strategy enum says which route to use, but contains no mathematical steps.
    if not _text(value, nonempty=True):
        return []
    return [text for text in _texts(value) if text.strip() not in ROUTE_STRATEGIES]


def _json_pointer(value, pointer):
    if not isinstance(pointer, str) or not pointer.startswith('/'):
        return None
    try:
        for piece in pointer[1:].split('/'):
            piece = piece.replace('~1', '/').replace('~0', '~')
            value = value[int(piece)] if isinstance(value, list) else value[piece]
        return value
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def _verified_selected_test(test, row_status):
    if not isinstance(test, dict):
        return False
    state = test.get('result_state', test.get('status'))
    if state is not None and not isinstance(state, str):
        return False
    accepted = {'verified_solution'}
    if row_status == 'conditional_source_interpretation':
        accepted.add('conditional_source_interpretation')
    if state is not None and state not in accepted:
        return False
    sufficient = [test[k] for k in ('sufficient_to_determine_answer',
        'sufficient_to_uniquely_determine_answer') if k in test]
    if any(value is False for value in sufficient):
        return False
    for field in CONDITION_FIELDS:
        conditions = test.get(field, [])
        conditions = conditions if isinstance(conditions, list) else [conditions]
        for condition in conditions:
            if isinstance(condition, dict) and (condition.get('satisfied') is False
                    or condition.get('status', condition.get('result')) in
                    ('failed', 'fail', 'not_matched', 'not_applicable', 'violated', 'blocked')):
                return False
    return state in accepted or any(value is True for value in sufficient)


def _project_authored_route(row):
    """Repair an enum-only derived route from explicitly selected, reviewed steps.

    This is a read projection. It never mutates the cache/business object, picks
    a new technique, concatenates unselected tests, or loosens source guards.
    Future materializers can call the same function after their review gates.
    """
    fields = ('short_route', 'conditions', 'checks', 'stop_loss')
    if _concrete_route(row.get('short_route')):
        return {field: copy.deepcopy(row.get(field)) for field in fields}
    business = row.get('selected_business_object')
    if not isinstance(business, dict):
        raise ValueError('selected_route_process_unavailable')
    preferred = business.get('preferred_route')
    selected_ids = []
    if isinstance(preferred, dict):
        for field in ('candidate_ids', 'candidate_id'):
            ids = preferred.get(field, [])
            ids = [ids] if isinstance(ids, str) else ids
            if not isinstance(ids, list) or any(not isinstance(x, str) or not x.strip() for x in ids):
                raise ValueError('selected_route_identity_invalid')
            selected_ids.extend(ids)
    selected_ids = _unique(selected_ids)
    tests = business.get('technique_tests', [])
    if not isinstance(tests, list):
        raise ValueError('selected_route_tests_invalid')
    selected = []
    for candidate in selected_ids:
        matches = [(i, test) for i, test in enumerate(tests)
                   if isinstance(test, dict) and test.get('candidate_id') == candidate]
        if len(matches) != 1 or not _verified_selected_test(matches[0][1], row.get('status')):
            raise ValueError('selected_route_test_not_verified')
        selected.append(matches[0])
    route = []
    route_paths = []
    if isinstance(preferred, dict):
        for field in PROCESS_FIELDS + ('route',):
            candidate = _concrete_route(preferred.get(field))
            if candidate:
                route = candidate
                route_paths = ['/preferred_route/' + field]
                break
    elif isinstance(preferred, str):
        route = _concrete_route(preferred)
        if route:
            route_paths = ['/preferred_route']
    if not route:
        if not selected:
            raise ValueError('selected_route_identity_missing')
        for index, test in selected:
            process = []
            for field in PROCESS_FIELDS + ('calculation',):
                process = _concrete_route(test.get(field))
                if process:
                    route_paths.append(f'/technique_tests/{index}/{field}')
                    break
            if not process:
                raise ValueError('selected_route_process_unavailable')
            route.extend(process)
    if not route:
        raise ValueError('selected_route_process_unavailable')

    selected_indices = {index for index, _test in selected}
    mapping = row.get('field_mapping', {})

    def preserved(field):
        # Where field provenance is known, exclude text copied from unselected
        # tests. Legacy independent cached fields remain intact otherwise.
        paths = mapping.get(field) if isinstance(mapping, dict) else None
        if not isinstance(paths, list):
            return _texts(row.get(field))
        values = []
        for pointer in paths:
            match = re.match(r'^/technique_tests/(\d+)(?:/|$)', pointer) if isinstance(pointer, str) else None
            if isinstance(pointer, str) and pointer.startswith('/technique_tests') and (
                    not match or int(match.group(1)) not in selected_indices):
                continue
            values.extend(_texts(_json_pointer(business, pointer)))
        return values

    projected = {field: preserved(field) for field in fields[1:]}
    for obj in [business, preferred] + [test for _index, test in selected]:
        if not isinstance(obj, dict):
            continue
        for field in CONDITION_FIELDS:
            projected['conditions'].extend(_texts(obj.get(field)))
        for field in STOP_FIELDS:
            projected['stop_loss'].extend(_texts(obj.get(field)))
    normal = business.get('normal_solution_check')
    if isinstance(normal, dict):
        for field in CHECK_FIELDS:
            projected['checks'].extend(_texts(normal.get(field)))
    else:
        projected['checks'].extend(_texts(normal))
    for _index, test in selected:
        for field in TEST_CHECK_FIELDS:
            projected['checks'].extend(_texts(test.get(field)))
    projected = {field: _unique(texts) for field, texts in projected.items()}
    projected['short_route'] = _unique(route)
    projected['technique_trace'] = {
        'schema': 'math-selected-route-projection-v1',
        'candidate_ids': selected_ids,
        'source_fields': route_paths,
        'review_status': row.get('status'),
        'policy': 'copy_explicitly_selected_verified_steps_only',
        'cache_written': False,
    }
    return projected


def _check_guards(row, source, question, library_root):
    guards = row.get('source_guards')
    if not isinstance(guards, list) or not guards or any(not isinstance(g, dict) for g in guards):
        raise ValueError('source_guards_required')
    contents = [g for g in guards if g.get('kind') == 'question_content']
    files = [g for g in guards if g.get('kind', 'file') == 'file']
    if len(contents) != 1 or not files or len(contents) + len(files) != len(guards):
        raise ValueError('question_content_and_file_guards_required')
    if any(not _sha(g.get('sha256')) for g in guards):
        raise ValueError('source_guard_hash_invalid')
    failures = []
    if contents[0]['sha256'] != question_sha256(source, question):
        failures.append({'kind': 'question_content', 'reason': 'question_content_changed'})
    library = Path(library_root).resolve()
    covered = set()
    for guard in files:
        relative = guard.get('path')
        if not isinstance(relative, str) or not relative:
            raise ValueError('source_guard_path_required')
        path = (library.parent / relative).resolve()
        if not path.is_relative_to(library):
            raise ValueError('source_guard_outside_native_library')
        covered.add(path)
        try:
            before = path.stat()
            actual = hashlib.sha256(path.read_bytes()).hexdigest()
            after = path.stat()
            unchanged = (before.st_size, before.st_mtime_ns, before.st_ctime_ns, before.st_ino) == (
                after.st_size, after.st_mtime_ns, after.st_ctime_ns, after.st_ino)
            if not unchanged or actual != guard['sha256']:
                failures.append({'kind': 'file', 'path': relative, 'reason': 'source_file_changed'})
        except OSError:
            failures.append({'kind': 'file', 'path': relative, 'reason': 'source_file_unavailable'})
    required = [question.get('student_path'), question.get('question_image')]
    required += question.get('student_assets', []) if source == 'mock_papers' else []
    missing = [str(path) for value in required if value
               and (path := (library.parent / value).resolve()) not in covered]
    if missing:
        if not failures:
            raise ValueError('hot_question_files_not_guarded')
        failures.append({'kind': 'file', 'reason': 'hot_question_guard_coverage_changed', 'paths': missing})
    return failures


def resolve(source, question, *, library_root, teacher=False):
    """Return a single candidate reference. Protected calls never read the cache."""
    if not teacher:
        return {'status': 'protected'}
    question_id = question.get('id') if source == 'exam_corpus' else question.get('question_id')
    base = {'question_id': question_id, 'source': source,
        'reference_role': 'candidate_method_reference', 'personal_evidence': False,
        'selection_policy': '核对当前题条件与用户要求；保留有效原路线和现有教学偏好。'}
    unavailable = lambda reason: {**base, 'status': 'not_available', 'reason': reason,
        'note': '此状态只说明本次未取得已核短路线参考，不表示本题不存在技巧。'}
    if source not in QUESTION_FIELDS or not isinstance(question_id, str):
        return unavailable('question_identity_unavailable')
    cache = Path(library_root).resolve().parent / CACHE
    try:
        payload = json.loads(cache.read_text())
    except FileNotFoundError:
        return unavailable('cache_missing')
    except (OSError, ValueError):
        return unavailable('cache_unreadable')
    if (not isinstance(payload, dict) or payload.get('schema') != SCHEMA
            or not isinstance(payload.get('batch_id'), str) or not payload['batch_id'].strip()
            or not isinstance(payload.get('records'), dict)):
        return unavailable('cache_contract_invalid')
    row = payload['records'].get(question_id)
    if row is None:
        return unavailable('question_not_matched')
    if not isinstance(row, dict) or row.get('question_id') != question_id or row.get('source') != source:
        return unavailable('review_identity_mismatch')
    try:
        identity = _source_identity(row)
        failures = _check_guards(row, source, question, library_root)
    except (ValueError, OSError):
        return unavailable('review_contract_invalid')
    base.update(batch_id=payload['batch_id'], review_status=row.get('status'), **identity)
    if failures:
        return {**base, 'status': 'source_changed', 'source_guard_failures': failures,
                'note': '当前输入与已核版本不同；保留原题读取，暂不返回旧短路线。'}
    status = row.get('status')
    native_hold = (question.get('readiness') != 'ready' if source == 'mock_papers' else
                   question.get('readiness') in {'source_hold', 'source_defect_confirmed'})
    if native_hold or status in BLOCKED_GATES or row.get('availability_gate') in BLOCKED_GATES:
        limits = row.get('source_limitations')
        if not _text(limits, nonempty=True):
            limits = question.get('warning') or '该条目的来源尚受限，当前不能据此给出确定答案。'
        return {**base, 'status': 'source_blocked', 'source_limitations': copy.deepcopy(limits),
                'availability_gate': row.get('availability_gate')}
    if status == 'no_applicable_verified_technique':
        return unavailable('review_did_not_select_short_route')
    gate = row.get('availability_gate')
    if gate and gate not in {'reviewed_reference_only', 'conditional_requires_explicit_interpretation'}:
        return unavailable('review_gate_not_accepted')
    if gate == 'conditional_requires_explicit_interpretation' and status != 'conditional_source_interpretation':
        return unavailable('conditional_interpretation_missing')
    if status not in {'verified_solution', 'conditional_source_interpretation'}:
        return unavailable('review_not_accepted')
    try:
        projected = _project_authored_route(row)
    except ValueError as exc:
        return unavailable(str(exc))
    if not all(_text(projected.get(field), nonempty=field in {'short_route', 'checks'})
               for field in ('short_route', 'conditions', 'checks', 'stop_loss')):
        return unavailable('review_route_incomplete')
    if status == 'conditional_source_interpretation' and not _text(projected['conditions'], nonempty=True):
        return unavailable('conditional_interpretation_missing')
    return {**base, 'status': 'conditional_reference' if status == 'conditional_source_interpretation'
            else 'available', **projected}
