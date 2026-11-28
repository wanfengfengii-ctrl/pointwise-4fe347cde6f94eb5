import argparse
from dataclasses import asdict
from http.server import ThreadingHTTPServer
from pathlib import Path

from bench.disposition import review_amendment
from bench.journal import BenchJournal
from bench.receipts import list_exposures, read_receipt
from darkroom_http import LocalHandler, Problem, key, request_json
from worksheet.actions import replay_action, submit_action
from worksheet.forms import parse_action_form
from worksheet.result import page, render_action_result
from worksheet.sheet import show_sheet


class WorksheetHandler(LocalHandler):
    def _context(self, paper_id):
        return request_json(self.server.mentor_url, '/context', query={'paper_id': paper_id})

    def do_GET(self):
        route, paper_id = '', None
        journal = self.server.journal
        try:
            route, query = self.target()
            if route == '/sheet':
                paper_id = key(query.get('paper_id'), 'paper_id')
                self.send_html(show_sheet(journal, self._context(paper_id)))
            elif route == '/receipt':
                with journal.read_transaction() as db:
                    receipt = read_receipt(db, journal, query.get('operation_id'))
                if receipt is None:
                    raise Problem(404, 'receipt_missing', '无该操作回执')
                self.send_html(render_action_result(receipt=receipt))
            elif route == '/desk/exposures':
                paper_id = key(query.get('paper_id'), 'paper_id')
                with journal.read_transaction() as db:
                    entries = list_exposures(db, journal, paper_id)
                self.send_json([asdict(entry) for entry in entries])
            elif route == '/':
                self.send_html(page('暗房工作纸', '<form action="/sheet"><label>试纸号 '
                                    '<input required name="paper_id"></label> <button>打开工作纸</button></form>'))
            else:
                raise Problem(404, 'route_missing', '无该桌端入口')
        except Problem as problem:
            self._error(route, problem, paper_id)

    def do_POST(self):
        route, paper_id = '', None
        journal = self.server.journal
        try:
            route, _ = self.target()
            if route == '/action':
                form = parse_action_form(self.body('application/x-www-form-urlencoded'))
                paper_id = form.paper_id
                with journal.read_transaction() as db:
                    receipt = replay_action(db, journal, form)
                if receipt is None:
                    receipt = submit_action(journal, self._context(paper_id),
                                            lambda: self._context(paper_id), form)
                self.send_html(render_action_result(receipt=receipt))
            elif route == '/desk/review':
                self.send_json(review_amendment(journal, self.json_body()))
            else:
                raise Problem(404, 'route_missing', '无该桌端入口')
        except Problem as problem:
            self._error(route, problem, paper_id)

    def _error(self, route, problem, paper_id):
        if route.startswith('/desk/'):
            self.send_json(problem.payload, problem.status)
        else:
            self.send_html(render_action_result(problem=problem, paper_id=paper_id), problem.status)


def new_worksheet(path, mentor_url, port):
    journal = BenchJournal(path)
    journal.initialize()
    server = ThreadingHTTPServer(('127.0.0.1', port), WorksheetHandler)
    server.journal = journal
    server.mentor_url = mentor_url
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description='运行独立的本机暗房桌端')
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--mentor', required=True)
    parser.add_argument('--port', type=int, default=8766)
    args = parser.parse_args(argv)
    args.db.parent.mkdir(parents=True, exist_ok=True)
    with new_worksheet(args.db, args.mentor, args.port) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
