"""End to end: build a shelf from real PDF files, then use every control in a browser.

    pip install pytest playwright pymupdf opencv-python-headless numpy
    playwright install chromium webkit
    pytest tests/test_newsstand.py
"""
import functools
import http.server
import json
from pathlib import Path
import os
import re
import sys
import threading

import pytest

pytest.importorskip("cv2")
pymupdf = pytest.importorskip("pymupdf")
sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_newsstand as shelf  # noqa: E402


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def pdf(path, heading, pages, size=(612, 792), type_size=17, when=1_700_000_000):
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    for n in range(pages):
        page = doc.new_page(width=size[0], height=size[1])
        if n == 0:
            page.insert_text((60, 100), heading, fontsize=type_size)
        page.insert_text((60, 160), f"{path.parent.name}: body of page {n + 1}", fontsize=9)
    doc.save(path)
    os.utime(path, (when, when))


@pytest.fixture(scope="session")
def source(tmp_path_factory):
    root = tmp_path_factory.mktemp("papers")
    pdf(root / "runs/tfo_lantern/final_paper.pdf", "My Title", 9)
    pdf(root / "runs/tfo_harbor/final_paper.pdf", "My Title", 4)
    tex = root / "runs/tfo_harbor/content_refinement_workdir/final_refined_paper.tex"
    tex.parent.mkdir(parents=True)
    tex.write_text(r"\title{Harbor: Moving \emph{Boats} Safely}")
    pdf(root / "paper_output_checked/tfo_harbor/final_paper.pdf", "My Title", 5, when=1_700_000_900)
    tex = root / "paper_output_checked/tfo_harbor/content_refinement_workdir/final_refined_paper.tex"
    tex.parent.mkdir(parents=True)
    tex.write_text(r"\title{Harbor: Moving Boats Safely}")
    pdf(root / "runs/tfo_harbor/content_refinement_workdir/draft.pdf", "Working draft", 2)
    pdf(root / "paper_output_research/note.pdf", "A short note", 1, (600, 800), 38, when=1_700_001_000)
    return root


@pytest.fixture(scope="session")
def site(source, tmp_path_factory):
    out = tmp_path_factory.mktemp("site") / "shelf"
    works = shelf.build(str(source), str(out))
    handler = functools.partial(Quiet, directory=str(out))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield {"url": f"http://127.0.0.1:{server.server_port}/", "works": works, "out": out}
    server.shutdown()


@pytest.fixture(params=["chromium", "webkit"])
def engine(request):
    with sync_api.sync_playwright() as p:
        # NEWSSTAND_WEBKIT / NEWSSTAND_CHROMIUM point at a browser that is already installed.
        browser = getattr(p, request.param).launch(executable_path=os.getenv("NEWSSTAND_" + request.param.upper()))
        yield browser
        browser.close()


@pytest.fixture
def page(engine, site):
    page = engine.new_page(viewport={"width": 1280, "height": 800})
    page.set_default_timeout(8000)
    page.problems = []
    page.on("pageerror", lambda e: page.problems.append(str(e)))
    page.on("console", lambda m: page.problems.append(m.text) if m.type == "error" else None)
    page.on("response", lambda r: page.problems.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    page.goto(site["url"])
    yield page
    assert page.problems == []


def test_finder_keeps_newest_build_and_real_names(site):
    works = {w["slug"]: w for w in site["works"]}
    assert list(works) == ["a-short-note", "harbor", "lantern"]          # newest first, no working drafts
    assert works["harbor"]["title"] == "Harbor: Moving Boats Safely"
    assert len(works["harbor"]["pages"]) == 5                             # the later build, not the run
    assert works["lantern"]["name"] == "Lantern"                          # the cover says only "My Title"
    assert works["a-short-note"]["name"] == ""                            # its cover already says it


def test_refuses_to_overwrite_a_folder_it_did_not_make(source, tmp_path):
    (tmp_path / "keep.txt").write_text("mine")
    with pytest.raises(SystemExit):
        shelf.build(str(source), str(tmp_path))
    assert (tmp_path / "keep.txt").read_text() == "mine"


def test_shelf_shows_every_work(page, site):
    links = page.locator(".shelves a")
    expect(links).to_have_count(len(site["works"]))
    assert page.evaluate("[...document.images].every(i => i.complete && i.naturalWidth > 0)")
    expect(page.locator(".shelves span")).to_have_text(["Harbor", "Lantern"])


def test_open_turn_pages_and_close(page):
    page.locator("#harbor").click()
    reader, where = page.locator("#reader"), page.locator("#where")
    expect(reader).to_be_visible()
    expect(page.locator("#reader-title")).to_have_text("Harbor: Moving Boats Safely")
    expect(where).to_have_text("1 of 5")
    expect(page.locator("#prev")).to_be_disabled()
    assert page.url.endswith("#harbor")

    page.locator("#next").click()
    expect(where).to_have_text("2 of 5")
    page.keyboard.press("ArrowRight")
    expect(where).to_have_text("3 of 5")
    page.keyboard.press("End")
    expect(where).to_have_text("5 of 5")
    expect(page.locator("#next")).to_be_disabled()
    page.locator("#prev").click()
    expect(where).to_have_text("4 of 5")
    # The page the counter names comes to rest in the middle of the screen, and it has loaded.
    page.wait_for_function("""() => {
      const r = document.querySelector('#pages').children[3].getBoundingClientRect();
      return Math.abs(r.left + r.width / 2 - innerWidth / 2) < 2 && document.querySelector('#pages').children[3].naturalWidth > 0;
    }""")
    page.keyboard.press("Home")
    expect(where).to_have_text("1 of 5")

    page.locator("#close").click()
    expect(reader).to_be_hidden()
    assert "#" not in page.url
    expect(page.locator("#harbor")).to_be_focused()
    expect(page.locator("li.out")).to_have_count(0)


def test_scrolling_updates_the_page_number(page):
    page.locator("#lantern").click()
    page.wait_for_timeout(600)
    page.evaluate("() => { const p = document.querySelector('#pages'); p.scrollTo(p.children[4].offsetLeft - (p.clientWidth - p.children[4].offsetWidth) / 2, 0); }")
    expect(page.locator("#where")).to_have_text("5 of 9")


@pytest.mark.parametrize("way", ["escape", "back", "backdrop"])
def test_other_ways_to_close(page, way):
    page.locator("#lantern").click()
    expect(page.locator("#reader")).to_be_visible()
    page.wait_for_timeout(600)
    if way == "escape":
        page.keyboard.press("Escape")
    elif way == "back":
        page.go_back()
    else:
        page.mouse.click(30, 400)
    expect(page.locator("#reader")).to_be_hidden()
    assert "#" not in page.url


def test_closing_mid_flight_leaves_a_working_shelf(page):
    page.locator("#lantern").click()
    page.keyboard.press("Escape")
    expect(page.locator("#reader")).to_be_hidden()
    expect(page.locator(".fly")).to_have_count(0)
    page.locator("#harbor").click()
    expect(page.locator("#reader-title")).to_have_text("Harbor: Moving Boats Safely")
    expect(page.locator("#pages img")).to_have_count(5)
    page.wait_for_timeout(600)
    assert page.evaluate("getComputedStyle(document.querySelector('#pages').firstChild).visibility") == "visible"


def test_paper_in_flight_already_shows_its_page(page):
    page.evaluate("""() => {
      const animate = Element.prototype.animate;
      window.flown = [];
      Element.prototype.animate = function (...a) { flown.push(this.complete && this.naturalWidth > 0); return animate.apply(this, a); };
    }""")
    page.locator("#lantern").click()
    page.wait_for_function("flown.length === 1")
    page.wait_for_function("getComputedStyle(document.querySelector('#pages').firstChild).visibility === 'visible'")
    page.locator("#close").click()
    expect(page.locator("#reader")).to_be_hidden()
    assert page.evaluate("flown") == [True, True]


def test_single_page_work_has_nothing_to_turn(page):
    page.locator("#a-short-note").click()
    expect(page.locator("#where")).to_have_text("1 of 1")
    expect(page.locator("#prev")).to_be_disabled()
    expect(page.locator("#next")).to_be_disabled()


def test_open_pdf_serves_the_original_file(page, site):
    page.locator("#harbor").click()
    href = page.locator("#pdf").get_attribute("href")
    work = next(w for w in site["works"] if w["slug"] == "harbor")
    with open(work["path"], "rb") as handle:
        assert page.request.get(site["url"] + href).body() == handle.read()


def test_link_opens_paper_and_unknown_link_does_not(page, site):
    page.goto(site["url"] + "#lantern")
    page.reload()
    expect(page.locator("#reader-title")).to_have_text("Lantern")
    page.locator("#close").click()
    expect(page.locator("#reader")).to_be_hidden()
    page.goto(site["url"] + "#nothing-here")
    page.reload()
    expect(page.locator("#reader")).to_be_hidden()


def test_works_from_the_keyboard(page):
    # Safari on a Mac moves between links with Option+Tab.
    page.keyboard.press("Alt+Tab" if page.context.browser.browser_type.name == "webkit" else "Tab")
    expect(page.locator("#a-short-note")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#reader")).to_be_visible()


@pytest.mark.parametrize("width,height", [(320, 640), (390, 844), (768, 1024), (1440, 900), (2560, 1300)])
def test_fits_every_screen(page, width, height):
    page.set_viewport_size({"width": width, "height": height})
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    # Papers stand on the lip: the wall image and the grid must agree on the height of a bay.
    row, wall = page.evaluate("""() => {
      const s = document.querySelector('.shelves');
      return [s.children[0].getBoundingClientRect().height, parseFloat(getComputedStyle(s).backgroundSize.split(' ')[1])];
    }""")
    assert abs(wall / 5 - row) < .05
    page.locator("#harbor").click()
    page.wait_for_timeout(600)
    left, name, right = (page.locator(s).bounding_box() for s in ("#close", "#reader-title", "#pdf"))
    assert left["x"] >= 0 and right["x"] + right["width"] <= width
    assert name["x"] >= 0 and name["x"] + name["width"] <= width
    if width <= 560:
        assert left["x"] + left["width"] <= right["x"]
        assert name["y"] >= max(b["y"] + b["height"] for b in (left, right))
    else:
        assert left["x"] + left["width"] <= name["x"] and name["x"] + name["width"] <= right["x"]
    box = page.locator("#pages img").first.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= width
    assert box["y"] >= 0 and box["y"] + box["height"] <= height


def test_reduced_motion_opens_at_once(engine, site):
    page = engine.new_context(reduced_motion="reduce").new_page()
    page.goto(site["url"])
    page.locator("#harbor").click()
    assert page.locator(".fly").count() == 0
    expect(page.locator("#pages img").first).to_be_visible()


def test_page_has_no_template_leftovers(site):
    text = (site["out"] / "index.html").read_text()
    assert "<!--items-->" not in text and "/*works*/" not in text
    assert not re.search(r"https?://(?!www\.w3\.org)", text)      # nothing loads from another server


def test_voice_proposals_are_separate_and_do_not_read_the_clipboard(source, tmp_path, monkeypatch):
    works = shelf.find_works(source)
    catalog = tmp_path / "titles.json"
    catalog.write_text("{}")

    def voice(args, *, input, **kwargs):
        assert args[:3] == ["voice", "--titles", "--out"]
        assert input == "Harbor: Moving Boats Safely\nLantern"
        Path(args[-1] + ".json").write_text(json.dumps([
            {"source": "Harbor: Moving Boats Safely", "output": "Can we move the boats safely?", "problem": None},
            {"source": "Lantern", "output": "A new claim", "problem": "new fact"},
        ]))

    monkeypatch.setattr(shelf.subprocess, "run", voice)
    shelf.headlines.apply_titles(works, catalog, ["harbor", "lantern"])
    assert catalog.read_text() == "{}"
    assert works[1]["slug"] == "harbor"
    assert works[1]["title"] == "Can we move the boats safely?"
    assert works[1]["name"] == "Draft · 5 pages"
    assert works[2]["title"] == "Lantern"
    # An offline build can reuse reviewed titles, except after the source changes.
    proposals = catalog.with_suffix(".proposed.json")
    works = shelf.find_works(source)
    works[2]["pages"][0] += "Revised version"
    shelf.headlines.apply_titles(works, proposals)
    assert works[1]["title"] == "Can we move the boats safely?"
    assert "kind" not in works[2]


def test_voice_rejects_misaligned_results(source, tmp_path, monkeypatch):
    def wrong_order(args, **kwargs):
        Path(args[-1] + ".json").write_text('[{"source":"Another paper"}]')

    monkeypatch.setattr(shelf.subprocess, "run", wrong_order)
    with pytest.raises(ValueError, match="different set"):
        shelf.headlines.apply_titles(shelf.find_works(source), tmp_path / "titles.json", ["harbor"])
    assert not list(tmp_path.iterdir())


def test_rejected_run_is_skipped(tmp_path):
    folder = tmp_path / "paper_output_research/inbox/weekly/bad"
    pdf(folder / "academic/draft.pdf", "Rejected", 1)
    (folder / "rejected").touch()
    assert shelf.find_works(tmp_path) == []


def test_preview_title_leaves_the_document_body_and_original_alone(tmp_path):
    path = tmp_path / "note.pdf"
    pdf(path, "TINFOIL / Research", 1, (600, 800))
    original = path.read_bytes()
    with pymupdf.open(path) as doc:
        page = doc[0]
        body = pymupdf.Rect(0, 165, 600, 800)
        before = page.get_pixmap(clip=body).samples
        shelf.headlines.typeset(page, "How long did we wait?")
        assert "How long did we wait?" in " ".join(page.get_text().split())
        assert before == page.get_pixmap(clip=body).samples
    assert path.read_bytes() == original


@pytest.fixture(scope="session")
def bound(tmp_path_factory):
    root = tmp_path_factory.mktemp("bound")
    for slug, pages in [("desk", 2), ("home_ai_lab", 3)]:
        pdf(root / "runs" / ("tfo_" + slug) / "final_paper.pdf", "My Title", pages)
    out = root / "shelf"
    works = shelf.build(str(root), str(out))
    assert len(works) == 1
    return root, out, works[0]


def test_volume_with_contents_and_untouched_originals(bound):
    root, out, volume = bound
    assert volume["slug"] == "volume-agents"
    with pymupdf.open(out / "pdf/volume-agents.pdf") as doc:
        assert len(doc) == 7
        assert doc[0].get_images() and "Picking Up" in doc[0].get_text()
        assert [link["page"] for link in doc[1].get_links()] == [2, 4]
        assert [row[2] for row in doc.get_toc()] == [1, 2, 3, 5]
        assert "tfo_desk" in doc[2].get_text()
        assert "tfo_home_ai_lab" in doc[4].get_text()
    for member in volume["members"]:
        assert (out / "pdf" / (member["slug"] + ".pdf")).read_bytes() == Path(member["path"]).read_bytes()


@pytest.mark.parametrize("width", [320, 1366])
def test_reader_jumps_to_selected_paper_and_preserves_its_link(bound, engine, width):
    _, out, volume = bound
    page = engine.new_page(viewport={"width": width, "height": 800}, reduced_motion="reduce")
    page.set_default_timeout(5000)
    page.goto((out / "index.html").as_uri())
    expect(page.locator(".shelves a")).to_have_count(1)
    page.locator("#volume-agents").click()
    expect(page.locator("#volume")).to_be_visible()
    expect(page.locator("#reader")).to_be_hidden()
    expect(page.locator("#volume-pdf")).to_have_attribute("href", "pdf/volume-agents.pdf")
    expect(page.locator("#papers .read")).to_have_count(2)
    assert page.locator("#volume").evaluate("v => v.scrollWidth === v.clientWidth")
    assert page.locator("#volume").evaluate("v => !v.getAnimations({subtree:true}).length")
    for link, member in zip(page.locator(".download").all(), volume["members"], strict=True):
        expect(link).to_have_attribute("href", "pdf/" + member["slug"] + ".pdf")
        assert (out / link.get_attribute("href")).read_bytes() == Path(member["path"]).read_bytes()
    page.locator(".read").last.click()
    expect(page.locator("#where")).to_have_text("1 of 3")
    expect(page.locator("#pages img").first).to_have_attribute("src", "pages/volume-agents/05.webp")
    expect(page.locator("#pdf")).to_have_attribute("href", "pdf/home-ai-lab.pdf")
    page.keyboard.press("End")
    expect(page.locator("#where")).to_have_text("3 of 3")
    expect(page.locator("#next")).to_be_disabled()
    assert page.url.endswith("#home-ai-lab")
    page.reload()
    expect(page.locator("#reader-title")).to_have_text("Home AI lab")
    expect(page.locator("#where")).to_have_text("1 of 3")
    page.locator("#close").click()
    expect(page.locator("#reader")).to_be_hidden()
    expect(page.locator(".read").last).to_be_focused()
    page.locator("#shelf").click()
    expect(page.locator("#volume")).to_be_hidden()


def test_volume_spreads_and_restores_papers(bound, engine):
    _, out, _ = bound
    page = engine.new_page(viewport={"width": 1280, "height": 720})
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((out / "index.html").as_uri())
    page.locator("#volume-agents").click()
    page.wait_for_function("document.querySelector('.read img').getAnimations().length > 0")
    first = page.locator(".read img").first
    start = first.bounding_box()
    page.wait_for_function("!document.querySelector('#volume').getAnimations({subtree:true}).length")
    end = first.bounding_box()
    assert abs(start["x"]-end["x"]) + abs(start["y"]-end["y"]) > 5
    assert page.locator("#papers").evaluate("g => [...g.querySelectorAll('img')].every(i => i.naturalWidth)")
    page.locator(".read").first.click()
    expect(page.locator("#where")).to_have_text("1 of 2")
    page.go_back()
    expect(page.locator("#reader")).to_be_hidden()
    expect(page.locator("#volume")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#volume")).to_be_hidden()
    expect(page.locator("#volume-agents")).to_be_focused()
    page.locator("#volume-agents").click()
    page.keyboard.press("Escape")
    expect(page.locator("#volume")).to_be_hidden()
    assert not errors


def test_public_edition_uses_reviewed_originals_only(tmp_path):
    originals = Path(ROOT) / "publications"
    incoming = tmp_path / "input"
    incoming.mkdir()
    for path in originals.glob("*.pdf"):
        (incoming / path.name).write_bytes(path.read_bytes())
    pdf(incoming / "unlisted.pdf", "Unlisted", 1)
    with pytest.raises(ValueError, match="Assign.*unlisted"):
        shelf.edition(incoming)
    (incoming / "unlisted.pdf").unlink()
    works = shelf.edition(incoming)
    assert {w["slug"] for w in works} == {p.stem for p in originals.glob("*.pdf")}
    shelf.headlines.apply_titles(works, Path(shelf.KIT) / "titles.json")
    assert all("kind" in work for work in works)
    assert not shelf.illustrations(works, incoming, True)
    for work in works:
        plate = shelf.cv2.imread(str(work["plate"]))
        assert plate is not None and plate.shape[1] >= 600
    catalog = json.loads((Path(shelf.KIT) / "volumes.json").read_text())
    assert [len(v["members"]) for v in shelf.volumes.group(works)] == [
        len(spec["papers"]) for spec in catalog.values()]
    pdf(incoming / "desk.pdf", "Unexpected revision", 1)
    with pytest.raises(ValueError, match="headline.*desk"):
        shelf.build(str(incoming), str(tmp_path / "output"), published=True)
    (incoming / "desk.pdf").unlink()
    with pytest.raises(ValueError, match="Missing original PDF: desk"):
        shelf.edition(incoming)


def test_new_research_and_art_queue(tmp_path):
    base = tmp_path / "paper_output_research"
    lab = tmp_path / "lab"
    pdf(base / "newsstand/Covers.pdf", "Old cover proof", 1)
    weekly = base / "inbox/weekly/2026-12-28"
    pdf(weekly / "article.pdf", "New brief", 1)
    pdf(lab / "work/today/editorial.pdf", "New experiment", 2)
    assert shelf.find_works(tmp_path, lab) == []
    (weekly / "complete").touch()
    outcome = base / "antigravity/today/outcome.txt"
    outcome.parent.mkdir(parents=True)
    outcome.write_text("Ready for review\n")
    assert len(shelf.find_works(tmp_path)) == 1
    works = shelf.find_works(tmp_path, lab)
    assert len(works) == 2
    assert len(shelf.volumes.group(works)[0]["members"]) == 2
    queue = shelf.illustrations(works, tmp_path, False)
    assert {item["slug"] for item in queue} == {"new-brief", "new-experiment"}
    for i, item in enumerate(queue):
        path = Path(item["destination"])
        path.parent.mkdir(parents=True, exist_ok=True)
        assert shelf.cv2.imwrite(str(path), shelf.np.full((80, 100, 3), 100 * i, dtype="uint8"))
    assert not shelf.illustrations(works, tmp_path, False)
    assert len(shelf.illustrations(works, tmp_path, True)) == 2
    one, two = (Path(item["destination"]) for item in queue)
    two.write_bytes(one.read_bytes())
    with pytest.raises(ValueError, match="repeated"):
        shelf.illustrations(works, tmp_path, False)


def test_multiple_contents_pages_and_imprint(tmp_path):
    weekly = tmp_path / "paper_output_research/inbox/weekly/done"
    for i in range(11):
        pdf(weekly / f"{i}.pdf", f"Timer experiment {i}", 1)
    (weekly / "complete").touch()
    volume, = shelf.volumes.group(shelf.find_works(tmp_path))
    shelf.volumes.bind(volume, tmp_path)
    with pymupdf.open(volume["path"]) as doc:
        assert len(doc) == 14
        assert all("llm.express" in doc[i].get_text() for i in range(3))
        assert [len(doc[i].get_links()) for i in (1, 2)] == [8, 3]
        links = [link for i in (1, 2) for link in doc[i].get_links()]
        for link, entry in zip(links, volume["book"]["contents"], strict=True):
            assert entry["page"] == link["page"] + 1
            assert entry["title"] in doc[link["page"]].get_text()


def test_standalone_art_changes_only_the_jacket(tmp_path):
    original = tmp_path / "runs/demo/final_paper.pdf"
    pdf(original, "Another study", 2)
    out = tmp_path / "shelf"
    work, = shelf.build(str(tmp_path), str(out))
    jacket = out / "covers/another-study.webp"
    before = jacket.read_bytes()
    item, = shelf.illustrations([work], tmp_path, False)
    path = Path(item["destination"])
    path.parent.mkdir(parents=True)
    path.write_bytes((Path(shelf.KIT) / "plates/papers/desk.webp").read_bytes())
    shelf.build(str(tmp_path), str(out))
    assert before != jacket.read_bytes()
    assert (out / "pdf/another-study.pdf").read_bytes() == original.read_bytes()
