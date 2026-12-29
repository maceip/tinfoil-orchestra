"""Reviewed shelf headlines. Only an explicit request invokes the user's voice CLI."""
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path


def first_page_id(work):
    return hashlib.sha256(work["pages"][0].encode()).hexdigest()[:16]


def rewrite(cues):
    """Use file output to avoid the clipboard. Check line mapping before applying anything."""
    if any(not cue.strip() or len(cue.splitlines()) != 1 for cue in cues):
        raise ValueError("Each headline needs one nonempty line")
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "titles.txt"
        subprocess.run(["voice", "--titles", "--out", str(out)], input="\n".join(cues),
                       text=True, timeout=600, check=True)
        parts = json.loads(out.with_suffix(".txt.json").read_text(encoding="utf-8"))
        if [p["source"] for p in parts] != cues:
            raise ValueError("voice returned a different set of inputs")
        return [p["source"] if p["problem"] else p["output"] for p in parts]


def apply_titles(works, catalog, selected=()):
    """Bind a title to a specific edition. Preserve slugs, order and source files."""
    entries = json.loads(catalog.read_text(encoding="utf-8")) if catalog.exists() else {}
    by_slug = {w["slug"]: w for w in works}
    if selected:
        missing = set(selected) - by_slug.keys()
        if missing:
            raise ValueError("Unknown work: " + ", ".join(sorted(missing)))
        for slug in selected:
            work = by_slug[slug]
            if entries.get(slug, {}).get("page") != first_page_id(work):
                entries[slug] = {"page": first_page_id(work), "cue": work["title"], "kind": "Draft"}
        titles = rewrite([entries[s]["cue"] for s in selected])
        for slug, title in zip(selected, titles, strict=True):
            entries[slug]["title"] = title
    for slug, work in by_slug.items():
        entry = entries.get(slug)
        if not entry or entry["page"] != first_page_id(work):
            continue
        title = entry.get("title", entry["cue"]).strip()
        if not title or len(title.splitlines()) != 1:
            raise ValueError("Invalid headline for " + slug)
        work["title"] = title
        work["kind"] = entry["kind"]
        count = len(work["pages"])
        work["name"] = f"{entry['kind']} · {count} page{'s' if count != 1 else ''}"
    if selected:
        # Keep proposals separate so a failed refresh never replaces reviewed headlines.
        proposals = catalog.with_suffix(".proposed.json")
        proposals.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Review headlines in {proposals}")


def typeset(page, title):
    """Set a shelf headline in the title space of the three known first-page templates.

    Only the preview is rendered from this in-memory page. Leave unknown layouts alone.
    """
    import pymupdf as pdf

    blocks = page.get_text("blocks")
    if page.rect.width == 600 and page.get_text().lstrip().startswith("TINFOIL / Research"):
        box = pdf.Rect(50, 86, 550, 164)
        paper, ink = (254/255, 254/255, 248/255), (16/255, 40/255, 59/255)
        maximum = 38
    elif page.rect.width == 612 and page.get_text().startswith("SHIPPED\n/\nSYSTEMS CASE STUDY"):
        box = pdf.Rect(70, 65, 541, 122)
        paper, ink, maximum = (1, 1, 1), (0, 0, 0), 25
    elif page.rect.width == 612 and any(b[4].startswith(("Anonymous authors", "Technical review")) for b in blocks):
        bottom = min(b[1] for b in blocks if b[4].startswith(("Anonymous authors", "Technical review")))
        # In the two-column template the abstract continues beside the title.
        right = 296 if any(b[0] > 310 and 70 < b[1] < bottom for b in blocks) else 505
        box = pdf.Rect(107, 60, right, bottom - 6)
        paper, ink, maximum = (1, 1, 1), (0, 0, 0), 24
    else:
        return
    path = Path.home() / "Library/Fonts/IBMPlexSerif-Bold.otf"
    font = pdf.Font(fontfile=str(path)) if path.exists() else pdf.Font("tibo")
    words = title.split()
    # Prefer balanced lines over leaving one word alone on the second line.
    choices = [[title]] + [[" ".join(words[:i]), " ".join(words[i:])] for i in range(1, len(words))]
    def size(lines):
        return min(maximum, box.height / (len(lines) * 1.08),
                   box.width / max(font.text_length(line, fontsize=1) for line in lines))
    lines = max(choices, key=lambda pair: (size(pair), -max(map(font.text_length, pair))))
    points = size(lines)
    if points < 10 or not all(font.has_glyph(ord(c)) for c in title):
        return
    page.draw_rect(box, color=None, fill=paper)
    page.insert_font(fontname="ShelfHeadline", fontbuffer=font.buffer)
    baseline = box.y0 + (box.height - points * (len(lines) - 1) * 1.04) / 2 + points * .30
    for line in lines:
        page.insert_text((box.x0, baseline), line, fontsize=points, fontname="ShelfHeadline", color=ink)
        baseline += points * 1.04
