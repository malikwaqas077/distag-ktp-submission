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


FONTS = ASSETS / "fonts"
NAVY = "#0f2a4a"  # print headings
# (family, file stem, weight, style). Open-source fonts (SIL OFL, licences beside the files), embedded so the PDFs
# look the same whichever machine renders them.
_FONT_FILES = [
    ("Inter", "inter-latin-400-normal", 400, "normal"),
    ("Inter", "inter-latin-400-italic", 400, "italic"),
    ("Inter", "inter-latin-500-normal", 500, "normal"),
    ("Inter", "inter-latin-600-normal", 600, "normal"),
    ("Inter", "inter-latin-700-normal", 700, "normal"),
    ("Source Serif 4", "source-serif-4-latin-400-italic", 400, "italic"),
    ("Source Serif 4", "source-serif-4-latin-600-normal", 600, "normal"),
    ("JetBrains Mono", "jetbrains-mono-latin-400-normal", 400, "normal"),
]


def font_faces() -> str:
    """@font-face rules with the font files embedded (fonts missing on disk are skipped; fallbacks apply)."""
    rules = []
    for family, stem, weight, style in _FONT_FILES:
        p = FONTS / f"{stem}.woff2"
        if p.exists():
            data = base64.b64encode(p.read_bytes()).decode()
            rules.append(
                f"@font-face{{font-family:'{family}';font-weight:{weight};font-style:{style};"
                f"src:url(data:font/woff2;base64,{data}) format('woff2');}}"
            )
    return "\n".join(rules)


def favicon_link() -> str:
    if not ICON_PNG.exists():
        return ""
    return f"<link rel='icon' href='data:image/png;base64,{base64.b64encode(ICON_PNG.read_bytes()).decode()}'>"
