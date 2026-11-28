from dataclasses import dataclass

from darkroom_http import Problem
from recipe.dose import ZoneDose, add_zone_dose, exceeded_zones


@dataclass(frozen=True)
class DoseCheck:
    totals: ZoneDose
    steps: tuple[ZoneDose, ...]


def check_exposure_sequence(paper, entries):
    if len(entries) < 2:
        raise Problem(409, 'print_incomplete', '底曝和补光齐全后才可封存')
    if len(entries) != 2 or [entry.stage for entry in entries] != ['base', 'supplement']:
        raise Problem(409, 'exposure_sequence', '实曝阶段顺序无效')
    totals = ZoneDose()
    steps = []
    for ordinal, entry in enumerate(entries, 1):
        if entry.paper_id != paper.paper_id or entry.sequence != ordinal:
            raise Problem(409, 'exposure_sequence', '实曝试纸或顺序不一致')
        try:
            totals = add_zone_dose(totals, entry.zone, entry.grids)
        except Problem as error:
            raise Problem(409, 'exposure_grids', '实曝区或格数无效') from error
        exceeded = exceeded_zones(totals, paper.limits)
        if exceeded:
            raise Problem(409, 'dose_exceeded', '逐笔实曝超过分区限量', exceeded=exceeded)
        steps.append(totals)
    return DoseCheck(totals, tuple(steps))
