"""Load the integration's pure modules without Home Assistant.

custom_components/civic_display/__init__.py imports Home Assistant. The pure modules (renderer, sources,
layout, schedule, telemetry, const, card) don't, so the tests make an empty package object pointing at that
folder and import the modules from it, skipping __init__.py. Use: from _pkg import cd
"""
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG_DIR = ROOT / "custom_components" / "civic_display"
if "civic_display" not in sys.modules:
    pkg = types.ModuleType("civic_display")
    pkg.__path__ = [str(PKG_DIR)]
    sys.modules["civic_display"] = pkg

import civic_display as cd  # noqa: E402
from civic_display import card, const, layout, renderer, schedule, sources, telemetry  # noqa: E402,F401
