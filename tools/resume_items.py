"""Finish items that already have a drafted manuscript but no final PDF.

The expensive stages - outline, literature review, plotting, section writing - write
their outputs into runs/<item>/. If a run died after those stages, for example
because pdflatex was missing, this script redoes only the last stage, content
refinement, from the existing draft.

Usage:
  python tools/resume_items.py                       # every item under runs/
  python tools/resume_items.py --items tfo_scalpel
  python tools/resume_items.py --dry-run             # show what would be resumed
"""
import argparse
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def find_items(runs_root):
    if not os.path.isdir(runs_root):
        return []
    return sorted(n for n in os.listdir(runs_root)
                  if os.path.isdir(os.path.join(runs_root, n)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs-root", default=os.path.join(ROOT, "runs"))
    ap.add_argument("--items", default="")
    ap.add_argument("--model", default=os.getenv("TINKER_MODEL", "Qwen/Qwen3.5-397B-A17B:peft:262144"))
    ap.add_argument("--max-reflections", type=int, default=3)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not os.getenv("TINKER_API_KEY"):
        sys.exit("TINKER_API_KEY is not set")
    for binary in ("pdflatex", "bibtex"):
        if shutil.which(binary) is None:
            sys.exit("%s not found on PATH. Install a LaTeX distribution first "
                     "(macOS: brew install --cask basictex, or mactex for everything)." % binary)

    items = find_items(args.runs_root)
    if args.items:
        wanted = [x.strip() for x in args.items.split(",") if x.strip()]
        items = [i for i in items if i in wanted]
    if not items:
        sys.exit("no item directories under %s" % args.runs_root)

    from methods.agents.content_refinement_agent import ContentRefinementAgent

    results = []
    for name in items:
        base = os.path.join(args.runs_root, name)
        latex_dir = os.path.join(base, "latex_writeup")
        draft = os.path.join(latex_dir, "raw_draft_paper.tex")
        final = os.path.join(base, "final_paper.pdf")

        if os.path.exists(final):
            print("skip %s (final_paper.pdf already exists)" % name)
            results.append((name, "skipped"))
            continue
        if not os.path.exists(draft):
            print("skip %s (no raw_draft_paper.tex: the run died before section writing)" % name)
            results.append((name, "no-draft"))
            continue
        if args.dry_run:
            print("would resume %s from %s" % (name, draft))
            results.append((name, "dry-run"))
            continue

        work = os.path.join(base, "content_refinement_workdir")
        if os.path.exists(work):
            shutil.rmtree(work)
        os.makedirs(work, exist_ok=True)
        shutil.copytree(latex_dir, work, dirs_exist_ok=True)

        agent = ContentRefinementAgent(
            experimental_log_path=os.path.join(base, "raw_materials", "experimental_log.md"),
            citation_map_path=os.path.join(base, "literature_agent_output", "citation_map.json"),
            guidelines_path=os.path.join(latex_dir, "guidelines.md"),
            model_name=args.model,
            max_reflections=args.max_reflections,
            work_dir=work,
        )
        print("resume %s" % name, flush=True)
        started = time.time()
        try:
            out_pdf = agent.run(texfile_path=draft)
        except Exception as exc:
            print("     failed after %.0fs: %s" % (time.time() - started, exc), flush=True)
            results.append((name, "failed"))
            continue
        if out_pdf and os.path.exists(out_pdf):
            shutil.copy(out_pdf, final)
            print("     ok in %.0fs -> %s" % (time.time() - started, final), flush=True)
            results.append((name, "ok"))
        else:
            print("     no PDF produced (agent returned %r)" % (out_pdf,), flush=True)
            results.append((name, "failed"))

    print()
    for name, status in results:
        print("%-40s %s" % (name, status))


if __name__ == "__main__":
    main()
