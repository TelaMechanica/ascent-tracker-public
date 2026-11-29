"""Build an independent Tracker bench bundle from a committed Git revision."""
import argparse
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import tarfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    'docs/tracker-widget.md',
    'host/bridge.py',
    'host/cot_xml.py',
    'host/max_widget.py',
    'host/receiver_ingress.py',
    'host/requirements.txt',
    'host/tak_identity.py',
    'host/widget_server.py',
    'host/widget_status.py',
    'receiver/tracker_ingress.c',
    'widget/index.html',
    'widget/tracker.css',
    'widget/tracker.js',
)

AAT_FILES = (
    'host/aat_flash.py', 'host/aat_flash_plan.py', 'host/requirements-aat.txt',
    'docs/crowpanel-build.md', 'tools/build_crowpanel.py',
    'firmware/MatcWire/MatcFrame.h', 'firmware/MatcWire/MatcPanel.h',
    'firmware/MatcWire/MatcSourceList.h', 'firmware/MatcWire/MatcWire.h',
    'firmware/MatcWire/library.properties', 'firmware/crowpanel/crowpanel.ino',
)


MAX_INSTALLER = 'receiver/install-max.sh'
CROWPANEL_IMAGE = 'firmware/crowpanel/tracker-crowpanel-playback-r2.bin'
CONSOLIDATED_FILES = (
    'docs/max-runtime-notices.txt',
    'host/requirements-aat-win-x64.txt', MAX_INSTALLER,
    'receiver/S99ztracker', 'receiver/uart-session',
    'firmware/max_panel/PanelDisplay.h', 'firmware/max_panel/max_panel.ino',
)
BENCH_ASSETS = (
    ('MAX portable Python runtime', 'ecdfb3c085c96ba6e342936bd0e6390629775bdbee67f2f3e3399ce2078525e3'),
    ('MAX AArch64 tracker-ingress', '9aff06ddd5bfac60d634265e51a16843669329ef63bc7b1064c5285ef39a867c'),
    ('CrowPanel app0', 'b75de1287a272a69e2e0b6c04814918274c5ffdb35e4d0dad126cfe469c37e6d'),
)


def max_payload(runtime, ingress, files):
    result = BytesIO()
    with (gzip.GzipFile(fileobj=result, mode='wb', mtime=0) as compressed,
          tarfile.open(fileobj=compressed, mode='w') as output,
          tarfile.open(fileobj=BytesIO(runtime), mode='r:gz') as dependencies):
        for member in dependencies:
            output.addfile(member, dependencies.extractfile(member) if member.isfile() else None)
        entries = {
            'tracker-ingress': (ingress, 0o700),
            'S99ztracker': (files['receiver/S99ztracker'], 0o700),
            'uart-session': (files['receiver/uart-session'], 0o700),
        }
        for name in ('bridge', 'cot_xml', 'receiver_ingress', 'tak_identity', 'widget_status'):
            filename = f'host/{name}.py'
            entries[filename] = files[filename], 0o600
        for name, (blob, mode) in entries.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(blob)
            entry.mode = mode
            output.addfile(entry, BytesIO(blob))
    return result.getvalue()


def git(*args):
    return subprocess.check_output(('git', '-C', str(ROOT), *args))


def build(output, revision, include_aat_flash=False, consolidated=None):
    commit = git('rev-parse', '--verify', '--end-of-options', revision + '^{commit}').decode().strip()
    files = FILES + AAT_FILES if include_aat_flash or consolidated else FILES
    if consolidated:
        files += CONSOLIDATED_FILES
    payload = {name: git('show', f'{commit}:{name}') for name in files}
    if consolidated:
        assets = []
        for path, (label, expected) in zip(consolidated, BENCH_ASSETS, strict=True):
            blob = path.read_bytes()
            if sha256(blob).hexdigest() != expected:
                raise ValueError(f'{label} does not match the verified bench asset')
            assets.append(blob)
        runtime, ingress, crowpanel = assets
        payload['receiver/tracker-max-payload.tgz'] = max_payload(runtime, ingress, payload)
        payload[CROWPANEL_IMAGE] = crowpanel
    manifest = {
        'id': 'tracker',
        'schema': 'ascent.tracker.bench-bundle.v1',
        'source_commit': commit,
        'files': {name: sha256(blob).hexdigest() for name, blob in payload.items()},
    }
    with ZipFile(output, 'x', compression=ZIP_DEFLATED) as archive:
        for name, blob in (*payload.items(), ('tracker-bundle.json', json.dumps(manifest, indent=2).encode() + b'\n')):
            archive.writestr(ZipInfo(name), blob, compress_type=ZIP_DEFLATED)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--revision', default='HEAD')
    parser.add_argument('--include-aat-flash', action='store_true')
    parser.add_argument('--consolidated', type=Path, nargs=3,
                        metavar=('MAX_RUNTIME', 'MAX_INGRESS', 'CROWPANEL_APP'))
    options = parser.parse_args()
    build(options.output, options.revision, options.include_aat_flash, options.consolidated)
