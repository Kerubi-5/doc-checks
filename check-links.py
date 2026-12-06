#!/usr/bin/env python3
"""Check a repository's Markdown for broken interlinking and repeated text.

Run from anywhere: python3 -I check-links.py [--themes [--json] | --terms | --show PATH#ID] [--skip NAME]... [repository root]
The root defaults to the current folder. Exit 1 with one line per finding, 0
when clean. Reads only.

--themes lists, instead of the checks below, the paragraph pairs in different
files that say the most similar things (shared vocabulary, weighted by how
rare each word is across the repository), best match first, with both
locations and the words they share. Run it before writing a new section: if
the idea already has a home, link there instead. Pairs the settings below
accept (generated or similar_ok) are hidden and counted, and the rest are
listed up to 25, so known pairs never crowd out ones still to review. A listed
pair is a reason to read both places, not proof of a duplicate. It is a reading
aid, not a pass or fail, so it always exits 0. With --json it prints the same
pairs as one JSON object for another tool to read: counts, and every pair to
review (uncapped) with its score, both files and lines, and the shared words.

--terms lists, instead of the checks, the technical-looking words in live
documents that no glossary row names: acronyms such as API (a plural s is
ignored) and words with a capital inside, such as GitHub. A word inside a row's
term counts as named, so "API token" names API. Inline code, fenced code, link
targets, URLs and the glossaries themselves are not read. First come words
explained in two or more files, which is repeated text a glossary row would
replace: "PKCE (a login check)" (a, an or the first), "PKCE (Proof Key for
Code Exchange)" or "Proof Key for Code Exchange (PKCE)" (the first letters
spell it), a sentence or list item that starts "PKCE is a" or "PKCE stands
for", or a "**PKCE**:" or "- PKCE:" line. A label in brackets, such as
"M-Lab (CC0)", is not an explanation. Record numbers such as I0000592 are not
terms. Then words used in three or more files, by how many files. Up to 40
are listed, each with where it is explained or first used; words used in
fewer files are only counted. A listed word is a candidate for a glossary
row, global or local, not an error, so it always exits 0.

Live documents are every .md file except hidden and node_modules folders,
symlinks (so a linked file is not read twice), files Git ignores when the root
is in a Git work tree, and everything a skip entry names. A skip entry is a
folder name, skipped at any depth, or a path from the root to one folder or
file (frozen history, another repository's raw material). Skipped files are
not checked, but links into them still are.

An optional .check-links.json at the root holds the repository's settings:

  {"skip": ["docs/archive", "HISTORY.md"],
   "aliases": ["~/Code/my-repo/"],
   "refs": {"Core": "rules.md"},
   "glossary": "docs/terms.md",
   "generated": ["CLAUDE.md", "AGENTS.md"],
   "similar_ok": [{"files": ["a.md", "b.md"], "reason": "each is read alone"}],
   "links": "lychee",
   "code": ["scripts", "src/*.ts", ".github/workflows"]}

skip adds to the --skip options. aliases are path prefixes that mean the root
in plain-text references. refs names documents that prose cites by a short
name, as in (Core, "Section"). glossary is the repository's own glossary,
found at docs/glossary.md or glossary.md when not set; a path outside the
repository, symlinks included, is refused. generated lists files written by a
tool from one source: their links are checked, but they never count as
duplicates of each other. similar_ok silences the NEAR warning and the
--themes listing for one pair of files and needs a reason; it never excuses a
DUP. generated alone never hides a pair of a generated and a written file. links set to "lychee" leaves missing local files and
anchors to lychee; the checker still reports the rest, code anchors included.

code lists the folders, files or globs (from the root; * also crosses folders,
so src/*.ts covers every .ts file under src) whose code comments are checked.
Without it no code is read. The rules for live documents apply, except that a
hidden folder an entry names is walked, after a wildcard too. An entry that
matches no code file is a LINK finding. Comments are # in .py, .sh, .yml,
.yaml and .toml files, and // or /* */ in .js, .ts and .tsx files; a marker
inside a string, or inside a YAML | or > block, doesn't count. Shell heredocs
are not understood: a quote inside one can hide the markers after it. In a
comment:

  # doc-anchor: retry-policy      (a-z, 0-9 and -, once per file)
  # doc-ref: docs/setup.md#install

doc-anchor gives Markdown a target, [retry policy](scripts/sync.py#retry-policy),
that survives edits. Fragments are checked only in the code files code names,
where a line-number fragment such as #L12 is a missing anchor. doc-ref points
from code at a file inside the repository, path from the root, and optionally
at one of its headings, <a id>s or doc-anchors; the word after "doc-ref:" is
always read as that path. lychee accepts any #fragment on a
code file and never reads comments, so with links set to "lychee" code anchors
and doc-refs are still checked here; only missing files a Markdown link names
are left to lychee.

--define TERM prints, instead of the checks, every row in the repository's
glossary and then the global glossary (glossary.md next to this script) whose
term starts with TERM. It exits 1 when none does. It reads only those two
glossaries, so one repository's terms never show up in another's lookup.

--vale DIR writes, instead of the checks, Vale's word lists under DIR: the
Global and Project vocabularies (every glossary term; in any case, except that
a one-word term with a lowercase letter and a capital after its first letter,
such as KairOS, keeps its exact case) and the Glossary substitution rule
(wording a row rejects with <!-- reject: a, b -->, and any term of more than
one word written as one word, replaced by the synonym, or its plural, that it
respells, ignoring case, spaces, hyphens and underscores, else by the row's
first term; when the repository's glossary and the global one reject the same
wording, the repository's suggestion wins). The rule sets vocab: false, so no
vocabulary entry can excuse rejected wording.

--show PATH#ID prints, instead of the checks, the comment block in this
repository's PATH that holds doc-anchor ID (comments alone on consecutive
lines are one block), so the comment can be read without the whole file. It
exits 1 when there is none, and reads nothing outside the repository.

For each live document, and each code file the code setting names, it reports:

- LINK: a relative link whose file is missing, or whose #fragment matches no
  heading, <a id> or doc-anchor in the target. A doc-ref that does the same
  is reported as file:line.
- UNSTABLE: a #fragment that resolves only through a heading's generated id.
  Give the heading an explicit id, `## Title <a id="title"></a>`, so the
  heading can be reworded without breaking links.
- ANCHOR: a doc-anchor whose id another doc-anchor in the same file already
  uses, or that isn't made of a-z, 0-9 and -.
- REF: a plain-text section reference that names no heading or bold label
  in its target: `` `file.md`, "Section" ``, (Name, "Section") for a name in
  refs, or "Section" below/above in the same file. Paths outside the
  repository are skipped.
- DUP: a sentence of nine words or more that appears in two files. Give each
  rule one home and link to it from everywhere else.
- DEF: a glossary row (`| <a id="id"></a>Term / Synonym | Meaning |`) whose
  term another row of the same glossary already defines, or whose term the
  global glossary defines and whose meaning doesn't link the global entry.
  Links to the global glossary's URL are checked like relative links.

It also prints, without failing, NEAR warnings: paragraph pairs in different
files at least 0.6 similar by --themes' measure. Similarity is a reason to
read both places, not proof that they say the same thing.
"""
import argparse
import collections
import fnmatch
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

LINK = re.compile(r"\]\(([^)\s]+)\)")
HEADING = re.compile(r"(?m)^#{1,6}[ \t]+(.+?)[ \t]*$")
EXPLICIT_ID = re.compile(r'<a id="([^"]+)"')
FILE_REF = re.compile(r'`([\w./~-]+\.md)`(?: \([^)]*\))?,? "([^"]{2,60})"')
LOCAL_REF = re.compile(r'"([^"]{2,60})" (?:below|above)')
TERM_ROW = re.compile(r'(?m)^\|\s*<a id="([^"]+)"></a>([^|]+)\|([^\n]*)$')
REJECT = re.compile(r"<!--\s*reject:\s*(.*?)\s*-->")
CONFIG = ".check-links.json"
GLOBAL = str(Path(__file__).resolve().with_name("glossary.md"))
GLOBAL_URL = "https://github.com/Kerubi-5/doc-checks/blob/main/glossary.md"

BLOCK_SCALAR = re.compile(r"^(\s*(?:-\s+)*)([^\s#'\"-][^#]*?:\s+)?[|>][-+0-9]*\s*(?:#.*)?$")


def yaml_text_only(text):
    """Blank the bodies of YAML block scalars (key: | or >), which are text, not comments; lines are kept."""
    lines, parent = text.split("\n"), None
    for number, line in enumerate(lines):
        indent = len(line) - len(line.lstrip(" "))
        if parent is not None and (not line.strip() or indent > parent):
            lines[number] = ""
            continue
        parent = None
        m = BLOCK_SCALAR.match(line)
        if m:  # the body sits deeper than its key, or than the dash of a bare "- |" item
            parent = len(m[1]) if m[2] else len(m[1].rstrip()) - 1
    return "\n".join(lines)


# How each code file type writes comments and strings, so markers in strings never count.
# line: the line-comment leader; block: (open, close) or None; strings: (open, close, backslash
# escapes, may span lines), longer openers first; hash_after: characters that must precede the
# leader (None: any); quote_after: characters that must precede a quote (None: any); text_only:
# blanks other text that holds no comments (None: nothing). Shell heredocs are not understood.
Syntax = collections.namedtuple("Syntax", "line block strings hash_after quote_after text_only")
PYTHON = Syntax("#", None, (('"""', '"""', True, True), ("'''", "'''", True, True),
                            ('"', '"', True, False), ("'", "'", True, False)), None, None, None)
SHELL = Syntax("#", None, (('"', '"', True, True), ("'", "'", False, True)), " \t\n;", None, None)
YAML = Syntax("#", None, (('"', '"', True, True), ("'", "'", False, True)), " \t\n", " \t\n:[{,-",
              yaml_text_only)
TOML = Syntax("#", None, (('"""', '"""', True, True), ("'''", "'''", False, True),
                          ('"', '"', True, False), ("'", "'", False, False)), None, None, None)
SCRIPT = Syntax("//", ("/*", "*/"), (('"', '"', True, False), ("'", "'", True, False), ("`", "`", True, True)),
                None, None, None)
COMMENTS = {".py": PYTHON, ".sh": SHELL, ".yml": YAML, ".yaml": YAML, ".toml": TOML,
            ".js": SCRIPT, ".ts": SCRIPT, ".tsx": SCRIPT}
MARKER = re.compile(r"(?<![\w-])doc-(anchor|ref):[ \t]*(\S*)")
ANCHOR_ID = re.compile(r"[a-z0-9-]+")


def inside(root, path):
    """True when path, symlinks resolved, is root or below it."""
    real_root, real = os.path.realpath(root), os.path.realpath(path)
    return real == real_root or real.startswith(real_root + os.sep)


def settings(root, skip=()):
    """The root's .check-links.json, with --skip entries added to its skip list."""
    path = os.path.join(root, CONFIG)
    found = json.loads(Path(path).read_text(encoding="utf-8")) if os.path.exists(path) else {}
    glossary = found.get("glossary") or next(
        (g for g in ("docs/glossary.md", "glossary.md") if os.path.exists(os.path.join(root, g))), None)
    if glossary and not inside(root, os.path.join(root, glossary)):
        sys.exit(f"{CONFIG}: glossary {glossary} is outside the repository; only this repository's own "
                 "glossary and the global one may be read")
    for entry in found.get("similar_ok", []):
        if len(entry.get("files", [])) != 2 or not entry.get("reason", "").strip():
            sys.exit(f"{CONFIG}: each similar_ok entry needs two files and a reason: {entry}")
    code = found.get("code")
    if code is not None and not (isinstance(code, list) and all(isinstance(c, str) and c.strip() for c in code)):
        sys.exit(f"{CONFIG}: code must be a list of folders, files or globs: {code}")
    return {"skip": [*found.get("skip", []), *skip], "aliases": found.get("aliases", []), "code": code,
            "refs": found.get("refs", {}), "glossary": glossary and os.path.join(root, glossary),
            "generated": {os.path.normpath(g) for g in found.get("generated", [])},
            "lychee": found.get("links") == "lychee",
            "similar_ok": {frozenset(map(os.path.normpath, e["files"])) for e in found.get("similar_ok", [])}}


def terms(path):
    """(id, names, line, meaning, rejected) for each glossary row; synonyms in the term cell are split on ' / '.

    rejected lists the wording a <!-- reject: a, b --> comment in the row asks to replace with the term."""
    text = Path(path).read_text(encoding="utf-8")
    rows = []
    for m in TERM_ROW.finditer(visible(text)):
        rejected = [w.strip() for found in REJECT.findall(m[3]) for w in found.split(",") if w.strip()]
        rows.append((m[1], [n.strip() for n in m[2].split(" / ") if n.strip()],
                     text.count("\n", 0, m.start()) + 1, REJECT.sub("", m[3]).strip(" |"), rejected))
    return rows


def glossaries(config, shared=GLOBAL):
    """(path, terms) for the repository's glossary, then the global one; the same file only once."""
    paths = [p for p in (config["glossary"], shared) if p and os.path.exists(p)]
    if len(paths) == 2 and os.path.samefile(*paths):
        paths = paths[1:]
    return [(p, terms(p)) for p in paths]


def definitions(root, config, shared=GLOBAL):
    """DEF findings: a term defined twice in one glossary, or a global term redefined without saying so."""
    found = []
    tables = glossaries(config, shared)
    for path, rows in tables:
        first = {}
        for _, names, line, _, _ in rows:
            for name in map(str.lower, names):
                if name in first:
                    found.append(f'DEF {os.path.relpath(path, root)}:{line}: "{name}" is already defined on line {first[name]}')
                first.setdefault(name, line)
    if len(tables) == 2:
        (local, rows), (_, shared) = tables
        shared_ids = {name.lower(): term_id for term_id, names, _, _, _ in shared for name in names}
        for _, names, line, meaning, _ in rows:
            for name in map(str.lower, names):
                if name in shared_ids and GLOBAL_URL not in meaning:
                    found.append(f'DEF {os.path.relpath(local, root)}:{line}: "{name}" is a global term; '
                                 f"remove the row, or link {GLOBAL_URL}#{shared_ids[name]} to mark a local meaning")
    return found


def define(root, word, skip=(), shared=GLOBAL):
    """Print every glossary row, the repository's first, whose term starts with word."""
    root = os.path.abspath(root)
    word = word.strip().lower()
    hits = 0
    for path, rows in glossaries(settings(root, skip), shared):
        where = "global" if path == shared else os.path.relpath(path, root)
        for _, names, line, meaning, _ in rows:
            if any(n.lower().startswith(word) for n in names):
                print(f"{' / '.join(names)} ({where}:{line}): {meaning}")
                hits += 1
    if not hits:
        print(f'No glossary defines "{word}".')
    return 0 if hits else 1


def git_files(root):
    """Paths under root, relative to it, that Git tracks or doesn't ignore; None without Git or a work tree."""
    try:
        listed = subprocess.run(["git", "-C", root, "ls-files", "-co", "--exclude-standard", "-z"],
                                capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    # Git prints composed Unicode on macOS; the file system may hand back decomposed names.
    return {unicodedata.normalize("NFC", os.fsdecode(p)) for p in listed.split(b"\0") if p}


def live_files(root, skip=(), keep=lambda name: name.endswith(".md"), reach=()):
    """Files keep accepts under root, minus what the live-document rules leave out.

    reach holds name patterns for hidden folders that are walked anyway."""
    root = os.path.abspath(root)
    allowed = git_files(root)
    paths = {os.path.normpath(s) for s in skip}
    for folder, directories, names in os.walk(root):
        rel = os.path.relpath(folder, root)

        def walked(name):
            reached = any(fnmatch.fnmatchcase(name, r) for r in reach)
            return ((reached or not name.startswith(".")) and name != "node_modules" and name not in skip
                    and os.path.normpath(os.path.join(rel, name)) not in paths)
        directories[:] = [name for name in directories if walked(name)]
        for name in names:
            path = os.path.join(folder, name)
            if (keep(name) and os.path.normpath(os.path.join(rel, name)) not in paths
                    and not os.path.islink(path)
                    and (allowed is None
                         or unicodedata.normalize("NFC", os.path.relpath(path, root)) in allowed)):
                yield path


def markdown_lines(text, omit_inline=False):
    """Keep line numbers while blanking frontmatter and fenced code."""
    frontmatter, fence = text.startswith("---\n") or text.startswith("---\r\n"), None
    for number, line in enumerate(text.splitlines(), 1):
        if frontmatter:
            if number > 1 and line.strip() in ("---", "..."):
                frontmatter = False
            yield number, ""
            continue
        marker = re.match(r"^\s*(`{3,}|~{3,})(.*)$", line)
        if fence:
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not marker[2].strip():
                fence = None
            yield number, ""
            continue
        if marker:
            fence = marker[1]
            yield number, ""
            continue
        yield number, re.sub(r"(`+).*?\1", "", line) if omit_inline else line


def visible(text, omit_inline=False):
    """markdown_lines joined back into one string."""
    return "\n".join(line for _, line in markdown_lines(text, omit_inline))


def prose(text):
    """Yield normalized paragraphs, keeping separate list items separate."""
    buffer, start = [], 0
    for number, line in markdown_lines(text):
        item = re.match(r"^\s*(?:[-*+]|\d+[.)])\s+", line)
        excluded = re.match(r"^\s*(?:#{1,6}\s|\||(?:[-*_]\s*){3,}$)", line)
        if buffer and (not line.strip() or excluded or item):
            yield start, " ".join(buffer)
            buffer = []
        if line.strip() and not excluded:
            if not buffer:
                start = number
            line = line[item.end():] if item else line
            buffer.append(re.sub(r"\]\([^)]*\)", "]", line.strip()))
    if buffer:
        yield start, " ".join(buffer)


def heading_id(text):
    """GitHub's generated anchor for a heading."""
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"[`*_\[\]()]", "", text).strip().lower()
    return re.sub(r"[^\w\- ]", "", text).replace(" ", "-")


def anchors(text):
    explicit = set(EXPLICIT_ID.findall(visible(text, omit_inline=True)))
    generated = {heading_id(h) for h in HEADING.findall(visible(text))}
    return explicit, generated


def comments(text, syntax):
    """(first line, body, alone on its line, kind) for each comment in code; string literals skipped."""
    if syntax.text_only:
        text = syntax.text_only(text)
    found, i, line, n = [], 0, 1, len(text)

    def alone(at):
        return not text[text.rfind("\n", 0, at) + 1:at].strip()
    while i < n:
        if text[i] == "\n":
            line, i = line + 1, i + 1
            continue
        if syntax.block and text.startswith(syntax.block[0], i):
            start = i + len(syntax.block[0])
            end = text.find(syntax.block[1], start)
            end = n if end < 0 else end
            found.append((line, text[start:end], alone(i), "block"))
            line += text.count("\n", i, end)
            i = end + len(syntax.block[1])
            continue
        if text.startswith(syntax.line, i) and (syntax.hash_after is None or i == 0
                                                or text[i - 1] in syntax.hash_after):
            end = text.find("\n", i)
            end = n if end < 0 else end
            found.append((line, text[i + len(syntax.line):end], alone(i), "line"))
            i = end
            continue
        for opener, closer, escapes, spans in syntax.strings:
            if text.startswith(opener, i) and (syntax.quote_after is None or i == 0
                                               or text[i - 1] in syntax.quote_after):
                j = i + len(opener)
                while j < n:
                    if escapes and text[j] == "\\":
                        j += 2
                    elif text.startswith(closer, j):
                        j += len(closer)
                        break
                    elif text[j] == "\n" and not spans:
                        break  # an unclosed one-line string ends with its line
                    else:
                        j += 1
                j = min(j, n)
                line += text.count("\n", i, j)
                i = j
                break
        else:
            i += 1
    return found


def comment_blocks(text, syntax):
    """[first line, last line, joinable] per comment; comments alone on consecutive lines join into one block."""
    blocks = []
    for line, body, own, kind in comments(text, syntax):
        joinable = kind == "line" and own
        if joinable and blocks and blocks[-1][2] and blocks[-1][1] == line - 1:
            blocks[-1][1] = line
        else:
            blocks.append([line, line + body.count("\n"), joinable])
    return blocks


def code_marks(text, syntax):
    """Anchors {id: line}, ANCHOR problems [(line, message)] and doc-refs [(line, ref)] in code comments."""
    found, problems, refs = {}, [], []
    for line, body, _, _ in comments(text, syntax):
        for m in MARKER.finditer(body):
            at = line + body.count("\n", 0, m.start())
            value = m[2].rstrip(".,;:)'\"`")
            if m[1] == "ref":
                if value:
                    refs.append((at, value))
            elif not ANCHOR_ID.fullmatch(value):
                problems.append((at, f'"{value}" is not a valid anchor id; use a-z, 0-9 and -'))
            elif value in found:
                problems.append((at, f'"{value}" is already an anchor on line {found[value]}'))
            else:
                found[value] = at
    return found, problems, refs


def read_code(path):
    """A code file's text and its anchors, problems and refs."""
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    return text, code_marks(text, COMMENTS[os.path.splitext(path)[1]])


def code_files(root, config):
    """(code files the "code" setting names, under the live-document rules; entries naming none of them).

    Both are empty without the setting."""
    if config["code"] is None:
        return [], []
    entries = config["code"]
    patterns = [os.path.normpath(e) for e in entries]  # "./src/" and "src" are the same entry
    # A hidden folder is walked when an entry names it, even after a wildcard (*/.cfg/*.yml).
    reach = {part for p in patterns for part in p.split(os.sep) if part.startswith(".") and part not in (".", "..")}

    def matches(rel, pattern):
        return (pattern == "." or rel == pattern or rel.startswith(pattern + os.sep)
                or fnmatch.fnmatchcase(rel, pattern))
    found = sorted(live_files(root, config["skip"], lambda name: os.path.splitext(name)[1] in COMMENTS, reach))
    rels = [os.path.relpath(p, root) for p in found]
    files = [p for p, rel in zip(found, rels) if any(matches(rel, pattern) for pattern in patterns)]
    unmatched = [e for e, pattern in zip(entries, patterns) if not any(matches(rel, pattern) for rel in rels)]
    return files, unmatched


def fragment_status(target, fragment, texts, ids, scope):
    """'ok', 'unstable' (only a heading's generated id matches) or 'missing' for #fragment in an existing file;
    None when that file isn't checked for anchors. Code anchors are checked only in the code files in scope."""
    if target.endswith(".md"):
        if target not in ids:  # skipped files are link targets too
            ids[target] = anchors(texts.get(target) or Path(target).read_text(encoding="utf-8"))
        explicit, generated = ids[target]
        return "ok" if fragment in explicit else "unstable" if fragment in generated else "missing"
    if target in scope:
        if target not in ids:
            ids[target] = read_code(target)[1]
        return "ok" if fragment in ids[target][0] else "missing"
    return None


def show(root, ref):
    """Print the comment block holding the doc-anchor path#id names, from this repository only."""
    root = os.path.abspath(root)
    path, _, anchor = ref.partition("#")
    target = os.path.join(root, path)
    if not inside(root, target):
        print(f"--show {path} is outside the repository")
        return 1
    syntax = COMMENTS.get(os.path.splitext(path)[1])
    if not anchor or syntax is None or not os.path.isfile(target):
        print(f"--show needs PATH#ID for an existing {', '.join(sorted(COMMENTS))} file: {ref}")
        return 1
    text, (found, _, _) = read_code(target)
    if anchor not in found:
        print(f'{path} has no doc-anchor "{anchor}".')
        return 1
    first, last, _ = next(b for b in comment_blocks(text, syntax) if b[0] <= found[anchor] <= b[1])
    print(f"{path}:{first}")
    print("\n".join(text.split("\n")[first - 1:last]))  # only \n ends a line, as comments() counts them
    return 0


def labels(text):
    """Lowercased headings (tags and numbering removed) and bold labels a reference may name."""
    body = visible(text)
    found = [re.sub(r"<[^>]+>|[`*]", "", h) for h in HEADING.findall(body)]
    found += re.findall(r"\*\*([^*]+?)\*\*", body)
    return {re.sub(r"^[\d.]+\s+", "", x).strip(" :.").lower() for x in found}


def references(path, text, root, config):
    """(target file, section) for each plain-text section reference; wrapped lines joined."""
    body = re.sub(r"\s+", " ", visible(text))
    for ref, section in FILE_REF.findall(body):
        alias = next((a for a in config["aliases"] if ref.startswith(a)), None)
        if ref.startswith("~") and alias is None:
            continue
        for base in (os.path.dirname(path), root):
            target = os.path.normpath(os.path.join(base, ref[len(alias):] if alias else ref))
            if os.path.exists(target):
                yield target, section
                break
    for name, document in config["refs"].items():
        for section in re.findall(re.escape(name) + r'(?:,|\'s) \(?"([^"]{2,60})"', body):
            yield os.path.join(root, document), section
    for section in LOCAL_REF.findall(body):
        yield path, section


URL = re.compile(r"https?://\S+")


def sentences(text):
    for _, body in prose(text):
        for raw in re.split(r"(?<=[.;:])\s+", URL.sub("", body)):
            words = re.sub(r"\s+", " ", re.sub(r"[`*_\[\]()>|#-]", "", raw)).strip().lower()
            if len(words.split()) >= 9:
                yield words


# Negations (no, not, never) stay in: "do X" and "never do X" must not look alike.
STOPWORDS = set("""a an and are as at be but by for from has have if in into is it its of
on or so that the their then there these this to was when which with your you
one two any each every only also than after before over under out up down all what who how why
where does did do done can may must ever same other such more most into onto via per""".split())
MIN_WORDS = 20      # shorter paragraphs are pointers or headings, not restatements
MIN_SCORE = 0.3     # cosine similarity; pairs below this are usually just shared vocabulary
NEAR_SCORE = 0.6    # a NEAR warning; calibrated so that only near-copies, not shared topics, reach it
MAX_PAIRS = 25


def paragraphs(path, text):
    """(file, first line, words) for each prose paragraph; code, tables and URLs skipped."""
    result = []
    for line, body in prose(text):
        words = [w for w in re.findall(r"[a-z][a-z'-]{2,}", URL.sub("", body).lower()) if w not in STOPWORDS]
        if len(words) >= MIN_WORDS:
            result.append((path, line, words))
    return result


def similar(files, minimum):
    """(score, unit, unit, shared words) for paragraph pairs in different files, most similar first."""
    import math
    units = []
    for f in files:
        if f.endswith("glossary.md"):
            continue  # its rows summarize every owner on purpose
        units += paragraphs(f, Path(f).read_text(encoding="utf-8"))
    frequency = collections.Counter()
    for _, _, words in units:
        frequency.update(set(words))
    total = len(units)
    vectors = []
    for _, _, words in units:
        counts = collections.Counter(words)
        vector = {w: (1 + math.log(c)) * math.log(total / frequency[w]) for w, c in counts.items()
                  if frequency[w] > 1}
        norm = math.sqrt(sum(v * v for v in vector.values())) or 1.0
        vectors.append({w: v / norm for w, v in vector.items()})
    pairs = []
    for i in range(len(units)):
        for j in range(i + 1, len(units)):
            if units[i][0] == units[j][0]:
                continue
            a, b = vectors[i], vectors[j]
            if len(a) > len(b):
                a, b = b, a
            score = sum(v * b[w] for w, v in a.items() if w in b)
            if score >= minimum:
                shared = sorted((w for w in a if w in b), key=lambda w: -(a[w] * b[w]))[:6]
                pairs.append((score, units[i], units[j], shared))
    pairs.sort(key=lambda p: -p[0])
    return units, pairs


def accepted(fa, fb, root, config):
    """True when .check-links.json expects this pair to be similar: both generated, or listed in similar_ok."""
    a, b = os.path.relpath(fa, root), os.path.relpath(fb, root)
    return (a in config["generated"] and b in config["generated"]) or frozenset((a, b)) in config["similar_ok"]


def themes(root, skip=(), as_json=False):
    root = os.path.abspath(root)
    config = settings(root, skip)
    files = sorted(live_files(root, config["skip"]))
    # Hidden files still count in the word weights, so hiding a pair never changes another pair's score.
    units, pairs = similar(files, MIN_SCORE)
    review = [p for p in pairs if not accepted(p[1][0], p[2][0], root, config)]
    if as_json:  # every pair to review, uncapped: the cap only keeps a printed list readable
        print(json.dumps({
            "paragraphs": len(units), "files": len(files), "min_score": MIN_SCORE, "pairs_found": len(pairs),
            "hidden": len(pairs) - len(review),
            "pairs": [{"score": round(score, 4), "a": {"file": os.path.relpath(fa, root), "line": la},
                       "b": {"file": os.path.relpath(fb, root), "line": lb}, "shared": shared}
                      for score, (fa, la, _), (fb, lb, _), shared in review]}, indent=2))
        return 0
    for score, (fa, la, _), (fb, lb, _), shared in review[:MAX_PAIRS]:
        print(f"{score:.2f} {os.path.relpath(fa, root)}:{la} ~ {os.path.relpath(fb, root)}:{lb}"
              f"  [{', '.join(shared)}]")
    print(f"{len(units)} paragraphs in {len(files)} files, {len(pairs)} pairs at or above {MIN_SCORE}, "
          f"{len(pairs) - len(review)} hidden by {CONFIG}, {len(review)} to review, "
          f"{min(len(review), MAX_PAIRS)} shown")
    return 0


# An acronym (API, CI, MCP, OAuth2 is not one) with an optional plural s, or a word with a capital after a
# lowercase letter (GitHub, KairOS). Not inside a path, a flag or an identifier.
TECH_WORD = re.compile(r"(?<![\w/.#$@-])([A-Z][A-Z0-9]+(?=s?\b)|[A-Z][a-z]+[A-Z][A-Za-z]*)s?(?![\w/@-]|\.\w)")


# A record number, not a term: I0000592, QUO09860 (H3, S3 and CC0 stay terms).
RECORD_NUMBER = re.compile(r"[A-Z]{1,4}\d{3,}")
# Where an explanation can start: the start of a line, list item or sentence, optionally in bold.
SUBJECT = re.compile(r"(?:^|[.!?]\s+)\s*(?:[-*+]\s+)?\*{0,2}$")
SMALL_WORDS = {"a", "an", "and", "for", "in", "of", "on", "the", "to"}


def spells(word, text, last=False):
    """True when the first letters of text's words (small words skipped) spell the acronym word."""
    letters = [c for c in word if c.isalpha()]
    words = [w for w in re.findall(r"[A-Za-z][\w'-]*", text) if w.lower() not in SMALL_WORDS]
    words = words[-len(letters):] if last else words[:len(letters)]
    return (len(letters) >= 2 and word.isupper() and len(words) == len(letters)
            and all(w[0].upper() == c for w, c in zip(words, letters)))


def explains(line, match):
    """True when the text around a TECH_WORD match explains the word: "PKCE (a login check)",
    "PKCE (Proof Key for Code Exchange)", "Proof Key for Code Exchange (PKCE)", a sentence that
    starts "PKCE is a" or "PKCE stands for", or a "**PKCE**:" or "- PKCE:" line."""
    word, before, after = match.group(1), line[:match.start()], line[match.end():]
    inner = re.match(r"\s*\(([^)]*)\)", after)
    if inner and (re.match(r"(?:a|an|the)\s", inner.group(1)) or spells(word, inner.group(1))):
        return True
    opener = re.search(r"([^()]*)\($", before)
    if opener and after.startswith(")") and spells(word, opener.group(1), last=True):
        return True
    if not SUBJECT.search(before):
        return False
    return bool(re.match(r"\*{0,2}\s+(?:(?:is|are)\s+(?:a|an|the)\b|stands for\b)", after)
                or (re.fullmatch(r"\s*(?:[-*+]\s+)?\*{0,2}", before) and re.match(r"\*{0,2}\s*:\s", after)))


def undefined_terms(root, skip=(), shared=GLOBAL):
    """({word: [places, in order of use]}, {word: [places where the text explains it]}) for
    technical-looking words no glossary row names. A place is path:line."""
    root = os.path.abspath(root)
    config = settings(root, skip)
    named = set()
    for _, rows in glossaries(config, shared):
        for _, names, _, _, _ in rows:
            for name in names:
                named.add(name.lower())
                named.update(w.lower() for w in re.findall(r"[\w.]+", name))  # "API" from "API token"
    glossary_files = {p for p, _ in glossaries(config, shared)}
    found, explained = collections.defaultdict(list), collections.defaultdict(list)
    for f in sorted(live_files(root, config["skip"])):
        if f in glossary_files:
            continue
        text = visible(Path(f).read_text(encoding="utf-8"), omit_inline=True)
        text = re.sub(r"<[^>]+>|\]\([^)]*\)", " ", URL.sub(" ", text))  # tags and link targets are not prose
        for number, line in enumerate(text.split("\n"), 1):
            for match in TECH_WORD.finditer(line):
                word = match.group(1)
                if word.lower() not in named and not RECORD_NUMBER.fullmatch(word):
                    place = f"{os.path.relpath(f, root)}:{number}"
                    found[word].append(place)
                    if explains(line, match):
                        explained[word].append(place)
    return found, explained


def file_count(places):
    return len({p.rsplit(":", 1)[0] for p in places})


def list_terms(root, skip=(), shared=GLOBAL):
    """Print glossary candidates, strongest first. Advisory: always exits 0."""
    found, explained = undefined_terms(root, skip, shared)
    twice = {w for w, places in explained.items() if file_count(places) >= 2}
    shown = [w for w in found if w in twice or file_count(found[w]) >= MIN_TERM_FILES]
    ranked = sorted(shown, key=lambda w: (-(file_count(explained[w]) if w in twice else 0),
                                          -file_count(found[w]), -len(found[w]), w))
    for word in ranked[:MAX_TERMS]:
        places = found[word]
        used = f"used {len(places)}x in {file_count(places)} files"
        if word in twice:
            where = explained[word]
            print(f"{word} explained in {file_count(where)} files ({', '.join(where)}); {used}")
        else:
            print(f"{word} {used}, first {places[0]}")
    print(f"{len(found)} technical-looking words no glossary defines: {len(twice)} explained in 2+ files, "
          f"{len(shown) - len(twice)} more used in {MIN_TERM_FILES}+ files; {min(len(shown), MAX_TERMS)} shown, "
          f"{len(found) - len(shown)} used in fewer files not shown")
    return 0


MAX_TERMS = 40
MIN_TERM_FILES = 3


def vocabulary_entry(name):
    """A Vale vocabulary pattern for a glossary term.

    A one-word term with both a lowercase letter and a capital after its first letter (KairOS, dueAt) is a
    fixed spelling, kept exact so Vale.Terms flags other casings. Any other term matches in any case: a
    capital first letter is table layout, an all-capitals term (PATH, DRY) is also an ordinary word, and a
    phrase (API token, Remote Control) is capitalized in headings and at the start of a sentence."""
    fixed = " " not in name and any(c.isupper() for c in name[1:]) and any(c.islower() for c in name)
    return pattern(name) if fixed else "(?i)" + pattern(name)


def pattern(words):
    """words as a Vale (Go) regular expression matching them literally; Go rejects an escaped space."""
    return re.escape(words).replace("\\ ", " ")


def squashed(words):
    """words lowercased, without spaces, hyphens or underscores: equal for two spellings of one term."""
    return re.sub(r"[\s_-]", "", words.lower())


def suggestion(names, wording):
    """The synonym (or its plural) that the rejected wording respells, else the row's first term.

    A term whose only capital is its first letter (table layout) is lowercased when the wording is."""
    term = next((n for n in names if squashed(n) == squashed(wording)), None)
    if term is None:
        term = next((n + "s" for n in names if squashed(wording) == squashed(n) + "s"), names[0])
    if wording[:1].islower() and term[:1].isupper() and not any(c.isupper() for c in term[1:]):
        term = term[0].lower() + term[1:]
    return term


def vale(root, out, skip=(), shared=GLOBAL):
    """Write Vale's Global and Project vocabularies and the Glossary substitution rule under out."""
    root = os.path.abspath(root)
    out = os.path.join(root, out)
    if not inside(root, out):
        sys.exit(f"--vale {out} is outside the repository")
    config = settings(root, skip)
    swap = {}
    lists = {"Global": [], "Project": []}
    for path, rows in glossaries(config, shared):
        layer = "Global" if path == shared else "Project"
        for _, names, _, _, rejected in rows:
            lists[layer] += [vocabulary_entry(n) for n in names]
            # A term of more than one word, written as one word, is never correct English.
            joined = [squashed(n) for n in names if re.fullmatch(r"[^\W_]+([\s_-]+[^\W_]+)+", n)]
            for wording in rejected + joined:  # the local glossary comes first, so its suggestion wins
                swap.setdefault(wording.lower(), suggestion(names, wording))
    for layer, entries in lists.items():
        folder = os.path.join(out, "config", "vocabularies", layer)
        os.makedirs(folder, exist_ok=True)
        Path(folder, "accept.txt").write_text("".join(f"{e}\n" for e in sorted(set(entries))), encoding="utf-8")
    os.makedirs(os.path.join(out, "Glossary"), exist_ok=True)
    rule = ["# Generated by doc-checks from the glossaries' terms and <!-- reject: ... --> comments; do not edit.",
            "extends: substitution", "message: \"Use '%s' instead of '%s' (glossary).\"",
            "level: error", "ignorecase: true",
            "# An accepted vocabulary word must never excuse rejected wording.", "vocab: false"]
    rule += (["swap:"] + [f"  {json.dumps(pattern(k))}: {json.dumps(v)}" for k, v in sorted(swap.items())]
             if swap else ["swap: {}"])
    Path(out, "Glossary", "Substitutions.yml").write_text("\n".join(rule) + "\n", encoding="utf-8")
    print(f"{sum(map(len, lists.values()))} vocabulary entries, {len(swap)} substitutions written to "
          f"{os.path.relpath(out, root)}")
    return 0


def main(root, skip=(), shared=GLOBAL):
    root = os.path.abspath(root)
    config = settings(root, skip)
    files = sorted(live_files(root, config["skip"]))
    texts = {f: Path(f).read_text(encoding="utf-8") for f in files}
    generated = {os.path.join(root, g) for g in config["generated"]}
    code, unmatched = code_files(root, config)
    scope = set(code)
    ids = {}
    names = {}
    findings = []
    seen = collections.defaultdict(set)
    for f, text in texts.items():
        rel = os.path.relpath(f, root)
        for link in LINK.findall(visible(text, omit_inline=True)):
            path, _, fragment = link.partition("#")
            if path == GLOBAL_URL:
                target = shared
            elif link.startswith(("http://", "https://", "mailto:")):
                continue
            else:
                target = f if not path else os.path.normpath(os.path.join(os.path.dirname(f), path))
            local = path != GLOBAL_URL
            if path and not os.path.exists(target):
                if not (local and config["lychee"]):
                    findings.append(f"LINK {rel}: {link} (missing file)")
                continue
            if not fragment or not os.path.isfile(target):
                continue
            status = fragment_status(target, fragment, texts, ids, scope)
            if status == "unstable":
                findings.append(f"UNSTABLE {rel}: {link} (heading has no <a id>)")
            # lychee accepts any #fragment on a code file, so code anchors are always checked here.
            elif status == "missing" and not (local and config["lychee"] and target.endswith(".md")):
                findings.append(f"LINK {rel}: {link} (missing anchor)")
        for target, section in references(f, text, root, config):
            if target not in names:
                names[target] = labels(Path(target).read_text(encoding="utf-8"))
            if not any(n.startswith(section.lower()) for n in names[target]):
                findings.append(f'REF {rel}: "{section}" ({os.path.relpath(target, root)} has no such section)')
        for sentence in sentences(text):
            seen[sentence].add(f)
    findings += [f'LINK {CONFIG}: code entry "{e}" (matches no code files)' for e in unmatched]
    for f in code:
        rel = os.path.relpath(f, root)
        _, (_, problems, refs) = read_code(f)
        found = [(line, f"ANCHOR {rel}:{line}: {message}") for line, message in problems]
        for line, ref in refs:  # lychee never reads comments, so these are checked in every mode
            path, _, fragment = ref.partition("#")
            target = f if not path else os.path.normpath(os.path.join(root, path))
            if not inside(root, target):
                found.append((line, f"LINK {rel}:{line}: {ref} (outside the repository)"))
            elif not os.path.exists(target):
                found.append((line, f"LINK {rel}:{line}: {ref} (missing file)"))
            elif fragment and not os.path.isfile(target):
                found.append((line, f"LINK {rel}:{line}: {ref} (fragment on a folder)"))
            elif fragment:
                status = fragment_status(target, fragment, texts, ids, scope)
                if status == "unstable":
                    found.append((line, f"UNSTABLE {rel}:{line}: {ref} (heading has no <a id>)"))
                elif status == "missing":
                    found.append((line, f"LINK {rel}:{line}: {ref} (missing anchor)"))
        findings += [message for _, message in sorted(found, key=lambda pair: pair[0])]
    for sentence, where in seen.items():
        # Generated copies of one source count as one place, so they never duplicate each other.
        if len({p if p not in generated else "generated" for p in where}) > 1:
            findings.append(f"DUP {', '.join(sorted(os.path.relpath(p, root) for p in where))}: {sentence[:100]}")
    findings += definitions(root, config, shared)
    findings = list(dict.fromkeys(findings))  # the same link twice in a file: one line
    warnings = []
    for score, (fa, la, _), (fb, lb, _), shared_words in similar(files, NEAR_SCORE)[1]:
        if accepted(fa, fb, root, config):
            continue
        warnings.append(f"NEAR (warning) {os.path.relpath(fa, root)}:{la} ~ {os.path.relpath(fb, root)}:{lb}"
                        f" {score:.2f} [{', '.join(shared_words)}]")
    for line in findings + warnings:
        print(line)
    checked = f"{len(files)} files checked" + (f", {len(code)} code files checked" if config["code"] is not None else "")
    print(f"{checked}, {len(findings)} findings, {len(warnings)} warnings")
    return 1 if findings else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--themes", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--terms", action="store_true")
    parser.add_argument("--define", metavar="TERM")
    parser.add_argument("--vale", metavar="DIR")
    parser.add_argument("--show", metavar="PATH#ID")
    parser.add_argument("--skip", action="append", default=[], metavar="NAME")
    parser.add_argument("root", nargs="?", default=".")
    options = parser.parse_args()
    if options.show:
        sys.exit(show(options.root, options.show))
    if options.define:
        sys.exit(define(options.root, options.define, options.skip))
    if options.vale:
        sys.exit(vale(options.root, options.vale, options.skip))
    if options.json and not options.themes:
        parser.error("--json works only with --themes")
    if options.terms:
        sys.exit(list_terms(options.root, options.skip))
    if options.themes:
        sys.exit(themes(options.root, options.skip, options.json))
    sys.exit(main(options.root, options.skip))
