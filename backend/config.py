import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
THEMES = ("sunset", "starlight", "film", "ginkgo", "celadon", "gold")


def load_env():
    path = ROOT / ".env"
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            name, sep, value = line.strip().partition("=")
            if sep and name.strip().isidentifier():
                value = value.strip()
                if value[:1] in ("'", '"') and value[-1:] == value[:1]:
                    value = value[1:-1]
                os.environ.setdefault(name.strip(), value)


def data_dir():
    return Path(os.getenv("CAPSULE_DATA_DIR") or ROOT / "data").resolve()


def frontend_dir():
    return Path(os.getenv("FRONTEND_DIST_DIR") or ROOT / "frontend").resolve()
