from dataclasses import dataclass

from bench.disposition import read_choice_state
from bench.receipts import ActionReceipt, ExposureEntry, list_exposures
from darkroom_http import Problem
from recipe.dose import ZoneDose, add_zone_dose, exceeded_zones


@dataclass(frozen=True)
class SupplementTerms:
    zone: str
    grids: int
    source_kind: str
    source_id: str

    @property
    def source(self):
        return f'{self.source_kind}:{self.source_id}'


def supplement_terms(db, journal, context):
    amendment = context.get('amendment')
    if amendment is not None:
        if amendment['state'] == 'pending':
            return None
        if amendment['state'] == 'approved':
            return SupplementTerms(amendment['supplement_zone'], amendment['supplement_grids'], 'amend',
                                   amendment['amendment_id'])
    recipe = context['recipe']
    return SupplementTerms(recipe['supplement_zone'], recipe['supplement_grids'], 'issue', context['issue_id'])


def _record(db, journal, context, operation_id, stage, terms, previous, submitted_source):
    totals = ZoneDose()
    for entry in previous:
        totals = add_zone_dose(totals, entry.zone, entry.grids)
    totals = add_zone_dose(totals, terms.zone, terms.grids)
    exceeded = exceeded_zones(totals, ZoneDose(**context['recipe']['limits']))
    if exceeded:
        raise Problem(409, 'dose_exceeded', '本次曝光会超过分区限量', exceeded=exceeded)
    sequence = len(previous) + 1
    entry = ExposureEntry(context['paper_id'], operation_id, stage, terms.zone, terms.grids,
                          sequence, terms.source_kind, terms.source_id)
    receipt = ActionReceipt(entry.paper_id, operation_id, stage, entry.zone, submitted_source,
                            entry.grids, sequence)
    journal.append_exposure(db, entry)
    journal.save_receipt(db, receipt)
    return receipt


def record_base_exposure(db, journal, claim, context, zone):
    originally_offered = any(choice['base_zone'] == zone and choice['feasible']
                             for choice in context['recipe']['choices'])
    if not originally_offered:
        choice = next(choice for choice in read_choice_state(db, journal, context) if choice.zone == zone)
        if choice.status != 'available':
            raise Problem(409, 'choice_unavailable', '该分区当前不能首次底曝')
    terms = SupplementTerms(zone, context['recipe']['base_grids'], 'issue', claim.issue_id)
    return _record(db, journal, context, claim.base_operation, 'base', terms, [], '')


def record_supplement_exposure(db, journal, claim, context, zone, source):
    exposures = list_exposures(db, journal, claim.paper_id)
    if len(exposures) != 1 or exposures[0].stage != 'base':
        raise Problem(409, 'supplement_stage', '须在底曝完成后办理一次补光')
    terms = supplement_terms(db, journal, context)
    if terms is None:
        raise Problem(409, 'supplement_pending', '配方待核，补光暂不可执行')
    if (zone, source) != (terms.zone, terms.source):
        raise Problem(409, 'supplement_changed', '该表单的补光配置已变更，请重开工作纸')
    return _record(db, journal, context, claim.supplement_operation, 'supplement', terms, exposures, source)
