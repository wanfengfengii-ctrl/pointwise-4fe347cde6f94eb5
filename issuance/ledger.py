from contextlib import contextmanager
import sqlite3

from finish.archive import create_archive_table
from recipe.draft import create_draft_table
from recipe.paper import create_paper_table
from recipe.revisions import create_revision_table


class IssuanceLedger:
    def __init__(self, path):
        self.path = path

    def initialize(self):
        with self.write_transaction() as db:
            create_paper_table(db)
            create_draft_table(db)
            create_revision_table(db)
            db.execute('''CREATE TABLE IF NOT EXISTS issues (
                issue_id TEXT PRIMARY KEY, paper_id TEXT NOT NULL UNIQUE REFERENCES papers(paper_id),
                frozen_id TEXT NOT NULL UNIQUE REFERENCES frozen_recipes(frozen_id))''')
            db.execute('''CREATE TABLE IF NOT EXISTS amendments (
                amendment_id TEXT PRIMARY KEY, paper_id TEXT NOT NULL UNIQUE REFERENCES papers(paper_id),
                issue_id TEXT NOT NULL REFERENCES issues(issue_id),
                supplement_zone TEXT NOT NULL CHECK(supplement_zone IN ('left', 'right')),
                supplement_grids INTEGER NOT NULL CHECK(supplement_grids > 0),
                state TEXT NOT NULL CHECK(state IN ('pending', 'approved', 'rejected')),
                reason TEXT NOT NULL)''')
            create_archive_table(db)

    @contextmanager
    def _transaction(self, begin):
        db = sqlite3.connect(self.path, isolation_level=None, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            db.execute('PRAGMA foreign_keys = ON')
            db.execute(begin)
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def write_transaction(self):
        return self._transaction('BEGIN IMMEDIATE')

    def read_transaction(self):
        return self._transaction('BEGIN')

    def get_issue(self, db, issue_id):
        return db.execute('SELECT * FROM issues WHERE issue_id = ?', (issue_id,)).fetchone()

    def issue_for_paper(self, db, paper_id):
        return db.execute('SELECT * FROM issues WHERE paper_id = ?', (paper_id,)).fetchone()

    def insert_issue(self, db, issue_id, paper_id, frozen_id):
        db.execute('INSERT INTO issues VALUES (?, ?, ?)', (issue_id, paper_id, frozen_id))

    def get_amendment(self, db, amendment_id):
        return db.execute('SELECT * FROM amendments WHERE amendment_id = ?', (amendment_id,)).fetchone()

    def amendment_for_paper(self, db, paper_id):
        return db.execute('SELECT * FROM amendments WHERE paper_id = ?', (paper_id,)).fetchone()

    def save_amendment(self, db, result):
        db.execute('''INSERT INTO amendments VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(amendment_id) DO UPDATE SET state = excluded.state, reason = excluded.reason
            WHERE amendments.state = 'pending' ''',
                   (result.amendment_id, result.paper_id, result.issue_id, result.supplement_zone,
                    result.supplement_grids, result.state, result.reason))
