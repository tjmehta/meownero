#!/usr/bin/env python3
"""Fetch exact upstream gitlinks, verify BoringSSL archive, apply local profile."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import urllib.request

here = Path(__file__).resolve().parent
pin = json.loads((here / 'full-source-lock.json').read_text())
out = Path(sys.argv[1]).resolve()
out.mkdir()  # unique directory, never overwrite a writer or previous result
source = out / 'source'
source.mkdir()
def git(*args):
    return subprocess.check_output(['git', '-C', str(source), *args], text=True).strip()
git('init', '-q')
git('remote', 'add', 'origin', 'https://github.com/SChernykh/p2pool.git')
git('fetch', '--depth', '1', 'origin', pin['p2pool'])
git('checkout', '--detach', 'FETCH_HEAD')
for name, sha in pin['submodules'].items():
    path = 'external/src/' + name
    assert git('ls-tree', 'HEAD', path).split()[2] == sha
    git('submodule', 'update', '--init', '--depth', '1', path)
    assert subprocess.check_output(['git', '-C', str(source / path), 'rev-parse', 'HEAD'], text=True).strip() == sha
assert git('ls-tree', 'HEAD', 'external/src/grpc').split()[2] == pin['grpc_parent']
archive = out / 'boringssl.tar.gz'
urllib.request.urlretrieve(pin['boringssl']['url'], archive)
assert hashlib.sha256(archive.read_bytes()).hexdigest() == pin['boringssl']['sha256']
bssl = source / 'external/src/grpc/third_party/boringssl-with-bazel'
bssl.mkdir(parents=True)
with tarfile.open(archive) as tf:
    for item in tf.getmembers():
        parts = Path(item.name).parts
        if len(parts) > 1:
            item.name = str(Path(*parts[1:]))
            tf.extract(item, bssl, filter='data')
git('apply', '--check', str(here / 'meownero-local.patch'))
git('apply', str(here / 'meownero-local.patch'))
git('add', '-N', 'src/meownero.h')
print(source)
