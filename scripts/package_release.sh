#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
umask 077
python3 -B -c '
from pathlib import Path
import io, os, re, zipfile

root = Path.cwd()
out = Path("deliverables")
archive = out / "SAIG_33_MarkIn_TimeCapsule_v1.0.1.zip"
files = [Path(name) for name in ("README.md", "CHANGELOG.md", "requirements.txt",
    "docs/DEMO_SCRIPT_5MIN.md", "docs/DELIVERY_ONEPAGER.html",
    "scripts/start.sh", "scripts/build_pdf.mjs", "scripts/e2e_verify.mjs", "scripts/package_release.sh")]
for folder, names in {
    "backend": "__init__.py config.py db.py llm_client.py redline.py poster.py nfc.py qr_svg.py main.py seed_demo.py",
    "tests": "test_api.py test_redlines.py test_nfc_poster.py",
    "frontend": "index.html capsule.html gallery.html mine.html css/app.css css/tokens.css js/api.js js/app.js js/capsule.js js/gallery.js js/mine.js js/nfc.js js/theme.js"
}.items():
    files.extend(Path(folder) / name for name in names.split())
if out.is_symlink() or archive.is_symlink():
    raise SystemExit("禁止通过符号链接输出")
exports = [out / "SAIG_33_一页交付说明.pdf"]
exports.extend(out / "screenshots" / (name + ".png") for name in
    "01-studio 02-night 03-sources 04-postcard-nfc 05-locked 06-mobile-studio 07-mobile-nfc 08-gallery".split())
dry = os.environ.get("VERIFY_ONLY") == "1"
if not dry or any(p.exists() for p in exports):
    files.extend(exports)
# Keep this guard even if the explicit file manifest grows.
blocked = {".venv", "venv", "data", ".env", "__pycache__", ".pytest_cache", "site-packages", "node_modules"}
for path in files:
    if blocked.intersection(path.parts) or path.name.endswith((".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3", ".pyc")):
        raise SystemExit("禁止打包运行环境或数据库 " + str(path))
patterns = [
    b"/" + b"Users" + b"/",
    rb"(?i)(?:sk-|gh[pousr]_|github_pat_|AKIA|AIza)[a-z0-9_-]{16,}",
    rb"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----",
    rb"(?i)bearer\s+[a-z0-9_.-]{18,}",
    rb"(?i)(?:api[_-]?key|access[_-]?token|client[_-]?secret|password)\s*[\"\x27]?\s*[:=]\s*[\"\x27]?[a-z0-9_.-]{18,}",
    rb"#k=[0-9a-zA-Z_-]{20,}",
]
def check(name, raw):
    if any(re.search(pattern, raw) for pattern in patterns):
        raise SystemExit("脱敏检查失败，停止打包 " + str(name))
buffer = io.BytesIO()
with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
    for path in files:
        if not path.is_file() or path.resolve() != root / path:
            raise SystemExit("缺少文件或路径不合规 " + str(path))
        raw = path.read_bytes()
        check(path, raw)
        info = zipfile.ZipInfo(path.as_posix())
        info.external_attr = (0o100755 if path.suffix == ".sh" else 0o100644) << 16
        z.writestr(info, raw, compress_type=zipfile.ZIP_DEFLATED)
with zipfile.ZipFile(buffer) as z:
    if z.testzip() or z.namelist() != [p.as_posix() for p in files]:
        raise SystemExit("ZIP 校验失败")
    for name in z.namelist():
        check(name, z.read(name))
if not dry:
    out.mkdir(exist_ok=True)
    archive.write_bytes(buffer.getvalue())
print("PASS", len(files), "files, 0 detected keys / personal paths", "in memory" if dry else archive)
'
