# prompts

## Overview

This directory is a pure prompt-template library for the paper-generation pipeline: each of the five modules exports exactly one system-prompt string constant (outline, literature review, section writing, content refinement, format), and every one appends the shared UNIVERSAL_NO_LEAKAGE_PROMPT knowledge-isolation and double-blind-anonymity suffix from utils/prompt_utils.py. The prompt texts encode the pipeline's hard contracts — JSON output schemas for the outline agent, two-code-block worklog+LaTeX output shapes, citation allow-listing against citation_map.json, numeric grounding against experimental_log.md, and LaTeX compilation constraints — so the strings are the effective interface between the LLM agents and their parsers, not mere prose. The directory has no runtime behaviour of its own: the only state change is the import-time concatenation of the prompt constants.

## Interface

- content_refinement_agent_system_prompt (module-level str constant; 'Rebuttal via Revision' system prompt for revising a LaTeX paper against peer-review feedback) [content_refinement_agent.py:17]
- format_agent_system_prompt (module-level str constant; final-gatekeeper prompt for layout/page-limit/typography debugging against conference_guidelines.md) [format_agent.py:17]
- literature_review_agent_writter_prompt (module-level str constant; note the misspelling 'writter' in the symbol name — this is the literal exported name) [literature_review_agent.py:17]
- outline_agent_system_prompt (module-level str constant, built via parenthesized string concatenation of a triple-quoted body plus UNIVERSAL_NO_LEAKAGE_PROMPT) [outline_agent.py:17]
- section_writing_agent_prompt (module-level str constant; prompt for filling missing LaTeX sections from outline.json) [section_writing_agent.py:17]
- UNIVERSAL_NO_LEAKAGE_PROMPT (imported dependency, re-exported by name into all five prompt modules; defined in utils/prompt_utils.py:15) [content_refinement_agent.py:15]
- UNIVERSAL_NO_LEAKAGE_PROMPT (imported dependency) [format_agent.py:15]
- UNIVERSAL_NO_LEAKAGE_PROMPT (imported dependency) [literature_review_agent.py:15]
- UNIVERSAL_NO_LEAKAGE_PROMPT (imported dependency) [outline_agent.py:15]
- UNIVERSAL_NO_LEAKAGE_PROMPT (imported dependency) [section_writing_agent.py:15]
- Template placeholder {cutoff_date} in outline_agent_system_prompt — must be supplied by the caller via str.format(cutoff_date=...) [outline_agent.py:57]
- Template placeholders {paper_count}, {min_cite_paper_count}, {cutoff_date} in literature_review_agent_writter_prompt — must be supplied by the caller via str.format(...) [literature_review_agent.py:32]
- Template placeholder {min_cite_paper_count} in literature_review_agent_writter_prompt [literature_review_agent.py:33]
- Template placeholder {cutoff_date} in literature_review_agent_writter_prompt [literature_review_agent.py:37]
- Consumer entry point: OutlineAgent calls outline_agent_system_prompt.format(cutoff_date=self.cutoff_date) [methods/agents/outline_agent.py:40]
- Consumer entry point: literature review writer calls literature_review_agent_writter_prompt.format(paper_count=..., min_cite_paper_count=..., cutoff_date=...) [methods/agents/literature_review_agent.py:492]
- Consumer entry point: SectionWritingAgent assigns section_writing_agent_prompt verbatim to self.system_prompt [methods/agents/section_writing_agent.py:57]
- Consumer entry point: ContentRefinementAgent assigns content_refinement_agent_system_prompt verbatim to self.system_prompt [methods/agents/content_refinement_agent.py:51]

## Invariants

- Every one of the five prompts MUST end with the appended UNIVERSAL_NO_LEAKAGE_PROMPT block (concatenated as <body> + "\n" + UNIVERSAL_NO_LEAKAGE_PROMPT). Verified: all five rendered strings end with the 'Strict Knowledge Isolation & Anonymity' section [content_refinement_agent.py:85]
- The no-leakage suffix MUST remain the terminal block of every prompt; it imposes strict knowledge isolation, forbids using training-data knowledge, and requires full double-blind anonymization [utils/prompt_utils.py:15]
- The no-leakage constraint explicitly states it 'overrides all other instructions', so it must remain the final block of the concatenated prompt to retain precedence over the preceding role/task text [utils/prompt_utils.py:~40]
- outline_agent_system_prompt and literature_review_agent_writter_prompt MUST be passed through str.format() by the caller. Both format cleanly with exactly the declared keys (outline: cutoff_date; literature_review: paper_count, min_cite_paper_count, cutoff_date) — verified zero residual placeholders after substitution [outline_agent.py:57]
- All literal braces in the two .format()-ed prompts MUST be escaped as {{ and }} so .format() does not raise. outline_agent_system_prompt contains 16 such escaped pairs; literature_review_agent_writter_prompt contains 3 [outline_agent.py:99]
- section_writing_agent_prompt and content_refinement_agent_system_prompt MUST NOT be passed through str.format(): they contain unescaped single braces such as {Hu2021LoraLowrank} and {figure*}, so .format() raises KeyError('Hu2021LoraLowrank') and KeyError('figure*') respectively. They are consumed verbatim as system_instruction strings [section_writing_agent.py:57]
- content_refinement_agent_system_prompt MUST be consumed verbatim, so its escaped '{{'/'}}' JSON skeleton is emitted literally to the model — verified the literal '{{' survives in the string [content_refinement_agent.py:59]
- format_agent_system_prompt is defined but has NO importer anywhere in the repository (grep for 'format_agent' matches only its own definition file). It is currently unreferenced dead code, and its brace-escaped '{{cleveref}}' literal is only meaningful if a future caller formats it [format_agent.py:17]
- outline_agent_system_prompt MUST instruct the model to emit a single valid JSON object with exactly three top-level keys: 'plotting_plan', 'intro_related_work_plan', 'section_plan' [outline_agent.py:83]
- In the outline plotting plan, plot_type MUST be exactly 'plot' or 'diagram'; data_source MUST be exactly 'idea.md', 'experimental_log.md', or 'both'; aspect_ratio MUST be one of the 13 enumerated values (1:1, 1:4, 2:3, 3:2, 3:4, 4:1, 4:3, 4:5, 5:4, 9:16, 16:9, 21:9); figure_id MUST NOT contain the word 'Figure' [outline_agent.py:34]
- The outline section plan enforces a structural-hierarchy invariant: if Subsection X.1 is created, X.2 is mandatory — orphaned subsections are forbidden, and sections are omitted entirely rather than partially subdivided [outline_agent.py:66]
- Every dataset, optimizer, metric, and foundational architecture/model mentioned in idea.md or experimental_log.md MUST have its own targeted citation_hints entry in the outline; the hint format is 'Author (Exact Paper Title)' when known, else "research paper or technical report introducing '[Exact Name]'" [outline_agent.py:71]
- A hard timeline invariant applies to both the outline and the literature-review writer: papers published after {cutoff_date} MUST NOT be treated as prior baselines to beat, and MUST be framed strictly as concurrent work [outline_agent.py:57]
- The literature-review writer MUST cite only keys present in 'collected_papers' / 'citation_checklist', and every \cite{{key}} MUST correspond exactly to a key in 'citation_checklist' [literature_review_agent.py:36]
- min_cite_paper_count is computed as int(len(papers) * 0.9) by the caller, so the prompt's 'cite at least {min_cite_paper_count} of {paper_count}' bound tracks 90% of the collected set [methods/agents/literature_review_agent.py:494]
- The literature-review writer MUST NOT claim SOTA over any cited paper unless that paper is explicitly evaluated in 'project_experimental_log' [literature_review_agent.py:38]
- The literature-review writer MUST fill only the Introduction and Related Work sections and leave all other template.tex code identical; output MUST be wrapped in &#96;&#96;&#96;latex ... &#96;&#96;&#96; [literature_review_agent.py:43]
- The content-refinement prompt requires exactly two code blocks in this order: a JSON worklog (addressed_weaknesses, integrated_answers, actions_taken) followed by the FULL revised LaTeX source — partial diffs are forbidden [content_refinement_agent.py:59]
- The format-agent prompt likewise requires exactly two code blocks in order: a JSON worklog (critical_errors, minor_issues, actions_taken) then the FULL corrected LaTeX source, even when only minor changes were made [format_agent.py:67]
- The section-writing prompt requires returning the full completed template.tex, wrapped in &#96;&#96;&#96;latex ... &#96;&#96;&#96;, with already-filled sections left mostly untouched and the preamble kept exactly as-is [section_writing_agent.py:71]
- LaTeX environment pairing invariant: \begin{figure*} must be closed with \end{figure*}, never \end{figure} — stated in both the content-refinement and section-writing prompts [content_refinement_agent.py:52]
- The cleveref invariant is repeated verbatim in three prompts: '\usepackage[capitalize]{cleveref}' MUST NOT be changed to 'cleverref', because no cleverref.sty exists [format_agent.py:86]
- Citation-grounding invariant: the content-refinement prompt restricts citations to keys in citation_map.json, and the section-writing prompt requires the exact keys found in citation_map.json [content_refinement_agent.py:53]
- Numeric-grounding invariant: all numerical claims (accuracy, parameter count, training hours, latency) MUST be verified against experimental_log.md, and requests for new experiments not present in that log MUST be ignored rather than fabricated [content_refinement_agent.py:43]
- The section-writing prompt requires tables to use the booktabs format (\toprule, \midrule, \bottomrule) and figures to be used individually with exact filenames including extensions from figures_list — no merging of multiple figures [section_writing_agent.py:41]
- Both the format-agent and section-writing prompts require all figures and tables to appear before the Conclusion section (unless placed in an Appendix), and require figure captions to omit a literal 'Figure x' prefix since the template handles numbering [format_agent.py:29]

## Side Effects

- None
- Note: all five modules are pure string-constant definitions. Verified by grep that this directory contains no file I/O, network calls, subprocess invocations, logging, threading/locks, or socket usage. The only hit for 'requests' is the English word inside the content-refinement prompt body ('If the reviewer asks...'), not a network call [content_refinement_agent.py:44]
- Import-time side effect (implicit): importing any of the five modules executes the module-level constant concatenation, which imports utils.prompt_utils and evaluates the concatenated prompt string at import time [outline_agent.py:198]

## Verification

- Run: `<test-command>`
