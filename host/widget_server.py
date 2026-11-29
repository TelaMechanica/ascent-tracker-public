"""Serve Tracker on local loopback."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from threading import Lock, Thread
from uuid import uuid4

from widget_status import read_status

ASSET_ROOT = Path(__file__).resolve().parents[1] / 'widget'
ASSETS = {
    '/': ('index.html', 'text/html'),
    '/tracker.css': ('tracker.css', 'text/css'),
    '/tracker.js': ('tracker.js', 'text/javascript'),
}


class TrackerHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        authority = f'127.0.0.1:{self.server.server_port}'
        if (self.headers.get('Host') != authority
                or self.headers.get('Origin') != f'http://{authority}'):
            self.send_error(403)
            return
        operation = getattr(self.server, 'flash', None)
        if self.path != '/aat/flash' or operation is None:
            self.send_error(404)
            return
        if self.headers.get_content_type() != 'application/json':
            self.send_error(415)
            return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 1024:
                raise ValueError('Invalid request size')
            self.connection.settimeout(5)
            fields = json.loads(self.rfile.read(size))
            if (not isinstance(fields, dict) or set(fields) != {'port', 'model', 'address'}
                    or any(not isinstance(value, str) for value in fields.values())):
                raise ValueError('Invalid flash request')
        except (ValueError, OSError):
            self.send_error(400)
            return
        if not self.server.flash_lock.acquire(blocking=False):
            self.send_error(409, 'AAT flash is in progress')
            return
        try:
            result = operation(fields)
        except ValueError:
            self.send_error(400, 'AAT target or application verification failed')
            return
        except Exception:
            self.send_error(500, 'AAT flash failed. Check the recovery folder.')
            return
        finally:
            self.server.flash_lock.release()
        data = json.dumps(result).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get('Host') != f'127.0.0.1:{self.server.server_port}':
            self.send_error(400)
            return
        if self.path == '/status':
            content_type = 'application/json'
            data = json.dumps(read_status(self.server.status_file)).encode()
        elif self.path == '/aat/flash':
            content_type = 'application/json'
            image = getattr(self.server, 'flash_image', None)
            data = json.dumps({'available': image is not None, 'image_name': image}).encode()
        elif self.path in ASSETS:
            name, content_type = ASSETS[self.path]
            data = (ASSET_ROOT / name).read_bytes()
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', content_type + '; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy',
                         "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, _format, *_args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('status_file', type=Path)
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--parent-pipe', action='store_true',
                        help='Stop accepting requests when the parent closes stdin')
    parser.add_argument('--aat-application', type=Path)
    parser.add_argument('--aat-backups', type=Path)
    args = parser.parse_args()
    if bool(args.aat_application) != bool(args.aat_backups):
        parser.error('Provide both the AAT application and recovery folder')
    if args.aat_application:
        from aat_flash import board_address, flash_port, flash_tools
        from aat_flash_plan import APPLICATION_CAPACITY, reviewed_image

        with args.aat_application.open('rb') as stream:
            application = stream.read(APPLICATION_CAPACITY + 1)
        try:
            _, image_name = reviewed_image(application)
            flash_tools()
        except ValueError as error:
            parser.error(str(error))
        args.aat_backups.mkdir(parents=True, exist_ok=True)

        def flash(fields):
            backup = args.aat_backups / f'aat-app0-{uuid4().hex}.bin'
            return flash_port(fields['port'], model=fields['model'],
                              expected_mac=board_address(fields['address']),
                              application=application, backup=backup)
    with ThreadingHTTPServer(('127.0.0.1', args.port), TrackerHandler) as server:
        server.status_file = args.status_file
        if args.aat_application:
            server.flash = flash
            server.flash_image = image_name
            server.flash_lock = Lock()
            server.daemon_threads = False
        if args.parent_pipe:
            def watch_parent():
                while sys.stdin.buffer.read(1):
                    pass
                server.shutdown()

            Thread(target=watch_parent, daemon=True).start()
        print(f'http://127.0.0.1:{server.server_port}/', flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
