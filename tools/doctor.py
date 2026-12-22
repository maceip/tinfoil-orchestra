"""Verify everything a run needs, in this interpreter, before anything expensive starts.

Usage:
  python tools/doctor.py            # full report, exit 1 if anything required is missing
  python tools/doctor.py --no-model # skip the live model call

Checks: interpreter, Python packages, LaTeX binaries, API keys, live model
reachability, research items, template files, and what each existing run can be
resumed from. Keys are read from the environment and from the repo-root .env.
"""
import argparse
import importlib.util
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

REQUIRED_MODULES = [
    ("google.genai", "google-genai"),
    ("openai", "openai"),
    ("pydantic", "pydantic"),
    ("thefuzz", "thefuzz"),
    ("json_repair", "json_repair"),
    ("tqdm", "tqdm"),
    ("tinker", "tinker"),
    ("dotenv", "python-dotenv"),
    ("fitz", "PyMuPDF"),
    ("pymupdf4llm", "pymupdf4llm"),
    ("cv2", "opencv-python"),
    ("numpy", "numpy"),
    ("matplotlib", "matplotlib"),
    ("requests", "requests"),
    ("rich", "rich"),
    ("joblib", "joblib"),
    ("jinja2", "jinja2"),
]
REQUIRED_BINARIES = ["pdflatex", "bibtex"]
ITEM_FILES = ["idea_sparse.md", "idea_dense.md", "experimental_log.md"]
TEMPLATE_FILES = ["template.tex", "guidelines.md"]


def load_env_file(path):
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


def check_model():
    """One tiny sample call proves the key, the model and the network all work."""
    try:
        import tinker

        model = os.getenv("TINKER_MODEL", "Qwen/Qwen3.5-397B-A17B:peft:262144")
        client = tinker.ServiceClient().create_sampling_client(base_model=model).result()
        tokenizer = client.get_tokenizer()
        ids = tokenizer.encode("ping")
        resp = client.sample(
            prompt=tinker.ModelInput.from_ints(ids),
            num_samples=1,
            sampling_params=tinker.SamplingParams(max_tokens=4, temperature=0.0),
        ).result()
        seq = resp.sequences[0]
        tokens = getattr(seq, "tokens", None) or list(seq.tokens_np)
        return True, "%s responded (%d tokens)" % (model, len(tokens))
    except Exception as exc:
        return False, "%s: %s" % (type(exc).__name__, str(exc)[:200])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--venue", default="iclr2025")
    ap.add_argument("--runs-root", default=os.path.join(ROOT, "runs"))
    ap.add_argument("--no-model", action="store_true")
    args = ap.parse_args()

    load_env_file(os.path.join(ROOT, ".env"))

    failures = []
    warnings = []
    lines = []

    lines.append("interpreter: %s" % sys.executable)
    lines.append("python: %s" % sys.version.split()[0])
    lines.append("repo: %s" % ROOT)
    lines.append("")

    lines.append("python packages")
    for module, package in REQUIRED_MODULES:
        if importlib.util.find_spec(module) is not None:
            lines.append("  ok      %s" % package)
        else:
            lines.append("  MISSING %s" % package)
            failures.append("pip install %s   (into %s)" % (package, sys.executable))

    lines.append("")
    lines.append("latex binaries")
    for binary in REQUIRED_BINARIES:
        path = shutil.which(binary)
        if path:
            lines.append("  ok      %s -> %s" % (binary, path))
        else:
            lines.append("  MISSING %s" % binary)
            failures.append("%s not on PATH: brew install --cask basictex "
                            "(or mactex), then open a new terminal or export "
                            "PATH=/Library/TeX/texbin:$PATH" % binary)

    lines.append("")
    lines.append("api keys")
    if os.getenv("TINKER_API_KEY"):
        lines.append("  ok      TINKER_API_KEY")
    else:
        lines.append("  MISSING TINKER_API_KEY")
        failures.append("export TINKER_API_KEY=... or put it in %s" % os.path.join(ROOT, ".env"))
    if os.getenv("TINFOIL_S2_API_KEY") or os.getenv("SEMANTIC_SCHOLAR_API_KEY"):
        lines.append("  ok      Semantic Scholar key")
    else:
        lines.append("  warn    no Semantic Scholar key: citation verification falls back "
                     "to OpenAlex, arXiv and Crossref")
        warnings.append("export TINFOIL_S2_API_KEY=... for faster, fuller citation verification")
    if os.getenv("GEMINI_API_KEY"):
        lines.append("  ok      GEMINI_API_KEY (diagram figures)")
    else:
        lines.append("  warn    no GEMINI_API_KEY: diagram figures will be skipped")
        warnings.append("export GEMINI_API_KEY=... if you want diagram figures")

    if not args.no_model and os.getenv("TINKER_API_KEY"):
        lines.append("")
        lines.append("model reachability")
        ok, detail = check_model()
        lines.append("  %s %s" % ("ok     " if ok else "FAILED ", detail))
        if not ok:
            failures.append("the Tinker model call failed: check TINKER_API_KEY, "
                            "TINKER_MODEL and network access")

    lines.append("")
    lines.append("research items (datasets/%s/papers)" % args.venue)
    papers = os.path.join(ROOT, "datasets", args.venue, "papers")
    if not os.path.isdir(papers):
        lines.append("  MISSING %s" % papers)
        failures.append("extract the items tarball into the repo root")
    else:
        items = sorted(n for n in os.listdir(papers) if os.path.isdir(os.path.join(papers, n)))
        lines.append("  %d item(s)" % len(items))
        for name in items:
            raw = os.path.join(papers, name, "raw_materials")
            missing = [f for f in ITEM_FILES if not os.path.exists(os.path.join(raw, f))]
            if missing:
                lines.append("  MISSING %s: %s" % (name, ", ".join(missing)))
                failures.append("item %s is missing %s" % (name, ", ".join(missing)))
            else:
                lines.append("  ok      %s" % name)

    template_dir = os.path.join(ROOT, "templates", args.venue)
    lines.append("")
    lines.append("template (templates/%s)" % args.venue)
    for f in TEMPLATE_FILES:
        if os.path.exists(os.path.join(template_dir, f)):
            lines.append("  ok      %s" % f)
        else:
            lines.append("  MISSING %s" % f)
            failures.append("template file %s not found in %s" % (f, template_dir))

    lines.append("")
    lines.append("existing runs (%s)" % args.runs_root)
    if not os.path.isdir(args.runs_root):
        lines.append("  none")
    else:
        for name in sorted(os.listdir(args.runs_root)):
            base = os.path.join(args.runs_root, name)
            if not os.path.isdir(base):
                continue
            if os.path.exists(os.path.join(base, "final_paper.pdf")):
                state = "done"
            elif os.path.exists(os.path.join(base, "latex_writeup", "raw_draft_paper.tex")):
                state = "resumable (draft present)"
            else:
                state = "needs a full run (no draft)"
            lines.append("  %-40s %s" % (name, state))

    print("\n".join(lines))
    print("")
    if warnings:
        print("warnings:")
        for w in warnings:
            print("  - %s" % w)
        print("")
    if failures:
        print("FAILED - fix these, then re-run this command:")
        for f in failures:
            print("  - %s" % f)
        return 1
    print("all required checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
