"""The frozen baseline never changes (DEV-02)."""
import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / "baseline" / "BASELINE.json").read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize("entry", MANIFEST["files"], ids=lambda e: e["frozen_copy"])
def test_frozen_copy_and_original_are_unchanged(entry):
    assert _sha(ROOT / entry["frozen_copy"]) == entry["sha256"]
    assert _sha(ROOT / entry["original"]) == entry["sha256"]
