#!/usr/bin/env python3
"""Read-only local exam library. Reading is never a learning/exposure event."""
from __future__ import annotations
import argparse
import hashlib
import json
import sqlite3
import sys
from pathlib import Path
import math_exam_context
import math_question_routes

PROJECT = Path(__file__).resolve().parents[2]
LIBRARY = PROJECT / '真题数据库'

def connect(root=LIBRARY):
    path = Path(root) / 'papers.sqlite3'
    if not path.is_file():
        raise FileNotFoundError(f'真题数据库尚未构建：{path}')
    conn = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA query_only=ON')
    return conn

def metadata(conn):
    return {row['key']: json.loads(row['value']) for row in conn.execute('SELECT * FROM metadata')}


def _source_stamp(path):
    stat = path.stat()
    return (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_ino)


def _frequency_not_ready(identity, reason, **details):
    return {'schema': math_exam_context.ANNOUNCEMENT_SCHEMA, 'status': 'not_ready',
            'question_id': identity, 'binding_source': 'current_question_topics',
            'status_label': '本题考频资料暂未就绪', 'reason': reason, **details}


def teacher_frequency(conn, identity, root=LIBRARY, expected_question=None):
    """Read current question-bound statistics without relying on a concept query.

    This optional teacher field never blocks the existing teacher material API.
    No learning/exposure data is written; student reads do not invoke it.
    """
    root = Path(root).resolve()
    own_transaction = not conn.in_transaction
    try:
        db_path = root / 'papers.sqlite3'
        databases = {row['name']: row['file'] for row in conn.execute('PRAGMA database_list')}
        if Path(databases.get('main', '')).resolve() != db_path.resolve():
            return _frequency_not_ready(identity, 'database_root_mismatch')
        data_version = conn.execute('PRAGMA data_version').fetchone()[0]
        if own_transaction:
            conn.execute('BEGIN')
        current = conn.execute('SELECT id,group_name,year,source_quality,readiness,payload '
                               'FROM questions WHERE id=?', (identity,)).fetchone()
        if current is None:
            return _frequency_not_ready(identity, 'question_missing')
        if expected_question is not None and any(current[key] != expected_question[key] for key in current.keys()):
            return _frequency_not_ready(identity, 'question_changed_during_read')
        if (current['readiness'] in {'source_hold', 'source_defect_confirmed', 'source_blocked'}
                or current['source_quality'] == 'source_defect_confirmed'):
            return _frequency_not_ready(identity, 'question_source_defect_or_hold')
        payload = json.loads(current['payload'])
        if (payload.get('id') != identity or payload.get('group') != current['group_name']
                or payload.get('year') != current['year']):
            return _frequency_not_ready(identity, 'question_payload_identity_mismatch')
        if any(payload.get(field) != current[field] for field in ('readiness', 'source_quality')):
            return _frequency_not_ready(identity, 'question_payload_quality_mismatch')
        documents, source_hashes, stamps = {}, {}, {}
        for name in ('metadata.json', 'frequency.json'):
            path = root / name
            if not path.is_file() or path.is_symlink() or path.resolve().parent != root:
                return _frequency_not_ready(identity, 'statistics_source_missing', source_file=name)
            before = _source_stamp(path)
            raw = path.read_bytes()
            if before != _source_stamp(path):
                return _frequency_not_ready(identity, 'statistics_source_changed_during_read', source_file=name)
            documents[name] = json.loads(raw)
            source_hashes[name] = hashlib.sha256(raw).hexdigest()
            stamps[name] = before
        db_meta = metadata(conn)
        file_meta, frequency_source = documents['metadata.json'], documents['frequency.json']
        if not isinstance(file_meta, dict) or file_meta != db_meta:
            return _frequency_not_ready(identity, 'database_metadata_mismatch')
        version = db_meta.get('source_version')
        if (db_meta.get('schema') != 'math-exam-corpus-v1' or not isinstance(version, str) or not version
                or not isinstance(frequency_source, dict)
                or frequency_source.get('schema') != 'math-exam-frequency-v1'
                or frequency_source.get('source_version') != version
                or not isinstance(frequency_source.get('topics'), dict)):
            return _frequency_not_ready(identity, 'statistics_source_version_or_schema_mismatch')
        if identity in db_meta.get('source_dispositions', {}).get('confirmed_source_defects', []):
            return _frequency_not_ready(identity, 'question_source_defect_or_hold')
        expected_roles = {}
        for role, field in (('primary', 'primary_topics'), ('secondary', 'secondary_topics')):
            ids = payload.get(field)
            if (not isinstance(ids, list) or any(not isinstance(topic_id, str) for topic_id in ids)
                    or len(set(ids)) != len(ids) or set(ids) & set(expected_roles)):
                return _frequency_not_ready(identity, 'question_topic_roles_invalid')
            expected_roles.update({topic_id: role for topic_id in ids})
        if not expected_roles:
            return _frequency_not_ready(identity, 'question_topics_missing')
        bindings = list(conn.execute(
            'SELECT qt.topic_id,qt.role,qt.basis,t.name,t.subject,t.path,t.payload '
            'FROM question_topics qt LEFT JOIN topics t ON qt.topic_id=t.topic_id '
            'WHERE qt.question_id=? ORDER BY CASE qt.role WHEN \'primary\' THEN 0 ELSE 1 END,qt.topic_id',
            (identity,)))
        if (len(bindings) != len(expected_roles)
                or {row['topic_id']: row['role'] for row in bindings} != expected_roles):
            return _frequency_not_ready(identity, 'question_topic_binding_mismatch')
        topics, binding_info, topic_hashes, raw_topics = [], {}, {}, {}
        for row in bindings:
            topic_id = row['topic_id']
            if (row['basis'] not in {'reviewed', 'source-tag'}
                    or row['basis'] != payload.get('annotation_basis')):
                return _frequency_not_ready(identity, 'question_topic_annotation_basis_mismatch', topic_id=topic_id)
            if row['payload'] is None:
                return _frequency_not_ready(identity, 'bound_topic_missing', topic_id=topic_id)
            topic = json.loads(row['payload'])
            if (not isinstance(topic, dict) or topic != frequency_source['topics'].get(topic_id)
                    or topic.get('topic_id') != topic_id
                    or any(topic.get(field) != row[field] for field in ('name', 'subject', 'path'))):
                return _frequency_not_ready(identity, 'topic_statistics_source_mismatch', topic_id=topic_id)
            if identity not in topic.get('question_ids', []):
                return _frequency_not_ready(identity, 'topic_question_membership_mismatch', topic_id=topic_id)
            windows = topic.get('windows')
            if not isinstance(windows, dict):
                return _frequency_not_ready(identity, 'topic_statistics_missing', topic_id=topic_id)
            for window_id in math_exam_context.PRIMARY_WINDOWS:
                window = windows.get(window_id)
                issue = math_exam_context._window_issue(window_id, window)
                if issue:
                    return _frequency_not_ready(identity, 'topic_statistics_invalid', topic_id=topic_id,
                                                window_id=window_id, detail=issue)
                roles = [window.get('primary_question_count'), window.get('secondary_question_count')]
                if any(value is not None for value in roles) and (
                        any(type(value) is not int or value < 0 for value in roles)
                        or sum(roles) != window['question_count']):
                    return _frequency_not_ready(identity, 'topic_role_counts_invalid', topic_id=topic_id,
                                                window_id=window_id)
            topics.append({'topic_id': topic_id, 'name': topic['name'], 'windows': windows})
            binding_info[topic_id] = {'current_question_role': row['role'],
                                     'current_question_role_label': '主考' if row['role'] == 'primary' else '兼考',
                                     'binding_basis': row['basis'],
                                     'binding_verification': 'reviewed' if row['basis'] == 'reviewed' else 'source_tag_only',
                                     'statistics_annotation_basis': topic.get('annotation_basis', 'unknown')}
            raw_topics[topic_id] = topic
            topic_hashes[topic_id] = hashlib.sha256(row['payload'].encode()).hexdigest()
        source_version = 'MATH-PAPER-FREQUENCY-' + hashlib.sha256(
            json.dumps({'version': version, 'sources': source_hashes}, sort_keys=True).encode()).hexdigest()
        reviewed = all(item['binding_verification'] == 'reviewed' for item in binding_info.values())
        note = ('当前题原库已审核的主考、兼考主题。' if reviewed else
                '当前题原库已登记的主题；来源标签与已审核标注按各绑定分别说明。')
        note += '以下是数学一主题级统计，主考与兼考按同卷同题去重；不是某个细小机制自身次数，也不是个人薄弱证据。'
        if current['group_name'] != '数学一':
            note += '当前题属于' + current['group_name'] + '，其题次未并入下列数学一统计。'
        result = math_exam_context.announcement({'status': 'ready', 'source_version': source_version,
            'mapping_status': 'current_question_topic_bindings', 'relation': 'exact',
            'frequency_scope': 'current_question_topics_not_atomic_mechanisms',
            'scope_note': note, 'topics': topics})
        for topic in result['topics']:
            topic_id = topic['topic_id']
            topic.update(binding_info[topic_id])
            for window_id, window in topic['windows'].items():
                original = raw_topics[topic_id]['windows'][window_id]
                for field in ('primary_question_count', 'secondary_question_count'):
                    if field in original:
                        window[field] = original[field]
        result.update(question_id=identity, question_group=current['group_name'], statistics_group='数学一',
                      binding_source='current_question_topics', declared_source_version=version,
                      source_consistency={'status': 'verified_same_version_and_topic_payload',
                                          'source_sha256': source_hashes, 'topic_payload_sha256': topic_hashes})
        if any(_source_stamp(root / name) != stamp for name, stamp in stamps.items()):
            return _frequency_not_ready(identity, 'statistics_source_changed_during_read')
        if own_transaction:
            conn.rollback()
        if conn.execute('PRAGMA data_version').fetchone()[0] != data_version:
            return _frequency_not_ready(identity, 'database_changed_during_read')
        return result
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
        return _frequency_not_ready(identity, 'statistics_unavailable', detail=type(exc).__name__)
    finally:
        if own_transaction and conn.in_transaction:
            conn.rollback()


def question(conn, identity, teacher=False, root=LIBRARY):
    row = conn.execute('SELECT * FROM questions WHERE id=?', (identity,)).fetchone()
    if not row: raise ValueError(f'题目不存在：{identity}')
    result = {key: row[key] for key in ('id','group_name','year','original_label','question_type','score',
              'statement_md','question_image','student_path','source_provider','source_quality','readiness')}
    for field in ('question_image','student_path'):
        if result.get(field): result[field] = str(Path(root) / result[field])
    result['learning_event_written'] = False
    variant_file=Path(root)/'source-variants.json'
    variant=json.loads(variant_file.read_text()).get('questions',{}).get(identity) if variant_file.is_file() else None
    if variant:
        result['source_variant_notice']=variant['student_notice']
    if row['readiness'] in {'source_hold','source_defect_confirmed'}:
        # Never return known broken conditions as a ready-to-answer question.
        result.pop('statement_md', None)
        result.pop('question_image', None)
        result['practice_eligible']=False
        result['grading_eligible']=False
        result['warning'] = ('已核来源条件矛盾，尚无可靠的唯一更正；保留原件，不用于常规作答或判分。'
            if row['readiness']=='source_defect_confirmed' else '题面有已知缺损；请先修复来源，不开始作答。')
    if teacher:
        value = conn.execute('SELECT payload FROM teacher_material WHERE question_id=?', (identity,)).fetchone()
        result['teacher_material'] = json.loads(value[0]) if value else {'status':'unavailable'}
        if result['teacher_material'].get('binding') == 'whole_year_reference_not_question_verified':
            result['teacher_material'] = {'status':'exact_question_binding_unavailable',
                'scope':'whole_year_unbound',
                'note':'本题答案尚未精确拆分；单题授权不返回整年解析。'}
        for key in ('reference_path','analysis_image','answers_image'):
            if result['teacher_material'].get(key):
                result['teacher_material'][key] = str(Path(root) / result['teacher_material'][key])
        payload = json.loads(row['payload'])
        result['exam_topics'] = [{'topic_id': r['topic_id'], 'name': r['name'], 'role': r['role']}
            for r in conn.execute('SELECT t.topic_id,t.name,qt.role FROM question_topics qt JOIN topics t '
                                  'ON t.topic_id=qt.topic_id WHERE qt.question_id=?', (identity,))]
        result['source_issues'] = payload.get('issues', [])
        result['source_corrections'] = payload.get('corrections', payload.get('source_corrections', []))
        if variant: result['source_variants']=variant
        result['exam_frequency'] = teacher_frequency(conn, identity, root, expected_question=row)
        result['question_route_reference'] = math_question_routes.resolve(
            'exam_corpus', result, library_root=root, teacher=True)
    return result

def paper(conn, group, year, root=LIBRARY):
    info = conn.execute('SELECT * FROM papers WHERE group_name=? AND year=?', (group,year)).fetchone()
    if not info: raise ValueError(f'尚未收录{year}年{group}；缺资料不代表未考查')
    return {'group':group,'year':year,'question_count':info['question_count'],
            'student_path':str(Path(root)/info['student_path']), 'status':'materials_only_not_studied',
            'questions':[dict(r) for r in conn.execute('SELECT id,original_label,question_type,score,readiness '
                         'FROM questions WHERE group_name=? AND year=? ORDER BY display_order',(group,year))],
            'learning_event_written':False}

def frequency(conn, query='', window='math1_2005_2025'):
    # Topic lookup is explicitly a study planning view, never the protected question view.
    values=[]
    for row in conn.execute('SELECT payload FROM topics ORDER BY path'):
        topic=json.loads(row[0])
        if query and query not in topic['path'] and query != topic['topic_id']: continue
        if window not in topic['windows']: raise ValueError(f'未知统计窗口：{window}')
        values.append({k:topic[k] for k in ('topic_id','path','annotation_basis','study_priority')} |
                      {'window':window,'statistics':topic['windows'][window]})
    values.sort(key=lambda x:(-x['statistics']['year_count'],-x['statistics']['question_count'],x['path']))
    return values

def verify(conn, root=LIBRARY):
    root=Path(root); errors=[]
    if conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok': errors.append('sqlite integrity')
    if conn.execute('PRAGMA foreign_key_check').fetchall(): errors.append('foreign key')
    meta=metadata(conn)
    registries={name:json.loads((root/name).read_text()) for name in ['metadata.json','frequency.json','concept-links.json']}
    if {x['source_version'] for x in registries.values()} != {meta['source_version']}: errors.append('source version mismatch')
    checked={}; holds=[]; defects=[]; unannotated=[]; answer_markers=[]
    annual_pages=0
    for row in conn.execute('SELECT group_name,year,student_path FROM papers'):
        path=root/row['student_path']; annual_pages+=1
        if not path.is_file(): errors.append(f'missing annual page:{row["group_name"]}-{row["year"]}')
        elif any(token in path.read_text() for token in ['【答案】','〖答案〗','【解析】','.teacher/']):
            errors.append(f'annual page answer contamination:{row["group_name"]}-{row["year"]}')
    for row in conn.execute('SELECT id,payload,student_path,readiness FROM questions'):
        q=json.loads(row['payload'])
        if row['readiness']=='source_hold': holds.append(row['id'])
        if row['readiness']=='source_defect_confirmed': defects.append(row['id'])
        if not q['primary_topics']: unannotated.append(row['id'])
        path=root/row['student_path']
        if not path.is_file(): errors.append(f'missing student page:{row["id"]}')
        else:
            content=path.read_text()
            if any(token in content for token in ['【答案】','〖答案〗','【解析】','.teacher/']): answer_markers.append(row['id'])
        for item in q['assets']:
            path=root/item['path']
            if str(path) not in checked:
                checked[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
            if checked[str(path)] != item['sha256']: errors.append(f'asset mismatch:{row["id"]}')
    if answer_markers: errors.append('student answer contamination')
    for topic in registries['frequency.json']['topics'].values():
        for name,w in topic['windows'].items():
            if not 0 <= w['year_count'] <= w['available_year_count']: errors.append('year denominator:'+topic['topic_id'])
            if w['primary_question_count']+w['secondary_question_count'] != w['question_count']: errors.append('role overlap:'+topic['topic_id'])
    teacher_assets=0
    for row in conn.execute('SELECT question_id,payload FROM teacher_material'):
        teacher=json.loads(row['payload'])
        for field in ('reference_path','analysis_image','answers_image'):
            if teacher.get(field) and not (root/teacher[field]).is_file(): errors.append('missing teacher material:'+row['question_id'])
        for field in ('analysis','answers'):
            if teacher.get(field+'_image'):
                p=root/teacher[field+'_image']; expected=teacher.get(field+'_sha256')
                if p.is_file() and expected and hashlib.sha256(p.read_bytes()).hexdigest()!=expected:
                    errors.append('teacher image mismatch:'+row['question_id'])
                teacher_assets+=1
    return {'status':'PASS' if not errors else 'FAIL','errors':errors,'question_count':meta['question_count'],
            'question_assets_checked':len(checked),'teacher_assets_checked':teacher_assets,
            'annual_pages_checked':annual_pages,
            'unannotated':unannotated,'source_hold':holds,'student_answer_marker_count':len(answer_markers),
            'source_defect_confirmed':defects,
            'source_version':meta['source_version'],'learning_event_written':False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=LIBRARY)
    sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('status'); sub.add_parser('verify')
    p=sub.add_parser('paper');p.add_argument('--group',choices=['数学一','数学二','数学三'],default='数学一');p.add_argument('--year',type=int,required=True)
    p=sub.add_parser('question');p.add_argument('--id',required=True);p.add_argument('--teacher',action='store_true',help='显式读取答案与解析，只在当前题获准后使用')
    p=sub.add_parser('frequency');p.add_argument('--topic',default='');p.add_argument('--window',default='math1_2005_2025')
    args=parser.parse_args()
    try:
        with connect(args.root) as conn:
            if args.command=='status': result=metadata(conn)
            elif args.command=='paper': result=paper(conn,args.group,args.year,args.root)
            elif args.command=='question': result=question(conn,args.id,args.teacher,args.root)
            elif args.command=='frequency': result=frequency(conn,args.topic,args.window)
            else: result=verify(conn,args.root)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        if isinstance(result,dict) and result.get('status')=='FAIL': return 1
        return 0
    except (OSError,ValueError,sqlite3.Error) as exc:
        print(json.dumps({'status':'ERROR','error':str(exc)},ensure_ascii=False),file=sys.stderr)
        return 1

if __name__=='__main__': raise SystemExit(main())
