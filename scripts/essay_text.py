"""Helpers shared by the scripts that check essays before publication."""

import re

# The opening or closing line of a fenced code block.
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
# A passage in straight or curly double quotation marks.
QUOTATION = re.compile(r'"([^"\n]+)"|“([^”\n]+)”')
# The same, but running on to later lines, though not past a blank line.
_CURLY = r'“(?:[^”\n]|\n(?![ \t]*\n))+”'
SPANNING_QUOTATION = re.compile(r'"(?:[^"\n]|\n(?![ \t]*\n))+"|' + _CURLY)
# Used instead when the straight marks cannot all be paired, as when one is
# an inch mark or a typing error: straight quotations then keep to one line.
LINE_QUOTATION = re.compile(r'"[^"\n]+"|' + _CURLY)


def body_lines(path):
    """Yield (line number, line) for each line of an essay's body.

    The YAML front matter and the contents of fenced code blocks are
    skipped.
    """
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    start = 0
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() in ("---", "..."):
                start = i + 1
                break
    fence = None
    for number, line in enumerate(lines[start:], start + 1):
        match = FENCE.match(line)
        if fence:
            if match and match.group(1).startswith(fence):
                fence = None
        elif match:
            fence = match.group(1)
        else:
            yield number, line


def quotations(line):
    """Yield (quoted text, end offset) for each quotation in a line."""
    for match in QUOTATION.finditer(line):
        yield match.group(1) or match.group(2), match.end()


def blank_quotations(text):
    """Return the text with the words of each quotation replaced by spaces.

    The quotation marks and line breaks are kept, so the result is as long
    as the text and an offset into one is an offset into the other.  A
    quotation may run across lines, but not across a blank line.  Straight
    marks pair across lines only if the text has an even number of them,
    so that a stray mark cannot hide the rest of the text; pass one
    paragraph at a time, so that a stray mark affects only its own.
    """
    def blank(match):
        quoted = match[0]
        return quoted[0] + re.sub(r"[^\n]", " ", quoted[1:-1]) + quoted[-1]
    pattern = LINE_QUOTATION if text.count('"') % 2 else SPANNING_QUOTATION
    return pattern.sub(blank, text)
