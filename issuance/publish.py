from darkroom_http import Problem, key
from issuance.lookup import read_issue
from recipe.dose import validate_grids
from recipe.draft import read_draft
from recipe.paper import read_paper
from recipe.revisions import freeze_recipe


def publish_recipe(ledger, paper_id, draft_id, issue_id, revision=None):
    issue_id = key(issue_id, 'issue_id')
    paper_id = key(paper_id, 'paper_id')
    draft_id = key(draft_id, 'draft_id')
    if revision is not None:
        validate_grids(revision, '修订号')
    with ledger.write_transaction() as db:
        if ledger.get_issue(db, issue_id) is not None:
            original = read_issue(db, ledger, issue_id)
            recipe = original['recipe']
            if original['paper_id'] != paper_id or recipe['draft_id'] != draft_id or (
                    revision is not None and recipe['revision'] != revision):
                raise Problem(409, 'issue_mismatch', '同一发行号的请求参数不同')
            return original
        paper = read_paper(db, paper_id)
        if ledger.issue_for_paper(db, paper_id) is not None:
            raise Problem(409, 'paper_issued', '试纸已有发行单')
        draft = read_draft(db, paper_id, draft_id, revision)
        frozen = freeze_recipe(db, f'frozen:{issue_id}', paper, draft)
        ledger.insert_issue(db, issue_id, paper_id, frozen.frozen_id)
        return read_issue(db, ledger, issue_id)
