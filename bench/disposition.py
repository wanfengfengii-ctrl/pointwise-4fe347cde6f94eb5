from dataclasses import asdict, dataclass

from bench.claim import read_claim, require_issue_binding
from bench.receipts import ActionReceipt, list_exposures
from darkroom_http import Problem
from recipe.dose import ZONES, ZoneDose
from recipe.paper import Paper
from recipe.proof import proof_recipe


@dataclass(frozen=True)
class ChoiceDisposition:
    zone: str
    status: str
    can_abandon: bool = False


def observe_amendment(db, journal, context):
    paper_id, issue_id = context['paper_id'], context['issue_id']
    review = journal.get_review(db, paper_id)
    amendment = context.get('amendment')
    if amendment is None:
        return review
    identity = (amendment['amendment_id'], amendment['supplement_zone'], amendment['supplement_grids'])
    if (amendment['paper_id'], amendment['issue_id']) != (paper_id, issue_id):
        raise Problem(409, 'review_binding', '改签与桌端发行上下文不一致')
    if review is None:
        journal.save_review(db, paper_id, issue_id, *identity)
        review = journal.get_review(db, paper_id)
    saved = tuple(review[name] for name in ('amendment_id', 'supplement_zone', 'supplement_grids'))
    if review['issue_id'] != issue_id or saved != identity:
        raise Problem(409, 'review_binding', '已登记的桌端提案与本次请求不一致')
    if amendment['state'] != 'pending' and review['status'] == 'pending':
        journal.settle_review(db, paper_id, amendment['state'])
        review = journal.get_review(db, paper_id)
    return review


def _compatible_zones(context, review):
    recipe = context['recipe']
    paper = Paper(context['paper_id'], ZoneDose(**recipe['limits']))
    return {choice.base_zone for choice in proof_recipe(
        paper, recipe['base_grids'], review['supplement_zone'], review['supplement_grids']) if choice.feasible}


def read_choice_state(db, journal, context):
    paper_id = context['paper_id']
    exposures = list_exposures(db, journal, paper_id)
    base = exposures[0] if exposures else None
    review = journal.get_review(db, paper_id)
    original = {choice['base_zone'] for choice in context['recipe']['choices'] if choice['feasible']}
    proposed = _compatible_zones(context, review) if review is not None else set()
    pending = review is not None and review['status'] == 'pending'
    if pending:
        candidates = original | proposed
    elif review is not None and review['status'] == 'approved':
        candidates = proposed
    else:
        candidates = original
    choices = []
    for zone in ZONES:
        if base is not None and base.zone == zone:
            choice = ChoiceDisposition(zone, 'exposed')
        elif journal.get_disposition(db, paper_id, zone) is not None:
            choice = ChoiceDisposition(zone, 'abandoned')
        elif base is not None:
            choice = ChoiceDisposition(zone, 'closed')
        elif zone in candidates:
            choice = ChoiceDisposition(zone, 'available', pending and zone not in proposed)
        else:
            choice = ChoiceDisposition(zone, 'unavailable')
        choices.append(choice)
    return choices


def abandon_choice(db, journal, claim, context, zone, operation_id):
    choice = next(choice for choice in read_choice_state(db, journal, context) if choice.zone == zone)
    if not choice.can_abandon:
        raise Problem(409, 'choice_not_abandonable', '当前分区没有可放弃的冲突底曝选择')
    receipt = ActionReceipt(claim.paper_id, operation_id, 'abandon', zone, '')
    journal.save_disposition(db, claim.paper_id, zone, operation_id)
    journal.save_receipt(db, receipt)
    return receipt


def review_amendment(journal, context):
    paper_id, issue_id = context['paper_id'], context['issue_id']
    amendment = context.get('amendment')
    if amendment is None:
        raise Problem(409, 'review_missing', '请求缺少桌端待核提案')
    if (amendment['paper_id'], amendment['issue_id']) != (paper_id, issue_id):
        raise Problem(409, 'review_binding', '改签与桌端发行上下文不一致')
    with journal.read_transaction() as db:
        claim = read_claim(db, journal, paper_id)
        if claim is not None:
            require_issue_binding(claim, context)
        exposures = list_exposures(db, journal, paper_id)
        base = exposures[0] if exposures else None
        abandoned = [zone for zone in ZONES if journal.get_disposition(db, paper_id, zone) is not None]
        return {'paper_id': paper_id, 'issue_id': issue_id, 'amendment_id': amendment['amendment_id'],
                'base': asdict(base) if base is not None else None, 'abandoned': abandoned,
                'original_supplement_done': any(entry.stage == 'supplement' and entry.source_kind == 'issue'
                                                for entry in exposures)}
