from dataclasses import dataclass

from darkroom_http import Problem


@dataclass(frozen=True)
class BenchClaim:
    paper_id: str
    issue_id: str
    frozen_id: str
    base_operation: str
    supplement_operation: str

    def operation_for(self, action, zone):
        if action == 'base':
            return self.base_operation
        if action == 'supplement':
            return self.supplement_operation
        if action == 'abandon':
            return f'abandon:{self.paper_id}:{zone}'
        raise Problem(400, 'invalid_action', '未知网页动作')


def read_claim(db, journal, paper_id):
    row = journal.get_claim(db, paper_id)
    return BenchClaim(**dict(row)) if row is not None else None


def require_issue_binding(claim, context):
    if (claim.paper_id, claim.issue_id, claim.frozen_id) != (
            context['paper_id'], context['issue_id'], context['frozen_id']):
        raise Problem(409, 'claim_binding', '领取记录与当前发行不一致')


def claim_paper(db, journal, context):
    paper_id = context['paper_id']
    claim = read_claim(db, journal, paper_id)
    if claim is None:
        claim = BenchClaim(paper_id, context['issue_id'], context['frozen_id'],
                           f'base:{paper_id}', f'supplement:{paper_id}')
        journal.save_claim(db, claim)
    else:
        require_issue_binding(claim, context)
    return claim
