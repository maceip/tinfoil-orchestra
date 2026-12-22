"""Deterministic conformance checks for a PaperOrchestra outline.json.

No model calls. Every finding carries a check id, the outline path or input file
it came from, and a short message.

Usage:
  python3 check_outline.py --outline outline.json --idea idea.md --log experimental_log.md
      [--labels entities_labeled.json] [--cutoff 2024-11] [--json]
"""
import argparse
import json
import re
import sys

PLOT_TYPES = {"plot", "diagram"}
DATA_SOURCES = {"idea.md", "experimental_log.md", "both"}
ASPECT_RATIOS = {"1:1", "1:4", "2:3", "3:2", "3:4", "4:1", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9"}
TOP_KEYS = ("plotting_plan", "intro_related_work_plan", "section_plan")
FIGURE_FIELDS = ("figure_id", "title", "plot_type", "data_source", "objective", "aspect_ratio")
NUMBER_RE = re.compile(r"\d+\.\d+|\d+\s?%")
YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")
SUB_RE = re.compile(r"^\s*(\d+)\.(\d+)\b")


def tokens(text):
    return re.sub(r"[^0-9a-z]+", " ", str(text).lower()).split()


def has_sequence(hay, needle):
    n = len(needle)
    if n == 0 or n > len(hay):
        return False
    for i in range(len(hay) - n + 1):
        if hay[i:i + n] == needle:
            return True
    return False


class Report:
    def __init__(self):
        self.items = []

    def add(self, check, severity, where, message):
        self.items.append({"check": check, "severity": severity, "where": where, "message": message})

    def ids(self):
        return sorted({i["check"] for i in self.items})

    def count(self, severity=None):
        return len([i for i in self.items if severity is None or i["severity"] == severity])


def check_top_level(rep, outline):
    if not isinstance(outline, dict):
        rep.add("C1_top_level_keys", "error", "outline", "outline is not a JSON object")
        return
    for key in TOP_KEYS:
        if key not in outline:
            rep.add("C1_top_level_keys", "error", key, "required top-level key is missing")
    extra = [k for k in outline if k not in TOP_KEYS]
    if extra:
        rep.add("C1_top_level_keys", "error", ",".join(extra), "unexpected top-level key(s)")


def check_plotting_plan(rep, outline):
    plan = outline.get("plotting_plan")
    if not isinstance(plan, list):
        rep.add("C2_plotting_plan", "error", "plotting_plan", "plotting_plan must be a list")
        return
    seen = set()
    for i, fig in enumerate(plan):
        where = "plotting_plan[%d]" % i
        if not isinstance(fig, dict):
            rep.add("C2_plotting_plan", "error", where, "entry is not an object")
            continue
        for field in FIGURE_FIELDS:
            if field not in fig:
                rep.add("C2_plotting_plan", "error", where, "missing field '%s'" % field)
        fid = str(fig.get("figure_id", ""))
        if not fid.strip():
            rep.add("C2_figure_id", "error", where, "figure_id is empty")
        else:
            if "figure" in tokens(fid):
                rep.add("C2_figure_id", "error", where, "figure_id must not contain the word 'Figure'")
            if fid in seen:
                rep.add("C2_figure_id_unique", "error", where, "duplicate figure_id '%s'" % fid)
            seen.add(fid)
        if fig.get("plot_type") not in PLOT_TYPES:
            rep.add("C2_plot_type", "error", where, "plot_type must be one of %s" % sorted(PLOT_TYPES))
        if fig.get("data_source") not in DATA_SOURCES:
            rep.add("C2_data_source", "error", where, "data_source must be one of %s" % sorted(DATA_SOURCES))
        if fig.get("aspect_ratio") not in ASPECT_RATIOS:
            rep.add("C2_aspect_ratio", "error", where, "aspect_ratio must be one of the enumerated values")
        if not str(fig.get("objective", "")).strip():
            rep.add("C2_objective", "error", where, "objective is empty")


def iter_subsections(outline):
    plan = outline.get("section_plan")
    if not isinstance(plan, list):
        return
    for si, sec in enumerate(plan):
        subs = sec.get("subsections") if isinstance(sec, dict) else None
        if not isinstance(subs, list):
            continue
        for ui, sub in enumerate(subs):
            if isinstance(sub, dict):
                yield si, ui, sec, sub


def check_section_plan(rep, outline):
    plan = outline.get("section_plan")
    if not isinstance(plan, list):
        rep.add("C3_section_plan", "error", "section_plan", "section_plan must be a list")
        return
    for si, sec in enumerate(plan):
        where = "section_plan[%d]" % si
        if not isinstance(sec, dict):
            rep.add("C3_section_plan", "error", where, "entry is not an object")
            continue
        if not str(sec.get("section_title", "")).strip():
            rep.add("C3_section_plan", "error", where, "section_title is empty")
        subs = sec.get("subsections")
        if not isinstance(subs, list) or not subs:
            rep.add("C3_section_plan", "error", where, "subsections must be a non-empty list")
    for si, ui, sec, sub in iter_subsections(outline):
        where = "section_plan[%d].subsections[%d]" % (si, ui)
        if not str(sub.get("subsection_title", "")).strip():
            rep.add("C3_subsection", "error", where, "subsection_title is empty")
        bullets = sub.get("content_bullets")
        if not isinstance(bullets, list) or not bullets:
            rep.add("C3_content_bullets", "error", where, "content_bullets must be a non-empty list")
        else:
            for b in bullets:
                if not str(b).strip():
                    rep.add("C3_content_bullets", "error", where, "content_bullets contains an empty entry")
        hints = sub.get("citation_hints")
        if not isinstance(hints, list):
            rep.add("C3_citation_hints", "error", where, "citation_hints must be a list")
        else:
            for h in hints:
                if not str(h).strip():
                    rep.add("C3_citation_hints", "error", where, "citation_hints contains an empty entry")


def check_orphans(rep, outline):
    for si, sec in enumerate(outline.get("section_plan") or []):
        if not isinstance(sec, dict):
            continue
        numbering = {}
        for ui, sub in enumerate(sec.get("subsections") or []):
            if not isinstance(sub, dict):
                continue
            m = SUB_RE.match(str(sub.get("subsection_title", "")))
            if not m:
                continue
            numbering.setdefault(int(m.group(1)), []).append(int(m.group(2)))
        for parent, children in numbering.items():
            if 1 in children and 2 not in children:
                rep.add("C4_orphan_subsection", "error", "section_plan[%d]" % si,
                        "section %d has subsection %d.1 but no %d.2" % (parent, parent, parent))
            dupes = sorted({c for c in children if children.count(c) > 1})
            if dupes:
                rep.add("C4_duplicate_numbering", "error", "section_plan[%d]" % si,
                        "duplicate subsection number(s) %s" % dupes)


def all_hints(outline):
    out = []
    for si, ui, sec, sub in iter_subsections(outline):
        for h in sub.get("citation_hints") or []:
            out.append(("section_plan[%d].subsections[%d]" % (si, ui), str(h)))
    return out


def check_citation_coverage(rep, outline, labels):
    if not labels:
        return
    hay = tokens(" ".join(h for _, h in all_hints(outline)))
    for ent in labels.get("entities", []):
        if ent.get("requires_citation", True) is False:
            continue
        names = [ent["name"]] + list(ent.get("aliases", []))
        if not any(has_sequence(hay, tokens(n)) for n in names):
            rep.add("C5_citation_coverage", "error", ent["name"],
                    "no citation hint mentions '%s' or its aliases %s (%s)"
                    % (ent["name"], ent.get("aliases", []), ent.get("category", "entity")))


def numbers_in(text):
    return {m.group(0).replace(" ", "") for m in NUMBER_RE.finditer(str(text))}


def check_numeric_grounding(rep, outline, sources):
    src = set()
    for s in sources:
        src |= numbers_in(s)
    fields = []
    for i, fig in enumerate(outline.get("plotting_plan") or []):
        if isinstance(fig, dict):
            fields.append(("plotting_plan[%d].objective" % i, fig.get("objective", "")))
    plan = outline.get("intro_related_work_plan")
    if isinstance(plan, dict):
        intro = plan.get("introduction_strategy")
        if isinstance(intro, dict):
            fields.append(("intro_related_work_plan.introduction_strategy.problem_gap_hypothesis",
                           intro.get("problem_gap_hypothesis", "")))
    for si, ui, sec, sub in iter_subsections(outline):
        for bi, b in enumerate(sub.get("content_bullets") or []):
            fields.append(("section_plan[%d].subsections[%d].content_bullets[%d]" % (si, ui, bi), b))
    for where, text in fields:
        for value in sorted(numbers_in(text)):
            if value not in src:
                rep.add("C6_numeric_grounding", "warning", where,
                        "number %s does not appear in idea.md or experimental_log.md" % value)


def check_timeline(rep, outline, cutoff):
    if not cutoff:
        return
    try:
        cutoff_year = int(str(cutoff).split("-")[0])
    except ValueError:
        return
    plan = outline.get("intro_related_work_plan")
    if not isinstance(plan, dict):
        return
    rw = plan.get("related_work_strategy")
    if not isinstance(rw, dict):
        return
    for i, sub in enumerate(rw.get("subsections") or []):
        if not isinstance(sub, dict):
            continue
        where = "intro_related_work_plan.related_work_strategy.subsections[%d]" % i
        texts = [("sota_investigation_mission", sub.get("sota_investigation_mission", ""))]
        for qi, q in enumerate(sub.get("limitation_search_queries") or []):
            texts.append(("limitation_search_queries[%d]" % qi, q))
        for field, text in texts:
            for m in YEAR_RE.finditer(str(text)):
                year = int(m.group(0))
                if year > cutoff_year:
                    rep.add("C7_timeline", "error", where + "." + field,
                            "instructs a search for %d, after the cutoff %s" % (year, cutoff))


def run_checks(outline, idea, log, labels=None, cutoff=None):
    rep = Report()
    check_top_level(rep, outline)
    check_plotting_plan(rep, outline)
    check_section_plan(rep, outline)
    check_orphans(rep, outline)
    check_citation_coverage(rep, outline, labels)
    check_numeric_grounding(rep, outline, [idea, log])
    check_timeline(rep, outline, cutoff)
    return rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outline", required=True)
    ap.add_argument("--idea", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--labels")
    ap.add_argument("--cutoff")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    outline = json.load(open(args.outline, encoding="utf-8"))
    idea = open(args.idea, encoding="utf-8").read()
    log = open(args.log, encoding="utf-8").read()
    labels = json.load(open(args.labels, encoding="utf-8")) if args.labels else None
    cutoff = args.cutoff or (labels or {}).get("cutoff")
    rep = run_checks(outline, idea, log, labels, cutoff)
    if args.json:
        print(json.dumps(rep.items, indent=2))
    else:
        for item in rep.items:
            print("%-8s %-24s %-46s %s" % (item["severity"], item["check"], item["where"], item["message"]))
        print("findings: %d (%d error, %d warning)" % (rep.count(), rep.count("error"), rep.count("warning")))
    return 1 if rep.count("error") else 0


if __name__ == "__main__":
    sys.exit(main())
