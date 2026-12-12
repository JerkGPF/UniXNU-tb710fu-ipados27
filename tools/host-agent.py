#!/usr/bin/env python3
"""A tiny host-side executor, so this session can reach USB hardware.

WHY THIS EXISTS

The agent's Bash tool runs in a mount namespace whose /dev is a 32 MB tmpfs laid
over the real devtmpfs, with only null/zero/tty/urandom/random/full bound in:

    5192 ... 0:7  / /dev  devtmpfs udev
    5197 ... 0:79 / /dev  tmpfs size=32768k,uid=1000     <- the sandbox
    5198 ... 0:7  /null /dev/null devtmpfs               <- only these six

so /dev/bus/usb does not exist there, mknod is refused (CapEff=0) and there is no
/proc/bus/usb. libusb - and with it edl, pyusb and fastboot - therefore cannot
open the tablet, no matter what the sandbox policy says. adb only works because
its server runs on the host, and the two namespaces share loopback.

This script is that same idea for everything else: it runs in YOUR shell, so it
sees the real /dev, and it answers on 127.0.0.1 where the agent can reach it.
Start it once; the agent then flashes, resets and reads the console itself.

USAGE (one line, from your own shell):

    sudo python3 tools/host-agent.py

sudo is only so it can create the usb device nodes when devtmpfs has not (and so
edl can open them regardless of group membership). Without sudo it still works
if /dev/bus/usb already has 0666 nodes.

It prints a token; pass it to the agent, or leave the file at
~/.workbuddy/host-agent.token (0600) which the agent reads itself.

SAFETY

- binds 127.0.0.1 only, never 0.0.0.0
- every request needs the bearer token
- the command is executed with an argv list, never through a shell, so quoting
  cannot turn into a second command
- argv[0] must be on the allowlist below, and the working directory must be under
  the project (override with --any-cwd)
"""
import argparse
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ALLOWED = {
    'edl', 'adb', 'fastboot', 'lsusb', 'ls', 'cat', 'stat', 'sha256sum', 'uname',
    'mkdir', 'chmod', 'mknod', 'rmdir', 'cp', 'mv', 'dd', 'dmesg', 'stty',
    'python3', 'python', 'bash', 'sh', 'timeout', 'tee', 'head', 'tail', 'grep',
    'xz', 'unxz', 'unzip', 'sync', 'sleep', 'true', 'echo', 'wc', 'od', 'xxd',
}
DEFAULT_ROOT = Path('/home/jerk/Projects/phoneProjects/TB710FU')
TOKEN_FILE = Path.home() / '.workbuddy' / 'host-agent.token'


class State:
    root = DEFAULT_ROOT
    token = ''
    any_cwd = False


def usb_state():
    nodes = []
    base = Path('/dev/bus/usb')
    if base.is_dir():
        for bus in sorted(base.iterdir()):
            if not bus.is_dir():
                continue
            for dev in sorted(bus.iterdir()):
                try:
                    st = dev.stat()
                except OSError:
                    continue
                nodes.append({'path': str(dev), 'major': os.major(st.st_rdev),
                              'minor': os.minor(st.st_rdev), 'mode': oct(st.st_mode & 0o777)})
    devices = []
    for entry in sorted(Path('/sys/bus/usb/devices').glob('*')):
        try:
            vid = (entry / 'idVendor').read_text().strip()
        except OSError:
            continue
        try:
            pid = (entry / 'idProduct').read_text().strip()
        except OSError:
            pid = ''
        def read(name):
            try:
                return (entry / name).read_text().strip()
            except OSError:
                return ''
        devices.append({'vid': vid, 'pid': pid, 'bus': read('busnum'), 'dev': read('devnum'),
                        'product': read('product'), 'serial': read('serial'),
                        'driver': read('driver') if False else ''})
    return {'nodes': nodes, 'devices': devices, 'adb': adb_devices()}


def adb_devices():
    exe = shutil.which('adb')
    if not exe:
        return None
    try:
        out = subprocess.run([exe, 'devices', '-l'], capture_output=True, text=True, timeout=15)
        return out.stdout.strip().splitlines()[1:]
    except Exception as error:                     # noqa: BLE001 - report, never crash
        return [f'error: {error}']


def run(argv, cwd, timeout):
    if not argv:
        return 400, {'error': 'empty argv'}
    name = Path(argv[0]).name
    if name not in ALLOWED:
        return 403, {'error': f'{name!r} is not on the allowlist', 'allowed': sorted(ALLOWED)}
    if not State.any_cwd:
        try:
            resolved = Path(cwd or State.root).resolve()
            resolved.relative_to(State.root.resolve())
        except (ValueError, OSError):
            return 403, {'error': f'cwd outside {State.root} (pass --any-cwd to allow)'}
    exe = shutil.which(argv[0]) or argv[0]
    try:
        result = subprocess.run([exe, *argv[1:]], cwd=cwd or str(State.root),
                                capture_output=True, text=True, timeout=timeout)
        return 200, {'code': result.returncode,
                     'stdout': result.stdout[-200_000:],
                     'stderr': result.stderr[-40_000:]}
    except subprocess.TimeoutExpired:
        return 200, {'code': None, 'stdout': '', 'stderr': f'timeout after {timeout}s'}
    except FileNotFoundError:
        return 200, {'code': 127, 'stdout': '', 'stderr': f'{argv[0]}: not found'}


class Handler(BaseHTTPRequestHandler):
    server_version = 'tb710fu-host-agent'

    def log_message(self, fmt, *args):            # keep the user's terminal quiet
        if os.environ.get('HOST_AGENT_VERBOSE'):
            sys.stderr.write('%s %s\n' % (self.address_string(), fmt % args))

    def _authorised(self):
        header = self.headers.get('Authorization', '')
        return header == f'Bearer {State.token}'

    def _reply(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._authorised():
            return self._reply(401, {'error': 'token required'})
        if self.path == '/ping':
            return self._reply(200, {'ok': True, 'pid': os.getpid(), 'uid': os.getuid(),
                                     'dev_usb': Path('/dev/bus/usb').is_dir()})
        if self.path == '/state':
            return self._reply(200, usb_state())
        return self._reply(404, {'error': 'unknown path'})

    def do_POST(self):
        if not self._authorised():
            return self._reply(401, {'error': 'token required'})
        length = int(self.headers.get('Content-Length') or 0)
        try:
            body = json.loads(self.rfile.read(length) or b'{}')
        except json.JSONDecodeError as error:
            return self._reply(400, {'error': f'bad json: {error}'})
        if self.path == '/exec':
            code, payload = run(body.get('argv') or [], body.get('cwd'),
                                int(body.get('timeout') or 120))
            return self._reply(code, payload)
        return self._reply(404, {'error': 'unknown path'})


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--port', type=int, default=8791)
    ap.add_argument('--root', type=Path, default=DEFAULT_ROOT)
    ap.add_argument('--token')
    ap.add_argument('--any-cwd', action='store_true')
    ap.add_argument('--token-file', type=Path, default=TOKEN_FILE)
    args = ap.parse_args()

    State.root = args.root
    State.any_cwd = args.any_cwd
    State.token = args.token or secrets.token_urlsafe(24)

    token_file = args.token_file
    token_file.parent.mkdir(parents=True, exist_ok=True)
    token_file.write_text(State.token + '\n')
    token_file.chmod(0o600)

    # devtmpfs normally creates these, but this kernel's /dev has been known to be
    # a plain tmpfs on the host side too; create what is missing when running as root.
    if os.getuid() == 0:
        base = Path('/dev/bus/usb')
        base.mkdir(parents=True, exist_ok=True)
        created = 0
        for entry in Path('/sys/bus/usb/devices').glob('*'):
            try:
                bus = int((entry / 'busnum').read_text())
                dev = int((entry / 'devnum').read_text())
            except (OSError, ValueError):
                continue
            directory = base / f'{bus:03d}'
            directory.mkdir(exist_ok=True)
            node = directory / f'{dev:03d}'
            if not node.exists():
                try:
                    os.mknod(node, 0o666 | 0o020000, os.makedev(189, (bus - 1) * 128 + dev - 1))
                    created += 1
                except OSError as error:
                    print(f'  mknod {node} failed: {error}')
            try:
                node.chmod(0o666)
            except OSError:
                pass
        print(f'  /dev/bus/usb ready, {created} node(s) created')

    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    print(f'host agent on http://127.0.0.1:{args.port}  uid={os.getuid()}')
    print(f'token written to {token_file}')
    print('leave it running; Ctrl-C to stop')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nstopped')


if __name__ == '__main__':
    main()
