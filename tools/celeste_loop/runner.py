from __future__ import annotations

import subprocess
import time
from pathlib import Path


def run_commands(commands: list[str], log_path: Path, cwd: Path) -> tuple[int, float]:
    if not commands:
        raise ValueError("No commands configured for this test tier.")

    log_path.parent.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    final_code = 0

    with log_path.open("w", encoding="utf-8") as log:
        for index, command in enumerate(commands, start=1):
            log.write(f"$ {command}\n")
            log.flush()
            process = subprocess.Popen(
                command,
                cwd=cwd,
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            assert process.stdout is not None
            for line in process.stdout:
                log.write(line)
            process.wait()
            final_code = process.returncode
            log.write(f"\n[command {index} exit_code={final_code}]\n")
            log.flush()
            if final_code != 0:
                break

    duration = time.perf_counter() - started
    return final_code, duration
