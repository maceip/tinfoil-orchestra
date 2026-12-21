"""Run the paper pipeline over every item in the research folder.

Usage:
  python tools/run_items.py                       # every item, plotting on
  python tools/run_items.py --items tfo_scalpel,tfo_stratura
  python tools/run_items.py --no-plotting --limit 3

Environment: see docs/RUNNING.md. Keys are read from the environment and from the
repo-root .env. Both this script and tools/resume_items.py run tools/doctor.py
first and refuse to start unless every required check passes.
"""
import argparse
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_env_file(path):
    """Load KEY=VALUE lines from a .env file without depending on python-dotenv."""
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


_load_env_file(os.path.join(ROOT, ".env"))


def _doctor():
    """Run the environment doctor in this interpreter; True when everything passes."""
    proc = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "doctor.py")])
    return proc.returncode == 0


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
    ap.add_argument("--dry-run", action="store_true",
                    help="list what would run and exit without running anything")
    ap.add_argument("--writer-model", default=os.getenv("TINKER_MODEL", "Qwen/Qwen3.5-397B-A17B:peft:262144"))
    ap.add_argument("--image-model", default="gemini-3-pro-image")
    ap.add_argument("--cutoff", default="2024-11")
    args = ap.parse_args()

    if not _doctor():
        sys.exit("environment check failed - see the report above")

    items = find_items(args.venue)
    if args.items:
        wanted = [x.strip() for x in args.items.split(",") if x.strip()]
        items = [i for i in items if i in wanted]
    if args.limit:
        items = items[: args.limit]
    if not items:
        sys.exit("no items found under datasets/%s/papers" % args.venue)

    if args.dry_run:
        print("dry run - nothing will be executed")
        for name in items:
            out_dir = os.path.join(args.output_root, name)
            done = os.path.exists(os.path.join(out_dir, "final_paper.pdf"))
            print("%-40s %s" % (name, "skip (final_paper.pdf exists)" if done else "would run"))
        return 0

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
        child_env = dict(os.environ)
        child_env.setdefault("IMAGE_BACKEND", "h3")
        # The Semantic Scholar throttle already spaces calls; long retry ladders
        # mostly add sleeps on titles that simply do not match.
        child_env.setdefault("S2_MAX_ATTEMPTS", "2")
        child_env.setdefault("OPENALEX_MAX_ATTEMPTS", "2")
        with open(log_path, "w", encoding="utf-8") as log:
            proc = subprocess.run(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env=child_env)
        status = "ok" if proc.returncode == 0 and os.path.exists(os.path.join(out_dir, "final_paper.pdf")) else "failed"
        print("     %s in %.0fs (log %s)" % (status, time.time() - started, log_path), flush=True)
        results.append((name, status))

    print()
    for name, status in results:
        print("%-40s %s" % (name, status))


if __name__ == "__main__":
    main()
