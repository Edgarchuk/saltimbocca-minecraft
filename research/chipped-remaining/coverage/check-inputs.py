"""Verify every locked server-side JAR before a runtime audit."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
lock = json.loads((ROOT / 'pack/lock.json').read_text())
verified = []
for entry in lock['files']:
    if 'server' not in entry['sides']:
        continue
    with (Path(sys.argv[1]) / entry['path']).open('rb') as jar:
        digest = hashlib.file_digest(jar, 'sha512').hexdigest()
    if digest != entry['hashes']['sha512']:
        raise ValueError(f"Lock mismatch: {entry['path']}")
    verified.append((entry['slug'], entry['version'], entry['path'], digest))
print('slug\tversion\tpath\tsha512')
for row in verified:
    print(*row, sep='\t')
