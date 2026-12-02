#!/usr/bin/env python3
"""Local mock-paper materials and derived Capture indexes; never grade or create Captures."""
from __future__ import annotations
import argparse
import copy
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import math_question_routes

REPO = Path(__file__).resolve().parents[2]
LIBRARY = REPO / '套卷数据库'
PUBLIC_KEYS = {
    'question_id','paper_id','number','display_order','original_label','question_type','score',
    'statement_md','options','subquestions','student_path','student_assets','readiness','source_locator'
}


def read(path):
    return json.loads(Path(path).read_text())


def safe_path(root, relative):
    p = (Path(root) / relative).resolve()
    p.relative_to(Path(root).resolve())
    return p


def image_links(markdown, base, root, student=False):
    def replace(match):
        target=match.group(2).strip().strip('<>')
        if re.match(r'[a-zA-Z]+://',target):
            return match.group(0)
        # Web JSON stores package-root asset paths; Markdown stores ../assets paths.
        anchor=Path(base).parent if target.startswith('assets/') else Path(base)
        resolved=(anchor/target).resolve()
        resolved.relative_to(Path(root).resolve())
        resolved.relative_to(Path(base).parent.resolve())
        if student and '/assets/student/' not in str(resolved):
            raise ValueError('学生题面引用了非学生图形')
        if not resolved.is_file():
            raise ValueError('题图文件不存在：'+target)
        return '!['+match.group(1)+'](<'+str(resolved)+'>)'
    return re.sub(r'!\[([^\]]*)\]\(([^)]+)\)',replace,markdown)


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.'+path.name+'.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd,'w') as stream:
            json.dump(value,stream,ensure_ascii=False,indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def catalog(root=LIBRARY):
    value=read(Path(root)/'catalog.json')
    if value.get('schema')!='math-mock-library-v1':
        raise ValueError('套卷资料库schema不匹配')
    return value


def paper_entry(number, root=LIBRARY):
    if type(number) is not int or not 1 <= number <= 8:
        raise ValueError('套卷号必须为1—8')
    values=[p for p in catalog(root)['papers'] if p['number']==number]
    if len(values)!=1:
        raise ValueError('套卷身份不唯一或不存在')
    return values[0]


def student_rows(number, root=LIBRARY):
    entry=paper_entry(number,root)
    path=safe_path(root,entry['student_json'])
    data=read(path)
    if data['paper_id']!=entry['paper_id']:
        raise ValueError('题面卷身份不匹配')
    for q in data['questions']:
        if set(q)!=PUBLIC_KEYS:
            raise ValueError('学生题面字段不符合白名单')
    return entry,data['questions']


def paper(number, root=LIBRARY):
    entry,rows=student_rows(number,root)
    return {'paper_id':entry['paper_id'],'paper_number':number,'title':entry['title'],
            'question_count':len(rows),'total_score':sum(q['score'] for q in rows),
            'student_path':str(safe_path(root,entry['student_index'])),
            'questions':[{k:q[k] for k in ('question_id','number','question_type','score','readiness')} for q in rows],
            'learning_event_written':False}


def question(paper_number, number, *, teacher=False, root=LIBRARY):
    if type(number) is not int or not 1 <= number <= 22:
        raise ValueError('题号必须为1—22')
    entry,rows=student_rows(paper_number,root)
    matches=[q for q in rows if q['number']==number]
    if len(matches)!=1:
        raise ValueError('题目身份不唯一或不存在')
    q=copy.deepcopy(matches[0])
    q['student_path']=str(safe_path(root,q['student_path']))
    base=Path(q['student_path']).parent
    q['student_md']=image_links(Path(q['student_path']).read_text(),base,root,student=True)
    q['statement_md']=image_links(q['statement_md'],base,root,student=True)
    for option in q['options']:
        option['content_md']=image_links(option['content_md'],base,root,student=True)
    for part in q['subquestions']:
        part['statement_md']=image_links(part['statement_md'],base,root,student=True)
    q['student_assets']=[str(safe_path(root,p)) for p in q['student_assets']]
    q['learning_event_written']=False
    if q['readiness']!='ready':
        for field in ('statement_md','options','subquestions','student_md','student_assets'):
            q.pop(field,None)
        q['warning']='题面来源受限，不能作为完整题目开始作答。'
    if teacher:
        teachers=read(safe_path(root,entry['teacher_json']))
        found=[t for t in teachers['questions'] if t['question_id']==q['question_id']]
        if len(found)!=1:
            raise ValueError('当前题解析身份不唯一或不存在')
        item=found[0]
        for key in ('teacher_material','topics','issues','corrections','restorations','local_source_completion'):
            if key in item:
                q[key]=copy.deepcopy(item[key])
        q['teacher_path']=str(safe_path(root,entry['directory']+f'/.teacher/Q{number:02d}.md'))
        for field,value in q['teacher_material'].items():
            if field.endswith('_md') and isinstance(value,str):
                q['teacher_material'][field]=image_links(value,Path(q['teacher_path']).parent,root)
        q['question_route_reference'] = math_question_routes.resolve(
            'mock_papers', q, library_root=root, teacher=True)
    return q


def capture_locators(capture):
    values=[capture.get('source_locator')]
    for key in ('target','conversation_package','source_bundle'):
        child=capture.get(key)
        if isinstance(child,dict):
            values.append(child.get('source_locator'))
    return {x for x in values if isinstance(x,str)}


def records_for(number, root=LIBRARY):
    entry=paper_entry(number,root)
    path=safe_path(root,entry['record_path'])
    if path.is_file():
        return read(path)
    return {'schema':'math-mock-study-index-v1','paper_id':entry['paper_id'],
            'paper_number':number,'thread_bindings':[],'captures':[],
            'saved_capture_count':0,'learning_status':'not_started',
            'score':None,'mastery':None,'authority':'native_math_capture_ledger',
            'note':'资料准备与查题不构成学习记录。'}


def project_records(number, events, state, root=LIBRARY):
    entry,qs=student_rows(number,root)
    by_locator={q['source_locator']:q for q in qs}
    old=records_for(number,root)
    result=copy.deepcopy(old)
    rows=[]
    for capture_id,capture in state['captures'].items():
        matched=capture_locators(capture).intersection(by_locator)
        if not matched:
            continue
        if len(matched)!=1:
            raise ValueError('同一Capture匹配到多道套卷题')
        q=by_locator[next(iter(matched))]
        closeout_id=state.get('closed_by',{}).get(capture_id)
        rows.append({'capture_id':capture_id,'question_id':q['question_id'],'number':q['number'],
                     'study_date':capture['study_date'],'attempt_id':capture.get('attempt_id'),
                     'thread_ref':capture.get('thread_ref'),'recorded_at':capture.get('recorded_at'),
                     'requested_action':capture.get('requested_action'),'closeout_id':closeout_id,
                     'evidence_status':'native_capture_saved',
                     'capture_content_hash':capture['content_hash']})
    rows.sort(key=lambda r:(r['study_date'],r.get('recorded_at') or '',r['capture_id']))
    result.update(schema='math-mock-study-index-v1',paper_id=entry['paper_id'],paper_number=number,
                  captures=rows,saved_capture_count=len(rows),score=None,mastery=None,
                  learning_status='has_saved_captures' if rows else 'session_registered_no_saved_capture' if old.get('thread_bindings') else 'not_started',
                  captured_question_numbers=sorted({r['number'] for r in rows}),
                  authority='native_math_capture_ledger',
                  note='只索引真实Capture；保存、讲解、独立掌握和成绩是不同事实，不在此推断。')
    return result


def sync_records(root=LIBRARY, repo=REPO):
    sys.path.insert(0,str(Path(repo)/'数学一回滚复习系统/scripts'))
    import quick_intake as qi
    ledger=Path(repo)/'数学一回滚复习系统/快速入库事件.jsonl'
    events=qi.load_jsonl(ledger)
    state=qi.replay(events)
    results=[]
    lock_path=Path(root)/'.study-index.lock'
    with lock_path.open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        for n in range(1,9):
            entry=paper_entry(n,root)
            value=project_records(n,events,state,root)
            atomic_json(safe_path(root,entry['record_path']),value)
            lines=[f'# 第{n}套学习记录','',
                   f'已保存的真实Capture：{len(value["captures"])}。','',
                   '本页仅索引已有原始学习记录，不推断正确率、掌握度或卷面分数。','']
            if value['thread_bindings']:
                lines+=['## 学习对话','']+[f'- {x["thread_id"]}' for x in value['thread_bindings']]+['']
            if value['captures']:
                lines+=['| 日期 | 题号 | Capture | 正式收口 |','| --- | --- | --- | --- |']
                for row in value['captures']:
                    lines.append(f'| {row["study_date"]} | {row["number"]} | {row["capture_id"]} | {row["closeout_id"] or "待处理"} |')
            else:
                lines+=['尚无本套作答Capture；当前为资料就绪。']
            safe_path(root,entry['directory']+'/学习记录.md').write_text('\n'.join(lines)+'\n')
            results.append({'paper':n,'saved_capture_count':len(value['captures'])})
    return {'status':'synced_existing_capture_indexes','papers':results,
            'new_capture_count':0,'score_write_count':0,'mastery_write_count':0}


def bind_thread(number, thread_id, root=LIBRARY):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{5,159}',thread_id):
        raise ValueError('无效对话ID')
    entry=paper_entry(number,root)
    with (Path(root)/'.study-index.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        for n in range(1,9):
            existing=records_for(n,root)
            if n!=number and any(x['thread_id']==thread_id for x in existing.get('thread_bindings',[])):
                raise ValueError('这个对话已绑定另一套卷子')
        current=records_for(number,root)
        if not any(x['thread_id']==thread_id for x in current.get('thread_bindings',[])):
            current.setdefault('thread_bindings',[]).append({'thread_id':thread_id,'binding_kind':'user_selected_paper_chat'})
            atomic_json(safe_path(root,entry['record_path']),current)
    return {'status':'thread_bound','paper_number':number,'thread_id':thread_id,
            'new_capture_count':0,'score_write_count':0}


def verify(root=LIBRARY):
    root=Path(root)
    errors=[]
    material_manifest=read(root/'.provenance/material-manifest.json')
    for row in material_manifest['files']:
        p=safe_path(root,row['path'])
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=row['sha256']:
            errors.append('material file missing/changed: '+row['path'])
    ids=[]
    for n in range(1,9):
        entry,students=student_rows(n,root)
        teachers=read(safe_path(root,entry['teacher_json']))['questions']
        if [q['number'] for q in students]!=list(range(1,23)):
            errors.append(f'P{n:02d} student question coverage')
        if [q['question_id'] for q in students]!=[q['question_id'] for q in teachers]:
            errors.append(f'P{n:02d} question/teacher identity')
        if sum(q['score'] for q in students)!=150:
            errors.append(f'P{n:02d} score total')
        for q in students:
            ids.append(q['question_id'])
            if q['readiness']!='ready':
                errors.append(q['question_id']+' source hold')
            student=safe_path(root,q['student_path']).read_text()
            if any(marker in student for marker in ('【答案】','【解析】','teacher/','.teacher/','TOP-','source_hold','待补拍')):
                errors.append(q['question_id']+' student contamination')
            for asset in q['student_assets']:
                if '/assets/student/' not in asset or not safe_path(root,asset).is_file():
                    errors.append(q['question_id']+' unsafe/missing student asset')
        for t in teachers:
            if t['readiness']!='ready' or not t['teacher_material']['solution_md'].strip():
                errors.append(t['question_id']+' teacher not ready')
    if len(ids)!=176 or len(set(ids))!=176:
        errors.append('176 unique IDs not satisfied')
    return {'status':'PASS' if not errors else 'FAIL','errors':errors,'paper_count':8,
            'question_count':len(ids),'material_files_checked':len(material_manifest['files']),
            'learning_event_written':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=LIBRARY)
    sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('status')
    sub.add_parser('verify')
    sub.add_parser('sync-records')
    for name in ('paper','records','bind-chat','question'):
        p=sub.add_parser(name)
        p.add_argument('--paper',type=int,required=True)
        if name=='question':
            p.add_argument('--number',type=int,required=True)
            p.add_argument('--teacher',action='store_true',help='Only for this explicitly unlocked question')
        if name=='bind-chat':
            p.add_argument('--thread-id',required=True)
    args=parser.parse_args()
    try:
        if args.command=='status':
            result={'status':'materials_ready','paper_count':8,'question_count':176,
                    'papers':[paper(n,args.root) for n in range(1,9)],'learning_event_written':False}
        elif args.command=='paper':
            result=paper(args.paper,args.root)
        elif args.command=='question':
            result=question(args.paper,args.number,teacher=args.teacher,root=args.root)
        elif args.command=='records':
            result=records_for(args.paper,args.root)
        elif args.command=='bind-chat':
            result=bind_thread(args.paper,args.thread_id,args.root)
        elif args.command=='sync-records':
            result=sync_records(args.root)
        else:
            result=verify(args.root)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 1 if result.get('status')=='FAIL' else 0
    except Exception as exc:
        print(json.dumps({'status':'error','error':str(exc)},ensure_ascii=False))
        return 1


if __name__=='__main__':
    raise SystemExit(main())
