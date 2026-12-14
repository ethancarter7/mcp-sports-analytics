"""Shared task implementations for the UFC DAGs."""

import subprocess
import sys


def run_ingestion(command: str, *options: str, browser: bool = True) -> None:
    args = [sys.executable, "-m", "ufc_ingest.cli", command, *options]
    if browser:
        args = ["xvfb-run", "-a", *args]
    subprocess.run(args, check=True)
