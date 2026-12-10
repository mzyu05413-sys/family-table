"""Build a clean Linux deployment archive without local state or macOS xattrs."""
import hashlib
import tarfile
from pathlib import Path

root=Path(__file__).resolve().parent.parent
output=root/'release'/'family-table-web-v3.0.tar.gz'
output.parent.mkdir(exist_ok=True)
paths=list((root/'backend').glob('*.py'))+list((root/'backend').glob('*.json'))+list((root/'deploy').glob('*'))
paths += [root/'compose.yaml',root/'dist'/'build'/'h5']
with tarfile.open(output,'w:gz',format=tarfile.USTAR_FORMAT) as tar:
    tar.add(root/'deploy'/'Dockerfile.prebuilt',arcname='family-table-web/Dockerfile')
    for path in paths:
        if path.is_file() or path.is_dir():
            tar.add(path,arcname='family-table-web/'+str(path.relative_to(root)))
with tarfile.open(output) as tar:
    names=tar.getnames()
    assert 'family-table-web/backend/v2.py' in names
    assert not any('.sqlite' in n or '/uploads/' in n or '/.venv/' in n or '/._' in n for n in names)
digest=hashlib.sha256(output.read_bytes()).hexdigest()
output.with_suffix('.sha256').write_text(f'{digest}  {output.name}\n')
print(f'{output}: {output.stat().st_size} bytes\nSHA256 {digest}')
