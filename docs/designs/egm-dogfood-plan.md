# EGM Dogfood Plan for tinfoil-orchestra

Status: draft for review. No product code changes in Phases 0-1.

## Background

tinfoil-orchestra (PaperOrchestra) is a multi-agent pipeline that turns an idea plus an
experimental log into a submission-ready LaTeX paper. Its own shape already mirrors the
Elephant-Goldfish Model: an elephant side that drafts from context (idea + log -> outline ->
literature -> sections -> figures) and a goldfish side that reviews (a 3-reviewer ensemble
plus an area-chair meta-review), followed by a resolve step (content refinement, up to 3
reflections).

What the repository does *not* have is that discipline applied to itself. There are no
design documents, no review records, no acceptance criteria for changes, and no drift
detection. The 8 `EGM.md` contracts generated on 2026-12-06 are the first artifacts of
that kind.

This plan makes EGM the development loop for the repository, run unattended.

## Decision

- **Scope:** dogfood EGM on this repository. Phases 0-1 change no product code.
- **Gates:** unattended only. No interactive questions. Every gate decision is made by a
  written policy and appended to an audit log.
- **First work item:** the outline spec gate - a fresh-context review of `outline.json`
  before the expensive stages run. It is designed through the EGM loop in Phase 1;
  implementation is Phase 2 and only on explicit approval.

Why this and not embedding EGM in the product first: the product already has a review loop,
so the marginal value is in the repo's own change discipline. The repo also has no test
suite and no CI, which makes design documents, contracts and drift reports the cheapest
quality lever available.

## The loop, unattended

| Stage | Skill | Artifact written | Unattended behaviour |
| --- | --- | --- | --- |
| Ideation | egm-brainstorm | `docs/designs/<feature>.md` (concepts brief) | No clarifying questions. Record assumptions under "Open questions". If an unknown blocks the design, write `BLOCKED` at the top and stop. |
| Design | egm-draft | `docs/designs/<feature>.design.md` | Consensus gates are answered by policy, not by a human. The elephant states its recommended option and the reason, then continues. |
| Review | egm-review | `docs/designs/<feature>.review/<persona>.md` | All five phases run. Fresh-context subagents only. No stage skipping. |
| Audit loop | egm-review-loop | `docs/designs/<feature>.findings.json` | Flat deficiency list, each item with a citation, severity and a PROPOSE FIX where applicable. |
| Resolve | egm-resolve | `docs/designs/<feature>.decisions.json` | Apply, reject or defer per policy. Every decision carries a rationale. |
| Drift | egm-drift-report | `docs/designs/drift/<date>-drift.md` | Compares design docs and the 8 `EGM.md` contracts against the code. |
| Contracts | egm-bootstrap | `EGM.md` per directory | Re-run when the directory tree changes. |
| Small changes | egm-lite | short note in `docs/designs/lite-log.md` | Used for bug fixes and single-file tweaks; full design loop not required. |

Subagent cap stays at 5 concurrent, per EGM. Review iteration cap: 2 rounds, then defer
remaining findings to the log.

## Unattended policy (Phase 0 deliverable)

Written to `docs/designs/egm-policy.md`. The loop reads it before every gate.

| Finding class | Default action |
| --- | --- |
| Factual error, wrong file path, wrong symbol name | Apply fix |
| Missing coverage (code or contract not documented) | Apply fix |
| Internal contradiction inside one document | Apply fix |
| Broken relative link, stale citation | Apply fix |
| New product scope, new dependency, new prompt behaviour | Reject and log |
| Anything touching credentials, billing or `.env` handling | Reject and log, mark NEEDS HUMAN |
| Change to the batch retry loop (`write_single_paper`, 3 tries) | Reject and log, mark NEEDS HUMAN |
| Contradiction with an approved design document | Block; do not proceed |
| Reviewer asks for a decision the policy does not cover | Defer; mark NEEDS HUMAN |

Every decision is appended to `docs/designs/<feature>.decisions.json` with: finding id,
reviewer persona, stage, action, rationale, timestamp, artifact path. NEEDS HUMAN items are
also summarised at the top of the next drift report so they cannot be forgotten.

## Phase 0 - working agreement (no product change)

1. Create `docs/designs/` with `SITEMAP.md`, `egm-policy.md` and `drift/`.
2. Run `egm-drift-report` once against the repository and the 8 existing `EGM.md`
   contracts. This is the baseline and also closes the drift review that was offered after
   the contracts were generated.
3. Dry-run the loop end to end on one small real change, unattended, and confirm the
   artifact set above is produced with zero prompts.

Acceptance: policy exists; baseline drift report exists; the dry run writes nothing outside
`docs/designs/` and `EGM.md`; `git status` shows no source file modified.

## Phase 1 - design the outline spec gate (no product change)

The gap: `methods/paper_writer.py` generates `outline.json` (lines 93-103) and consumes it
immediately (lines 108-150). Literature search, figure generation, section writing and three
refinement rounds with PDF compiles all run before anything adversarial checks the plan.

Questions the design must answer:

- **Placement.** Between `OutlineAgent.run` and `HybridLiteratureAgent` in
  `write_single_paper`, and at the equivalent point in
  `methods/paper_writer_with_plotting.py`.
- **Goldfish input.** `outline.json` plus its references (idea, experimental log,
  `guidelines.md`, `template.tex`) and nothing else. No drafting rationale, no
  conversation history. This is the isolation rule that makes the review worth running.
- **Reviewer personas.** Map EGM's set onto paper-spec equivalents: zoom-out (is the
  contribution stated and scoped), comprehension (can a fresh reader restate it),
  design critique (does the plan fit the materials), structural (section plan coherence),
  guideline compliance, citation-plan adequacy.
- **Output.** A flat findings list citing `[outline.json:<key>]`, with severity and a
  proposed fix where one exists.
- **Failure behaviour.** Batch runs must not die on a gate. Recommended: fail open - run the
  pipeline with the unreviewed outline, record `gate_skipped` plus the reason in
  `paper_writing_log.json`, and surface it in the next drift report.
- **Cost.** Extra model calls per paper, multiplied by `max_workers=4` in
  `run_batch_writeup`. The design must state the added calls per paper.

Acceptance: concepts brief and design draft exist; one review report per persona; every
finding has a decision and a rationale; no source file modified.

## Phase 2 - implement (only on explicit approval)

1. Implement the gate as designed.
2. Verify with a fixture paper: gate on versus gate off. With the gate passing, pipeline
   behaviour must be identical. With the gate failing, the run must continue and log
   `gate_skipped`.
3. Re-run `egm-bootstrap` and `egm-drift-report` so the contracts match the new code.

## Boundaries and assumptions

- No commits, no pushes. Artifacts stay in the working tree; the user decides what lands.
- The EGM skills are installed in this session's `.skills/` directory. Whether they persist
  to the account is unverified, so each session should confirm they load before starting.
- Unattended mode loses EGM's interactive negotiation, which is the sharpest part of
  resolve. The mitigation is the policy plus the audit log plus a NEEDS HUMAN bucket.
- There is no test suite, so "verification" means drift reports, contract re-checks and
  fixture runs - not `pytest`.
- Assumption: unattended EGM cannot ask questions, so blocking unknowns must appear as
  files, never as silence.

## Critical files

- Pipeline: `methods/paper_writer.py`, `methods/paper_writer_with_plotting.py`
- Agents: `methods/agents/outline_agent.py`, `literature_review_agent.py`,
  `section_writing_agent.py`, `plotting_agent.py`, `content_refinement_agent.py`
- Review: `autoraters/agent_review.py`, `autoraters/prompts/`
- Contracts: `EGM.md` and the 7 per-directory contracts
- EGM skills: `/workspace/.skills/egm-*/SKILL.md`, with personas in `agents/` and
  standards in `resources/document_standards/`

## Next step

Phase 0, step 1 and 2: create `docs/designs/` with the policy, then run the baseline drift
report against the repository and the 8 contracts.
