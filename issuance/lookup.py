from dataclasses import asdict

from darkroom_http import Problem, key
from recipe.revisions import read_frozen_recipe


def read_issue(db, ledger, issue_id):
    row = ledger.get_issue(db, key(issue_id, 'issue_id'))
    if row is None:
        raise Problem(404, 'issue_missing', '无该发行单')
    return {**dict(row), 'recipe': asdict(read_frozen_recipe(db, row['frozen_id']))}


def read_amendment(db, ledger, amendment_id):
    row = ledger.get_amendment(db, key(amendment_id, 'amendment_id'))
    if row is None:
        raise Problem(404, 'amendment_missing', '无该改签单')
    return dict(row)


def read_context(db, ledger, paper_id):
    original = ledger.issue_for_paper(db, key(paper_id, 'paper_id'))
    if original is None:
        raise Problem(404, 'paper_unissued', '试纸未发行，暂不可领取')
    result = read_issue(db, ledger, original['issue_id'])
    amendment = ledger.amendment_for_paper(db, paper_id)
    result['amendment'] = dict(amendment) if amendment is not None else None
    return result


def read_recipe_source(db, ledger, source_kind, source_id):
    amendment = None
    if source_kind == 'amend':
        amendment = read_amendment(db, ledger, source_id)
        if amendment['state'] != 'approved':
            raise Problem(409, 'source_unapproved', '出票出处尚未签出')
        issue_id = amendment['issue_id']
    elif source_kind == 'issue':
        issue_id = source_id
    else:
        raise Problem(409, 'source_kind', '曝光出处类型无效')
    issue = read_issue(db, ledger, issue_id)
    recipe = issue['recipe']
    supplement = amendment if amendment is not None else recipe
    return {'source_kind': source_kind, 'source_id': source_id, 'issue_id': issue_id,
            'paper_id': issue['paper_id'], 'frozen_id': issue['frozen_id'],
            'base_grids': recipe['base_grids'], 'supplement_zone': supplement['supplement_zone'],
            'supplement_grids': supplement['supplement_grids']}
