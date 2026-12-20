"""Run the paper pipeline over every item in the research folder.

Usage:
  python tools/run_items.py                       # every item, plotting on
  python tools/run_items.py --items tfo_scalpel,tfo_stratura
  python tools/run_items.py --no-plotting --limit 3

Environment:
  TINKER_API_KEY           required; text and multimodal calls go to Tinker
  TINKER_MODEL             text model (default Qwen/Qwen3.5-397B-A17B:peft:262144)
  TINKER_VL_MODEL          vision model for image inputs
  GEMINI_API_KEY           optional; only used for diagram figures
  TINFOIL_S2_API_KEY        optional; citation verification. SEMANTIC_SCHOLAR_API_KEY
                           is the upstream name and still works. Without either, the
                           cascade falls back to OpenAlex, arXiv and Crossref, which
                           is slower and returns fewer abstracts.
  S2_MIN_INTERVAL          seconds between Semantic Scholar calls (default 1.05).
                           Their limit is 1 request per second, cumulative across
                           endpoints, so run items sequentially.
  S2_MAX_ATTEMPTS          Semantic Scholar 429 retries (default 4)
  OPENALEX_FALLBACK        set 0 to disable the OpenAlex / arXiv / Crossref fallbacks
  OPENALEX_MAILTO          contact email for the OpenAlex polite pool
  OPENALEX_MAX_ATTEMPTS    OpenAlex 429 retries (default 3)

Items live in datasets/<venue>/papers/<paper_id>/raw_materials. An item is skipped
when its output directory already contains final_paper.pdf, so the script is safe to
re-run. Logs are written next to the output directory.
"""
import argparse
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def find_items(venue):
    base = os.path.join(ROOT, "datasets", venue, "papers")
    if not os.path.isdir(base):
        return []
    items = []
    for name in sorted(os.listdir(base)):
        raw = os.path.join(base, name, "raw_materials")
        if os.path.isdir(raw):
            items.append(name)
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--venue", default="iclr2025")
    ap.add_argument("--items", default="")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--output-root", default=os.path.join(ROOT, "runs"))
    ap.add_argument("--no-plotting", action="store_true")
    ap.add_argument("--writer-model", default=os.getenv("TINKER_MODEL", "Qwen/Qwen3.5-397B-A17B:peft:262144"))
    ap.add_argument("--image-model", default="gemini-3-pro-image")
    ap.add_argument("--cutoff", default="2024-11")
    args = ap.parse_args()

    if not os.getenv("TINKER_API_KEY"):
        sys.exit("TINKER_API_KEY is not set")
    import shutil as _shutil

    for binary in ("pdflatex", "bibtex"):
        if _shutil.which(binary) is None:
            sys.exit("%s not found on PATH. The pipeline compiles LaTeX at the end of "
                     "every item, so install a LaTeX distribution first "
                     "(macOS: brew install --cask basictex, or mactex for everything). "
                     "Without it each item burns three full attempts and produces no PDF." % binary)
    if not (os.getenv("TINFOIL_S2_API_KEY") or os.getenv("SEMANTIC_SCHOLAR_API_KEY")):
        print("warning: SEMANTIC_SCHOLAR_API_KEY is not set; citation verification will "
              "use OpenAlex, arXiv and Crossref, which is slower and returns fewer abstracts")

    items = find_items(args.venue)
    if args.items:
        wanted = [x.strip() for x in args.items.split(",") if x.strip()]
        items = [i for i in items if i in wanted]
    if args.limit:
        items = items[: args.limit]
    if not items:
        sys.exit("no items found under datasets/%s/papers" % args.venue)

    os.makedirs(args.output_root, exist_ok=True)
    template_dir = os.path.join("templates", args.venue)
    results = []
    for name in items:
        out_dir = os.path.join(args.output_root, name)
        if os.path.exists(os.path.join(out_dir, "final_paper.pdf")):
            print("skip %s (already done)" % name)
            results.append((name, "skipped"))
            continue
        cmd = [
            sys.executable, os.path.join(ROOT, "paper_writing_cli.py"),
            "--raw_materials_dir", os.path.join("datasets", args.venue, "papers", name, "raw_materials"),
            "--latex_template_dir", template_dir,
            "--output_dir", out_dir,
            "--writer_model_name", args.writer_model,
            "--reflection_model_name", args.writer_model,
            "--research_cutoff", args.cutoff,
            "--use_plotting", "false" if args.no_plotting else "true",
        ]
        if not args.no_plotting:
            cmd += ["--plotting_model_name", args.writer_model, "--image_model_name", args.image_model]
        log_path = os.path.join(args.output_root, name + ".log")
        print("run  %s -> %s" % (name, out_dir), flush=True)
        started = time.time()
        with open(log_path, "w", encoding="utf-8") as log:
            proc = subprocess.run(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        status = "ok" if proc.returncode == 0 and os.path.exists(os.path.join(out_dir, "final_paper.pdf")) else "failed"
        print("     %s in %.0fs (log %s)" % (status, time.time() - started, log_path), flush=True)
        results.append((name, status))

    print()
    for name, status in results:
        print("%-40s %s" % (name, status))


if __name__ == "__main__":
    main()
