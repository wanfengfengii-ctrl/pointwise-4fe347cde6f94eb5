from dataclasses import asdict

from darkroom_http import Problem, key
from finish.archive import load_finished_record


def read_finished_print(ledger, seal_id):
    seal_id = key(seal_id, 'seal_id')
    with ledger.read_transaction() as db:
        record = load_finished_record(db, seal_id)
    if record is None:
        raise Problem(404, 'seal_missing', '该封存号无成品')
    return asdict(record)
