"""Extract the pinned GUI-enabled executable for a cross-build."""
import base64, hashlib, pathlib, re, sys, tarfile, tempfile, shutil, urllib.request
target = sys.argv[1]
assert target in ('darwin-arm64','darwin-x64','windows-x64','linux-x64')
name = 'cli-' + target
line = next(l for l in pathlib.Path('bun.lock').read_text().splitlines() if f'"@opencode/{name}": [' in l)
version, digest = re.search(r'@(\d+\.\d+\.\d+)".*"sha512-([^"]+)"',line).groups()
with tempfile.TemporaryFile() as f:
    with urllib.request.urlopen(f'https://registry.npmjs.org/@opencode/{name}/-/{name}-{version}.tgz',timeout=120) as response:
        shutil.copyfileobj(response, f)
    f.seek(0)
    if hashlib.file_digest(f,'sha512').digest()!=base64.b64decode(digest):
        raise ValueError('Engine integrity error')
    f.seek(0)
    with tarfile.open(fileobj=f, mode='r:gz') as archive:
        binary = next(m for m in archive if m.isfile() and m.name in ('package/bin/opencode.exe','package/bin/opencode'))
        with open(sys.argv[2],'wb') as out:
            shutil.copyfileobj(archive.extractfile(binary),out)
pathlib.Path(sys.argv[2]).chmod(0o755)
