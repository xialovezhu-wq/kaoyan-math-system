from pathlib import Path
import copy
import json
import sqlite3
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'错题知识网络/scripts'))
from math_sprint import transfer_evidence, transfer_plan
from math_sprint.common import BASE, digest


class TransferReviewTests(unittest.TestCase):
    def test_subquestion_calculation_can_match_without_title_or_stem_match(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            goal=root/BASE/'goal'
            goal.mkdir(parents=True)
            question='MATH3-2017-Q19'
            with sqlite3.connect(root/BASE/'index.sqlite3') as sources:
                sources.execute('create table questions(id text,data text)')
                sources.execute('insert into questions values(?,?)',(question,json.dumps({'source_digest':'s'})))
            with sqlite3.connect(goal/'exam-work.sqlite3') as work:
                work.execute('create table active(qid text,part text,version text)')
                work.execute('create table editions(qid text,part text,source_version text,version text,content text)')
                for part,calculation in [('1','|a_n x^n| ≤ |x|^n'),('2','S′ 与 S 的方程')]:
                    doc={'question':question,'part':part,'statement':'给定递推系数',
                         'steps':[{'step_id':'s'+part,'goal':'完成本问','calculation':[calculation]}]}
                    work.execute('insert into active values(?,?,?)',(question,part,part))
                    work.execute('insert into editions values(?,?,?,?,?)',(question,part,'s',part,json.dumps(doc)))
            result=transfer_evidence.search(root,['≤|x|^n'])
            self.assertEqual([(r['question'],r['part']) for r in result['rows']],[(question,'1')])
            self.assertFalse(result['rows'][0]['statement_matches'])

    def test_publication_checks_interval_protected_identity_and_actual_part(self):
        qid='MATH3-2017-Q19'
        match='控制系数后与几何级数比较'
        case={'title':'比较','qid':qid,'part':'1','part_binding':qid+'/1','match':match,
              'verification':{'qid':qid,'part':'1','problem_hash':'a'*64,'answer_hash':'b'*64,
                              'receipt':'c'*64,'type':'原题解析','match_hash':digest([qid,'1',match])}}
        plan={'schema':'math-transfer-review/1','date':'2026-11-25','topics':{'级数':[case]},
              'origins':[{'question':{'id':'origin'},'points':[{'topics':['级数'],'evidence':['原答']}]}],
              'questions':{qid:{'id':qid,'identity':qid,'statement':'求半径界','source':'原卷',
                                'part_surfaces':{'1':'求半径界'},'eligible':True,'last':'2026-11-17','exam_identities':[qid],'proved_math1':[]}}}
        self.assertEqual(transfer_plan.validate(plan)['questions'],1)
        for field,value in [('last','2026-11-18'),('exam_identities',[qid,'MATH1-2021-Q19'])]:
            different=copy.deepcopy(plan)
            different['questions'][qid][field]=value
            with self.assertRaises(ValueError):transfer_plan.validate(different)
        case['part']='2'
        with self.assertRaises(ValueError):transfer_plan.validate(plan)


    def test_reserved_paper_and_year_follow_whole_and_exact_part_links(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / BASE).mkdir(parents=True)
            with sqlite3.connect(root / BASE / 'index.sqlite3') as db:
                db.execute('create table identities(a text,b text,kind text,parta text,partb text)')
                db.executemany('insert into identities values(?,?,?,?,?)', [
                    ('CARD-A', 'MATH2-2016-Q01', 'same_question', '', ''),
                    ('MATH2-2016-Q01', 'MATH1-2024-Q03', 'shared_subquestion', '2', '1'),
                    ('CARD-B', 'MATH1-2009-Q01', 'same_question', '', '')])
            links = transfer_plan.identity_links(root)
            q = {'id':'CARD-A','identity':'CARD-A','exam_identities':[], 'proved_math1':['MATH1-2024-Q03']}
            for part in ['', '2', '2.i']:
                with self.subTest(part=part), self.assertRaisesRegex(ValueError, '2024'):
                    transfer_plan.check_exam_scope(q['id'], q, part, links)
            transfer_plan.check_exam_scope(q['id'], q, '1', links)
            q.update(id='CARD-B', identity='CARD-B')
            with self.assertRaisesRegex(ValueError, '年份'):
                transfer_plan.check_exam_scope(q['id'], q, '', links)

    def test_same_scope_for_reader_card_public_json_and_images(self):
        q = {'id':'Q','label':'练习','statement':'给定 x。（1）求甲。（2）求乙。','images':['whole.png'],
             'part_surfaces':{'1':'给定 x。求甲。','2':'给定 x。求乙。'},
             'part_images':{'1':['first.png'],'2':['second.png']}}
        plan = {'questions':{'Q':q},'topics':{'一次计算':[{'qid':'Q','part':'2'}]}}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = transfer_plan.directory(root,'2026-11-25')
            revision = 'a'*64
            (folder/revision).mkdir(parents=True)
            (folder/revision/'plan.json').write_text(json.dumps(plan))
            (folder/'current.json').write_text(json.dumps({'version':revision}))
            visible = transfer_plan.public_plan(plan)
            direct = transfer_plan.lookup(root,'2026-11-25',qid='Q')
            card = transfer_plan.question_card(root, 'transfer.2026-11-25.Q', 'Q', None)
            for surface in [visible['questions']['Q'], direct, card]:
                self.assertEqual(surface['statement'], q['part_surfaces']['2'])
                self.assertIn('second.png', str(surface['images']))
            for hidden in ['求甲', 'whole.png', 'first.png']:
                self.assertNotIn(hidden, str(visible))
            with self.assertRaisesRegex(ValueError,'未列入'):
                transfer_plan.lookup(root,'2026-11-25',qid='Q',part='1')
            with self.assertRaisesRegex(ValueError,'未列入'):
                transfer_plan.question_card(root,'transfer.2026-11-25.Q~1','Q',None)
