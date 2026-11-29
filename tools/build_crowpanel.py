"""Compile a CrowPanel AAT candidate without accessing a board."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CLI_VERSION = '0.35.3'
CORE_VERSION = '2.0.14'
ESPTOOL_VERSION = '4.5.1'
LIBRARIES = {
    'GxEPD2': '1.6.5',
    'Adafruit GFX Library': '1.11.9',
    'Adafruit BusIO': '1.15.0',
}
FQBN = ('esp32:esp32:esp32s3:FlashMode=dio,FlashSize=8M,PSRAM=opi,'
        'PartitionScheme=default_8MB,CDCOnBoot=default')
APP_LIMIT = 0x300000


def run(args):
    return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT)


def selected_libraries(root):
    selected = {}
    for properties in sorted(root.glob('*/library.properties')):
        fields = dict(line.split('=', 1) for line in properties.read_text(
            encoding='utf-8-sig').splitlines() if '=' in line and not line.startswith('#'))
        name = fields.get('name')
        if name not in LIBRARIES:
            continue
        if name in selected or fields.get('version') != LIBRARIES[name]:
            raise ValueError(f'Expected one {name} library at version {LIBRARIES[name]}')
        selected[name] = properties.parent
    if selected.keys() != LIBRARIES.keys():
        raise ValueError(f'Missing pinned libraries: {", ".join(sorted(LIBRARIES.keys() - selected.keys()))}')
    return selected


def build(cli, esptool, library_root, output):
    if not re.search(rf'\bVersion:\s*{re.escape(CLI_VERSION)}\b', run([cli, 'version'])):
        raise ValueError(f'Expected Arduino CLI {CLI_VERSION}')
    if not re.search(rf'(?m)^{re.escape(ESPTOOL_VERSION)}\s*$', run([esptool, 'version'])):
        raise ValueError(f'Expected esptool {ESPTOOL_VERSION}')
    cores = json.loads(run([cli, 'core', 'list', '--format', 'json']))
    if not any(c['id'] == 'esp32:esp32' and c['installed'] == CORE_VERSION for c in cores):
        raise ValueError(f'Expected esp32:esp32 {CORE_VERSION}')
    libraries = selected_libraries(library_root)
    output.mkdir()
    log = output / 'compile.log'
    build_dir = output / 'build'
    command = [cli, 'compile', '--fqbn', FQBN, '--build-path', str(build_dir),
               '--library', str(ROOT / 'firmware' / 'MatcWire')]
    for path in libraries.values():
        command.extend(['--library', str(path)])
    command.append(str(ROOT / 'firmware' / 'crowpanel'))
    with log.open('x', encoding='utf-8') as stream:
        subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, check=True)
    compiled = build_dir / 'crowpanel.ino.bin'
    data = compiled.read_bytes()
    if not 24 < len(data) <= APP_LIMIT or data[0] != 0xe9 or data[8:10] != b'\x09\0':
        raise ValueError('Compiler output is not an ESP32-S3 application within the app0 capacity')
    info = run([esptool, '--chip', 'esp32s3', 'image_info', '--version', '2', str(compiled)])
    with (output / 'image-info.txt').open('x', encoding='utf-8') as stream:
        stream.write(info)
    if not re.search(r'(?im)^Checksum:.*\(valid\)', info) or not re.search(
            r'(?im)^Validation hash:.*\(valid\)', info):
        raise ValueError('The application checksum or appended validation hash was not confirmed')
    image = output / 'Tracker-CrowPanel-candidate.bin'
    shutil.copyfile(compiled, image)
    receipt = {'board': 'CrowPanel DIE01021S', 'fqbn': FQBN, 'arduino_cli': CLI_VERSION,
               'core': CORE_VERSION, 'esptool': ESPTOOL_VERSION, 'libraries': LIBRARIES,
               'image': image.name, 'bytes': len(data), 'sha256': sha256(data).hexdigest(),
               'flash_authorized': False}
    (output / 'candidate.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--arduino-cli', default='arduino-cli')
    parser.add_argument('--esptool', default='esptool')
    parser.add_argument('--libraries', required=True, type=Path)
    parser.add_argument('output', type=Path)
    options = parser.parse_args()
    try:
        print(json.dumps(build(options.arduino_cli, options.esptool,
                               options.libraries.resolve(), options.output.resolve())))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f'CrowPanel compile failed: {error}', file=sys.stderr)
        raise SystemExit(1)
