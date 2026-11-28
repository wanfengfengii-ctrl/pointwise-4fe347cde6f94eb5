from dataclasses import asdict, dataclass
import json


@dataclass(frozen=True)
class FinishedRecord:
    seal_id: str
    paper_id: str
    totals: dict
    exposures: list[dict]


def create_archive_table(db):
    db.execute('''CREATE TABLE IF NOT EXISTS finished_prints (
        seal_id TEXT PRIMARY KEY, paper_id TEXT NOT NULL REFERENCES papers(paper_id),
        snapshot TEXT NOT NULL)''')


def save_finished_record(db, record):
    db.execute('INSERT INTO finished_prints VALUES (?, ?, ?)',
               (record.seal_id, record.paper_id, json.dumps(asdict(record), ensure_ascii=False)))


def load_finished_record(db, seal_id):
    row = db.execute('SELECT snapshot FROM finished_prints WHERE seal_id = ?', (seal_id,)).fetchone()
    return FinishedRecord(**json.loads(row[0])) if row is not None else None
