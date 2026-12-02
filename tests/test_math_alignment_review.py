"""Independent, synthetic review examples. No account, disk or study database is required."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'错题知识网络/scripts'))
sys.path.insert(0, str(ROOT/'codex-skill-sources/kaoyan-math-visual-review/scripts'))
import math_summary_evidence as summaries
import render_review


class ReviewAlignmentTests(unittest.TestCase):
    def test_typed_outcome_and_scope(self):
        obs = [{'observation_id':'o1','question_ref':'Q1','concept_key':'k','outcome':'corrected_after_hint',
                'error_detail':'提示后补上指数','user_turn_indices':[1]},
               {'observation_id':'o2','question_ref':'Q2','concept_key':'k','outcome':'independent_correct',
                'error_detail':'无提示先查定义域','user_turn_indices':[2]}]
        turns = [{'role':'assistant','text':'核对指数。'},{'role':'user','text':'补上了指数。'},
                 {'role':'user','text':'先查定义域。'}]
        for wrong in ('Q1 首答独立写出指数。','Q2 首答独立完成矩阵求逆。'):
            with self.assertRaises(ValueError):
                summaries.check_review([{'concept_key':'k','short_summary':wrong}],obs,turns)
        summaries.check_review([{'concept_key':'k','short_summary':'Q1 提示后补上指数。Q2 无提示先查定义域。'}],obs,turns)

    def test_missing_view_and_explicit_legacy(self):
        card = {'id':'synthetic','title':'示例解题','source':'fixture',
                'question_parts':[{'label':'条件','text':'给定一条曲线。'}],
                'conclusions':[],'method':{'label':'示例步骤','process':[{'latex':'t=1'}]},
                'formulas':[{'label':'旧式示例','latex':'u=v'}]}
        data = {'date':'2000-01-01','sections':[{'key':'sample','title':'示例主题','cards':[card]}]}
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            protected = render_review.render(data,root)
            self.assertIn('给定一条曲线。',protected)
            self.assertNotIn('示例步骤',protected)
            self.assertIn('旧稿参考式',render_review.render(data,root,legacy_reviewed=True))
            card['view']='direct'
            with self.assertRaisesRegex(ValueError,'指定讲义'):
                render_review.render(data,root)
