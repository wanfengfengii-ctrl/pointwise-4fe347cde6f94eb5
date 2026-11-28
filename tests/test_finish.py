from tests.support import ClassroomTest, doses


class FinishedPrintTests(ClassroomTest):
    def test_n7_base_only_close_preserves_continuation(self):
        self.prepare()
        self.action(self.sheet('p').form('base', 'left'))
        incomplete = self.post('/close', 409, paper_id='p', seal_id='s')
        missing = self.get('/finished', 404, seal_id='s')
        self.action(self.sheet('p').form('supplement', 'right'))
        record = self.post('/close', paper_id='p', seal_id='s')
        self.scenario('n7', {'paper_id': 'p', 'initial_stage': 'base', 'seal_id': 's'},
                      ['print_incomplete', 'seal_missing'], [incomplete['error'], missing['error']],
                      {'left': 5, 'right': 2}, record['totals'],
                      ['finish/dose_check.py', 'finish/close.py', 'finish/readback.py', 'bench/expose.py'],
                      '只有第一笔无法封存，复用原封存号可在右区补光之后完成')

    def test_n8_reopen_snapshot_and_actual_source_identity(self):
        issue = self.prepare()
        base = self.sheet('p').form('base', 'left')
        self.action(base)
        supplement = self.sheet('p').form('supplement', 'right')
        self.action(supplement)
        record = self.post('/close', paper_id='p', seal_id='s')
        self.assertNotEqual(base['operation_id'], supplement['operation_id'])
        seen = []
        for entry in record['exposures']:
            provenance = entry['provenance']
            self.assertNotEqual(entry['operation_id'], provenance['source_id'])
            seen.append([provenance['source_kind'], provenance['source_id'], provenance['issue_id'],
                         provenance['frozen_id']])
        self.assertEqual(seen, [['issue', 'i-p', 'i-p', issue['frozen_id']]] * 2)
        self.assertEqual([entry['operation_id'] for entry in record['exposures']],
                         [base['operation_id'], supplement['operation_id']])
        self.assertEqual([entry['cumulative'] for entry in record['exposures']],
                         [{'left': 5, 'right': 0}, {'left': 5, 'right': 2}])
        self.post('/drafts', paper_id='p', draft_id='d', base_grids=4, supplement_zone='left', supplement_grids=1)
        self.post('/initialize')
        self.restart()
        reopened = self.get('/finished', seal_id='s')
        self.assertEqual(reopened, record)
        self.assertEqual(self.post('/close', paper_id='p', seal_id='s'), record)
        self.assertEqual(self.post('/close', 409, paper_id='lesson-normal', seal_id='s')['error'], 'seal_mismatch')
        self.assertEqual(self.get('/finished', 404, seal_id='unused')['error'], 'seal_missing')
        self.scenario('n8', {'seal_id': 's', 'issue_id': 'i-p', 'operations': [base['operation_id'], supplement['operation_id']]},
                      [['base', 'left', 5, 1], ['supplement', 'right', 2, 2]], doses(reopened['exposures']),
                      [{'left': 5, 'right': 2}, ['i-p', 'i-p'], True],
                      [reopened['totals'], [row['provenance']['issue_id'] for row in reopened['exposures']],
                       reopened == record],
                      ['finish/dose_check.py', 'finish/provenance.py', 'finish/archive.py', 'finish/readback.py'],
                      '依两笔课堂表单手算，再比对封存时的冻结发行及重开后的持久快照')
