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
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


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

    if not _doctor():
        sys.exit("environment check failed - see the report above")

    items = find_items(args.runs_root)
    if args.items:
        wanted = [x.strip() for x in args.items.split(",") if x.strip()]
        items = [i for i in items if i in wanted]
    if not items:
        sys.exit("no item directories under %s" % args.runs_root)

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
        needs_sections = not os.path.exists(draft)
        if needs_sections:
            required = {
                "outline.json": os.path.join(base, "outline.json"),
                "template.tex": os.path.join(latex_dir, "template.tex"),
                "citation_map.json": os.path.join(base, "literature_agent_output", "citation_map.json"),
                "figures/info.json": os.path.join(latex_dir, "figures", "info.json"),
            }
            missing = [k for k, v in required.items() if not os.path.exists(v)]
            if missing:
                print("skip %s (no draft and missing %s)" % (name, ", ".join(missing)))
                results.append((name, "no-draft"))
                continue
        if args.dry_run:
            stage = "section writing + refinement" if needs_sections else "refinement"
            print("would resume %s from %s" % (name, stage))
            results.append((name, "dry-run"))
            continue

        if needs_sections:
            from methods.agents.section_writing_agent import SectionWritingAgent

            print("resume %s from section writing" % name, flush=True)
            writer = SectionWritingAgent(
                outline_path=os.path.join(base, "outline.json"),
                template_path=os.path.join(latex_dir, "template.tex"),
                idea_path=os.path.join(base, "raw_materials", "idea_sparse.md"),
                experimental_log_path=os.path.join(base, "raw_materials", "experimental_log.md"),
                citation_map_path=os.path.join(base, "literature_agent_output", "citation_map.json"),
                figures_info_path=os.path.join(latex_dir, "figures", "info.json"),
                guidelines_path=os.path.join(latex_dir, "guidelines.md"),
                model_name=args.model,
            )
            writer.run(output_path=draft)

        from methods.agents.content_refinement_agent import ContentRefinementAgent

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
