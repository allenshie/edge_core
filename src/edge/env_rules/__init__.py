"""環境變數的鍵清單與檢查（只用標準函式庫，不載入 edge 的其他模組），說明見 docs/ENV.md。"""
from __future__ import annotations

from edge.env_rules.check import (
    BLANK,
    INVALID,
    PLACEHOLDER_RE,
    VALID,
    Issue,
    check_env,
    checked_keys,
    classify_bool,
    is_k8s_link,
    parse_bool,
)
from edge.env_rules.keys import CATEGORIES, KEYS, LOG_LEVELS, TYPES, KeySpec, all_keys, register

__all__ = [
    "BLANK",
    "CATEGORIES",
    "INVALID",
    "KEYS",
    "LOG_LEVELS",
    "PLACEHOLDER_RE",
    "TYPES",
    "VALID",
    "Issue",
    "KeySpec",
    "all_keys",
    "check_env",
    "checked_keys",
    "classify_bool",
    "is_k8s_link",
    "parse_bool",
    "register",
]
