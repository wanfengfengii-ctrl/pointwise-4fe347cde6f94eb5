from dataclasses import dataclass

from darkroom_http import Problem, key
from recipe.dose import validate_grids, validate_zone
from recipe.paper import read_paper


@dataclass(frozen=True)
class RecipeDraft:
    paper_id: str
    draft_id: str
    revision: int
    base_grids: int
    supplement_zone: str
    supplement_grids: int


def create_draft_table(db):
    db.execute('''CREATE TABLE IF NOT EXISTS drafts (
        paper_id TEXT NOT NULL REFERENCES papers(paper_id), draft_id TEXT NOT NULL,
        revision INTEGER NOT NULL CHECK(revision > 0), base_grids INTEGER NOT NULL CHECK(base_grids > 0),
        supplement_zone TEXT NOT NULL CHECK(supplement_zone IN ('left', 'right')),
        supplement_grids INTEGER NOT NULL CHECK(supplement_grids > 0),
        PRIMARY KEY(paper_id, draft_id, revision))''')


def read_draft(db, paper_id, draft_id, revision=None):
    read_paper(db, paper_id)
    draft_id = key(draft_id, 'draft_id')
    args = (paper_id, draft_id)
    sql = 'SELECT * FROM drafts WHERE paper_id = ? AND draft_id = ?'
    if revision is not None:
        args += (validate_grids(revision, '修订号'),)
        sql += ' AND revision = ?'
    row = db.execute(sql + ' ORDER BY revision DESC LIMIT 1', args).fetchone()
    if row is None:
        raise Problem(404, 'draft_missing', '没有该草稿修订')
    return RecipeDraft(**dict(row))


def save_draft(db, paper_id, draft_id, base_grids, supplement_zone, supplement_grids):
    read_paper(db, paper_id)
    draft_id = key(draft_id, 'draft_id')
    base_grids = validate_grids(base_grids, '底曝格数')
    supplement_zone = validate_zone(supplement_zone)
    supplement_grids = validate_grids(supplement_grids, '补光格数')
    last = db.execute('SELECT MAX(revision) FROM drafts WHERE paper_id = ? AND draft_id = ?',
                      (paper_id, draft_id)).fetchone()[0]
    draft = RecipeDraft(paper_id, draft_id, (last or 0) + 1, base_grids, supplement_zone, supplement_grids)
    db.execute('INSERT INTO drafts VALUES (?, ?, ?, ?, ?, ?)',
               (draft.paper_id, draft.draft_id, draft.revision, draft.base_grids,
                draft.supplement_zone, draft.supplement_grids))
    return draft
