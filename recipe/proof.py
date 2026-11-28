from dataclasses import dataclass

from recipe.dose import ZONES, ZoneDose, add_zone_dose, exceeded_zones, validate_grids, validate_zone


@dataclass(frozen=True)
class ChoiceProof:
    base_zone: str
    totals: ZoneDose
    exceeded: list[str]
    feasible: bool


def proof_recipe(paper, base_grids, supplement_zone, supplement_grids):
    base_grids = validate_grids(base_grids, '底曝格数')
    supplement_zone = validate_zone(supplement_zone)
    supplement_grids = validate_grids(supplement_grids, '补光格数')
    proof = []
    for zone in ZONES:
        totals = add_zone_dose(ZoneDose(), zone, base_grids)
        totals = add_zone_dose(totals, supplement_zone, supplement_grids)
        exceeded = exceeded_zones(totals, paper.limits)
        proof.append(ChoiceProof(zone, totals, exceeded, not exceeded))
    return proof
