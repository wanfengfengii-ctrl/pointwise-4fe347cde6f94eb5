from tests.support import ClassroomTest, doses


class AmendmentTests(ClassroomTest):
    def test_n5_unknown_pending_then_rejects_actual_conflict(self):
        self.prepare(supplement='left')
        original = self.sheet('p').form('base', 'right')
        self.gate.hold_after_once('/action')
        self.assertEqual(self.action(original, 504), {'error': 'reply_held', 'forwarded': True})
        self.gate.hold_before('/desk/review')
        requested = self.amend()
        first_lookup = self.get('/amend', amendment_id='a-p')
        self.assertEqual(first_lookup, requested)
        self.assertEqual(first_lookup['state'], 'pending', 'n5:失答时不得提前签出右区补光')
        pending_sheet = self.sheet('p')
        self.assertEqual(pending_sheet.amendment_state, 'pending')
        self.assertFalse(any(form['action'] == 'supplement' for form in pending_sheet.actions))
        self.restart()
        decision = self.post('/reconcile', amendment_id='a-p')
        self.assertEqual(decision['reason'], 'actual_base_conflict')
        self.assertEqual(self.get('/amend', amendment_id='a-p'), decision)
        self.assertEqual(self.amend(), decision)
        self.assertEqual(self.amend(grids=1, status=409)['error'], 'amendment_mismatch')
        self.assertIn('第 1 笔，右区底曝 5 格', self.action(original))
        self.assertEqual(self.sheet('p').form('supplement', 'left')['source'], 'issue:i-p')
        self.scenario('n5', {'limits': [6, 6], 'real_base': ['right', 5], 'proposal': ['right', 2]},
                      ['pending', 'rejected'], [first_lookup['state'], decision['state']],
                      [['base', 'right', 5, 1]], doses(self.exposures('p')),
                      ['bench/expose.py', 'bench/disposition.py', 'issuance/amend.py', 'worksheet/sheet.py'],
                      '右区实曝 5 格与新补光 2 格相加为 7，高于上限 6，失答期间保留待核')

    def test_n6_abandoned_old_form_and_reopen(self):
        self.prepare(supplement='left')
        self.assertEqual(self.amend()['state'], 'pending')
        old = self.sheet('p')
        left, right = old.form('base', 'left'), old.form('base', 'right')
        abandon = old.form('abandon', 'right')
        self.gate.hold_after_once('/action')
        self.assertEqual(self.action(abandon, 504), {'error': 'reply_held', 'forwarded': True})
        denied = self.action(right, 409)
        self.assertIn('data-code="choice_abandoned"', denied, 'n6:已放弃右区旧表单不得首次底曝')
        self.assertEqual(self.exposures('p'), [])
        current = self.sheet('p')
        self.assertEqual(current.choices, {'left': 'available', 'right': 'abandoned'})
        self.assertEqual(current.amendment_state, 'pending')
        self.assertIn('左区底曝 5 格', self.action(left))
        self.restart()
        self.assertIn('已放弃 右区底曝', self.action(abandon))
        self.assertIn('第 1 笔，左区底曝 5 格', self.action(left))
        result = self.post('/reconcile', amendment_id='a-p')
        self.assertEqual(self.get('/amend', amendment_id='a-p'), result)
        self.assertEqual(result['state'], 'approved')
        supplement = self.sheet('p').form('supplement', 'right')
        self.assertEqual(supplement['source'], 'amend:a-p')
        self.action(supplement)
        finished = self.post('/close', paper_id='p', seal_id='s')
        self.assertEqual(finished['totals'], {'left': 5, 'right': 2})
        self.scenario('n6', {'abandoned': 'right', 'old_choices': [right['zone'], left['zone']]},
                      [True, 'abandoned', 'approved'],
                      ['choice_abandoned' in denied, current.choices['right'], result['state']],
                      [[['base', 'left', 5, 1], ['supplement', 'right', 2, 2]], ['i-p', 'a-p']],
                      [doses(finished['exposures']), [entry['provenance']['source_id'] for entry in finished['exposures']]],
                      ['bench/disposition.py', 'bench/expose.py', 'issuance/amend.py', 'finish/provenance.py'],
                      '放弃只关闭右区首曝资格，左区 5 格和右区 2 格分别取原发行与正式改签出处')

    def test_n6_compatible_base_first_needs_no_abandonment(self):
        self.prepare(supplement='left')
        self.assertEqual(self.amend()['state'], 'pending')
        first = self.sheet('p').form('base', 'left')
        original = self.action(first)
        self.assertEqual(self.sheet('p').choices, {'left': 'exposed', 'right': 'closed'})
        result = self.amend()
        self.assertEqual((result['state'], result['reason']), ('approved', 'compatible_actual_base'))
        self.assertEqual(self.action(first), original)
        self.assertIn('action_mismatch', self.action({**first, 'zone': 'right'}, 409))
        self.action(self.sheet('p').form('supplement', 'right'))
        self.assertEqual(doses(self.exposures('p')), [['base', 'left', 5, 1], ['supplement', 'right', 2, 2]])

    def test_n6_amend_before_base_with_lost_review_reply(self):
        self.prepare(supplement='left')
        self.assertEqual(self.amend()['state'], 'pending')
        old = self.sheet('p')
        self.action(old.form('abandon', 'right'))
        self.gate.hold_after_once('/desk/review')
        self.assertEqual(self.post('/reconcile', amendment_id='a-p')['state'], 'pending')
        self.assertEqual(self.exposures('p'), [])
        self.restart()
        decision = self.post('/reconcile', amendment_id='a-p')
        self.assertEqual((decision['state'], decision['reason']), ('approved', 'compatible_remaining_choices'))
        self.assertIn('choice_abandoned', self.action(old.form('base', 'right'), 409))
        self.action(old.form('base', 'left'))
        self.action(self.sheet('p').form('supplement', 'right'))
        self.assertEqual(doses(self.exposures('p')), [['base', 'left', 5, 1], ['supplement', 'right', 2, 2]])

    def test_all_possible_base_choices_compatible_at_issue_time(self):
        self.prepare(supplement='left')
        self.assertEqual(self.amend(grids=1)['state'], 'approved')
        forms = self.sheet('p')
        self.assertEqual(forms.choices, {'left': 'available', 'right': 'available'})
        self.action(forms.form('base', 'right'))
        self.action(self.sheet('p').form('supplement', 'right'))
        self.assertEqual(doses(self.exposures('p')), [['base', 'right', 5, 1], ['supplement', 'right', 1, 2]])

    def test_old_supplement_cannot_execute_after_formal_change(self):
        self.prepare(supplement='left')
        self.action(self.sheet('p').form('base', 'right'))
        original = self.sheet('p').form('supplement', 'left')
        self.assertEqual(self.amend(grids=1)['state'], 'approved')
        self.assertIn('supplement_changed', self.action(original, 409))
        self.assertEqual(doses(self.exposures('p')), [['base', 'right', 5, 1]])
        self.action(self.sheet('p').form('supplement', 'right'))
        self.assertEqual(doses(self.exposures('p')), [['base', 'right', 5, 1], ['supplement', 'right', 1, 2]])

    def test_already_completed_supplement_preserves_original_exposures(self):
        self.prepare(supplement='left')
        self.action(self.sheet('p').form('base', 'right'))
        original = self.sheet('p').form('supplement', 'left')
        receipt = self.action(original)
        decision = self.amend(grids=1)
        self.assertEqual((decision['state'], decision['reason']), ('rejected', 'supplement_completed'))
        self.assertEqual(self.action(original), receipt)
        self.assertEqual(doses(self.exposures('p')), [['base', 'right', 5, 1], ['supplement', 'left', 2, 2]])
