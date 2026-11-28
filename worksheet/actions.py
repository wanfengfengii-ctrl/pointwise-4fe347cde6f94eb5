from dataclasses import dataclass

from bench.claim import read_claim, require_issue_binding
from bench.disposition import abandon_choice, observe_amendment
from bench.expose import record_base_exposure, record_supplement_exposure, supplement_terms
from bench.receipts import list_exposures, match_replay, read_receipt
from darkroom_http import Problem
from worksheet.forms import ActionForm


ZONE_NAMES = {'left': '左区', 'right': '右区'}


@dataclass(frozen=True)
class AvailableAction:
    form: ActionForm
    label: str


def available_actions(db, journal, claim, context, choices):
    actions = []
    for choice in choices:
        zone = choice.zone
        name = ZONE_NAMES[zone]
        if choice.status == 'available':
            form = ActionForm(claim.paper_id, claim.base_operation, 'base', zone)
            actions.append(AvailableAction(form, f'{name}底曝 {context["recipe"]["base_grids"]} 格'))
        if choice.can_abandon:
            form = ActionForm(claim.paper_id, claim.operation_for('abandon', zone), 'abandon', zone)
            actions.append(AvailableAction(form, f'放弃{name}底曝'))
    exposures = list_exposures(db, journal, claim.paper_id)
    terms = supplement_terms(db, journal, context)
    if len(exposures) == 1 and terms is not None:
        form = ActionForm(claim.paper_id, claim.supplement_operation, 'supplement', terms.zone, terms.source)
        actions.append(AvailableAction(form, f'{ZONE_NAMES[terms.zone]}补光 {terms.grids} 格'))
    return actions


def replay_action(db, journal, form):
    receipt = read_receipt(db, journal, form.operation_id)
    if receipt is not None:
        return match_replay(receipt, form.paper_id, form.action, form.zone, form.source)
    return None


def submit_action(journal, context, refresh, form):
    with journal.write_transaction() as db:
        receipt = replay_action(db, journal, form)
        if receipt is not None:
            return receipt
        claim = read_claim(db, journal, form.paper_id)
        if claim is None:
            raise Problem(404, 'claim_missing', '请先打开工作纸领取该试纸')
        require_issue_binding(claim, context)
        if form.operation_id != claim.operation_for(form.action, form.zone):
            raise Problem(409, 'action_binding', '操作号与该试纸的动作不符')
        current = refresh()
        require_issue_binding(claim, current)
        observe_amendment(db, journal, current)
        if form.action == 'base':
            return record_base_exposure(db, journal, claim, current, form.zone)
        if form.action == 'abandon':
            return abandon_choice(db, journal, claim, current, form.zone, form.operation_id)
        return record_supplement_exposure(db, journal, claim, current, form.zone, form.source)
