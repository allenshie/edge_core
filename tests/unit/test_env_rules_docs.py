"""docs/ENV.md 與 env/*.example 和鍵清單一致。"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from edge.env_rules import KEYS

ROOT = Path(__file__).resolve().parents[2]
ENV_MD = ROOT / "docs" / "ENV.md"
TEMPLATES = sorted((ROOT / "env").glob(".env*.example"))
REMOVED_SECTION = "## 已移除"
TEMPLATE_KEY_RE = re.compile(r"^#?\s*([A-Z][A-Z0-9_]*)=", re.M)
CELL_KEY_RE = re.compile(r"`([A-Z][A-Z0-9_]*)`")


def _sections() -> dict[str, str]:
    """ENV.md 依 `## ` 標題切開（第一個標題之前的內容不算）。"""
    sections: dict[str, str] = {}
    current = None
    for line in ENV_MD.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            current = line.strip()
            sections[current] = ""
        elif current is not None:
            sections[current] += line + "\n"
    return sections


def _table_keys(text: str) -> set[str]:
    """表格每一列第一欄裡用反引號標示的鍵名。"""
    found: set[str] = set()
    for line in text.splitlines():
        if line.startswith("| `"):
            found.update(CELL_KEY_RE.findall(line.split("|")[1]))
    return found


def test_env_md_table_keys_are_listed() -> None:
    keys = set().union(*(_table_keys(text) for text in _sections().values()))

    assert sorted(keys - set(KEYS)) == []


def test_every_listed_key_is_documented() -> None:
    documented = set().union(*(_table_keys(text) for text in _sections().values()))

    assert sorted(set(KEYS) - documented) == []


def test_removed_keys_only_appear_in_removed_section() -> None:
    sections = _sections()
    removed = {n for n, s in KEYS.items() if s.category == "H"}

    assert _table_keys(sections[REMOVED_SECTION]) == removed
    elsewhere = {n for title, text in sections.items() if title != REMOVED_SECTION for n in removed if n in text}
    assert elsewhere == set()


def test_legacy_keys_are_documented_with_their_new_names() -> None:
    legacy = [line for line in _sections()["## 舊名"].splitlines() if line.startswith("| `")]
    by_key = {CELL_KEY_RE.findall(line.split("|")[1])[0]: line for line in legacy}

    for name, spec in KEYS.items():
        if spec.category == "G":
            assert f"`{spec.replaced_by}`" in by_key[name]


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda p: p.name)
def test_template_keys_are_listed_and_current(template: Path) -> None:
    keys = TEMPLATE_KEY_RE.findall(template.read_text(encoding="utf-8"))

    assert keys, "範本裡沒有找到任何鍵"
    assert sorted(set(keys) - set(KEYS)) == []
    assert sorted(k for k in keys if KEYS[k].category in {"G", "H"}) == []


def test_three_templates_are_checked() -> None:
    assert [p.name for p in TEMPLATES] == [".env.cam01.example", ".env.cam02.example", ".env.example"]
