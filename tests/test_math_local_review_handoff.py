"""Local B identities and postcommit routing, without learner or network writes."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '错题知识网络/scripts'))
import math_review_handoff as handoff


class LocalReviewTests(unittest.TestCase):
    def test_audit_summary_cannot_borrow_another_questions_independent_step(self):
        import json
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            eid = handoff.evidence_id("fixture")
            folder = root / handoff.EVIDENCE / eid
            folder.mkdir(parents=True)
            (folder / "manifest.json").write_text("{}")
            turns = [{"role":"user","text":"漏写内层导数。"},{"role":"assistant","text":"乘内层导数。"},
                     {"role":"user","text":"补上内层导数。"},{"role":"user","text":"第二问我先查了定义域。"}]
            (folder / "conversation.json").write_text(json.dumps(turns))
            ev = dict(evidence_id=eid, session_id="fixture", conversation_path="conversation.json",
                      study_date="2026-01-02", started_at="start", ended_at="end")
            first = dict(concept_key="point", observation_id="o1", question_ref="Q1", outcome="corrected_after_hint",
                         error_detail="提示后补上内层导数", user_turn_indices=[2], hint_turn_indices=[1],related_formal_ids=[])
            second = dict(first, observation_id="o2", question_ref="Q2", outcome="independent_correct",
                          error_detail="Q2 无提示先查了定义域", user_turn_indices=[3], hint_turn_indices=[])
            row = dict(concept_key="point", source_refs=[], short_summary="首答已独立写全链式法则。")
            payload = dict(schema=handoff.AUDIT_SCHEMA, subject="math", evidence_session_id="fixture",
                           audit_summary="两题分开审核", observations=[first], assistant_mistakes=[],
                           profile_updates={"schema":handoff.PROFILE_SCHEMA,"updates":[row]})
            with self.assertRaisesRegex(ValueError,"summary_requires_matching_evidence"):
                handoff._validate_audit(root,ev,payload)
            payload["observations"].append(second)
            row["short_summary"] = "Q1 无提示写全内层导数。"
            row["review_summary_evidence"] = [{"text":row["short_summary"][:-1],"outcome":"independent_correct","evidence_id":"o2"}]
            with self.assertRaisesRegex(ValueError,"summary_requires_matching_evidence"):
                handoff._validate_audit(root,ev,payload)
            row.pop("review_summary_evidence")
            row["short_summary"] = "Q1 提示后补上内层导数。Q2 无提示先查了定义域。"
            _, profile = handoff._validate_audit(root,ev,payload)
            self.assertEqual(profile["updates"][0]["short_summary"], row["short_summary"])
            row["short_summary"] = "Q2 首答独立完成了矩阵求逆。"
            with self.assertRaisesRegex(ValueError, "summary_operation_not_in_source"):
                handoff._validate_audit(root,ev,payload)
            row["short_summary"] = "相互独立事件的条件仍待核。两个随机变量相互独立。没有证据说明首答已独立完成。"
            handoff._validate_audit(root,ev,payload)

    def test_distinct_runs_share_chat_without_replaying_messages(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            def save(run, start):
                package = root / run
                package.mkdir(exist_ok=True)
                files = {'START_HERE.md': b'B', 'review_plan.json': b'{}',
                         'student/questions.jsonl': b'{"question_id":"Q1"}'}
                entries = []
                for path, raw in files.items():
                    dest = package / path
                    dest.parent.mkdir(exist_ok=True)
                    dest.write_bytes(raw)
                    entries.append({'path': path, 'size': len(raw),
                                    'sha256': handoff.file_hash(dest)})
                (package / 'manifest.json').write_bytes(handoff.canonical({
                    'project': 'B', 'subject': 'math', 'run_id': run,
                    'authoring_origin': 'local_codex', 'files': entries}))
                args = argparse.Namespace(session_id='chat', study_date='2026-11-05',
                       started_at='2026-11-05T09:00:00+08:00', ended_at='2026-11-05T09:10:00+08:00',
                       start_line=start, review_package=package)
                transcript = {'raw': b'fixture', 'conversation': [{'role': 'user', 'text': 'test'}],
                              'rollout': {'start_line': start, 'finish_line': start + 5},
                              'message_boundaries': {}, 'artifacts_specification': None,
                              'missing_attachments': [], 'artifacts': []}
                with patch.object(handoff, '_extract_transcript', return_value=transcript):
                    return handoff.preserve_evidence(root, args)
            first = save('b1', 10)
            self.assertEqual(save('b1', 10)['status'], 'noop')
            with self.assertRaisesRegex(ValueError, 'message_range_already_bound'):
                save('b2', 12)
            second = save('b2', 25)
            self.assertNotEqual(first['evidence_id'], second['evidence_id'])
            self.assertEqual(handoff.load_evidence(root, second['evidence_id'])['session_id'], 'chat')
            with self.assertRaisesRegex(ValueError, 'multiple_B_runs_use_exact_evidence_id'):
                handoff.read_evidence(root, session_id='chat')

    def test_local_audit_finishes_after_local_refresh_while_replica_pending(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            identity = handoff.evidence_id('chat', 'run')
            directory = handoff._audit_directory(root, identity)
            directory.mkdir(parents=True)
            for name in ['concept-session.json','prepared-profile.json']:
                (directory / name).write_text('{}')
            state = {'status':'formal_committed','session_id':'chat','authoring_origin':'local_codex',
                     'commit_result':{'content_sha256':'hash','event_id':'event'},
                     'profile_result':{'status':'accepted'}}
            module = Mock()
            module.committed_event.return_value = {'content_sha256':'hash'}
            module.run_after_commit.return_value = {'local_refresh':{'status':'refreshed'},
                    'concept_index':{'status':'ready','version':'local'},'publication':{'status':'PENDING'}}
            with patch.object(handoff, 'load_evidence', return_value={'session_id':'chat'}), \
                 patch.object(handoff, '_verified_audit_state', return_value=state), \
                 patch.object(handoff, '_load_module', return_value=module), \
                 patch.object(handoff, '_verify_publication_current', side_effect=AssertionError('remote')):
                result = handoff.advance_audit(root, identity)
                replay = handoff.advance_audit(root, identity)
            self.assertEqual(result['status'], 'completed_local')
            self.assertEqual(replay['c_handoff']['status'], 'ready_local')
            self.assertEqual(module.run_after_commit.call_count, 1)
            module.commit_session.assert_not_called()

    def test_local_resume_of_legacy_publication_pending_does_not_require_zip_or_cloud(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            identity = handoff.evidence_id('old-chat')
            directory = handoff._audit_directory(root, identity)
            directory.mkdir(parents=True)
            for name in ['concept-session.json', 'prepared-profile.json']:
                (directory / name).write_text('{}')
            for legacy_status in ('publication_pending', 'completed'):
                with self.subTest(legacy_status=legacy_status):
                    state = {'status':legacy_status,'session_id':'old-chat',
                             'commit_result':{'content_sha256':'hash','event_id':'old-event'},
                             'profile_result':{'status':'accepted'},'c_handoff':{'status':'legacy-value'},
                             'postcommit':{'local_refresh':{'status':'refreshed'},
                                           'concept_index':{'status':'ready','version':'old-index'}}}
                    reader = Mock()
                    reader.committed_event.return_value = {'content_sha256':'hash'}
                    with patch.object(handoff,'load_evidence',return_value={'session_id':'old-chat'}), patch.object(handoff,'_verified_audit_state',return_value=state), patch.object(handoff,'_load_module',return_value=reader), patch.object(handoff,'_verify_publication_current',side_effect=AssertionError('network')), patch.object(handoff,'_verified_completed_handoff',side_effect=AssertionError('old ZIP')):
                        result = handoff.advance_audit(root, identity)
                    self.assertEqual(result['status'], 'completed_local')
                    self.assertEqual(result['legacy_status'], legacy_status)
                    self.assertEqual(result['c_handoff']['source_event_id'],'old-event')
                    self.assertEqual(state['status'], legacy_status)
                    self.assertEqual(state['c_handoff'], {'status':'legacy-value'})
                    reader.commit_session.assert_not_called()
                    reader.accept_updates.assert_not_called()
