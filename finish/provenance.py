from dataclasses import dataclass

from darkroom_http import Problem
from issuance.lookup import read_recipe_source


@dataclass(frozen=True)
class ExposureProvenance:
    source_kind: str
    source_id: str
    issue_id: str
    frozen_id: str


def resolve_provenance(db, ledger, entry):
    try:
        source = read_recipe_source(db, ledger, entry.source_kind, entry.source_id)
    except Problem as error:
        raise Problem(409, 'exposure_source', '实曝没有可核对的正式配方出处') from error
    if source['paper_id'] != entry.paper_id:
        raise Problem(409, 'exposure_source', '实曝与配方出处不属于同一张试纸')
    if entry.stage == 'base':
        authorized = entry.source_kind == 'issue' and entry.grids == source['base_grids']
    else:
        authorized = (entry.zone, entry.grids) == (source['supplement_zone'], source['supplement_grids'])
    if not authorized:
        raise Problem(409, 'exposure_source', '实曝区或剂量与正式配方出处不符')
    return ExposureProvenance(entry.source_kind, entry.source_id, source['issue_id'], source['frozen_id'])
