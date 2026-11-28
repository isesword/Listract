"""Template-free structural list extraction.

The package is intentionally small and dependency-light:
- DOM parsing: lxml
- static fetch: requests
- browser fallback: playwright (optional at runtime)
"""

from .extractor import ListExtractor
from .features import analyze_html
from .manifest import build_manifest, diff_manifest, verify_click_entries, verify_link
from .production_gate import input_health, production_decision

__version__ = "0.1.0"

__all__ = ["ListExtractor", "analyze_html", "build_manifest", "diff_manifest", "verify_link", "verify_click_entries", "production_decision", "input_health"]
