import argparse
from dataclasses import asdict
from html.parser import HTMLParser
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from darkroom_http import LocalHandler, Problem, address, request_json, running
from finish.close import close_finished_print
from finish.readback import read_finished_print
from issuance.amend import reconcile_amendment, submit_amendment
from issuance.ledger import IssuanceLedger
from issuance.lookup import read_amendment, read_context, read_issue
from issuance.publish import publish_recipe
from recipe.dose import ZoneDose
from recipe.draft import read_draft, save_draft
from recipe.paper import read_paper, register_paper
from recipe.proof import proof_recipe
from recipe.samples import initialize_samples
from worksheet.server import new_worksheet


def _revision(query):
    value = query.get('revision')
    if value is None:
        return None
    if not value.isascii() or not value.isdecimal() or len(value) > 19:
        raise Problem(400, 'invalid_revision', '修订号必须是正整数')
    return int(value)


def _proof(paper, base_grids, supplement_zone, supplement_grids):
    return {'paper_id': paper.paper_id, 'limits': asdict(paper.limits),
            'choices': [asdict(choice) for choice in proof_recipe(paper, base_grids, supplement_zone,
                                                                supplement_grids)]}


class MentorHandler(LocalHandler):
    def do_GET(self):
        try:
            route, query = self.target()
            self.send_json(self._read(route, query))
        except Problem as problem:
            self.send_json(problem.payload, problem.status)

    def do_POST(self):
        try:
            route, _ = self.target()
            self.send_json(self._write(route, self.json_body()))
        except Problem as problem:
            self.send_json(problem.payload, problem.status)

    def _read(self, route, query):
        ledger = self.server.ledger
        if route == '/finished':
            return read_finished_print(ledger, query.get('seal_id'))
        with ledger.read_transaction() as db:
            if route == '/issue':
                return read_issue(db, ledger, query.get('issue_id'))
            if route == '/amend':
                return read_amendment(db, ledger, query.get('amendment_id'))
            if route == '/context':
                return read_context(db, ledger, query.get('paper_id'))
            if route == '/proof':
                paper = read_paper(db, query.get('paper_id'))
                draft = read_draft(db, paper.paper_id, query.get('draft_id'), _revision(query))
                return {**_proof(paper, draft.base_grids, draft.supplement_zone, draft.supplement_grids),
                        'draft': asdict(draft)}
        raise Problem(404, 'route_missing', '无该导师入口')

    def _review(self, context):
        return request_json(self.server.desk_url, '/desk/review', payload=context)

    def _exposures(self, paper_id):
        return request_json(self.server.desk_url, '/desk/exposures', query={'paper_id': paper_id})

    def _write(self, route, body):
        ledger = self.server.ledger
        paper_id = body.get('paper_id')
        if route == '/publish':
            return publish_recipe(ledger, paper_id, body.get('draft_id'), body.get('issue_id'),
                                  body.get('revision'))
        if route == '/amend':
            return submit_amendment(ledger, self._review, paper_id, body.get('issue_id'),
                                    body.get('amendment_id'), body.get('supplement_zone'),
                                    body.get('supplement_grids'))
        if route == '/reconcile':
            return reconcile_amendment(ledger, self._review, body.get('amendment_id'))
        if route == '/close':
            return close_finished_print(ledger, self._exposures, paper_id, body.get('seal_id'))
        if route == '/proof':
            with ledger.read_transaction() as db:
                paper = read_paper(db, paper_id)
                if ZoneDose.limits(body.get('limits')) != paper.limits:
                    raise Problem(409, 'paper_limits_fixed', '试算上限须与登记一致')
                return _proof(paper, body.get('base_grids'), body.get('supplement_zone'),
                              body.get('supplement_grids'))
        with ledger.write_transaction() as db:
            if route == '/initialize':
                return initialize_samples(db)
            if route == '/papers':
                return asdict(register_paper(db, paper_id, body.get('limits')))
            if route == '/drafts':
                return asdict(save_draft(db, paper_id, body.get('draft_id'), body.get('base_grids'),
                                         body.get('supplement_zone'), body.get('supplement_grids')))
        raise Problem(404, 'route_missing', '无该导师入口')


def new_mentor(path, port):
    ledger = IssuanceLedger(path)
    ledger.initialize()
    server = ThreadingHTTPServer(('127.0.0.1', port), MentorHandler)
    server.ledger = ledger
    server.desk_url = None
    return server


def new_classroom(directory, mentor_port, desk_port):
    directory.mkdir(parents=True, exist_ok=True)
    mentor = new_mentor(directory / 'mentor.sqlite3', mentor_port)
    try:
        with mentor.ledger.write_transaction() as db:
            initialize_samples(db)
        desk = new_worksheet(directory / 'desk.sqlite3', address(mentor), desk_port)
    except BaseException:
        mentor.server_close()
        raise
    mentor.desk_url = address(desk)
    return mentor, desk


class DemoForms(HTMLParser):
    def __init__(self):
        super().__init__()
        self.forms = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'form' and attrs.get('action') == '/action':
            self.current = {}
        if tag == 'input' and self.current is not None and attrs.get('type') == 'hidden':
            self.current[attrs['name']] = attrs['value']

    def handle_endtag(self, tag):
        if tag == 'form' and self.current is not None:
            self.forms.append(self.current)
            self.current = None


def _demo():
    with TemporaryDirectory(prefix='darkroom-demo-') as directory:
        mentor, desk = new_classroom(Path(directory), 0, 0)
        with running(mentor, desk):
            tutor, learner = address(mentor), address(desk)
            paper = 'lesson-normal'
            issue = request_json(tutor, '/publish', payload={'paper_id': paper, 'draft_id': 'standard',
                                                            'issue_id': 'demo-issue'})
            for action, zone in (('base', 'left'), ('supplement', 'right')):
                forms = DemoForms()
                with urlopen(learner + '/sheet?' + urlencode({'paper_id': paper}), timeout=4) as response:
                    forms.feed(response.read().decode())
                form = next(form for form in forms.forms if (form['action'], form['zone']) == (action, zone))
                request = Request(learner + '/action', urlencode(form).encode())
                with urlopen(request, timeout=4) as response:
                    if '已曝光' not in response.read().decode():
                        raise RuntimeError('该步骤未返回实曝回执')
            record = request_json(tutor, '/close', payload={'paper_id': paper, 'seal_id': 'demo-seal'})
            observed = [(row['stage'], row['zone'], row['grids'], row['sequence'], row['source_id'])
                        for row in record['exposures']]
            expected = [('base', 'left', 5, 1, issue['issue_id']),
                        ('supplement', 'right', 2, 2, issue['issue_id'])]
            if observed != expected or record['totals'] != {'left': 5, 'right': 2}:
                raise RuntimeError('演示成品实曝与课堂配方不符')
            print(json.dumps(record, ensure_ascii=False, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description='社区暗房导师与工作纸服务')
    commands = parser.add_subparsers(dest='command', required=True)
    serve = commands.add_parser('serve')
    serve.add_argument('--data-dir', type=Path, required=True)
    serve.add_argument('--mentor-port', type=int, default=8765)
    serve.add_argument('--desk-port', type=int, default=8766)
    commands.add_parser('demo')
    args = parser.parse_args(argv)
    if args.command == 'demo':
        _demo()
        return
    mentor, desk = new_classroom(args.data_dir, args.mentor_port, args.desk_port)
    with running(mentor, desk):
        print(f'导师 {address(mentor)} · 学员 {address(desk)}', flush=True)
        try:
            Event().wait()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
