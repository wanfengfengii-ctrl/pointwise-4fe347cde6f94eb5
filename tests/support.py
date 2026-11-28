from html.parser import HTMLParser
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from darkroom_http import LocalHandler, address, running
from issuance.http import new_mentor
from worksheet.server import new_worksheet


class DeliveryGate:
    def __init__(self):
        self.blocked = set()
        self.drop_next = set()
        self.lock = Lock()

    def hold_before(self, path):
        with self.lock:
            self.blocked.add(path)

    def hold_after_once(self, path):
        with self.lock:
            self.drop_next.add(path)

    def before(self, path):
        with self.lock:
            return path in self.blocked

    def after(self, path):
        with self.lock:
            if path not in self.drop_next:
                return False
            self.drop_next.remove(path)
            return True


class DeskRelay(LocalHandler):
    def do_GET(self):
        self._forward()

    def do_POST(self):
        self._forward()

    def _forward(self):
        path = urlsplit(self.path).path
        gate = self.server.gate
        if gate.before(path):
            self.send_json({'error': 'delivery_held', 'forwarded': False}, 504)
            return
        headers = {}
        data = None
        if self.command == 'POST':
            data = self.rfile.read(int(self.headers['Content-Length']))
            headers['Content-Type'] = self.headers['Content-Type']
        source = HTTPConnection('127.0.0.1', self.server.desk_port, timeout=3)
        try:
            source.request(self.command, self.path, body=data, headers=headers)
            response = source.getresponse()
            status, media_type = response.status, response.headers.get_content_type()
            contents = response.read()
        finally:
            source.close()
        if gate.after(path):
            self.send_json({'error': 'reply_held', 'forwarded': True}, 504)
            return
        self.send_payload(status, media_type, contents)


class WorksheetForms(HTMLParser):
    def __init__(self, document):
        super().__init__()
        self.actions = []
        self.current = None
        self.choices = {}
        self.amendment_state = None
        self.feed(document)
        self.close()

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == 'form' and attrs.get('method') == 'post' and attrs.get('action') == '/action':
            self.current = {}
        elif tag == 'input' and self.current is not None and attrs.get('type') == 'hidden':
            self.current[attrs['name']] = attrs['value']
        elif tag == 'li' and 'data-choice-state' in attrs:
            self.choices[attrs['data-zone']] = attrs['data-choice-state']
        elif 'data-amendment-state' in attrs:
            self.amendment_state = attrs['data-amendment-state']

    def handle_endtag(self, tag):
        if tag == 'form' and self.current is not None:
            self.actions.append(self.current)
            self.current = None

    def form(self, action, zone):
        matches = [form for form in self.actions if (form['action'], form['zone']) == (action, zone)]
        if len(matches) != 1:
            raise AssertionError(f'Expected one {action} {zone} form, found {len(matches)}')
        return matches[0]


def exchange(url, path, *, query=None, payload=None, form=None):
    target = url + path + ('?' + urlencode(query) if query else '')
    encoded = None
    headers = {}
    if payload is not None:
        encoded = json.dumps(payload).encode()
        headers['Content-Type'] = 'application/json'
    if form is not None:
        encoded = urlencode(form).encode()
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    try:
        response = urlopen(Request(target, encoded, headers), timeout=6)
    except HTTPError as error:
        response = error
    with response:
        text = response.read().decode()
        if response.headers.get_content_type() == 'application/json':
            return response.code, json.loads(text)
        return response.code, text


class ClassroomTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix='darkroom-test-')
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.services = None
        self.addCleanup(self._stop)
        self._start()

    def _start(self):
        mentor = new_mentor(self.directory / 'mentor.sqlite3', 0)
        desk = new_worksheet(self.directory / 'desk.sqlite3', address(mentor), 0)
        relay = ThreadingHTTPServer(('127.0.0.1', 0), DeskRelay)
        self.gate = relay.gate = DeliveryGate()
        relay.desk_port = desk.server_port
        mentor.desk_url = address(relay)
        self.mentor, self.desk = address(mentor), address(relay)
        self.services = running(mentor, desk, relay)
        self.services.__enter__()

    def _stop(self):
        if self.services is not None:
            self.services.__exit__(None, None, None)
            self.services = None

    def restart(self):
        self._stop()
        self._start()

    def get(self, path, status=200, **query):
        actual, value = exchange(self.mentor, path, query=query)
        self.assertEqual(actual, status, value)
        return value

    def post(self, path, status=200, **payload):
        actual, value = exchange(self.mentor, path, payload=payload)
        self.assertEqual(actual, status, value)
        return value

    def page(self, paper, status=200):
        actual, value = exchange(self.desk, '/sheet', query={'paper_id': paper})
        self.assertEqual(actual, status, value)
        return value

    def sheet(self, paper):
        return WorksheetForms(self.page(paper))

    def action(self, form, status=200):
        actual, value = exchange(self.desk, '/action', form=form)
        self.assertEqual(actual, status, value)
        return value

    def receipt(self, operation_id):
        status, result = exchange(self.desk, '/receipt', query={'operation_id': operation_id})
        self.assertEqual(status, 200, result)
        return result

    def exposures(self, paper):
        status, result = exchange(self.desk, '/desk/exposures', query={'paper_id': paper})
        self.assertEqual(status, 200, result)
        return result

    def prepare(self, paper='p', supplement='right', left=6, right=6):
        self.post('/papers', paper_id=paper, limits={'left': left, 'right': right})
        self.post('/drafts', paper_id=paper, draft_id='d', base_grids=5,
                  supplement_zone=supplement, supplement_grids=2)
        return self.post('/publish', paper_id=paper, draft_id='d', issue_id=f'i-{paper}')

    def amend(self, paper='p', grids=2, zone='right', status=200):
        return self.post('/amend', status, paper_id=paper, issue_id=f'i-{paper}', amendment_id=f'a-{paper}',
                         supplement_zone=zone, supplement_grids=grids)

    def scenario(self, case_id, inputs, expected, actual, downstream_expected, downstream_actual,
                 code_paths, oracle):
        self.assertEqual(actual, expected, case_id)
        self.assertEqual(downstream_actual, downstream_expected, case_id)
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': case_id, 'input': inputs, 'expected': expected, 'actual': actual,
            'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
            'code_paths': code_paths, 'oracle': oracle}, ensure_ascii=False, sort_keys=True))


def doses(entries):
    return [[entry['stage'], entry['zone'], entry['grids'], entry['sequence']] for entry in entries]
