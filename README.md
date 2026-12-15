# Warwick Allen's Essays

This repository contains theological essays and reflections by Warwick Allen,
along with the GitHub Pages site that publishes them at:

https://warwick-allen.github.io/essays/

The repository keeps the original essay sources in `essays/` and publishes
web-ready copies from `docs/`, using a manifest-driven publishing script.

## Repository Structure

- `essays/` contains the source essays, one folder per essay.  Each folder is
  named after the essay's slug, so `essays/<slug>/` holds the source of the
  page published at `docs/<slug>/` (or `docs/<slug>.html` for HTML essays),
  together with any files that belong to that essay alone (build scripts,
  bibliographies and reference material).  Grouping essays by subject is the
  job of the manifest's `collections`, not of the folders.
- `docs/` contains the GitHub Pages site.
- `docs/_data/essays.yml` is the manifest that controls which essays appear on
  the site, how they are grouped, and where each published page lives.
- `scripts/publish-essays.py` copies manifest entries into `docs/` for
  publishing.
- `scripts/check-style.py` and `scripts/bible.py` check an essay before it is
  published (see "Checking Essays" below).
- `docs/_data/bible_books.tsv` lists the books of the Bible and their
  abbreviations, for `scripts/bible.py` and the audio reader.
- `docs/_data/pronunciations.yml` tells the audio reader how to say words
  that speech synthesisers get wrong.
- `.github/workflows/update-github-pages.yml` runs the publishing script on
  pushes to `main` and commits any updated `docs/` output.

## Publishing Model

The source essays are the canonical files. Generated essay pages under `docs/`
are published copies and may be overwritten by `scripts/publish-essays.py`.

Markdown essays are copied to `docs/<slug>/index.md` with a small GitHub source
footer appended. HTML essays are copied to `docs/<slug>.html` as-is.

Sources may put a reference-style link's URL on the line after its `[label]:`,
as GitHub allows. Jekyll's kramdown needs both on one line, so the publisher
joins them in the published copy. Fenced `mermaid` code blocks are drawn as
diagrams in the browser by `docs/_includes/mermaid.html`.

## Adding Or Updating Essays

To update an existing essay, edit its source file in `essays/<slug>/`. If the
essay is already listed in `docs/_data/essays.yml`, the publish script will
refresh the corresponding page in `docs/`.

To add a new essay:

1. Choose a slug for the essay, and add the source file to a new folder,
   `essays/<slug>/`.
2. Add an entry to the `essays` list in `docs/_data/essays.yml` with its
   `title`, `collections`, `description`, `slug`, `source`, and `type`.
   `collections` is a list, so an essay can appear in more than one
   collection; a new collection must also be added to the manifest's
   `collections` list, whose order is the order of the index.
3. Run the publisher:

   ```sh
   python3 scripts/publish-essays.py
   ```

4. Review the generated files under `docs/`.

The publisher requires Python 3 and PyYAML. The GitHub Actions workflow installs
PyYAML automatically; for local use, install it with:

```sh
python3 -m pip install PyYAML
```

## Checking Essays

Two scripts check an essay before it is published. They need only Python 3,
and each describes itself in full when it is run with `--help`.

`scripts/check-style.py` checks an essay against the house style in
`CLAUDE.md`. It reports footnotes that are undefined, unused or defined twice,
dashes with spaces around them, list items without a full stop, and American
spellings outside quotations. It also lists each em-dash outside a quotation,
so that over-use is easy to see. With `--pronouns`, it flags lower-case
pronouns in sentences that mention God or Christ.

```sh
python3 scripts/check-style.py path/to/essay.md
```

A finding that has been accepted, such as an American spelling in the title
of a cited book, can be recorded in a `.style-exceptions` file in the essay's
folder so that it is not reported again.  Each line names the check (shown in
brackets after each finding) and a regular expression that matches the text
around the finding, so the exception survives edits elsewhere in the essay:

```text
# The title of the King James Version keeps its American spelling.
american  Authorized or King James Version
```

An exception that no longer accepts anything is reported as a problem, so
that it is removed.  This happens only when every essay in its folder has
been checked, and for a `pronoun` exception only with `--pronouns`.
`--no-exceptions` shows every finding.

`scripts/bible.py` prints passages from the Berean Standard Bible (BSB), the
SBL Greek New Testament (with the MorphGNT parsing of each word), Rahlfs's
Septuagint and the Westminster Leningrad Codex. Its `check-quotes` command
checks each quotation in an essay against the BSB and against the verses cited
after it, so it suits essays that quote the BSB, whose text is in the public
domain.

```sh
python3 scripts/bible.py text "John 1:1-5" "Romans 9:5"
python3 scripts/bible.py text --source sblgnt --parse "John 1:1"
python3 scripts/bible.py check-quotes path/to/essay.md
```

The Bible texts are downloaded when they are first needed, and are cached in
`~/.cache/essays-bible`, or in the folder that `ESSAYS_BIBLE_CACHE` names.

## Site Files

The site is configured with Jekyll for GitHub Pages:

- `docs/_config.yml` contains the Pages and Markdown configuration.
- `docs/index.html` renders the essay index from `docs/_data/essays.yml`.
- `docs/_layouts/default.html`, `docs/_includes/`, and
  `docs/assets/css/style.scss` define the shared reading layout and styling.

GitHub Pages should be configured to deploy from the `main` branch using the
`/docs` folder.

The publishing workflow can also be run by hand from the repository's
**Actions** tab, by choosing "Update GitHub Pages" and then "Run workflow".  It
commits the refreshed pages to `main`, so if it fails with a permission error,
set **Settings → Actions → General → Workflow permissions** to "Read and write
permissions".

To preview the site locally with the same Jekyll stack as GitHub Pages, run
`./scripts/serve-jekyll.sh` from the repository root (see `docs/README.md` for
setup details and troubleshooting).
