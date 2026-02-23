from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any
import warnings

import yaml

from .contracts import SCHEMA_VERSION
from .util import ensure_dir, runtime_root


DEFAULT_CONFIG: dict[str, Any] = {
    "version": SCHEMA_VERSION,
    "tests": {
        "baseline": [],
        "sanity": [],
        "gate": [],
    },
    "gates": {
        "require_sanity": True,
        "phase_prefixes": ["policy/", "grounding/", "retrieval/"],
    },
    "bundle": {
        "diff_max_lines": 900,
        "log_excerpt_lines": 80,
    },
}


def config_path(root: Path | None = None) -> Path:
    return runtime_root(root) / "config.yaml"


def _warn_unknown_keys(path: Path, section: str, data: dict[str, Any], allowed: set[str]) -> None:
    for key in sorted(set(data.keys()) - allowed):
        prefix = f"{section}." if section else ""
        warnings.warn(
            f"Unknown config key '{prefix}{key}' in {path}. This key is ignored.",
            stacklevel=2,
        )


def _ensure_list_of_strings(path: Path, key_path: str, value: Any) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise ValueError(f"Invalid config in {path}: '{key_path}' must be a list of non-empty strings.")
    return value


def validate_config(config: dict[str, Any], path: Path) -> dict[str, Any]:
    allowed_top = {"version", "tests", "gates", "bundle"}
    _warn_unknown_keys(path, "", config, allowed_top)

    version = config.get("version", SCHEMA_VERSION)
    if not isinstance(version, int):
        raise ValueError(f"Invalid config in {path}: 'version' must be an integer.")

    tests = config.get("tests", {})
    if not isinstance(tests, dict):
        raise ValueError(f"Invalid config in {path}: 'tests' must be a mapping.")
    _warn_unknown_keys(path, "tests", tests, {"baseline", "sanity", "gate"})
    baseline = _ensure_list_of_strings(path, "tests.baseline", tests.get("baseline", []))
    sanity = _ensure_list_of_strings(path, "tests.sanity", tests.get("sanity", []))
    gate = _ensure_list_of_strings(path, "tests.gate", tests.get("gate", []))

    gates = config.get("gates", {})
    if not isinstance(gates, dict):
        raise ValueError(f"Invalid config in {path}: 'gates' must be a mapping.")
    _warn_unknown_keys(path, "gates", gates, {"require_sanity", "phase_prefixes"})
    require_sanity = gates.get("require_sanity", True)
    if not isinstance(require_sanity, bool):
        raise ValueError(f"Invalid config in {path}: 'gates.require_sanity' must be true or false.")
    phase_prefixes_raw = gates.get("phase_prefixes", DEFAULT_CONFIG["gates"]["phase_prefixes"])
    if not isinstance(phase_prefixes_raw, list) or not all(isinstance(item, str) for item in phase_prefixes_raw):
        raise ValueError(f"Invalid config in {path}: 'gates.phase_prefixes' must be a list of strings.")

    bundle = config.get("bundle", {})
    if not isinstance(bundle, dict):
        raise ValueError(f"Invalid config in {path}: 'bundle' must be a mapping.")
    _warn_unknown_keys(path, "bundle", bundle, {"diff_max_lines", "log_excerpt_lines"})
    diff_max_lines = bundle.get("diff_max_lines", DEFAULT_CONFIG["bundle"]["diff_max_lines"])
    log_excerpt_lines = bundle.get("log_excerpt_lines", DEFAULT_CONFIG["bundle"]["log_excerpt_lines"])
    if not isinstance(diff_max_lines, int) or diff_max_lines <= 0:
        raise ValueError(f"Invalid config in {path}: 'bundle.diff_max_lines' must be a positive integer.")
    if not isinstance(log_excerpt_lines, int) or log_excerpt_lines <= 0:
        raise ValueError(f"Invalid config in {path}: 'bundle.log_excerpt_lines' must be a positive integer.")

    return {
        "version": version,
        "tests": {
            "baseline": baseline,
            "sanity": sanity,
            "gate": gate,
        },
        "gates": {
            "require_sanity": require_sanity,
            "phase_prefixes": phase_prefixes_raw,
        },
        "bundle": {
            "diff_max_lines": diff_max_lines,
            "log_excerpt_lines": log_excerpt_lines,
        },
    }


def load_config(root: Path | None = None) -> dict[str, Any]:
    path = config_path(root)
    if not path.exists():
        return deepcopy(DEFAULT_CONFIG)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return deepcopy(DEFAULT_CONFIG)
    merged = deepcopy(DEFAULT_CONFIG)
    merged.update(data)
    for key in ("tests", "gates", "bundle"):
        section = deepcopy(DEFAULT_CONFIG.get(key, {}))
        section.update(merged.get(key, {}) or {})
        merged[key] = section
    merged.setdefault("version", SCHEMA_VERSION)
    return validate_config(merged, path)


def save_config(config: dict[str, Any], root: Path | None = None) -> Path:
    path = config_path(root)
    ensure_dir(path.parent)
    validated = validate_config(config, path)
    path.write_text(yaml.safe_dump(validated, sort_keys=False), encoding="utf-8")
    return path


def ensure_default_config(root: Path | None = None) -> Path:
    path = config_path(root)
    if path.exists():
        return path
    return save_config(deepcopy(DEFAULT_CONFIG), root)
