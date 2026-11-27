"""Text clean-up for the PDF fonts (the standard fonts use the Windows-1252 character set)."""

REPLACEMENTS = {"≥": ">=", "≤": "<=", "→": "->", "−": "-", "≈": "~", "²": "2"}


def pdf_text(text):
    """Text the standard PDF fonts can draw; unsupported characters become '?'."""
    for old, new in REPLACEMENTS.items():
        text = text.replace(old, new)
    return text.encode("cp1252", errors="replace").decode("cp1252")