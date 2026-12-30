"""Minimal but real merged .ass tracks for the export tests."""

_HEADER = """[Script Info]
ScriptType: v4.00+
Title: Test

[V4+ Styles]
Format: Name, Fontname, Fontsize
Style: Default,Arial,48
Style: Dubtitles,Arial,48
Style: Signs,Arial,40
Style: ED1-English,Arial,40

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _clock(seconds):
    cs = round(seconds * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def ass(*events, title="Test"):
    """An .ass document from (start_seconds, end_seconds, style, text) tuples."""
    lines = [f"Dialogue: 0,{_clock(s)},{_clock(e)},{style},,0,0,0,,{text}" for s, e, style, text in events]
    return _HEADER.replace("Title: Test", f"Title: {title}") + "".join(line + "\n" for line in lines)


def dub(text="hi", title="Test"):
    """A one-card dialogue track covering the first two seconds."""
    return ass((0.0, 2.0, "Dubtitles", text), title=title)
