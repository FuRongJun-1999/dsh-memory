# -*- coding: utf-8 -*-
import json
import os
import tempfile
import unittest
from unittest.mock import patch
from .promotion_policy import promotion_mode, evaluate_ai_decision

def decision_args(pid='p', **extra):
    values = dict(proposal_id=pid, node_id='n', payload_hash='h', actor='a',
                  session='s', model='m', config_version='v1',
                  decision='approve', reason='reason')
    values.update(extra)
    return values

class PromotionPolicyTests(unittest.TestCase):
    def test_default_and_invalid_mode_are_user_confirm(self):
        self.assertEqual(promotion_mode({}), 'user_confirm')
        self.assertEqual(promotion_mode({'knowledgePromotion': {'mode': 'invalid'}}), 'user_confirm')
    def test_explicit_ai_mode_is_recognized(self):
        self.assertEqual(promotion_mode({'knowledgePromotion': {'mode': 'ai'}}), 'ai')
    def test_audited_decision_is_not_authorization_and_reads_back(self):
        with tempfile.TemporaryDirectory() as root:
            result = evaluate_ai_decision(root, **decision_args())
            self.assertEqual(result, {'recorded_decision': 'approve', 'audited': True, 'fail_closed': False, 'authorization': False})
            with open(os.path.join(root, 'knowledge_promotion_decisions.jsonl'), encoding='utf8') as f:
                event = json.loads(f.readline())
            self.assertEqual((event['proposal_id'], event['payload_hash'], event['decision']), ('p', 'h', 'approve'))
    def test_defer_is_audited_but_never_authorizes(self):
        with tempfile.TemporaryDirectory() as root:
            result = evaluate_ai_decision(root, **decision_args('p2', decision='defer'))
            self.assertTrue(result['audited'])
            self.assertFalse(result['authorization'])
            self.assertEqual(result['recorded_decision'], 'defer')
    def test_invalid_timestamps_fail_closed(self):
        with tempfile.TemporaryDirectory() as root:
            for bad in (-1, float('nan'), float('inf'), True):
                with self.subTest(timestamp=bad):
                    result = evaluate_ai_decision(root, **decision_args('bad', timestamp=bad))
                    self.assertEqual(result['recorded_decision'], 'defer')
                    self.assertTrue(result['fail_closed'])
                    self.assertFalse(result['audited'])
    def test_empty_root_fails_closed(self):
        result = evaluate_ai_decision('', **decision_args('empty-root'))
        self.assertEqual(result['recorded_decision'], 'defer')
        self.assertTrue(result['fail_closed'])
        self.assertFalse(result['audited'])
    def test_audit_io_failure_fails_closed(self):
        with tempfile.TemporaryDirectory() as root, patch('md_cg.promotion_policy.append_jsonl', side_effect=OSError('disk unavailable')):
            result = evaluate_ai_decision(root, **decision_args('io-fail'))
            self.assertEqual(result['recorded_decision'], 'defer')
            self.assertTrue(result['fail_closed'])
            self.assertFalse(result['authorization'])


if __name__ == '__main__':
    unittest.main()
