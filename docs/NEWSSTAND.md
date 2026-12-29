# Newsstand

The shelf mixes short notes, manuscripts and older drafts. Page counts refer to the PDF in the reader. A three-page lab note can have its own replication kit, while a manuscript can combine the evidence from several experiments. The research inbox in `paper_output_research/inbox/index.html` links the experiments, raw data and kits.

```sh
python tools/build_newsstand.py          # writes newsstand_site/, then open newsstand_site/index.html
```

It needs PyMuPDF, OpenCV, NumPy and Typst. It looks in `runs/` and the `paper_output_*` folders, skips working files and history, and keeps the newest build of each work. A PDF whose pages are all bound into a longer one is left out. The numbered volumes come first, followed by any unassigned papers.

The builder skips runs marked `rejected`. The shelf and reader use the reviewed headlines in `tools/newsstand/titles.json`. Each headline is keyed by the original link and a fingerprint of the first page. If the first page changes, the printed title or project name returns pending review. The builder typesets the headline on previews of known layouts. **Original PDF** always opens a byte-for-byte copy of the source.

## Illustrated volumes

Choose a volume to spread its papers across the screen. Each preview opens the individual reader at page one. **PDF** opens the untouched original. **Volume PDF** includes the cover, linked contents and all the papers. **All papers** returns to the group. **Shelf** returns to the bookcase. Links to original slugs still open the individual papers.

`tools/newsstand/volumes.json` assigns each paper slug to one subject. Order determines the contents page, which fits eight entries. Keep both title lines short. Each key has an original watercolor in `tools/newsstand/plates/` generated with the built-in image tool. The prompt set in `plates/prompts.json` pairs the shared direction with each subject. The visual reference is [Raoul Dufy’s 1927 watercolor](https://onlineonly.christies.com/s/joie-de-vivre-modern-art-riviera/raoul-dufy-1877-1953-1/90724). Rebuilding uses only local files. Typst sets the cover and contents in Bodoni 72, Baskerville and IBM Plex Sans, with Libertinus fallbacks. Inspect the two opening pages if the fonts change.

## GitHub Pages

Run `python tools/build_newsstand.py --published --out _site` to reproduce the public shelf. The Pages workflow builds on changes to the publications, builder or workflow on main. The public edition uses only the PDFs under `publications/` named by the volume catalog. Each filename is its paper slug plus `.pdf`. The build stops for a missing original or a headline that no longer matches the first page.

To add a paper, put its public PDF in that folder, update the volume and headline catalogs and verify the reader and original download. Keep working drafts in the research folders. Ordinary local builds continue to discover new work there.

## Using voice

Ordinary builds work offline. To preview new wording for specific items, use the slug from the build output or the reader URL. From the main checkout with the newsstand worktree in place, run

```sh
.venv/bin/python tools/build_newsstand.py --voice desk tatewari
```

This creates `newsstand_preview/index.html` and a separate `titles.proposed.json` beside the catalog. The regular shelf and catalog stay unchanged. For a different catalog use `--titles PATH`. The installed Prosode command needs `voice --titles --out FILE`. It sends the selected one-line cues and personal style examples to Tinker. Usage may be billed. The builder supplies no paper bodies or clipboard contents.

For a new entry the cue defaults to the extracted title. For a vague title, put a concrete, supported finding or question in the cue and use the proposal as input with `--titles`. Check the subject, units, denominator, conditions and certainty against the evidence. A question must stay a question. The voice checks can miss changes in meaning. Copy approved entries to the reviewed catalog and rebuild without `--voice`. Keep unpublished studies and proposals private. No build publishes the shelf.

## The cabinet

The wood is path-traced once in Blender Cycles and kept in `tools/newsstand/assets`. A new paper needs no Blender: each baked pose stores where every pixel falls on the page and how much light reaches it, and the builder prints the page through that. Rebuild the cabinet only to change the wood, the light or the engraved name. The steps are at the top of `tools/newsstand/bake/bake.py`.

- Wood scan: [Cherry Veneer](https://polyhaven.com/a/cherry_veneer) from Poly Haven, CC0
- Lettering: [Cabin](https://github.com/impallari/Cabin), SIL Open Font License, included beside the font

## Tests

```sh
pytest tests/test_newsstand.py
```

Builds a shelf from sample PDFs and uses every control in Chromium and WebKit.
