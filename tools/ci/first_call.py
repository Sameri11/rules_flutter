#!/usr/bin/env python3
"""Runs the first command of tools/ci/writable_cache_test.py under one planted fault per case."""
import http.server, json, os, re, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path

root = Path(sys.argv[1])
wanted = sys.argv[2:]
bazel = os.environ.get('BAZEL', 'bazel')
store = {}
hits = []


class Handler(http.server.BaseHTTPRequestHandler):
    """/503/* always fails like raw.githubusercontent.com did; /cache/* is a remote cache."""
    protocol_version = 'HTTP/1.1'

    def reply(self, code, body=b'', reason=None):
        self.send_response(code, reason)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith('/cache/'):
            body = store.get(self.path)
            return self.reply(200, body) if body is not None else self.reply(404)
        hits.append(time.time())
        self.reply(503, reason='Backend.max_conn reached')

    do_HEAD = do_GET

    def do_PUT(self):
        store[self.path] = self.rfile.read(int(self.headers['Content-Length']))
        self.reply(200)

    def log_message(self, *_):
        pass


server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
port = server.server_address[1]
fail = 'http://127.0.0.1:%d/503/$1' % port
cache = '--remote_cache=http://127.0.0.1:%d/cache' % port
rewrites = {
    'metadata-503': 'rewrite raw.githubusercontent.com/(.*/engine.version) ' + fail,
    'last-metadata-503': 'rewrite raw.githubusercontent.com/(.*/ios-deploy.version) ' + fail,
    'archive-503': 'rewrite storage.googleapis.com/(.*gradle-wrapper.*) ' + fail,
    'registry-503': 'rewrite bcr.bazel.build/(.*) ' + fail,
}


def run(name, flags=(), tool=('--version', '--machine'), base=None, keep=False):
    temp = Path(tempfile.mkdtemp(prefix='first-call-'))
    work = temp / 'work'
    work.mkdir()
    base = base or (Path(os.environ['SHARED_ROOT']) if 'SHARED_ROOT' in os.environ else temp / 'root')
    core = root / 'rules_flutter_core'
    (work / '.bazelversion').write_text((core / '.bazelversion').read_text())
    (work / 'BUILD.bazel').write_text('')
    (work / 'MODULE.bazel').write_text('''module(name = "cache_bypass_check")
bazel_dep(name = "sameri11_rules_flutter_core", version = "0.1.0", repo_name = "rules_flutter_core")
local_path_override(module_name = "sameri11_rules_flutter_core", path = %s)
flutter = use_extension("@rules_flutter_core//flutter:extensions.bzl", "flutter")
flutter.sdk(version = "3.50.1")
''' % json.dumps(str(core)))
    command = [bazel, '--output_user_root=%s' % base, 'run', '--lockfile_mode=update', '--disk_cache=', *flags]
    if name in rewrites:
        (work / 'downloader.cfg').write_text(rewrites[name] + '\n')
        command.append('--downloader_config=downloader.cfg')
    command += ['--repo_env=RULES_FLUTTER_UNSAFE_WRITABLE_CACHE=1', '@rules_flutter_core//flutter', '--', *tool]
    hits.clear()
    start = time.time()
    result = subprocess.run(command, cwd=work, text=True, capture_output=True)
    seconds = time.time() - start
    first = hits[0] - start if hits else 0
    print('== %s: exit %d after %.1f s; fault first hit at %.1f s, %d requests over %.1f s' % (
        name, result.returncode, seconds, first, len(hits), hits[-1] - hits[0] if hits else 0), flush=True)
    for line in result.stderr.splitlines():
        if re.search(r'ERROR|Error in|WARNING: Download|evict|[Ll]ost|not exist remotely|remote cache hit|Could not', line):
            print('   ' + line[:330], flush=True)
    subprocess.run([bazel, '--output_user_root=%s' % base, 'shutdown'], cwd=work, capture_output=True)
    if keep:
        return base
    subprocess.run(['chmod', '-R', 'u+w', str(temp)], stderr=subprocess.DEVNULL)
    shutil.rmtree(temp, ignore_errors=True)


for name in wanted:
    if name == 'evicted':
        # Fill the cache, then drop every large blob while its action result still lists it.
        run('evicted: fill', [cache])
        lost = [k for k, v in store.items() if k.startswith('/cache/cas/') and len(v) > 100000]
        print('cache: %d entries, dropping %d large blobs' % (len(store), len(lost)))
        for key in lost:
            del store[key]
        run('evicted', [cache, '--remote_upload_local_results=false'])
    elif name == 'tool-error':
        run(name, tool=('no-such-command',))
    else:
        run(name)
