"""One physical shelf position per subject, with linked PDF and reader editions."""
import json
import shutil
from pathlib import Path

import pymupdf

import headlines

KIT = Path(__file__).parent


def group(works):
    catalog = json.loads((KIT / "volumes.json").read_text(encoding="utf-8"))
    remaining = {w["slug"]: w for w in works}
    shelf = []
    assigned = set()
    for key, spec in catalog.items():
        if assigned.intersection(spec["papers"]):
            raise ValueError("A paper cannot be bound twice")
        assigned.update(spec["papers"])
        members = [remaining.pop(s) for s in spec["papers"] if s in remaining]
        if not members:
            continue
        contents = []
        pages = ["Cover", "Contents"]
        for w in members:
            contents.append({"slug": w["slug"], "title": w["title"], "kind": w.get("kind", "Draft"),
                             "page": len(pages) + 1, "length": len(w["pages"])})
            pages.extend(w["pages"])
        shelf.append({"slug": "volume-" + key, "title": " ".join(spec["title"]),
                      "size": (600, 800), "pages": pages, "members": members,
                      "book": dict(spec, contents=contents, art=key),
                      "kind": "Volume", "name": f"{len(members)} {'papers' if len(members) > 1 else 'paper'} · {len(pages)} pages"})
    # An unclassified project must remain reachable until it has an editorial home.
    return shelf + list(remaining.values())


def bind(volume, folder):
    import typst

    book = volume["book"]
    front = typst.compile(str(KIT / "volume.typ"), sys_inputs={"book": json.dumps(book)})
    with pymupdf.open(stream=front, filetype="pdf") as doc:
        if len(doc) != 2:
            raise ValueError("Expected a cover and one contents page")
        toc = [[1, volume["title"], 1], [2, "Contents", 2]]
        for entry, member in zip(book["contents"], volume["members"], strict=True):
            shutil.copyfile(member["path"], folder / (member["slug"] + ".pdf"))
            with pymupdf.open(member["path"]) as original:
                doc.insert_pdf(original)
            if "kind" in member:
                headlines.typeset(doc[entry["page"] - 1], member["title"])
            toc.append([2, entry["title"], entry["page"]])
        for i, entry in enumerate(book["contents"]):
            y = 159 + 72 * i
            doc[1].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(41, y, 559, y + 72),
                                "page": entry["page"] - 1, "to": pymupdf.Point(0, 0)})
        doc.set_metadata({"title": volume["title"], "subject": book["subtitle"]})
        doc.set_toc(toc)
        volume["path"] = str(folder / (volume["slug"] + ".pdf"))
        doc.subset_fonts()
        doc.save(volume["path"], garbage=4, deflate=True)
