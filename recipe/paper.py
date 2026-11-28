from dataclasses import dataclass

from darkroom_http import Problem, key
from recipe.dose import ZoneDose


@dataclass(frozen=True)
class Paper:
    paper_id: str
    limits: ZoneDose


def create_paper_table(db):
    db.execute('''CREATE TABLE IF NOT EXISTS papers (
        paper_id TEXT PRIMARY KEY, left_limit INTEGER NOT NULL CHECK(left_limit > 0),
        right_limit INTEGER NOT NULL CHECK(right_limit > 0))''')


def read_paper(db, paper_id):
    paper_id = key(paper_id, 'paper_id')
    row = db.execute('SELECT left_limit, right_limit FROM papers WHERE paper_id = ?', (paper_id,)).fetchone()
    if row is None:
        raise Problem(404, 'paper_missing', '试纸未登记')
    return Paper(paper_id, ZoneDose(*row))


def register_paper(db, paper_id, limits):
    paper_id = key(paper_id, 'paper_id')
    limits = ZoneDose.limits(limits)
    db.execute('INSERT INTO papers VALUES (?, ?, ?) ON CONFLICT(paper_id) DO NOTHING',
               (paper_id, limits.left, limits.right))
    paper = read_paper(db, paper_id)
    if paper.limits != limits:
        raise Problem(409, 'paper_limits_fixed', '该试纸已登记其他分区上限')
    return paper
