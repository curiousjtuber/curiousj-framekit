"""Marked blocks in rc files: a few lines between `# >>> NAME: PART >>>`
and `# <<< NAME: PART <<<`, which a later run finds and replaces in
place. The kit's own blocks are named curiousj-framekit. Pure text
functions; the files are read and written by the callers."""

from __future__ import annotations

PREFIX = "curiousj-framekit"


def begin(part: str) -> str:
    return f"# >>> {PREFIX}: {part} >>>"


def end(part: str) -> str:
    return f"# <<< {PREFIX}: {part} <<<"


def block(text: str, part: str) -> str | None:
    """The block's full text, markers included, or None."""
    lines = text.splitlines()
    b, e = begin(part), end(part)
    if b not in lines:
        return None
    start = lines.index(b)
    try:
        stop = lines.index(e, start)
    except ValueError:
        stop = len(lines) - 1
    return "\n".join(lines[start:stop + 1]) + "\n"


def remove(text: str, part: str) -> str:
    """text without that block; unchanged when there is none. A blank
    line left where the block was, with blank neighbours, goes too."""
    lines = text.splitlines()
    b, e = begin(part), end(part)
    if b not in lines:
        return text
    start = lines.index(b)
    try:
        stop = lines.index(e, start)
    except ValueError:
        stop = len(lines) - 1
    del lines[start:stop + 1]
    if 0 < start < len(lines) and lines[start] == "" and lines[start - 1] == "":
        del lines[start]
    while lines and lines[0] == "":
        del lines[0]
    while lines and lines[-1] == "":
        del lines[-1]
    return ("\n".join(lines) + "\n") if lines else ""


def ensure(text: str, part: str, content: str, where: str = "end") -> str:
    """text with the block holding exactly content (lines without the
    markers). A new block goes at the end, or with `where="top"` at the
    start; an existing one stays where it is."""
    want = begin(part) + "\n" + content.rstrip("\n") + "\n" + end(part) + "\n"
    have = block(text, part)
    if have == want:
        return text
    if have is not None:
        return text.replace(have, want, 1)
    if where == "top":
        return want + ("\n" if text and not text.startswith("\n") else "") + text
    if text and not text.endswith("\n"):
        text += "\n"
    return text + want


def outside(text: str) -> str:
    """text's lines outside every block of the kit's."""
    out = []
    inside = False
    lead_b, lead_e = f"# >>> {PREFIX}: ", f"# <<< {PREFIX}: "
    for line in text.splitlines():
        if line.startswith(lead_b) and line.endswith(" >>>"):
            inside = True
            continue
        if line.startswith(lead_e) and line.endswith(" <<<"):
            inside = False
            continue
        if not inside:
            out.append(line)
    return "\n".join(out) + ("\n" if out else "")
