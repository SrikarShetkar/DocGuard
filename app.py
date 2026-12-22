"""Vercel ASGI entrypoint for the hosted CPU research demo."""
import os
import sys
from pathlib import Path

os.environ.setdefault("DOCGUARD_HOSTED", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from docguard.api import app  # noqa: E402,F401
