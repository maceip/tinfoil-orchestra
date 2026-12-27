# Newsstand

A shelf of every finished PDF, in the style of Apple's old Newsstand.

```sh
python tools/build_newsstand.py          # writes newsstand_site/, then open newsstand_site/index.html
```

It needs PyMuPDF, OpenCV and NumPy. It looks in `runs/` and the `paper_output_*` folders, skips working files and history, and keeps the newest build of each work. A PDF whose pages are all bound into a longer one is left out. Newest work stands first.

Each cover is the real first page. A name is engraved on the shelf only when the cover does not show a title large enough to read, which includes papers still printed with the template's "My Title". Those take their project name.

The papers are unreleased, so the built site ignores itself in Git. Nothing here publishes it.

## The cabinet

The wood is path-traced once in Blender Cycles and kept in `tools/newsstand/assets`. A new paper needs no Blender: each baked pose stores where every pixel falls on the page and how much light reaches it, and the builder prints the page through that. Rebuild the cabinet only to change the wood, the light or the engraved name. The steps are at the top of `tools/newsstand/bake/bake.py`.

- Wood scan: [Cherry Veneer](https://polyhaven.com/a/cherry_veneer) from Poly Haven, CC0
- Lettering: [Cabin](https://github.com/impallari/Cabin), SIL Open Font License, included beside the font

## Tests

```sh
pytest tests/test_newsstand.py
```

Builds a shelf from sample PDFs and uses every control in Chromium and WebKit.
