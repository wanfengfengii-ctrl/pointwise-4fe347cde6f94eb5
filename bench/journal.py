from contextlib import contextmanager
from dataclasses import asdict
import json
import sqlite3


class BenchJournal:
    def __init__(self, path):
        self.path = path

    def initialize(self):
        with self.write_transaction() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS claims (
                paper_id TEXT PRIMARY KEY, issue_id TEXT NOT NULL UNIQUE, frozen_id TEXT NOT NULL,
                base_operation TEXT NOT NULL UNIQUE, supplement_operation TEXT NOT NULL UNIQUE)''')
            db.execute('''CREATE TABLE IF NOT EXISTS choice_dispositions (
                paper_id TEXT NOT NULL REFERENCES claims(paper_id),
                zone TEXT NOT NULL CHECK(zone IN ('left', 'right')), operation_id TEXT NOT NULL UNIQUE,
                PRIMARY KEY(paper_id, zone))''')
            db.execute('''CREATE TABLE IF NOT EXISTS reviews (
                paper_id TEXT PRIMARY KEY, issue_id TEXT NOT NULL, amendment_id TEXT NOT NULL UNIQUE,
                supplement_zone TEXT NOT NULL CHECK(supplement_zone IN ('left', 'right')),
                supplement_grids INTEGER NOT NULL CHECK(supplement_grids > 0),
                status TEXT NOT NULL CHECK(status IN ('pending', 'approved', 'rejected')))''')
            db.execute('''CREATE TABLE IF NOT EXISTS receipts (
                operation_id TEXT PRIMARY KEY, paper_id TEXT NOT NULL REFERENCES claims(paper_id),
                receipt TEXT NOT NULL)''')
            db.execute('''CREATE TABLE IF NOT EXISTS exposures (
                paper_id TEXT NOT NULL REFERENCES claims(paper_id), operation_id TEXT NOT NULL UNIQUE,
                stage TEXT NOT NULL CHECK(stage IN ('base', 'supplement')),
                zone TEXT NOT NULL CHECK(zone IN ('left', 'right')),
                grids INTEGER NOT NULL CHECK(grids > 0), sequence INTEGER NOT NULL CHECK(sequence IN (1, 2)),
                source_kind TEXT NOT NULL CHECK(source_kind IN ('issue', 'amend')), source_id TEXT NOT NULL,
                PRIMARY KEY(paper_id, sequence), UNIQUE(paper_id, stage))''')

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

    def get_claim(self, db, paper_id):
        return db.execute('SELECT * FROM claims WHERE paper_id = ?', (paper_id,)).fetchone()

    def save_claim(self, db, claim):
        db.execute('INSERT INTO claims VALUES (?, ?, ?, ?, ?)',
                   (claim.paper_id, claim.issue_id, claim.frozen_id, claim.base_operation,
                    claim.supplement_operation))

    def get_disposition(self, db, paper_id, zone):
        return db.execute('SELECT * FROM choice_dispositions WHERE paper_id = ? AND zone = ?',
                          (paper_id, zone)).fetchone()

    def save_disposition(self, db, paper_id, zone, operation_id):
        db.execute('INSERT INTO choice_dispositions VALUES (?, ?, ?)', (paper_id, zone, operation_id))

    def get_review(self, db, paper_id):
        row = db.execute('SELECT * FROM reviews WHERE paper_id = ?', (paper_id,)).fetchone()
        return dict(row) if row is not None else None

    def save_review(self, db, paper, issue, amendment, zone, grids):
        db.execute("INSERT INTO reviews VALUES (?, ?, ?, ?, ?, 'pending')",
                   (paper, issue, amendment, zone, grids))

    def settle_review(self, db, paper_id, state):
        db.execute("UPDATE reviews SET status = ? WHERE paper_id = ? AND status = 'pending'",
                   (state, paper_id))

    def get_receipt(self, db, operation_id):
        row = db.execute('SELECT receipt FROM receipts WHERE operation_id = ?', (operation_id,)).fetchone()
        return json.loads(row[0]) if row is not None else None

    def save_receipt(self, db, receipt):
        db.execute('INSERT INTO receipts VALUES (?, ?, ?)',
                   (receipt.operation_id, receipt.paper_id, json.dumps(asdict(receipt))))

    def append_exposure(self, db, entry):
        db.execute('''INSERT INTO exposures (paper_id, operation_id, stage, zone, grids, sequence,
            source_kind, source_id) VALUES (:paper_id, :operation_id, :stage, :zone, :grids,
            :sequence, :source_kind, :source_id)''', asdict(entry))

    def read_exposures(self, db, paper_id):
        return db.execute('SELECT * FROM exposures WHERE paper_id = ? ORDER BY sequence',
                          (paper_id,)).fetchall()
