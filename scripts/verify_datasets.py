"""Fail closed when bundled OSM GraphML differs from recorded provenance."""
from pathlib import Path
import hashlib,json,sys
root=Path(__file__).resolve().parents[1]/'data'; manifest=json.loads((root/'manifest.json').read_text()); failed=[]
for name,meta in manifest['areas'].items():
    actual=hashlib.sha256((root/f'{name}.graphml').read_bytes()).hexdigest()
    print(f'{name}: {actual}')
    if actual!=meta['sha256']: failed.append(name)
if failed: print('checksum mismatch: '+', '.join(failed),file=sys.stderr);raise SystemExit(1)
