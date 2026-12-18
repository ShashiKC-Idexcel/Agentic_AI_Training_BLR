"""Load an exercise module - from practice/exercises by default, or practice/solutions when
PRACTICE_TARGET=solutions (the trainer uses that to check the answer key)."""

import importlib.util
import os
from pathlib import Path

PRACTICE = Path(__file__).resolve().parent.parent


def load(name: str):
    target = os.environ.get("PRACTICE_TARGET", "exercises")
    path = PRACTICE / target / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"{target}_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
