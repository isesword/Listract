"""Listract public facade.

Implementation lives in ``list_extract_v4``; this package keeps the
project-facing import name stable while preserving the v4 runtime path.
"""

from list_extract_v4 import *  # noqa: F401,F403
from list_extract_v4 import __version__

__all__ = [
    "ListExtractor",
    "analyze_html",
    "build_manifest",
    "diff_manifest",
    "verify_link",
    "verify_click_entries",
    "production_decision",
    "input_health",
    "__version__",
]
