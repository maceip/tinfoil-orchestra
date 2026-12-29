"""Build an offline newsstand of illustrated volumes and individual papers.

The volume catalog groups related PDFs. Each volume opens with a typeset cover and
linked contents. Unassigned papers remain available individually. Building uses
PyMuPDF, Typst, OpenCV and NumPy.

    python tools/build_newsstand.py                   # writes newsstand_site/index.html
    python tools/build_newsstand.py --source ~/papers --out /tmp/shelf
"""
import argparse
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(HERE, "newsstand")
ASSETS = os.path.join(KIT, "assets")
sys.path.insert(0, KIT)
import headlines  # noqa: E402
import volumes  # noqa: E402
from tone import linear, tone  # noqa: E402

ROOTS = ("runs", "paper_output_review", "paper_output_checked", "paper_output_research")
# Working files, superseded editions, and copies made for the web.
SKIP = {"content_refinement_workdir", "latex_writeup", "raw_materials", "literature_agent_output",
        "history", "figures", ".venv", "node_modules"}
SPRITE = (816, 1008)
PAPER = np.array([.84, .8358, .819], np.float32)
PAGE_WIDTH = 1280
NAME_LIMIT = 26        # letters that fit on the lip under one paper, on a phone


# ---- finding the works ---------------------------------------------------------------

def main_checkout():
    """The checkout that holds the generated papers, also when run from a git worktree."""
    here = os.path.dirname(HERE)
    try:
        common = subprocess.run(["git", "-C", here, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                capture_output=True, text=True, check=True).stdout.strip()
        return os.path.dirname(common)
    except (OSError, subprocess.CalledProcessError):
        return here


def braces(text, start):
    """The balanced {...} group that opens at text[start]."""
    depth = 0
    for i in range(start, len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return text[start + 1:i]
    return ""


def tex_title(path):
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as handle:
        text = re.sub(r"(?<!\\)%.*", "", handle.read())
    at = text.find("\\title{")
    if at < 0:
        return ""
    title = braces(text, at + 6)
    title = re.sub(r"\\fontsize\s*\{[^}]*\}\s*\{[^}]*\}|\\selectfont|\\(textsc|textbf|emph|textit)\b", " ", title)
    title = re.sub(r"\\\\|\\[a-zA-Z]+|[{}~]", " ", title)
    return re.sub(r"\s+", " ", title).strip()


def pdf_title(doc):
    """The largest type on the first page, and its size as a share of the page width."""
    lines = []
    for block in doc[0].get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            spans = [x for x in line["spans"] if x["text"].strip()]
            if spans:
                lines.append((max(x["size"] for x in spans), "".join(x["text"] for x in line["spans"]).strip()))
    top = max((size for size, _ in lines), default=0)
    return re.sub(r"\s+", " ", " ".join(text for size, text in lines if size > top - .4)), top / doc[0].rect.width


def is_blank_title(title):
    """The conference template ships with the words 'My Title'; several papers never replaced them."""
    return title.lower().strip() in ("", "my title", "title")


def project_name(item):
    name = re.sub(r"^tfo_", "", item)
    m = re.fullmatch(r"arxiv_(\d{4})_(\d{4,5})", name)
    if m:
        return "arXiv %s.%s" % m.groups()
    words = name.replace("_", " ").replace("-", " ").split()
    words = [{"ai": "AI", "llm": "LLM", "esbt": "ESBT"}.get(w, w) for w in words]
    return (words[0][:1].upper() + words[0][1:] + " " + " ".join(words[1:])).strip()


def slugify(text, limit=60):
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug if len(slug) <= limit else slug[:limit + 1].rsplit("-", 1)[0]


def find_works(source, lab=None):
    """Include completed local research only. Never read a lab for a public build."""
    research = Path(source) / "paper_output_research"
    weekly = research / "inbox" / "weekly"
    roots = [Path(source) / root for root in ROOTS]
    if lab:
        for outcome in sorted((research / "antigravity").glob("*/outcome.txt")):
            if outcome.read_text().strip() == "Ready for review":
                roots.append(Path(lab) / "work" / outcome.parent.name)
    best = {}
    for root in roots:
        for folder, dirs, files in os.walk(root):
            directory = Path(folder)
            if (directory == research / "newsstand" or "rejected" in files
                    or (directory.parent == weekly and "complete" not in files)):
                dirs.clear()
                continue
            dirs[:] = sorted(d for d in dirs if d not in SKIP)
            for name in sorted(files):
                if not name.endswith(".pdf"):
                    continue
                path = os.path.join(folder, name)
                item = os.path.basename(folder) if name == "final_paper.pdf" else ""
                stem = os.path.splitext(name)[0]
                tex = (os.path.join(folder, "content_refinement_workdir", "final_refined_paper.tex") if item
                       else os.path.join(folder, stem + ".tex"))
                with pymupdf.open(path) as doc:
                    title = tex_title(tex)
                    printed, scale = pdf_title(doc)
                    if is_blank_title(title):
                        title = printed
                    pages = [page.get_text() for page in doc]
                    size = (doc[0].rect.width, doc[0].rect.height)
                if is_blank_title(re.sub(r"\s", "", title).replace("MyTitle", "").replace("MYTITLE", "")):
                    title = ""
                work = {"path": path, "item": item, "title": title or project_name(item or stem),
                        "pages": pages, "size": size, "when": os.path.getmtime(path),
                        "project": project_name(item or stem), "readable": bool(title) and scale > .05}
                if directory.is_relative_to(weekly) or (lab and directory.is_relative_to(lab)):
                    work["volume"] = "editing"
                key = item or slugify(title)
                old = best.get(key)
                if old is None or (work["when"], len(pages)) > (old["when"], len(old["pages"])):
                    best[key] = work
    works = sorted(best.values(), key=lambda w: (-w["when"], w["title"]))
    kept, titles = [], set()
    for w in works:
        # Two folders can hold builds of the same paper, and a supplement can be bound into a longer one.
        inside = any(o is not w and len(o["pages"]) > len(w["pages"]) and all(p in o["pages"] for p in w["pages"])
                     for o in works)
        if inside or slugify(w["title"]) in titles:
            continue
        titles.add(slugify(w["title"]))
        short = w["title"].split(":")[0].strip()
        w["slug"] = slugify(short)
        # Engrave a name on the shelf only when the cover does not already show one you can read.
        opening = re.split(r" (?:for|under|via|about|with|across|between|in|of) ", short)[0]
        fits = [name for name in (short, opening) if len(name) <= NAME_LIMIT]
        w["name"] = "" if w["readable"] else (fits or [w["project"]])[0]
        while w["slug"] in {k["slug"] for k in kept}:
            w["slug"] += "-b"
        kept.append(w)
    return kept


# ---- rendering -----------------------------------------------------------------------

def poses():
    out = []
    for name in sorted(os.listdir(os.path.join(ASSETS, "poses"))):
        fmt, sheets, seed = name[:-4].split("-")
        out.append({"name": name[:-4], "fmt": fmt, "sheets": int(sheets), "seed": int(seed)})
    return out


def pick_poses(works):
    """The baked paper nearest in shape and page count, taking turns so neighbours differ."""
    shapes, used = {"letter": 11 / 8.5, "press": 4 / 3}, {}
    for w in works:
        ratio = w["size"][1] / w["size"][0]
        fmt = min(shapes, key=lambda f: abs(shapes[f] - ratio))
        near = [p for p in poses() if p["fmt"] == fmt]
        gap = min(abs(p["sheets"] - len(w["pages"])) for p in near)
        w["pose"] = min((p for p in near if abs(p["sheets"] - len(w["pages"])) == gap),
                        key=lambda p: (used.get(p["name"], 0), p["seed"]))["name"]
        used[w["pose"]] = used.get(w["pose"], 0) + 1


def raster(page, width):
    z = width / page.rect.width
    px = page.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False)
    return np.frombuffer(px.samples, np.uint8).reshape(px.height, px.width, 3)


def cover(page, pose):
    """Print the page onto the baked paper: look up each pixel's place on the page, then light it."""
    with np.load(os.path.join(ASSETS, "poses", pose + ".npz")) as f:
        kind = cv2.imdecode(f["kind"], cv2.IMREAD_GRAYSCALE)
        rest = cv2.imdecode(f["rest"], cv2.IMREAD_COLOR)[..., ::-1].astype(np.float32) / 255
        size = kind.shape[::-1]
        uv = cv2.resize(f["uv"], size, interpolation=cv2.INTER_CUBIC)
        light = cv2.resize(f["light"].astype(np.float32), size, interpolation=cv2.INTER_CUBIC)
    front = kind == 4
    across = int(np.ptp(np.where(front.any(0))[0])) + 1
    ink = raster(page, across)
    h, w = ink.shape[:2]
    ink = cv2.remap(ink, (uv[..., 0] * w - .5).astype(np.float32), ((1 - uv[..., 1]) * h - .5).astype(np.float32),
                    cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
    lit = tone(linear(ink / 255.0) * PAPER * light)
    rgb = np.where(front[..., None], lit, rest)
    a = (kind > 0).astype(np.float32)
    small = cv2.resize(np.dstack([rgb * a[..., None], a]).astype(np.float32), SPRITE, interpolation=cv2.INTER_AREA)
    a = small[..., 3]
    return np.dstack([small[..., :3] / np.maximum(a, 1e-3)[..., None], a])


def write(path, rgb8, quality):
    order = [2, 1, 0, 3][:rgb8.shape[2]]
    if not cv2.imwrite(path, rgb8[..., order], [cv2.IMWRITE_WEBP_QUALITY, quality]):
        raise OSError("could not write " + path)


def render_work(job):
    path, slug, pose, out, headline, plate, title = job
    folder = os.path.join(out, "pages", slug)
    os.makedirs(folder)
    sizes = []
    with pymupdf.open(path) as doc:
        if headline:
            headlines.typeset(doc[0], headline)
        if plate:
            # Give an unassigned paper an illustrated jacket without inserting a PDF page.
            with pymupdf.open() as jacket:
                page = jacket.new_page(width=600, height=800)
                page.draw_rect(page.rect, fill=(1, .98, .92), color=None)
                page.insert_text((42, 52), "llm.express", fontname="hebo", fontsize=16)
                # MuPDF cannot read WebP directly. Give it the same pixels as a pixmap.
                rgb = cv2.cvtColor(cv2.imread(str(plate)), cv2.COLOR_BGR2RGB)
                pixmap = pymupdf.Pixmap(pymupdf.csRGB, rgb.shape[1], rgb.shape[0], rgb.tobytes(), False)
                page.insert_image(pymupdf.Rect(42, 313, 558, 726), pixmap=pixmap)
                for points in range(40, 9, -2):
                    if page.insert_textbox((42, 82, 558, 298), title, fontname="tiro", fontsize=points) >= 0:
                        break
                sprite = cover(page, pose)
        else:
            sprite = cover(doc[0], pose)
        art = (np.clip(sprite, 0, 1) * 255 + .5).astype(np.uint8)
        write(os.path.join(out, "covers", slug + ".webp"), art, 90)
        for i, page in enumerate(doc, 1):
            px = raster(page, PAGE_WIDTH)
            write(os.path.join(folder, "%02d.webp" % i), px, 82)
            sizes.append([px.shape[1], px.shape[0]])
    dest = os.path.join(out, "pdf", slug + ".pdf")
    if path != dest:
        shutil.copyfile(path, dest)
    return sizes


# ---- the page ------------------------------------------------------------------------

def item_html(w):
    e = {k: html.escape(str(v), quote=True) for k, v in w.items() if k in ("slug", "name", "title", "pose")}
    count = len(w["pages"])
    details = e["name"] if "kind" in w else f"{count} page{'s' if count != 1 else ''}"
    label = f'{e["title"]} · {details}'
    name = f'<span aria-hidden="true">{e["name"]}</span>' if w["name"] else ""
    return f"""<li style="--shade:url(assets/shade-{e['pose']}.webp)">
<a href="pdf/{e['slug']}.pdf" id="{e['slug']}" title="{label}"><img src="covers/{e['slug']}.webp" width="{SPRITE[0]}" height="{SPRITE[1]}" alt="{label}"></a>{name}</li>"""


def edition(folder):
    """Read only the published originals in catalog order. Never scan local runs in CI."""
    catalog = json.loads((Path(KIT) / "volumes.json").read_text())
    works = []
    for volume in catalog.values():
        for slug in volume["papers"]:
            if not re.fullmatch(r"[a-z0-9-]+", slug):
                raise ValueError(f"Invalid paper slug: {slug}")
            path = Path(folder) / (slug + ".pdf")
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"Missing original PDF: {slug}")
            with pymupdf.open(path) as doc:
                works.append(dict(slug=slug, title=slug, path=str(path),
                                  pages=[page.get_text() for page in doc]))
    unlisted = {p.stem for p in Path(folder).glob("*.pdf")} - {w["slug"] for w in works}
    if unlisted:
        raise ValueError("Assign new publications to a volume: " + ", ".join(sorted(unlisted)))
    return works


def illustrations(works, source, published):
    """A plate belongs to one paper. Never fall back to a volume's artwork."""
    public = Path(KIT) / "plates" / "papers"
    private = Path(source) / "paper_output_research" / "newsstand"
    pending = []
    seen = set()
    for work in works:
        slug = work["slug"]
        work.pop("plate", None)
        path = public / (slug + ".webp")
        local = private / "plates" / path.name
        if not published and local.is_file():
            path = local
        if not path.is_file() or path.is_symlink():
            pending.append(dict(slug=slug, title=work["title"], pdf=work["path"],
                                page=headlines.first_page_id(work), destination=str(path if published else local)))
            continue
        data = path.read_bytes()
        digest = hashlib.sha256(data).digest()
        if digest in seen or data[8:12] != b"WEBP" or cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) is None:
            raise ValueError("Invalid or repeated paper illustration: " + slug)
        seen.add(digest)
        work["plate"] = path
    return pending


def build(source, out, *, titles=None, voice=(), published=False, lab=None, pending_art=False):
    works = edition(source) if published else find_works(source, lab)
    if not works:
        sys.exit("No finished PDFs under %s (looked in %s)" % (source, ", ".join(ROOTS)))
    if pending_art:
        print(json.dumps(illustrations(works, source, published), indent=2))
        return []
    marker = os.path.join(out, ".newsstand")
    if os.path.isdir(out) and os.listdir(out) and not os.path.exists(marker):
        sys.exit("%s is not empty and was not made by this tool. Choose another --out." % out)
    headlines.apply_titles(works, titles or Path(KIT) / "titles.json", voice)
    if not published and not titles and not voice:
        headlines.apply_titles(works, Path(source) / "paper_output_research/newsstand/titles.json")
    if published:
        for work in works:
            if "kind" not in work:
                raise ValueError("Check the headline against the published PDF: " + work["slug"])
    missing = illustrations(works, source, published)
    if missing and published:
        raise ValueError("Missing paper artwork: " + ", ".join(item["slug"] for item in missing))
    if missing:
        print("Awaiting illustrations: " + ", ".join(item["slug"] for item in missing), file=sys.stderr)
    works = volumes.group(works)
    pick_poses(works)
    shutil.rmtree(out, ignore_errors=True)
    for name in ("covers", "pages", "pdf", "previews"):
        os.makedirs(os.path.join(out, name))
    open(marker, "w").close()
    with open(os.path.join(out, ".gitignore"), "w", encoding="utf-8") as handle:
        handle.write("*\n")          # generated files, including any local drafts
    shutil.copytree(ASSETS, os.path.join(out, "assets"), ignore=shutil.ignore_patterns("poses"))
    for work in works:
        if "book" in work:
            volumes.bind(work, Path(out) / "pdf")
    with ProcessPoolExecutor() as pool:
        jobs = [(w["path"], w["slug"], w["pose"], out, w["title"] if "kind" in w and "book" not in w else None,
                 w.get("plate"), w["title"]) for w in works]
        sizes = list(pool.map(render_work, jobs))
    data = {w["slug"]: {"title": w["title"], "pages": s} for w, s in zip(works, sizes)}
    for work in works:
        if "book" in work:
            book = work["book"]
            data[work["slug"]].update(contents=book["contents"], color=book["color"], number=book["number"])
            # Keep previews independent of the original PDF and the reader page numbers.
            with pymupdf.open(work["path"]) as doc:
                for item, member in zip(book["contents"], work["members"], strict=True):
                    dest = os.path.join(out, "previews", item["slug"] + ".webp")
                    if "plate" in member:
                        shutil.copyfile(member["plate"], dest)
                    else:
                        write(dest, raster(doc[item["page"] - 1], 340), 84)
    with open(os.path.join(KIT, "index.html"), encoding="utf-8") as handle:
        page = handle.read()
    if len(works) == 6 and all("book" in w for w in works):
        page = page.replace("<main class=\"case\">", "<main class=\"case collection\">")
    page = page.replace("<!--items-->", "\n".join(item_html(w) for w in works))
    page = page.replace("/*works*/{}", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as handle:
        handle.write(page)
    return works


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    inputs = ap.add_mutually_exclusive_group()
    inputs.add_argument("--source")
    inputs.add_argument("--published", action="store_true", help="Build just the catalog from publications/")
    ap.add_argument("--lab", type=Path, help="Local Antigravity lab with completed editorial runs")
    ap.add_argument("--pending-art", action="store_true", help="List missing illustrations as JSON without rebuilding")
    ap.add_argument("--out")
    ap.add_argument("--titles", type=Path, help="Local headline catalog (default: tools/newsstand/titles.json)")
    ap.add_argument("--voice", nargs="+", metavar="SLUG",
                    help="Ask voice to rewrite just these titles and preview the proposals")
    args = ap.parse_args()
    if args.published and args.lab:
        ap.error("Lab drafts are only available on the local shelf")
    if not args.source and not args.published and not args.lab:
        args.lab = Path.home() / "Library/Application Support/Tinfoil Research/Lab"
    default_site = "newsstand_preview" if args.voice else "newsstand_site"
    source = os.path.join(os.path.dirname(HERE), "publications") if args.published else os.path.abspath(args.source or main_checkout())
    if args.published and args.voice:
        ap.error("Review voice proposals before publishing")
    out = os.path.abspath(args.out or os.path.join(main_checkout(), default_site))
    works = build(source, out, titles=args.titles, voice=args.voice, published=args.published,
                  lab=args.lab, pending_art=args.pending_art)
    if args.pending_art:
        return
    for w in works:
        for member in w.get("members", []):
            print(f'  {member["slug"]}  {member["title"]}')
        print(f'{w["slug"]}  {len(w["pages"])} pages  {w["title"]}  {os.path.relpath(w["path"], source)}')
    print("%d works -> %s" % (len(works), os.path.join(out, "index.html")))


if __name__ == "__main__":
    main()
