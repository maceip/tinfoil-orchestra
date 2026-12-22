"""Mutation test for the outline conformance checker.

Applies each single-defect mutation to the conforming fixture, runs the checker,
and reports whether the expected check fired. Also reports findings on the
untouched baseline (false positives) and the heuristic extractor's precision and
recall against the hand-labelled entity list.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from check_outline import run_checks, tokens, has_sequence
from mutations import MUTATIONS, apply
from extract_entities import extract

FIX = os.path.join(HERE, "fixtures")


def load(name):
    return json.load(open(os.path.join(FIX, name), encoding="utf-8"))


def read(name):
    return open(os.path.join(FIX, name), encoding="utf-8").read()


def main():
    baseline = load("outline_ok.json")
    labels = load("entities_labeled.json")
    idea = read("idea.md")
    log = read("experimental_log.md")
    cutoff = labels.get("cutoff")

    base_rep = run_checks(baseline, idea, log, labels, cutoff)
    print("=== baseline (conforming outline) ===")
    print("findings: %d (%d error, %d warning)" % (base_rep.count(), base_rep.count("error"), base_rep.count("warning")))
    for item in base_rep.items:
        print("   %-8s %-24s %s" % (item["severity"], item["check"], item["message"]))

    print()
    print("=== mutations ===")
    rows = []
    caught = 0
    for label, fn, desc in MUTATIONS:
        name = label.split()[0]
        mutated, expected = apply(name, baseline)
        rep = run_checks(mutated, idea, log, labels, cutoff)
        ids = rep.ids()
        hit = expected in ids
        extra = [i for i in ids if i != expected]
        caught += 1 if hit else 0
        rows.append({"mutation": label, "defect": desc, "expected": expected,
                     "caught": hit, "fired": ids, "extra": extra})
        print("%-4s %-28s expected=%-24s %s%s" % (
            name, desc[:28], expected, "CAUGHT" if hit else "MISSED",
            ("  extra=" + ",".join(extra)) if extra else ""))

    print()
    print("catch rate: %d/%d" % (caught, len(MUTATIONS)))

    print()
    print("=== heuristic entity extraction vs hand labels ===")
    found = extract(idea + "\n" + log)
    label_names = [e["name"] for e in labels["entities"]]
    matched_labels = [l for l in label_names if any(has_sequence(tokens(n), tokens(l)) for n in found)]
    matched_found = [n for n in found if any(has_sequence(tokens(n), tokens(l)) for l in label_names)]
    precision = len(matched_found) / len(found) if found else 0.0
    recall = len(matched_labels) / len(label_names) if label_names else 0.0
    print("extracted: %d  labelled: %d" % (len(found), len(label_names)))
    print("precision: %.2f  recall: %.2f" % (precision, recall))
    print("missed labels: %s" % sorted(set(label_names) - set(matched_labels)))
    print("spurious extractions: %s" % sorted(set(found) - set(matched_found)))

    out = {
        "baseline_findings": base_rep.items,
        "mutations": rows,
        "catch_rate": "%d/%d" % (caught, len(MUTATIONS)),
        "extractor": {"extracted": sorted(found), "precision": round(precision, 3),
                      "recall": round(recall, 3),
                      "missed_labels": sorted(set(label_names) - set(matched_labels)),
                      "spurious": sorted(set(found) - set(matched_found))},
    }
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    path = os.path.join(HERE, "results", "mutation_results.json")
    json.dump(out, open(path, "w", encoding="utf-8"), indent=2)
    print()
    print("wrote", os.path.relpath(path, HERE))


if __name__ == "__main__":
    main()
