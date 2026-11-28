import json
from pathlib import Path

from recipe.draft import save_draft
from recipe.paper import register_paper


SAMPLES = Path(__file__).resolve().parents[1] / 'samples.json'


def initialize_samples(db, sample_path=SAMPLES):
    samples = json.loads(Path(sample_path).read_text(encoding='utf-8'))
    papers = drafts = 0
    for sample in samples:
        paper_id, draft_id = sample['paper_id'], sample['draft_id']
        if db.execute('SELECT 1 FROM papers WHERE paper_id = ?', (paper_id,)).fetchone() is None:
            register_paper(db, paper_id, sample['limits'])
            papers += 1
        found = db.execute('SELECT 1 FROM drafts WHERE paper_id = ? AND draft_id = ? LIMIT 1',
                           (paper_id, draft_id)).fetchone()
        if found is None:
            save_draft(db, paper_id, draft_id, sample['base_grids'], sample['supplement_zone'],
                       sample['supplement_grids'])
            drafts += 1
    return {'papers': papers, 'drafts': drafts}
