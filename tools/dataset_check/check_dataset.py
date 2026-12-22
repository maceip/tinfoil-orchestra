"""Validate (or scaffold) a research-folder item for the paper pipeline.

Usage:
  python3 check_dataset.py --init <venue> <paper_id> [--root datasets]
  python3 check_dataset.py <path-to-item-or-papers-dir> [--venue <venue>]

Rules come from the code paths and the paper; see SPEC.md in this directory.
"""
import argparse
import json
import os
import re
import sys

IDEA_SPARSE = "idea_sparse.md"
IDEA_DENSE = "idea_dense.md"
LOG = "experimental_log.md"
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".pdf")

# PaperWritingBench Table 8, mean +/- sd, (CVPR 2025, ICLR 2025)
SCOPE = {
    IDEA_SPARSE: (591.42, 52.68, 586.96, 53.81),
    IDEA_DENSE: (1082.82, 263.45, 1056.78, 165.62),
    LOG: (1529.91, 364.87, 2386.71, 1484.56),
}

URL_RE = re.compile(r"https?://", re.I)
ARXIV_RE = re.compile(r"arxiv[:.]|arXiv:\s*\d{4}\.\d{4,5}", re.I)
DOI_RE = re.compile(r"\b10\.\d{4,9}/")
FIGREF_RE = re.compile(r"\b(figure|fig\.|table)\s+\d+", re.I)
ETAL_RE = re.compile(r"\bet al\.", re.I)

SKELETON = {
    IDEA_SPARSE: "# Idea (sparse)\n\n## Problem Statement\n\n## Core Hypothesis\n\n"
                 "## Proposed Methodology (High-Level Technical Approach)\n\n## Expected Contribution\n",
    IDEA_DENSE: "# Idea (dense)\n\n## Problem Statement\n\n## Core Hypothesis\n\n"
                "## Proposed Methodology (Detailed Technical Approach)\n\n## Expected Contribution\n",
    LOG: "# Experimental Log\n\n## 1. Experimental Setup\n\n### Datasets\n\n### Evaluation Metrics\n\n"
         "### Baselines Compared\n\n### Implementation Details\n\n## 2. Raw Numeric Data\n\n"
         "## 3. Qualitative Observations\n",
}


class Report:
    def __init__(self):
        self.items = []

    def add(self, severity, where, message):
        self.items.append({"severity": severity, "where": where, "message": message})

    def count(self, severity=None):
        return len([i for i in self.items if severity is None or i["severity"] == severity])


def words(text):
    return len(text.split())


def init_item(root, venue, paper_id):
    item = os.path.join(root, venue, "papers", paper_id)
    raw = os.path.join(item, "raw_materials")
    figs = os.path.join(raw, "figures")
    os.makedirs(figs, exist_ok=True)
    for name, body in SKELETON.items():
        path = os.path.join(raw, name)
        if not os.path.exists(path):
            open(path, "w", encoding="utf-8").write(body)
    info = os.path.join(figs, "info.json")
    if not os.path.exists(info):
        json.dump([], open(info, "w", encoding="utf-8"), indent=2)
    print("created", item)
    print("fill in:")
    for name in (IDEA_SPARSE, IDEA_DENSE, LOG):
        print("  ", os.path.join("raw_materials", name))
    print("   raw_materials/figures/  (images plus info.json entries)")
    print("   %s.pdf  (only needed for batch mode and the autoraters)" % paper_id)
    return item


def check_leakage(rep, where, text):
    for label, pattern in (("URL", URL_RE), ("arXiv id", ARXIV_RE), ("DOI", DOI_RE),
                           ("explicit figure/table reference", FIGREF_RE), ("author reference", ETAL_RE)):
        for m in pattern.finditer(text):
            snippet = text[max(0, m.start() - 30):m.end() + 30].replace("\n", " ")
            rep.add("warning", where, "%s found: ...%s..." % (label, snippet.strip()))


def check_item(rep, item, venue=None):
    paper_id = os.path.basename(os.path.normpath(item))
    raw = os.path.join(item, "raw_materials")
    if not os.path.isdir(raw):
        rep.add("error", item, "raw_materials/ is missing")
        return
    for name in (IDEA_SPARSE, IDEA_DENSE, LOG):
        path = os.path.join(raw, name)
        if not os.path.isfile(path):
            rep.add("error" if name == LOG else "warning", item,
                    "%s is missing%s" % (name, "" if name == LOG else " (pass --idea_filename to use the other variant)"))
            continue
        text = open(path, encoding="utf-8").read()
        n = words(text)
        cvpr_m, cvpr_s, iclr_m, iclr_s = SCOPE[name]
        lo = min(cvpr_m - 2 * cvpr_s, iclr_m - 2 * iclr_s)
        hi = max(cvpr_m + 2 * cvpr_s, iclr_m + 2 * iclr_s)
        if n < lo or n > hi:
            rep.add("warning", name, "%d words is outside the benchmark range %d-%d" % (n, int(lo), int(hi)))
        if n < 120:
            rep.add("error", name, "%d words is too short to draft a paper from" % n)
        check_leakage(rep, name, text)

    figs = os.path.join(raw, "figures")
    images = []
    if os.path.isdir(figs):
        images = sorted(f for f in os.listdir(figs) if f.lower().endswith(IMAGE_EXT))
    else:
        rep.add("warning", item, "raw_materials/figures/ is missing; the no-plotting path needs it")
    info_path = os.path.join(figs, "info.json")
    if images and not os.path.isfile(info_path):
        rep.add("error", "figures/info.json", "images are present but info.json is missing, so the writer sees no figures")
    if os.path.isfile(info_path):
        try:
            info = json.load(open(info_path, encoding="utf-8"))
        except json.JSONDecodeError as exc:
            rep.add("error", "figures/info.json", "invalid JSON: %s" % exc)
            info = None
        if isinstance(info, list):
            names = set()
            for i, entry in enumerate(info):
                if not isinstance(entry, dict):
                    rep.add("error", "figures/info.json[%d]" % i, "entry is not an object")
                    continue
                name = str(entry.get("name", ""))
                if not name:
                    rep.add("error", "figures/info.json[%d]" % i, "missing 'name'")
                else:
                    if not name.lower().endswith(IMAGE_EXT):
                        name += ".png"
                    names.add(name)
                    if images and name not in images:
                        rep.add("error", "figures/info.json[%d]" % i, "name '%s' has no matching file in figures/" % name)
                if not str(entry.get("caption", "")).strip():
                    rep.add("warning", "figures/info.json[%d]" % i, "caption is empty")
            for img in images:
                if img not in names:
                    rep.add("warning", "figures/%s" % img, "image is not listed in info.json")
        elif info is not None:
            rep.add("error", "figures/info.json", "must be a JSON array of {name, caption} objects")

    pdf = os.path.join(item, "%s.pdf" % paper_id)
    if not os.path.isfile(pdf):
        rep.add("warning", item, "%s.pdf is missing; batch mode skips items without it and the autoraters need it" % paper_id)

    if venue:
        tdir = os.path.join("templates", venue)
        for req in ("template.tex", "guidelines.md"):
            if not os.path.isfile(os.path.join(tdir, req)):
                rep.add("error", tdir, "%s is missing from the template directory" % req)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target", nargs="?")
    ap.add_argument("--init", nargs=2, metavar=("VENUE", "PAPER_ID"))
    ap.add_argument("--root", default="datasets")
    ap.add_argument("--venue")
    args = ap.parse_args()

    if args.init:
        init_item(args.root, args.init[0], args.init[1])
        return 0
    if not args.target:
        ap.error("give a path, or --init VENUE PAPER_ID")

    rep = Report()
    target = os.path.normpath(args.target)
    venue = args.venue
    if not venue:
        parts = target.split(os.sep)
        if "papers" in parts:
            idx = parts.index("papers")
            if idx > 0:
                venue = parts[idx - 1]
    if os.path.isdir(os.path.join(target, "raw_materials")):
        check_item(rep, target, venue)
        print("checked item %s (venue %s)" % (target, venue))
    elif os.path.isdir(target):
        items = sorted(os.path.join(target, d) for d in os.listdir(target)
                       if os.path.isdir(os.path.join(target, d)))
        for item in items:
            check_item(rep, item, venue)
        print("checked %d items under %s (venue %s)" % (len(items), target, venue))
    else:
        rep.add("error", target, "path does not exist or is not a directory")
        print("checked %s (venue %s)" % (target, venue))

    for item in rep.items:
        print("%-8s %-28s %s" % (item["severity"], item["where"], item["message"]))
    print("findings: %d (%d error, %d warning)" % (rep.count(), rep.count("error"), rep.count("warning")))
    return 1 if rep.count("error") else 0


if __name__ == "__main__":
    sys.exit(main())
