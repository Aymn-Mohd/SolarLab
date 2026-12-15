"""Write data/v8energy/PROVENANCE.json: hashes of code, raw downloads, offline CSVs and results. python -m v8.energy.provenance"""
import hashlib
import json
from pathlib import Path

from .study import VERSION, code_digest, _now

ROOT = Path('data/v8energy')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    files = {}
    for sub in ('cache', 'weather', 'results', 'example'):
        for p in sorted((ROOT / sub).rglob('*')):
            if p.is_file() and not p.name.endswith('.part'):
                files[str(p)] = dict(bytes=p.stat().st_size, sha256=sha(p))
    raw = {}
    for p in sorted((ROOT / 'cache').rglob('*.provenance.json')):
        raw[str(p).removesuffix('.provenance.json')] = json.loads(p.read_text())
    out = dict(version=VERSION, written_utc=_now(), code=code_digest(), downloads=raw, files=files,
               licences='see v8/energy/README.md#data-sources-and-licences',
               policy='public free downloads only; no uploads, accounts, paid services, GPU or seeds outside 100-109')
    (ROOT / 'PROVENANCE.json').write_text(json.dumps(out, indent=1))
    print(ROOT / 'PROVENANCE.json', len(files), 'files')


if __name__ == '__main__':
    main()
