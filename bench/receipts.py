from dataclasses import dataclass

from darkroom_http import Problem


@dataclass(frozen=True)
class ExposureEntry:
    paper_id: str
    operation_id: str
    stage: str
    zone: str
    grids: int
    sequence: int
    source_kind: str
    source_id: str


@dataclass(frozen=True)
class ActionReceipt:
    paper_id: str
    operation_id: str
    action: str
    zone: str
    source: str
    grids: int | None = None
    sequence: int | None = None


def read_receipt(db, journal, operation_id):
    row = journal.get_receipt(db, operation_id)
    return ActionReceipt(**row) if row is not None else None


def match_replay(receipt, paper_id, action, zone, source):
    if (receipt.paper_id, receipt.action, receipt.zone, receipt.source) != (paper_id, action, zone, source):
        raise Problem(409, 'action_mismatch', '同一操作号的请求参数不同')
    return receipt


def list_exposures(db, journal, paper_id):
    return [ExposureEntry(**dict(row)) for row in journal.read_exposures(db, paper_id)]
