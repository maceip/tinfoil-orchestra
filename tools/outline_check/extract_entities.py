"""Heuristic entity extraction from idea.md + experimental_log.md.

Purpose: measure whether citation-hint coverage can be checked without a curated
label list. Deliberately simple. run_mutation_test.py reports its precision and
recall against the hand-labelled fixture.
"""
import re

CURATED = {
    "adamw": "optimizer", "adam": "optimizer", "sgd": "optimizer", "rmsprop": "optimizer",
    "sam": "architecture", "vit-b": "architecture", "vit": "architecture",
    "transformer": "architecture", "resnet": "architecture", "bert": "architecture",
    "roberta": "model", "vggish": "model", "clip": "model", "llama": "model", "gpt": "model",
    "pvt-v2": "backbone", "video-swin": "backbone", "mask2former": "backbone",
    "jaccard index": "metric", "f-score": "metric", "f1": "metric", "accuracy": "metric",
    "bleu": "metric", "rouge": "metric", "psnr": "metric", "ssim": "metric", "fid": "metric",
    "imagenet": "dataset", "cifar-10": "dataset", "mnist": "dataset", "coco": "dataset",
    "pytorch": "framework", "tensorflow": "framework",
    "binary cross-entropy": "loss", "intersection over union": "loss",
    "ref-avs": "dataset",
}
METRIC_RE = re.compile(r"\b([A-Z][A-Za-z0-9]*(?:[- ][A-Za-z0-9]+)*\s+(?:Index|Score|Accuracy|Error|Rate|Metric))\b")
DATASET_RE = re.compile(r"\b([A-Z][A-Za-z0-9]*(?:[- ][A-Za-z0-9]+)*\s+(?:Dataset|Benchmark|Bench))\b")
BASELINE_RE = re.compile(r"\b([A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*)\s+baseline\b")
BACKBONE_RE = re.compile(r"\b([A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*)\s+backbone\b")
OPTIMIZER_RE = re.compile(r"\b(AdamW|Adam|SGD|RMSProp|LAMB|Adagrad)\b")


def extract(text):
    found = {}
    low = text.lower()
    for name, category in CURATED.items():
        if re.search(r"(?<![a-z0-9])" + re.escape(name) + r"(?![a-z0-9])", low):
            found[name] = category
    for pattern, category in ((METRIC_RE, "metric"), (DATASET_RE, "dataset"),
                              (BASELINE_RE, "baseline"), (BACKBONE_RE, "backbone"),
                              (OPTIMIZER_RE, "optimizer")):
        for m in pattern.finditer(text):
            found.setdefault(m.group(1).strip().lower(), category)
    return found
