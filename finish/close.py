from dataclasses import asdict

from bench.receipts import ExposureEntry
from darkroom_http import Problem, key
from finish.archive import FinishedRecord, load_finished_record, save_finished_record
from finish.dose_check import check_exposure_sequence
from finish.provenance import resolve_provenance
from recipe.paper import read_paper


def _existing(db, seal_id, paper_id):
    record = load_finished_record(db, seal_id)
    if record is not None and record.paper_id != paper_id:
        raise Problem(409, 'seal_mismatch', '该封存号已对应其他试纸')
    return record


def close_finished_print(ledger, fetch_exposures, paper_id, seal_id):
    paper_id, seal_id = key(paper_id, 'paper_id'), key(seal_id, 'seal_id')
    with ledger.read_transaction() as db:
        stored = _existing(db, seal_id, paper_id)
        if stored is not None:
            return asdict(stored)
        paper = read_paper(db, paper_id)
    entries = [ExposureEntry(**entry) for entry in fetch_exposures(paper_id)]
    with ledger.write_transaction() as db:
        stored = _existing(db, seal_id, paper_id)
        if stored is not None:
            return asdict(stored)
        check = check_exposure_sequence(paper, entries)
        evidence = []
        for entry, cumulative in zip(entries, check.steps, strict=True):
            provenance = resolve_provenance(db, ledger, entry)
            evidence.append({**asdict(entry), 'cumulative': asdict(cumulative),
                             'provenance': asdict(provenance)})
        record = FinishedRecord(seal_id, paper_id, asdict(check.totals), evidence)
        save_finished_record(db, record)
        return asdict(record)
