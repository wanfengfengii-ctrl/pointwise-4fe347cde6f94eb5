from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
import json
import re
from threading import Thread
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen


class Problem(Exception):
    def __init__(self, status, code, message, **details):
        super().__init__(message)
        self.status = status
        self.code = code
        self.payload = {'error': code, 'message': message, **details}


class PeerUnavailable(Problem):
    def __init__(self):
        super().__init__(503, 'peer_unavailable', '暂不能核回另一端的办理结果')


def key(value, name):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}', value):
        raise Problem(400, 'invalid_key', f'{name} 必须是合法业务键')
    return value


def fields(text):
    try:
        query = parse_qs(text, keep_blank_values=True, strict_parsing=True,
                         errors='strict', max_num_fields=24)
    except ValueError as error:
        raise Problem(400, 'invalid_fields', '参数编码无效') from error
    if any(len(values) != 1 for values in query.values()):
        raise Problem(400, 'duplicate_fields', '参数不得重复')
    return {name: values[0] for name, values in query.items()}


def address(server):
    return f'http://127.0.0.1:{server.server_port}'


def request_json(base, path, *, query=None, payload=None):
    url = base + path + ('?' + urlencode(query) if query else '')
    data = None if payload is None else json.dumps(payload).encode('utf-8')
    request = Request(url, data, {'Content-Type': 'application/json'} if data is not None else {})
    try:
        with urlopen(request, timeout=4) as response:
            return json.load(response)
    except HTTPError as error:
        with error:
            if error.code >= 500:
                raise PeerUnavailable() from error
            body = json.load(error)
        raise Problem(error.code, body['error'], body['message']) from error
    except (OSError, URLError, ValueError) as error:
        raise PeerUnavailable() from error


class LocalHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def target(self):
        target = urlsplit(self.path)
        return target.path, fields(target.query)

    def body(self, media_type):
        if self.headers.get_content_type() != media_type:
            raise Problem(400, 'content_type', f'需要 {media_type}')
        length = self.headers.get('Content-Length', '')
        if not length.isascii() or not length.isdecimal() or len(length) > 5 or int(length) > 65536:
            raise Problem(400, 'content_length', '正文长度无效')
        return self.rfile.read(int(length))

    def json_body(self):
        try:
            value = json.loads(self.body('application/json'))
        except (ValueError, UnicodeError) as error:
            raise Problem(400, 'invalid_json', '需要 JSON 对象') from error
        if not isinstance(value, dict):
            raise Problem(400, 'invalid_json', '需要 JSON 对象')
        return value

    def send_payload(self, status, media_type, data):
        self.send_response(status)
        self.send_header('Content-Type', media_type + '; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            return

    def send_json(self, value, status=200):
        self.send_payload(status, 'application/json', json.dumps(value, ensure_ascii=False).encode())

    def send_html(self, value, status=200):
        self.send_payload(status, 'text/html', value.encode())


@contextmanager
def running(*servers):
    threads = []
    try:
        for server in servers:
            thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.03}, daemon=True)
            thread.start()
            threads.append((server, thread))
        yield
    finally:
        for server, thread in reversed(threads):
            server.shutdown()
            thread.join()
        for server in servers:
            server.server_close()
