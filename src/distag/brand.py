"""Distag branding for generated documents (logo from distag.com, see app/assets/SOURCE.txt)."""

from __future__ import annotations

import base64

from distag import config

ASSETS = config.ROOT / "app" / "assets"
LOGO_SVG = ASSETS / "distag_logo.svg"
ICON_PNG = ASSETS / "distag_icon.png"
ORANGE = "#f18932"  # Distag brand orange (used for accents only; charts keep their validated palette)
GREY = "#575756"


def logo_img(height_px: int = 34, style: str = "") -> str:
    """An <img> tag with the logo embedded, so single-file HTML/PDF outputs stay self-contained."""
    if not LOGO_SVG.exists():
        return ""
    data = base64.b64encode(LOGO_SVG.read_bytes()).decode()
    return f"<img alt='Distag QCS' src='data:image/svg+xml;base64,{data}' style='height:{height_px}px;{style}'>"


def favicon_link() -> str:
    if not ICON_PNG.exists():
        return ""
    return f"<link rel='icon' href='data:image/png;base64,{base64.b64encode(ICON_PNG.read_bytes()).decode()}'>"
