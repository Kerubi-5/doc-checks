# doc-checks

One Markdown checker shared by many repositories, so each one checks its docs
the same way instead of keeping its own copy. It finds broken links and
anchors, links that break when a heading is reworded, plain-text section
references that point nowhere, sentences repeated across files, and glossary
terms defined twice. It warns about paragraphs that are nearly the same. With
`--themes` it lists paragraphs in different files that say similar things,
and `--vale` writes word lists for [Vale](https://vale.sh) from the glossaries.
A repository that checks links with [lychee](https://lychee.cli.rs) can set
`"links": "lychee"` to leave missing files and anchors to lychee; this checker
still reports the rest.
`python3 check-links.py --help` explains each finding, each setting, and how
to fix what it reports.

## Add it to a repository <a id="adopt"></a>

1. Add one step to a GitHub Actions job, after the checkout:

   ```yaml
   - uses: actions/checkout@v7
     with:
       persist-credentials: false
   - uses: Kerubi-5/doc-checks@main
   ```

2. If some folders or files shouldn't be checked (build output, frozen
   history), list them in `.check-links.json` at the repository root. The
   settings are described in `python3 check-links.py --help`:

   ```json
   {"skip": ["dist", "docs/archive"]}
   ```

   To let docs link to comments in code, and check the links code comments
   make, add `"code"` with the folders to read. A comment
   `# doc-anchor: retry-policy` in `scripts/sync.py` becomes the target of
   `[retry policy](scripts/sync.py#retry-policy)`, and
   `# doc-ref: docs/setup.md#install` is checked like a link. The syntax,
   file types and lychee notes are under "code" in `--help`.

   ```json
   {"skip": ["dist"], "code": ["scripts"]}
   ```

3. Run it locally from the repository root with a clone of this repository:

   ```bash
   python3 -I ~/Code/doc-checks/check-links.py
   ```

   A repository without GitHub Actions runs this same command in its own
   check script instead of step 1.

Fix what it finds, then remove any older link or repeated-text checks the
repository had, so only one checker remains. Keep a repository's own check
only for what this one can't read, such as wiki-style `[[links]]`.

## Global and local terms <a id="global-and-local-terms"></a>

Definitions live in two layers, and meaning only flows one way:

- **Global:** [glossary.md](glossary.md) in this repository. It holds terms
  that mean the same everywhere, written so anyone can read them. It never
  links to or names a project or client.
- **Local:** each repository's own glossary (`docs/glossary.md` or
  `glossary.md`). It holds terms that belong to that project or client, and
  links to global terms instead of repeating them:
  `[rollback](https://github.com/Kerubi-5/doc-checks/blob/main/glossary.md#rollback)`.

A repository with its own meaning for a global term adds a row whose meaning
links to the global entry, which marks the difference as deliberate. A row
that repeats a global term without that link is a DEF finding.

To look up a term from a repository, run the following from its root. It
prints the repository's own meaning first, then the global one, and never
reads another repository:

```bash
python3 -I ~/Code/doc-checks/check-links.py --define rollback
```

To find words that need a row, `--terms` lists technical-looking words, such
as acronyms, that no glossary defines yet. Words explained again in two or
more files come first: one glossary row replaces those repeats. It never fails
a check.

## Develop <a id="develop"></a>

```bash
python3 -I test_check_links.py
```

Every repository using `@main` runs the latest version, so a change here
reaches all of them at once. Run the tests before pushing.
