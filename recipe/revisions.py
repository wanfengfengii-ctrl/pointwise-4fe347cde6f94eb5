from dataclasses import asdict, dataclass
import json

from darkroom_http import Problem
from recipe.dose import ZoneDose
from recipe.proof import proof_recipe


@dataclass(frozen=True)
class FrozenRecipe:
    frozen_id: str
    paper_id: str
    draft_id: str
    revision: int
    limits: ZoneDose
    base_grids: int
    supplement_zone: str
    supplement_grids: int
    choices: list[dict]


def create_revision_table(db):
    db.execute('''CREATE TABLE IF NOT EXISTS frozen_recipes (
        frozen_id TEXT PRIMARY KEY, paper_id TEXT NOT NULL REFERENCES papers(paper_id),
        recipe TEXT NOT NULL)''')


def freeze_recipe(db, frozen_id, paper, draft):
    if draft.paper_id != paper.paper_id:
        raise Problem(409, 'draft_binding', '草稿不属于该试纸')
    choices = [asdict(choice) for choice in proof_recipe(
        paper, draft.base_grids, draft.supplement_zone, draft.supplement_grids)]
    if not any(choice['feasible'] for choice in choices):
        raise Problem(409, 'no_feasible_choice', '两种底曝组合都越界', choices=choices)
    frozen = FrozenRecipe(frozen_id, paper.paper_id, draft.draft_id, draft.revision, paper.limits,
                          draft.base_grids, draft.supplement_zone, draft.supplement_grids, choices)
    db.execute('INSERT INTO frozen_recipes VALUES (?, ?, ?)',
               (frozen_id, paper.paper_id, json.dumps(asdict(frozen))))
    return frozen


def read_frozen_recipe(db, frozen_id):
    row = db.execute('SELECT recipe FROM frozen_recipes WHERE frozen_id = ?', (frozen_id,)).fetchone()
    if row is None:
        raise Problem(404, 'revision_missing', '无该冻结配方')
    values = json.loads(row[0])
    values['limits'] = ZoneDose(**values['limits'])
    return FrozenRecipe(**values)
