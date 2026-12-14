"""presales-copilot: from a tender document to a checked bid draft, with a human in the loop."""

from pathlib import Path

__version__ = "1.0.0"

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
CONFIG_DIR = ROOT / "config"
RESULTS_DIR = ROOT / "results"
SITE_DIR = ROOT / "site"
FONTS_DIR = ROOT / "assets" / "fonts"
