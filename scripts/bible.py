#!/usr/bin/env python3
"""Look up Bible passages, and check an essay's quotations against the BSB.

Examples:

  python3 scripts/bible.py text "John 1:1-5" "Romans 9:5"
  python3 scripts/bible.py text --source sblgnt --parse "John 1:1"
  python3 scripts/bible.py text --source lxx "Isaiah 45:23"
  python3 scripts/bible.py text --source wlc "Isaiah 9:5"
  python3 scripts/bible.py check-quotes "Christology/Some Essay.md"

The texts are the Berean Standard Bible (bsb, the default), the SBL Greek
New Testament with MorphGNT parsing (sblgnt), Rahlfs's Septuagint (lxx) and
the Westminster Leningrad Codex (wlc).  A reference gives a book, in full
or abbreviated ("1 Cor", "Ps", "Jn"), and then a chapter, a verse or a
range: "John 1:1-5", "John 1:1-2:3", "Psalm 110" or "Jude 5".  The LXX and
the WLC keep their own numbering, so Isaiah 9:6 in English Bibles is
Isaiah 9:5 in the WLC, and Psalm 102:25 is Psalm 101:26 in the LXX.  For a
Septuagint book with no English counterpart, give its code in Rahlfs, such
as "Sir 24:3" or "DanOG 7:13".

check-quotes splits each double-quoted passage at ellipses and bracketed
insertions, and looks for every segment of four or more words in the BSB.
NOTFOUND means that a segment is not in the BSB, which is expected when an
essay quotes another work.  MISCITED means that it is in the BSB, but not
in the verses cited in the brackets after the quotation.  With --all,
UNCITED (found, but no citation follows) and OK are listed as well.  The
exit status is 1 if anything is MISCITED.

Each text is downloaded when it is first needed, and cached in the folder
named by $ESSAYS_BIBLE_CACHE (by default ~/.cache/essays-bible).
"""

import argparse
import bisect
import collections
import functools
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from essay_text import body_lines, quotations  # noqa: E402

CACHE = os.environ.get("ESSAYS_BIBLE_CACHE") or os.path.join(
    os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"),
    "essays-bible")
AGENT = "bible-text-lookup/1.0"
GITHUB = "https://raw.githubusercontent.com/"
URLS = {
    "bsb": "https://bereanbible.com/bsb.txt",
    "sblgnt": GITHUB + "morphgnt/sblgnt/"
    "aaed91e57c8e4a8dc9a2383e129ca5e75fe6393d/{}-morphgnt.txt",
    "wlc": GITHUB + "openscriptures/morphhb/"
    "db6c5c9b46b8f39346f10915ddb1a70dcd429901/wlc/{}.xml",
    "lxx": GITHUB + "eliranwong/LXX-Rahlfs-1935/"
    "21f5a75ca4369dc88f355f07716db901c05755f4/{}",
}
LXX_WORDS = "01_wordlist_unicode/text_accented.csv"
LXX_VERSES = "08_versification/001_verse_c_modified_KEEP.csv"
OSIS_NS = "{http://www.bibletechnologies.net/2003/OSIS/namespace}"
MAQQEF = "־"

# The name of each book in the BSB, its OSIS code (which names the WLC
# files), its MorphGNT file code, and any further abbreviations.
BOOKS = """\
Genesis|Gen||Gn
Exodus|Exod||Ex
Leviticus|Lev||Lv
Numbers|Num||Nm
Deuteronomy|Deut||Dt
Joshua|Josh||
Judges|Judg||Jdg
Ruth|Ruth||
1 Samuel|1Sam||
2 Samuel|2Sam||
1 Kings|1Kgs||
2 Kings|2Kgs||
1 Chronicles|1Chr||
2 Chronicles|2Chr||
Ezra|Ezra||
Nehemiah|Neh||
Esther|Esth||
Job|Job||
Psalm|Ps||Psalms,Pss
Proverbs|Prov||
Ecclesiastes|Eccl||Qoh
Song of Solomon|Song||Song of Songs,Canticles
Isaiah|Isa||
Jeremiah|Jer||
Lamentations|Lam||
Ezekiel|Ezek||
Daniel|Dan||
Hosea|Hos||
Joel|Joel||
Amos|Amos||
Obadiah|Obad||
Jonah|Jonah||
Micah|Mic||
Nahum|Nah||
Habakkuk|Hab||
Zephaniah|Zeph||
Haggai|Hag||
Zechariah|Zech||
Malachi|Mal||
Matthew|Matt|61-Mt|
Mark|Mark|62-Mk|
Luke|Luke|63-Lk|
John|John|64-Jn|
Acts|Acts|65-Ac|
Romans|Rom|66-Ro|
1 Corinthians|1Cor|67-1Co|
2 Corinthians|2Cor|68-2Co|
Galatians|Gal|69-Ga|
Ephesians|Eph|70-Eph|
Philippians|Phil|71-Php|
Colossians|Col|72-Col|
1 Thessalonians|1Thess|73-1Th|
2 Thessalonians|2Thess|74-2Th|
1 Timothy|1Tim|75-1Ti|
2 Timothy|2Tim|76-2Ti|
Titus|Titus|77-Tit|
Philemon|Phlm|78-Phm|
Hebrews|Heb|79-Heb|
James|Jas|80-Jas|
1 Peter|1Pet|81-1Pe|
2 Peter|2Pet|82-2Pe|
1 John|1John|83-1Jn|
2 John|2John|84-2Jn|
3 John|3John|85-3Jn|
Jude|Jude|86-Jud|
Revelation|Rev|87-Re|Apocalypse
"""
SINGLE_CHAPTER = {"Obadiah", "Philemon", "2 John", "3 John", "Jude"}
# Septuagint books whose codes differ from the OSIS codes.  Nehemiah is
# chapters 11-23 of 2 Esdras.
LXX_CODES = {"Joshua": "JoshB", "Judges": "JudgB", "Daniel": "DanTh",
             "Ezra": "2Esdr", "Nehemiah": "2Esdr"}
LXX_OFFSET = {"Nehemiah": 10}
END = 10 ** 6


def key(text):
    """Return text in the form used to compare book names."""
    return re.sub(r"[\s.]+", "", text).lower()


def read_books():
    """Return the book names in order, their codes and their aliases."""
    names, osis, gnt, aliases = [], {}, {}, {}
    for line in BOOKS.splitlines():
        name, code, gnt_code, extra = line.split("|")
        names.append(name)
        osis[name] = code
        if gnt_code:
            gnt[name] = gnt_code
        for alias in [name, code, gnt_code.partition("-")[2]]:
            if alias:
                aliases.setdefault(key(alias), name)
        for alias in filter(None, extra.split(",")):
            aliases.setdefault(key(alias), name)
    return names, osis, gnt, aliases


NAMES, OSIS, GNT, ALIASES = read_books()


def book_name(text):
    """Return the BSB name of the book that text names, or None."""
    k = key(text)
    if k in ALIASES:
        return ALIASES[k]
    hits = [name for name in NAMES if key(name).startswith(k)]
    return hits[0] if k and len(hits) == 1 else None


REFERENCE = re.compile(
    r"(?P<book>.*?\D)\s*(?P<c1>\d+)(?::(?P<v1>\d+))?"
    r"(?:\s*[-–]\s*(?:(?P<c2>\d+):)?(?P<v2>\d+))?")


def parse_reference(spec):
    """Return (book text, first, last) for a reference.

    first and last are (chapter, verse, suffix) triples, so that a whole
    chapter, and lettered verses such as LXX Exodus 28:29a, fall inside.
    """
    match = REFERENCE.fullmatch(spec.strip())
    if not match:
        raise ValueError(f"cannot read the reference {spec!r}")
    book = match["book"].strip()
    c1, v1, c2, v2 = (int(g) if g else None
                      for g in match.group("c1", "v1", "c2", "v2"))
    if v1 is None and not c2 and book_name(book) in SINGLE_CHAPTER:
        first, last = (1, c1), (1, v2 or c1)
    elif v1 is None:
        first, last = (c1, 0), (c2, v2) if c2 else (v2 or c1, END)
    else:
        first, last = (c1, v1), (c2 or c1, v2 or v1)
    return book, first + ("",), last + ("~",)


def fetch(url, name):
    """Return the path of the cached copy of url, downloading it if need be."""
    path = os.path.join(CACHE, name)
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        print(f"Downloading {url}", file=sys.stderr)
        request = urllib.request.Request(url, headers={"User-Agent": AGENT})
        with urllib.request.urlopen(request, timeout=120) as response:
            data = response.read()
        if len(data) < 1000:
            raise RuntimeError(f"{url} returned only {len(data)} bytes")
        with open(path + ".part", "wb") as f:
            f.write(data)
        os.replace(path + ".part", path)
    return path


@functools.lru_cache(maxsize=None)
def bsb():
    """Return the whole BSB as a list of (book, chapter, verse, text)."""
    verses = []
    with open(fetch(URLS["bsb"], "bsb/bsb.txt"), encoding="utf-8-sig") as f:
        for line in f:
            ref, _, text = line.rstrip("\r\n").partition("\t")
            match = re.fullmatch(r"(.+) (\d+):(\d+)", ref)
            if match and text.strip():
                verses.append((match[1], int(match[2]), int(match[3]),
                               text.strip()))
    if len(verses) < 31000:
        raise RuntimeError("the cached BSB is incomplete; delete "
                           + os.path.join(CACHE, "bsb") + " and try again")
    return verses


def bsb_book(name):
    """Return {(chapter, verse, ""): text} for a book of the BSB."""
    return {(c, v, ""): t for b, c, v, t in bsb() if b == name}


@functools.lru_cache(maxsize=None)
def sblgnt_book(name):
    """Return {(chapter, verse, ""): [(word, POS, parsing, lemma)]}."""
    if name not in GNT:
        raise ValueError(f"the SBLGNT has no book called {name}")
    code = GNT[name]
    path = fetch(URLS["sblgnt"].format(code), f"sblgnt/{code}.txt")
    verses = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            ref, pos, parsing, word, _, _, lemma = line.split()
            verse = (int(ref[2:4]), int(ref[4:6]), "")
            verses.setdefault(verse, []).append((word, pos, parsing, lemma))
    return verses


@functools.lru_cache(maxsize=None)
def wlc_book(name):
    """Return {(chapter, verse, ""): text} for a book of the WLC.

    Where the English numbering differs, the text ends with the English
    reference, which the WLC records in a note.
    """
    if name in GNT:
        raise ValueError(f"the WLC has no book called {name}")
    code = OSIS[name]
    verses = {}
    root = ET.parse(fetch(URLS["wlc"].format(code), f"wlc/{code}.xml"))
    for verse in root.getroot().iter(OSIS_NS + "verse"):
        _, chapter, number = verse.get("osisID").split(".")
        text, english = "", ""
        for part in verse:
            tag = part.tag[len(OSIS_NS):]
            # A word can contain a nested element, such as a large letter.
            letters = "".join(part.itertext())
            if tag == "w":
                if text and not text.endswith(MAQQEF):
                    text += " "
                text += letters.replace("/", "")
            elif tag == "seg":
                text += letters
            elif tag == "note" and (part.text or "").startswith("KJV:"):
                english = re.sub(r"(\w+)\.(\d+)\.(\d+)", r"\1 \2:\3",
                                 part.text[4:])
                english = f"  [English {english}]"
        verses[(int(chapter), int(number), "")] = text + english
    return verses


@functools.lru_cache(maxsize=None)
def lxx():
    """Return the LXX's words, and its verses in order with their starts."""
    words = {}
    path = fetch(URLS["lxx"].format(LXX_WORDS), "lxx/words.csv")
    with open(path, encoding="utf-8") as f:
        for line in f:
            fields = line.rstrip("\n").split("\t")
            words[int(fields[0])] = fields[-1]
    path = fetch(URLS["lxx"].format(LXX_VERSES), "lxx/verses.csv")
    with open(path, encoding="utf-8") as f:
        verses = [(fields[0], int(fields[1]))
                  for fields in map(str.split, f) if fields]
    return words, verses


def lxx_book(code, offset=0):
    """Return {(chapter, verse, suffix): text} for a book of the LXX."""
    words, verses = lxx()
    found = {}
    for i, (ref, start) in enumerate(verses):
        book, chapter, number = ref.split(".")
        if book != code:
            continue
        end = verses[i + 1][1] if i + 1 < len(verses) else max(words) + 1
        # Labels include "28.29a", "5.26-28" and, for the prologue to
        # Sirach, "Prolog.1", which is given chapter 0.
        verse, suffix = re.match(r"(\d*)(.*)", number).groups()
        chapter = int(chapter) - offset if chapter.isdigit() else 0
        text = " ".join(words.get(n, "") for n in range(start, end))
        found[(chapter, int(verse or 0), suffix)] = text
    if not found:
        raise ValueError(f"the LXX has no book called {code}")
    return found


def show(source, specs, parse=False):
    """Print the passages named by specs; return False if any was missing."""
    ok = True
    for spec in specs:
        try:
            book, first, last = parse_reference(spec)
            name = book_name(book)
            if source == "lxx":
                code = LXX_CODES.get(name) or OSIS.get(name) or book
                verses = lxx_book(code, LXX_OFFSET.get(name, 0))
            elif name is None:
                raise ValueError(f"there is no book called {book!r}")
            elif source == "sblgnt":
                verses = sblgnt_book(name)
            elif source == "wlc":
                verses = wlc_book(name)
            else:
                verses = bsb_book(name)
        except (ValueError, OSError, RuntimeError) as error:
            print(f"{spec}: {error}", file=sys.stderr)
            ok = False
            continue
        chosen = [(v, t) for v, t in verses.items() if first <= v <= last]
        if not chosen:
            print(f"{spec}: not found in the {source} text", file=sys.stderr)
            ok = False
        for (chapter, verse, suffix), text in chosen:
            label = f"{name or book} {chapter}:{verse}{suffix}"
            if source != "sblgnt":
                print(f"{label}  {text}")
                continue
            print(f"{label}  " + " ".join(word[0] for word in text))
            if parse:
                for word, pos, parsing, lemma in text:
                    print(f"    {word:20} {pos} {parsing} {lemma}")
    return ok


def normalise(text):
    """Reduce text to lower-case words separated by single spaces."""
    text = text.lower().replace("’", "").replace("'", "")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


class Corpus:
    """The normalised text of the BSB, searchable by phrase."""

    def __init__(self, verses):
        self.verses, self.starts, parts, position = [], [], [], 1
        for book, chapter, verse, text in verses:
            words = normalise(text)
            self.verses.append((book, chapter, verse))
            self.starts.append(position)
            parts.append(words)
            position += len(words) + 1
        self.text = " " + " ".join(parts) + " "

    def locate(self, phrase):
        """Return, for each place where phrase occurs, the verses it spans."""
        places, needle = [], f" {phrase} "
        i = self.text.find(needle)
        while i >= 0:
            a = bisect.bisect_right(self.starts, i + 1) - 1
            b = bisect.bisect_right(self.starts, i + len(phrase)) - 1
            places.append(self.verses[a:b + 1])
            i = self.text.find(needle, i + 1)
        return places


CITATION = re.compile(r"\s*[,.;:!?]?\s*\(([^)]*\d[^)]*)\)")
SEGMENT_BREAK = re.compile(r"\.{3,}|…|\[[^\]]*\]")
CITED_PART = re.compile(
    r"(?:(?:compare|see|cf\.?|and|also)\s+)?"
    r"(?P<book>(?:[1-3]\s?)?[A-Za-z][A-Za-z .]*?)?\s*(?P<ch>\d+)"
    r"(?::(?P<vs>\d[\d\s,–-]*)(?::(?P<v2>\d+))?)?", re.I)
UNKNOWN = object()


def cited_verses(citation):
    """Return the (book, chapter, verse) triples that a citation names.

    The book is None if the citation names no book, as in "(1:18)".  Parts
    that name something other than a book of the Bible are ignored.
    """
    found, book = set(), None
    for part in citation.split(";"):
        match = CITED_PART.match(part.strip())
        if not match:
            continue
        if match["book"]:
            book = book_name(match["book"]) or UNKNOWN
        if book is UNKNOWN:
            continue
        chapter, ranges = int(match["ch"]), match["vs"]
        if not ranges and book in SINGLE_CHAPTER:
            chapter, ranges = 1, match["ch"]
        items = (ranges or f"1-{END}").split(",")
        for index, item in enumerate(items):
            numbers = [int(n) for n in re.findall(r"\d+", item)][:2]
            if not numbers:
                continue
            lo, hi = numbers[0], numbers[-1]
            if match["v2"] and index == len(items) - 1 and len(numbers) > 1:
                # A range across chapters, such as "1:1-2:3".
                first, last = (chapter, lo), (hi, int(match["v2"]))
                found.update((book, c, v) for c in range(chapter, hi + 1)
                             for v in range(1, 200)
                             if first <= (c, v) <= last)
            else:
                found.update((book, chapter, v)
                             for v in range(lo, min(hi, 200) + 1))
    return found


def overlaps(place, cited):
    """Say whether a place in the BSB includes any of the cited verses."""
    return any((b, c, v) in cited or (None, c, v) in cited
               for b, c, v in place)


def describe(place):
    """Return a label for the verses that a place spans."""
    label = "{} {}:{}".format(*place[0])
    return label + ("–{1}:{2}".format(*place[-1]) if len(place) > 1 else "")


def check_quotes(paths, show_all):
    """Check quotations against the BSB; return the count of each status."""
    corpus, counts = Corpus(bsb()), collections.Counter()
    for path in paths:
        for number, line in body_lines(path):
            for quote, end in quotations(line):
                match = CITATION.match(line, end)
                citation = match.group(1) if match else ""
                cited = cited_verses(citation) if citation else set()
                for segment in SEGMENT_BREAK.split(quote):
                    words = normalise(segment)
                    if len(words.split()) < 4:
                        continue
                    places = corpus.locate(words)
                    if not places:
                        status = "NOTFOUND"
                    elif not cited:
                        status = "UNCITED"
                    elif any(overlaps(place, cited) for place in places):
                        status = "OK"
                    else:
                        status = "MISCITED"
                    counts[status] += 1
                    if show_all or status in ("NOTFOUND", "MISCITED"):
                        where = "; ".join(map(describe, places[:4]))
                        print(f"{path}:{number}: {status} "
                              f"[{citation}] -> {where}\n"
                              f"    {segment.strip()}")
    summary = ", ".join(f"{counts[s]} {s}" for s in
                        ("OK", "UNCITED", "NOTFOUND", "MISCITED"))
    total = sum(counts.values())
    print(f"Checked {total} quoted segment{'' if total == 1 else 's'}: "
          f"{summary}.")
    return counts


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    text = commands.add_parser("text", help="print Bible passages")
    text.add_argument("--source", default="bsb",
                      choices=("bsb", "sblgnt", "lxx", "wlc"))
    text.add_argument("--parse", action="store_true",
                      help="show the parsing of each word (sblgnt only)")
    text.add_argument("reference", nargs="+")
    check = commands.add_parser(
        "check-quotes", help="check an essay's quotations against the BSB")
    check.add_argument("--all", action="store_true",
                       help="list every quoted segment, not only problems")
    check.add_argument("essay", nargs="+")
    args = parser.parse_args()
    if args.command == "text":
        return 0 if show(args.source, args.reference, args.parse) else 1
    return 1 if check_quotes(args.essay, args.all)["MISCITED"] else 0


if __name__ == "__main__":
    sys.exit(main())
