from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from .util import ensure_dir, runtime_root


def tracked_prompt_dir() -> Path:
    return Path(__file__).parent / "prompts"


def runtime_prompt_dir(root: Path) -> Path:
    return runtime_root(root) / "prompts"


def copy_default_prompts(root: Path) -> Path:
    src = tracked_prompt_dir()
    dst = runtime_prompt_dir(root)
    ensure_dir(dst)
    for template in src.glob("*.j2"):
        shutil.copy2(template, dst / template.name)
    return dst


def render_prompt(root: Path, template_name: str, output_path: Path, context: dict[str, Any]) -> Path:
    prompt_dir = runtime_prompt_dir(root)
    env = Environment(
        loader=FileSystemLoader(str(prompt_dir)),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    template = env.get_template(template_name)
    rendered = template.render(**context)
    ensure_dir(output_path.parent)
    output_path.write_text(rendered, encoding="utf-8")
    return output_path
