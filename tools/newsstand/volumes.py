"""One physical shelf position per subject, with linked PDF and reader editions."""
import json
import shutil
from pathlib import Path

import pymupdf

import headlines

KIT = Path(__file__).parent
ROWS = 8


def group(works):
    catalog = json.loads((KIT / "volumes.json").read_text(encoding="utf-8"))
    remaining = {w["slug"]: w for w in works}
    shelf = []
    listed = [slug for spec in catalog.values() for slug in spec["papers"]]
    assigned = set(listed)
    if len(assigned) != len(listed):
        raise ValueError("A paper cannot be bound twice")
    for key, spec in catalog.items():
        members = [remaining.pop(s) for s in spec["papers"] if s in remaining]
        for slug, work in list(remaining.items()):
            if work.get("volume") == key and slug not in assigned:
                members.append(remaining.pop(slug))
        if not members:
            continue
        contents = []
        pages = ["Cover"] + ["Contents"] * ((len(members) + ROWS - 1) // ROWS)
        for w in members:
            contents.append({"slug": w["slug"], "title": w["title"], "kind": w.get("kind", "Draft"),
                             "page": len(pages) + 1, "length": len(w["pages"])})
            pages.extend(w["pages"])
        shelf.append({"slug": "volume-" + key, "title": " ".join(spec["title"]),
                      "size": (600, 800), "pages": pages, "members": members,
                      "book": dict(spec, contents=contents, art=key, rows=ROWS),
                      "kind": "Volume", "name": f"{len(members)} {'papers' if len(members) > 1 else 'paper'} · {len(pages)} pages"})
    # An unclassified project must remain reachable until it has an editorial home.
    return shelf + list(remaining.values())


def bind(volume, folder):
    import typst

    book = volume["book"]
    front = typst.compile(str(KIT / "volume.typ"), sys_inputs={"book": json.dumps(book)})
    with pymupdf.open(stream=front, filetype="pdf") as doc:
        if len(doc) != book["contents"][0]["page"] - 1:
            raise ValueError("Incorrect number of contents pages")
        toc = [[1, volume["title"], 1], [2, "Contents", 2]]
        for entry, member in zip(book["contents"], volume["members"], strict=True):
            shutil.copyfile(member["path"], folder / (member["slug"] + ".pdf"))
            with pymupdf.open(member["path"]) as original:
                doc.insert_pdf(original)
            if "kind" in member:
                headlines.typeset(doc[entry["page"] - 1], member["title"])
            toc.append([2, entry["title"], entry["page"]])
        for i, entry in enumerate(book["contents"]):
            sheet, row = divmod(i, ROWS)
            y = 159 + 72 * row
            doc[1 + sheet].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(41, y, 559, y + 72),
                                "page": entry["page"] - 1, "to": pymupdf.Point(0, 0)})
        doc.set_metadata({"title": volume["title"], "subject": book["subtitle"]})
        doc.set_toc(toc)
        volume["path"] = str(folder / (volume["slug"] + ".pdf"))
        doc.subset_fonts()
        doc.save(volume["path"], garbage=4, deflate=True)
