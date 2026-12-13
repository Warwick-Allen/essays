"""Helpers shared by the scripts that check essays before publication."""

import re

# The opening or closing line of a fenced code block.
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
# A passage in straight or curly double quotation marks.
QUOTATION = re.compile(r'"([^"\n]+)"|“([^”\n]+)”')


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


def strip_quotations(line):
    """Return the line with the text of each quotation removed."""
    return QUOTATION.sub('""', line)
