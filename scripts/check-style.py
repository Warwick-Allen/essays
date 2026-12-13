#!/usr/bin/env python3
"""Check essays in markdown against the house style set out in CLAUDE.md.

Usage: python3 scripts/check-style.py [--pronouns] ESSAY.md [ESSAY.md ...]

The script reports:

- footnotes that are used but not defined, defined but not used, or
  defined more than once;
- dashes with spaces around them ("word — word"), which CLAUDE.md forbids;
- each em-dash outside a quotation, with a count, so that over-use shows;
- list items that do not end with a full stop or other closing punctuation,
  except items in bold alone, which serve as headings;
- American spellings outside quotations, italics, code and links (quoted
  translations, such as the BSB, keep their American spelling); and
- with --pronouns, a lower-case "he", "him", "his" or "himself" in a
  sentence that mentions God or Christ, for essays that capitalise the
  pronouns that refer to God.

The YAML front matter and fenced code blocks are skipped, and so are block
quotations, except when footnotes are checked.  Each finding is printed as
FILE:LINE: message.  The exit status is 1 if anything other than an
em-dash or a pronoun was reported.
"""

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from essay_text import body_lines, strip_quotations  # noqa: E402

FOOTNOTE_USE = re.compile(r"\[\^([^\]]+)\](?!:)")
FOOTNOTE_DEFINITION = re.compile(r"^\[\^([^\]]+)\]:")
SPACED_DASH = re.compile(r"\s[—–]\s|\s—|—\s|\s--\s")
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d{1,3}[.)])\s+")
BOLD_ONLY = re.compile(r"\*\*[^*]+\*\*:?")
# The end of a list item: closing punctuation, perhaps followed by closing
# quotation marks, brackets or emphasis, and by footnote markers.
ITEM_END = re.compile(r"[.?!:][\"'”’)\]*_]*(?:\[\^[^\]]+\])*\s*$")
# A line that cannot continue a list item.
NOT_CONTINUATION = re.compile(r"^\s*(?:$|#|>|\||\[\^)")
NON_PROSE = re.compile(
    r"`[^`]*`|<[^>]*>|\]\([^)]*\)|https?://\S+|\[\^[^\]]*\]"
    r"|(?<![*\w])\*(?!\*)[^*]+(?<!\*)\*(?![*\w])")
AMERICAN = re.compile(r"\b(?:" + "|".join([
    r"(?:dis)?(?:arb|ard|arm|behavi|cand|clam|col|endeav|fav|ferv|flav"
    r"|harb|hon|hum|lab|neighb|od|parl|rig|rum|savi|splend|val|vap|vig)"
    r"or(?:s|ed|ing|er|ers|able|ably|al|ful|less|ite|ites|hood)?",
    r"(?:cent|theat|fib|meag|somb|spect|sab|scept|sepulch|calib|mit)"
    r"er(?:s|ed|ing)?",
    r"(?:travel|cancel|label|model|counsel|fuel|level|signal|marvel"
    r"|quarrel|rival|total|equal|jewel|channel|tunnel|dial|duel)"
    r"(?:ed|ing|er|ers|or|ors)",
    r"worship(?:ed|ing|er|ers)",
    r"marvelous(?:ly)?",
    r"(?:fulfill|enroll|instill|distill)(?:s|ment|ments)?",
    r"(?:skill|will)ful(?:ly|ness)?",
    r"(?:defen|offen|preten)se(?:s|less)?",
    r"(?:judg|acknowledg)ments?",
    r"\w+yz(?:e|es|ed|ing)",
    r"\w+iz(?:e|es|ed|ing|er|ers|ation|ations)",
    r"catalog(?:s|ed|ing)?",
    r"gray(?:er|est|ish|s)?",
    r"plow(?:s|ed|ing)?",
    r"mold(?:s|ed|ing|y)?",
    r"skeptic(?:s|al|ally|ism)?",
    r"maneuver\w*",
]) + r")\b", re.I)
# Words that the patterns above catch, but which are British as well.
BRITISH = set("""assize assizes baize belize capsize capsized downsize
downsized maize outsize outsized oversize oversized prize prized prizes
resize resized seize seized seizes seizing size sized sizes sizing""".split())
DIVINE = re.compile(
    r"\b(?:God|Jesus|Christ|Lord|LORD|Son|Father|Spirit|Messiah|Yahweh)\b")
PRONOUN = re.compile(r"\b(?:he|him|his|himself)\b")


def list_items(lines):
    """Yield (line number, text) for each list item, joining its lines."""
    item = None
    for number, line in lines:
        if LIST_ITEM.match(line):
            if item:
                yield item
            item = (number, line.strip())
        elif item and not NOT_CONTINUATION.match(line):
            item = (item[0], item[1] + " " + line.strip())
        elif item:
            yield item
            item = None
    if item:
        yield item


def check_footnotes(lines):
    """Yield a finding for each footnote that is misused."""
    uses, definitions = {}, {}
    for number, line in lines:
        match = FOOTNOTE_DEFINITION.match(line)
        if match:
            definitions.setdefault(match[1], []).append(number)
            line = line[match.end():]
        for label in FOOTNOTE_USE.findall(line):
            uses.setdefault(label, []).append(number)
    for label, numbers in uses.items():
        if label not in definitions:
            yield numbers[0], f"footnote [^{label}] is not defined"
    for label, numbers in definitions.items():
        if label not in uses:
            yield numbers[0], f"footnote [^{label}] is never used"
        if len(numbers) > 1:
            yield numbers[1], f"footnote [^{label}] is defined again"


def check_lines(lines):
    """Yield the findings that concern single lines."""
    for number, line in lines:
        prose = strip_quotations(line)
        if SPACED_DASH.search(prose):
            yield number, "dash with a space beside it"
        for word in AMERICAN.findall(NON_PROSE.sub(" ", prose)):
            if word.lower() not in BRITISH:
                yield number, f"American spelling: {word}"


def check(path, pronouns):
    """Print the findings for one essay; return the number of problems."""
    lines = list(body_lines(path))
    findings = list(check_footnotes(lines))
    # Block quotations reproduce other people's words, so they are blanked.
    lines = [(n, "" if line.lstrip().startswith(">") else line)
             for n, line in lines]
    findings += list(check_lines(lines))
    for number, text in list_items(lines):
        heading = BOLD_ONLY.fullmatch(LIST_ITEM.sub("", text, count=1))
        if not heading and not ITEM_END.search(text):
            findings.append((number, "list item without a full stop"))
    problems = len(findings)
    words = dashes = 0
    for number, line in lines:
        prose = strip_quotations(line)
        words += len(line.split())
        if "—" in prose:
            dashes += prose.count("—")
            findings.append((number, "em-dash outside a quotation"))
        if pronouns:
            for sentence in re.split(r"(?<=[.!?])\s+", prose):
                if DIVINE.search(sentence) and PRONOUN.search(sentence):
                    findings.append((number, "lower-case pronoun near a "
                                     "divine name: " + sentence[:100]))
    for number, message in sorted(findings):
        print(f"{path}:{number}: {message}")
    rate = 1000 * dashes / words if words else 0
    print(f"{path}: {plural(problems, 'problem')}; "
          f"{plural(dashes, 'em-dash', 'em-dashes')} outside quotations "
          f"in {plural(words, 'word')} ({rate:.1f} per 1,000 words).")
    return problems


def plural(number, singular, many=None):
    """Return the number with the noun in the right form, as "1 problem"."""
    return f"{number} {singular if number == 1 else many or singular + 's'}"


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pronouns", action="store_true",
                        help="flag lower-case pronouns near divine names")
    parser.add_argument("essay", nargs="+")
    args = parser.parse_args()
    problems = sum([check(path, args.pronouns) for path in args.essay])
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
