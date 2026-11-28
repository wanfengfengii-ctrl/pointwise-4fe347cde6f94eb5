from tests.support import ClassroomTest, doses


class WorksheetTests(ClassroomTest):
    def test_n3_browser_uses_official_supplement(self):
        self.post('/papers', paper_id='unissued', limits={'left': 6, 'right': 6})
        self.assertIn('暂不可领取', self.page('unissued', 404))
        issue = self.prepare()
        first = self.sheet('p')
        self.assertEqual(first.choices, {'left': 'available', 'right': 'unavailable'})
        self.assertIn('第 1 笔，左区底曝 5 格', self.action(first.form('base', 'left')))
        supplemental = self.sheet('p').form('supplement', 'right')
        self.assertEqual(supplemental['source'], 'issue:i-p')
        self.assertIn('第 2 笔，右区补光 2 格', self.action(supplemental))
        self.assertEqual(self.sheet('p').actions, [])
        entries = self.exposures('p')
        finished = self.post('/close', paper_id='p', seal_id='s')
        self.scenario('n3', {'issue_id': issue['issue_id'], 'base': 'left', 'supplement': 'right'},
                      [['base', 'left', 5, 1], ['supplement', 'right', 2, 2]], doses(entries),
                      {'left': 5, 'right': 2}, finished['totals'],
                      ['worksheet/sheet.py', 'worksheet/actions.py', 'bench/expose.py', 'finish/dose_check.py'],
                      '按两张真实表单各加一次，各区独立合计')

    def test_n4_replay_binding_and_original_receipt(self):
        self.prepare()
        original = self.sheet('p').form('base', 'left')
        first = self.action(original)
        self.restart()
        same = self.action(original)
        self.assertEqual(first, same)
        changed = self.action({**original, 'zone': 'right'}, 409)
        self.assertIn('data-code="action_mismatch"', changed)
        wrong_action = self.action({**original, 'action': 'abandon'}, 409)
        self.assertIn('data-code="action_mismatch"', wrong_action)
        self.assertEqual(self.receipt(original['operation_id']), first)
        self.scenario('n4', {'submitted': original, 'changed_zone': 'right'},
                      [True, True], [first == same, 'action_mismatch' in changed],
                      [['base', 'left', 5, 1]], doses(self.exposures('p')),
                      ['bench/receipts.py', 'worksheet/forms.py', 'worksheet/actions.py'],
                      '两次同参返回同一原执，换区仍只有左区首笔')
