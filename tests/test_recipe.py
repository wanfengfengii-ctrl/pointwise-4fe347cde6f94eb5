from tests.support import ClassroomTest


class RecipeTests(ClassroomTest):
    def test_n1_seed_preserves_revision_and_issue(self):
        paper = 'lesson-normal'
        self.post('/papers', paper_id=paper, limits={'left': 6, 'right': 6})
        self.assertEqual(self.post('/initialize'), {'papers': 1, 'drafts': 2})
        self.assertEqual(self.get('/proof', paper_id='lesson-amend', draft_id='standard')['draft']['revision'], 1)
        edited = self.post('/drafts', paper_id=paper, draft_id='standard', base_grids=5,
                           supplement_zone='right', supplement_grids=1)
        self.assertEqual(edited['revision'], 2)
        issue = self.post('/publish', paper_id=paper, draft_id='standard', issue_id='sample-issue')
        self.action(self.sheet(paper).form('base', 'left'))
        self.assertEqual(self.post('/initialize'), {'papers': 0, 'drafts': 0})
        current = self.get('/proof', paper_id=paper, draft_id='standard')
        self.assertEqual(current['draft'], edited)
        self.assertEqual(self.get('/issue', issue_id='sample-issue'), issue)
        self.assertEqual(self.sheet(paper).choices['left'], 'exposed')
        next_draft = self.post('/drafts', paper_id=paper, draft_id='standard', base_grids=5,
                               supplement_zone='right', supplement_grids=2)
        self.assertEqual(next_draft['revision'], 3)
        self.assertEqual(self.get('/proof', paper_id=paper, draft_id='standard', revision=1)['draft']['supplement_grids'], 2)
        self.assertEqual(self.get('/proof', paper_id=paper, draft_id='standard', revision=2)['draft'], edited)
        retained = self.get('/issue', issue_id='sample-issue')
        self.assertEqual(retained, issue)
        actual = [[choice['base_zone'], choice['totals'], choice['feasible']] for choice in current['choices']]
        self.scenario('n1', {'limits': {'left': 6, 'right': 6}, 'base_grids': 5, 'right_supplement': 1},
                      [['left', {'left': 5, 'right': 1}, True], ['right', {'left': 0, 'right': 6}, True]],
                      actual, [2, 1, 'exposed'], [retained['recipe']['revision'], retained['recipe']['supplement_grids'],
                                                    self.sheet(paper).choices['left']],
                      ['recipe/samples.py', 'recipe/proof.py', 'recipe/revisions.py', 'issuance/publish.py'],
                      '5+1 恰为右区上限，原发行保留第二次草稿修订，左区底曝发布后已完成')

    def test_n1_invalid_proof_and_exact_limit(self):
        self.post('/papers', 400, paper_id='p', limits={'left': 5})
        self.post('/papers', 400, paper_id='p', limits={'left': 5, 'right': True})
        limits = {'left': 5, 'right': 2}
        self.post('/papers', paper_id='p', limits=limits)
        valid = dict(paper_id='p', limits=limits, base_grids=5, supplement_zone='right', supplement_grids=2)
        for changes in ({'base_grids': None}, {'base_grids': ''}, {'base_grids': 2.5},
                        {'supplement_zone': 'middle'}, {'supplement_grids': '2'}, {'limits': {'right': 2}}):
            with self.subTest(changes=changes):
                self.post('/proof', 400, **{**valid, **changes})
        self.post('/proof', 404, **{**valid, 'paper_id': 'missing'})
        self.post('/drafts', 404, paper_id='missing', draft_id='d', base_grids=5,
                  supplement_zone='right', supplement_grids=2)
        proof = self.post('/proof', **valid)
        self.assertEqual(proof['choices'], [
            {'base_zone': 'left', 'totals': {'left': 5, 'right': 2}, 'exceeded': [], 'feasible': True},
            {'base_zone': 'right', 'totals': {'left': 0, 'right': 7}, 'exceeded': ['right'], 'feasible': False}])

    def test_n2_separate_caps_block_unusable_issue(self):
        limits = {'left': 4, 'right': 6}
        self.post('/papers', paper_id='p', limits=limits)
        self.post('/drafts', paper_id='p', draft_id='d', base_grids=5,
                  supplement_zone='right', supplement_grids=2)
        choices = self.get('/proof', paper_id='p', draft_id='d')['choices']
        failure = self.post('/publish', 409, paper_id='p', draft_id='d', issue_id='i-p')
        self.assertEqual(failure['choices'], choices)
        missing = self.get('/issue', 404, issue_id='i-p')
        self.assertIn('paper_unissued', self.page('p', 404))
        actual = [[c['base_zone'], c['totals'], c['exceeded'], c['feasible']] for c in choices]
        self.scenario('n2', {'limits': limits, 'base_grids': 5, 'right_supplement': 2},
                      [['left', {'left': 5, 'right': 2}, ['left'], False],
                       ['right', {'left': 0, 'right': 7}, ['right'], False]], actual,
                      ['no_feasible_choice', 'issue_missing'], [failure['error'], missing['error']],
                      ['recipe/dose.py', 'recipe/proof.py', 'recipe/revisions.py', 'issuance/publish.py'],
                      '左底曝 5 大于左上限 4，右底曝与补光合计 7 大于右上限 6')
