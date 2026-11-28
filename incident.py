"""Replay the amendment and worksheet incidents through the classroom HTTP interfaces."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from http.server import ThreadingHTTPServer
from threading import Event
from urllib.parse import urlsplit
import unittest

from darkroom_http import address, running
from issuance.http import new_mentor
from tests.support import ClassroomTest, DeliveryGate, DeskRelay, doses, exchange
from worksheet.server import new_worksheet


MARKER = 'DARKROOM_EXPOSURE_HANDOFF'


def report_mismatch(test, message):
    print(f'{MARKER} {message}', flush=True)
    test.fail(message)


class ExposureIncidents(ClassroomTest):
    def test_unconfirmed_right_base(self):
        self.prepare(supplement='left')
        base = self.sheet('p').form('base', 'right')
        self.gate.hold_after_once('/action')
        self.assertEqual(self.action(base, 504), {'error': 'reply_held', 'forwarded': True})
        self.gate.hold_before('/desk/review')
        decision = self.amend()
        self.assertEqual(self.get('/amend', amendment_id='a-p'), decision)
        expected_base = [['base', 'right', 5, 1]]
        self.assertEqual(doses(self.exposures('p')), expected_base)
        if decision['state'] == 'approved':
            report_mismatch(self, '已实曝右区 5 格且暂不能核实，导师仍签出右区补光 2 格')
        self.assertEqual(decision['state'], 'pending')
        pending = self.sheet('p')
        self.assertEqual(pending.amendment_state, 'pending')
        self.assertFalse(any(form['action'] == 'supplement' for form in pending.actions))
        self.restart()
        self.assertEqual(self.post('/reconcile', amendment_id='a-p')['state'], 'rejected')
        receipt = self.action(base)
        self.assertEqual(self.receipt(base['operation_id']), receipt)
        self.action({**base, 'zone': 'left'}, 409)
        self.assertEqual(doses(self.exposures('p')), expected_base)

    def test_abandoned_choice_from_old_page(self):
        self.prepare(supplement='left')
        old_right = self.sheet('p').form('base', 'right')
        self.assertEqual(self.amend()['state'], 'pending')
        pending = self.sheet('p')
        old_left = pending.form('base', 'left')
        abandon = pending.form('abandon', 'right')
        self.gate.hold_after_once('/action')
        self.assertEqual(self.action(abandon, 504), {'error': 'reply_held', 'forwarded': True})
        current = self.sheet('p')
        self.assertEqual(current.amendment_state, 'pending')
        self.assertEqual(current.choices, {'left': 'available', 'right': 'abandoned'})
        status, body = exchange(self.desk, '/action', form=old_right)
        entries = doses(self.exposures('p'))
        if status == 200 and entries == [['base', 'right', 5, 1]]:
            report_mismatch(self, '工作纸已显示放弃右区，原右区表单仍首次实曝 5 格')
        self.assertEqual(status, 409, body)
        self.assertEqual(entries, [])
        left_receipt = self.action(old_left)
        self.restart()
        self.assertEqual(self.action(old_left), left_receipt)
        self.assertIn('已放弃 右区底曝', self.action(abandon))
        self.assertEqual(self.post('/reconcile', amendment_id='a-p')['state'], 'approved')
        self.action(self.sheet('p').form('supplement', 'right'))
        finished = self.post('/close', paper_id='p', seal_id='s')
        self.assertEqual(finished['totals'], {'left': 5, 'right': 2})
        self.assertEqual(doses(finished['exposures']), [['base', 'left', 5, 1], ['supplement', 'right', 2, 2]])
        self.assertEqual([entry['source_id'] for entry in finished['exposures']], ['i-p', 'a-p'])
        self.assertEqual(self.get('/finished', seal_id='s'), finished)


class ContextRelay(DeskRelay):
    def send_payload(self, status, media_type, data):
        relay = self.server
        if status == 200 and urlsplit(self.path).path == '/context' and relay.pause.is_set():
            relay.pause.clear()
            relay.captured.set()
            if not relay.release.wait(3):
                self.send_json({'error': 'fixture_timeout'}, 504)
                return
        super().send_payload(status, media_type, data)


class SupplementIncident(ClassroomTest):
    def _start(self):
        mentor = new_mentor(self.directory / 'mentor.sqlite3', 0)
        context = ThreadingHTTPServer(('127.0.0.1', 0), ContextRelay)
        context.gate = DeliveryGate()
        context.desk_port = mentor.server_port
        context.pause, context.captured, context.release = Event(), Event(), Event()
        desk = new_worksheet(self.directory / 'desk.sqlite3', address(context), 0)
        relay = ThreadingHTTPServer(('127.0.0.1', 0), DeskRelay)
        self.gate = relay.gate = DeliveryGate()
        relay.desk_port = desk.server_port
        mentor.desk_url = address(relay)
        self.mentor, self.desk = address(mentor), address(relay)
        self.context_relay = context
        self.services = running(mentor, desk, relay, context)
        self.services.__enter__()

    def test_old_supplement_crosses_amendment(self):
        self.prepare(supplement='left')
        self.action(self.sheet('p').form('base', 'right'))
        old = self.sheet('p').form('supplement', 'left')
        relay = self.context_relay
        with ThreadPoolExecutor(max_workers=2) as requests:
            relay.pause.set()
            submitting = requests.submit(exchange, self.desk, '/action', form=old)
            amending = None
            try:
                if relay.captured.wait(1):
                    amending = requests.submit(self.amend, grids=1)
                    try:
                        amending.result(timeout=1)
                    except TimeoutError:
                        pass
            finally:
                relay.release.set()
            status, body = submitting.result(timeout=7)
            decision = amending.result(timeout=7) if amending is not None else self.amend(grids=1)
        if decision['state'] == 'pending':
            decision = self.post('/reconcile', amendment_id='a-p')
        entries = self.exposures('p')
        if status == 200:
            self.assertEqual(doses(entries), [['base', 'right', 5, 1], ['supplement', 'left', 2, 2]])
            self.assertEqual(entries[1]['source_id'], 'i-p')
            if decision['state'] == 'approved':
                report_mismatch(self, '右区改签与旧左区补光同时成立，第二笔仍使用原发行')
            self.assertEqual(decision['state'], 'rejected')
        else:
            self.assertEqual(status, 409, body)
            self.assertEqual(decision['state'], 'approved')
            self.assertEqual(doses(entries), [['base', 'right', 5, 1]])
            self.action(self.sheet('p').form('supplement', 'right'))
            entries = self.exposures('p')
            self.assertEqual(doses(entries), [['base', 'right', 5, 1], ['supplement', 'right', 1, 2]])
            self.assertEqual(entries[1]['source_id'], 'a-p')
        finished = self.post('/close', paper_id='p', seal_id='s')
        self.assertEqual(doses(finished['exposures']), doses(entries))
        self.assertEqual(finished['exposures'][1]['source_id'], entries[1]['source_id'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
