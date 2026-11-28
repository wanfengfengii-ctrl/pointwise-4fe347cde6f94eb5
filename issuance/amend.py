from dataclasses import asdict, dataclass, replace

from darkroom_http import PeerUnavailable, Problem, key
from issuance.lookup import read_amendment, read_context, read_issue
from recipe.dose import ZoneDose, add_zone_dose, exceeded_zones, validate_grids, validate_zone
from recipe.paper import Paper
from recipe.proof import proof_recipe


@dataclass(frozen=True)
class AmendmentResult:
    amendment_id: str
    paper_id: str
    issue_id: str
    supplement_zone: str
    supplement_grids: int
    state: str
    reason: str

    def binding(self):
        return (self.paper_id, self.issue_id, self.supplement_zone, self.supplement_grids)


def _proposal_choices(result, recipe):
    paper = Paper(result.paper_id, ZoneDose(**recipe['limits']))
    return proof_recipe(paper, recipe['base_grids'], result.supplement_zone, result.supplement_grids)


def submit_amendment(ledger, review, paper_id, issue_id, amendment_id, supplement_zone, supplement_grids):
    proposed = AmendmentResult(key(amendment_id, 'amendment_id'), key(paper_id, 'paper_id'),
                               key(issue_id, 'issue_id'), validate_zone(supplement_zone),
                               validate_grids(supplement_grids), 'pending', 'awaiting_desk')
    with ledger.write_transaction() as db:
        row = ledger.get_amendment(db, proposed.amendment_id)
        if row is not None:
            stored = AmendmentResult(**dict(row))
            if stored.binding() != proposed.binding():
                raise Problem(409, 'amendment_mismatch', '同一改签号的请求参数不同')
            if stored.state != 'pending':
                return asdict(stored)
        else:
            issue = read_issue(db, ledger, proposed.issue_id)
            if issue['paper_id'] != proposed.paper_id:
                raise Problem(409, 'issue_binding', '发行号不属于该试纸')
            if ledger.amendment_for_paper(db, proposed.paper_id) is not None:
                raise Problem(409, 'amendment_exists', '该试纸已有改签单')
            if not any(choice.feasible for choice in _proposal_choices(proposed, issue['recipe'])):
                raise Problem(409, 'no_feasible_choice', '改签配方没有可行组合')
            ledger.save_amendment(db, proposed)
    return reconcile_amendment(ledger, review, proposed.amendment_id)


def _verdict(current, recipe, evidence):
    if evidence is None:
        return 'approved', 'compatible_remaining_choices'
    if (evidence['paper_id'], evidence['issue_id'], evidence['amendment_id']) != (
            current.paper_id, current.issue_id, current.amendment_id):
        raise Problem(409, 'review_binding', '桌端核实事实与改签单不一致')
    if evidence['original_supplement_done']:
        return 'rejected', 'supplement_completed'
    base = evidence['base']
    if base is not None:
        totals = add_zone_dose(ZoneDose(), base['zone'], base['grids'])
        totals = add_zone_dose(totals, current.supplement_zone, current.supplement_grids)
        if exceeded_zones(totals, ZoneDose(**recipe['limits'])):
            return 'rejected', 'actual_base_conflict'
        return 'approved', 'compatible_actual_base'
    feasible = {choice.base_zone for choice in _proposal_choices(current, recipe) if choice.feasible}
    original = {choice['base_zone'] for choice in recipe['choices'] if choice['feasible']}
    possible = (original | feasible) - set(evidence['abandoned'])
    if possible and possible <= feasible:
        return 'approved', 'compatible_remaining_choices'
    return 'pending', 'awaiting_desk'


def reconcile_amendment(ledger, review, amendment_id):
    with ledger.read_transaction() as db:
        current = AmendmentResult(**read_amendment(db, ledger, amendment_id))
        if current.state != 'pending':
            return asdict(current)
        context = read_context(db, ledger, current.paper_id)
    try:
        evidence = review(context)
    except PeerUnavailable:
        evidence = None
    with ledger.write_transaction() as db:
        current = AmendmentResult(**read_amendment(db, ledger, amendment_id))
        if current.state == 'pending':
            state, reason = _verdict(current, context['recipe'], evidence)
            current = replace(current, state=state, reason=reason)
            ledger.save_amendment(db, current)
        return asdict(current)
