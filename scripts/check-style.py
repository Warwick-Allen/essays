#!/usr/bin/env python3
"""Check essays in markdown against the house style set out in CLAUDE.md.

Usage: python3 scripts/check-style.py [--pronouns] [--no-exceptions]
       ESSAY.md [ESSAY.md ...]

The script reports, under the name of the check in brackets:

- footnotes that are used but not defined, defined but not used, or
  defined more than once [footnote];
- dashes with spaces around them ("word — word"), which CLAUDE.md forbids
  [spaced-dash];
- each em-dash outside a quotation, with a count, so that over-use shows
  [em-dash];
- list items that do not end with a full stop or other closing punctuation,
  except items in bold alone or that are markdown headings, which serve as
  headings [list-item];
- American spellings outside quotations, italics, code and links (quoted
  translations, such as the BSB, keep their American spelling) [american];
  and
- with --pronouns, a lower-case "he", "him", "his" or "himself" in a
  sentence that mentions God or Christ, for essays that capitalise the
  pronouns that refer to God [pronoun].

The YAML front matter and fenced code blocks are skipped, and so are block
quotations, except when footnotes are checked.  A quotation may run on to
later lines of its paragraph.  Each finding is printed as FILE:LINE: message
[check].  The exit status is 1 if anything other than an em-dash or a
pronoun was reported.

Exceptions
----------
A file named .style-exceptions in an essay's folder lists findings that
have been accepted, so that they are not reported again.  Each line names a
check and gives a Python regular expression, separated by spaces:

    # The KJV's title keeps its American spelling.
    american     Authorized or King James Version
    spaced-dash  ^Catholics in the Mass.*
    list-item    .

A finding is accepted when an expression for its check matches the source
line that contains it (the whole item, for a list item).  For a word or a
dash, the match must also overlap the word or dash that was flagged, so
"american  honor the Son" accepts that "honor" but not another on the same
line, and "^Catholics in the Mass.*" accepts every dash on its line.
Exceptions name text, not line numbers, so they survive edits elsewhere in
the essay.  Blank lines and lines that begin with "#" are ignored, and so is
space at either end of an expression.

An exception that accepts nothing is reported as a problem, so that stale
ones are removed.  This is done only when every essay in the folder has
been checked, and a pronoun exception only when --pronouns is given, since
otherwise the finding it accepts may simply not have been looked for.
--no-exceptions reports every finding.
"""

import argparse
import glob
import os
import re
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from essay_text import blank_quotations, body_lines  # noqa: E402

EXCEPTIONS_FILE = ".style-exceptions"
CHECKS = {"footnote", "spaced-dash", "em-dash", "list-item", "american",
          "pronoun"}
# Checks whose findings are listed for information, not counted as problems.
ADVISORY = {"em-dash", "pronoun"}

FOOTNOTE_USE = re.compile(r"\[\^([^\]]+)\](?!:)")
FOOTNOTE_DEFINITION = re.compile(r"^\[\^([^\]]+)\]:")
SPACED_DASH = re.compile(r"\s[—–]\s|\s—|—\s|\s--\s")
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d{1,3}[.)])\s+")
# A list item that serves as a heading.
HEADING = re.compile(r"\*\*[^*]+\*\*:?|#{1,6}\s.*")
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


@dataclass
class Finding:
    """One departure from the house style.

    The text is what an exception's expression is matched against, and the
    span, if any, is the part of it that the finding concerns.
    """
    number: int
    check: str
    message: str
    text: str
    span: tuple = None


@dataclass
class Exception_:
    """One accepted kind of finding, from a .style-exceptions file."""
    path: str
    number: int
    check: str
    pattern: re.Pattern
    used: bool = field(default=False)

    def accepts(self, finding):
        """Return whether this exception accepts the finding."""
        if finding.check != self.check:
            return False
        for match in self.pattern.finditer(finding.text):
            if (finding.span is None or match.start() < finding.span[1]
                    and finding.span[0] < match.end()):
                self.used = True
                return True
        return False


def load_exceptions(directory, cache):
    """Return (exceptions, errors) for the essays in the directory.

    The cache maps each directory's real path to its exceptions, so that a
    folder named in two ways is read once.
    """
    path = os.path.join(directory, EXCEPTIONS_FILE)
    key = os.path.realpath(directory)
    if key in cache:
        return cache[key], []
    exceptions, errors = [], []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for number, line in enumerate(f, 1):
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                check, expression = (re.split(r"\s+", line, maxsplit=1)
                                     + [""])[:2]
                if check not in CHECKS:
                    errors.append(f"{path}:{number}: unknown check {check!r}"
                                  f" (expected one of "
                                  f"{', '.join(sorted(CHECKS))})")
                elif not expression:
                    errors.append(f"{path}:{number}: no expression")
                else:
                    try:
                        exceptions.append(Exception_(
                            path, number, check, re.compile(expression)))
                    except re.error as error:
                        errors.append(f"{path}:{number}: bad expression: "
                                      f"{error}")
    cache[key] = exceptions
    return exceptions, errors


def stale_exceptions(cache, checked, pronouns):
    """Yield each exception that accepted nothing, where that shows.

    Only folders whose essays were all checked are considered, and pronoun
    exceptions only if pronouns were checked.
    """
    for directory, exceptions in cache.items():
        essays = {os.path.realpath(path) for path in
                  glob.glob(os.path.join(glob.escape(directory), "*.md"))}
        if not essays <= checked:
            continue
        for exception in exceptions:
            if not exception.used and (pronouns
                                       or exception.check != "pronoun"):
                yield exception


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


def paragraphs(lines):
    """Split (number, line) pairs into runs that a quotation may cross."""
    run = []
    for number, line in lines:
        if run and (number != run[-1][0] + 1 or LIST_ITEM.match(line)
                    or NOT_CONTINUATION.match(line)):
            yield run
            run = []
        run.append((number, line))
    if run:
        yield run


def prose_lines(lines):
    """Return {line number: line} with the words of quotations blanked."""
    prose = {}
    for run in paragraphs(lines):
        text = blank_quotations("\n".join(line for _, line in run))
        prose.update(zip((number for number, _ in run), text.split("\n")))
    return prose


def check_footnotes(lines):
    """Yield a finding for each footnote that is misused."""
    uses, definitions, text = {}, {}, dict(lines)
    for number, line in lines:
        match = FOOTNOTE_DEFINITION.match(line)
        if match:
            definitions.setdefault(match[1], []).append(number)
            line = line[match.end():]
        for label in FOOTNOTE_USE.findall(line):
            uses.setdefault(label, []).append(number)

    def finding(number, message):
        return Finding(number, "footnote", message, text[number])
    for label, numbers in uses.items():
        if label not in definitions:
            yield finding(numbers[0], f"footnote [^{label}] is not defined")
    for label, numbers in definitions.items():
        if label not in uses:
            yield finding(numbers[0], f"footnote [^{label}] is never used")
        if len(numbers) > 1:
            yield finding(numbers[1], f"footnote [^{label}] is defined again")


def check_lines(lines, prose, pronouns):
    """Yield the findings that concern single lines."""
    for number, line in lines:
        text = prose[number]
        for match in SPACED_DASH.finditer(text):
            yield Finding(number, "spaced-dash", "dash with a space beside it",
                          line, match.span())
        words = NON_PROSE.sub(lambda match: " " * len(match[0]), text)
        for match in AMERICAN.finditer(words):
            if match[0].lower() not in BRITISH:
                yield Finding(number, "american",
                              f"American spelling: {match[0]}", line,
                              match.span())
        if "—" in text:
            yield Finding(number, "em-dash", "em-dash outside a quotation",
                          line)
        if pronouns:
            for sentence in re.split(r"(?<=[.!?])\s+", text):
                if DIVINE.search(sentence) and PRONOUN.search(sentence):
                    yield Finding(number, "pronoun",
                                  "lower-case pronoun near a divine name: "
                                  + " ".join(sentence.split())[:100], line)


def check(path, pronouns, exceptions):
    """Print the findings for one essay; return the number of problems."""
    lines = list(body_lines(path))
    findings = list(check_footnotes(lines))
    # Block quotations reproduce other people's words, so they are blanked.
    lines = [(n, "" if line.lstrip().startswith(">") else line)
             for n, line in lines]
    prose = prose_lines(lines)
    findings += check_lines(lines, prose, pronouns)
    for number, text in list_items(lines):
        heading = HEADING.fullmatch(LIST_ITEM.sub("", text, count=1))
        if not heading and not ITEM_END.search(text):
            findings.append(Finding(number, "list-item",
                                    "list item without a full stop", text))
    reported = [finding for finding in findings
                if not any([exception.accepts(finding)
                            for exception in exceptions])]
    problems = sum(finding.check not in ADVISORY for finding in reported)
    for finding in sorted(reported, key=lambda finding: finding.number):
        print(f"{path}:{finding.number}: {finding.message} [{finding.check}]")
    words = sum(len(line.split()) for _, line in lines)
    dashes = sum(text.count("—") for text in prose.values())
    rate = 1000 * dashes / words if words else 0
    accepted = len(findings) - len(reported)
    print(f"{path}: {plural(problems, 'problem')}"
          + (f" ({plural(accepted, 'accepted finding')} not shown)"
             if accepted else "")
          + f"; {plural(dashes, 'em-dash', 'em-dashes')} outside quotations "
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
    parser.add_argument("--no-exceptions", action="store_true",
                        help=f"ignore {EXCEPTIONS_FILE} files")
    parser.add_argument("essay", nargs="+")
    args = parser.parse_args()
    problems, cache = 0, {}
    checked = {os.path.realpath(path) for path in args.essay}
    for path in args.essay:
        exceptions = []
        if not args.no_exceptions:
            exceptions, errors = load_exceptions(
                os.path.dirname(path) or ".", cache)
            for error in errors:
                print(error)
            problems += len(errors)
        problems += check(path, args.pronouns, exceptions)
    for exception in stale_exceptions(cache, checked, args.pronouns):
        print(f"{exception.path}:{exception.number}: exception accepts "
              f"nothing: {exception.check} {exception.pattern.pattern}")
        problems += 1
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
