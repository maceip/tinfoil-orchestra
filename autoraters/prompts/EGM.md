# prompts

## Overview

This directory holds only two pure-prompt-constant modules for the autoraters pipeline: lit_review_quality_prompts.py provides the single-paper literature-review scoring rubric, and sxs_quality_prompts.py provides the side-by-side literature-review and whole-paper comparison rubrics. Neither file imports anything, defines functions or classes, or touches disk, network, or subprocesses; they are consumed as system_instruction strings by the sibling autoraters/lit_review_quality.py, autoraters/sxs_lit_review_quality.py, and autoraters/sxs_paper_quality.py. The only behavioral contract they impose is on the LLM's output schema and on the single .format(avg_citation_count=...) substitution used by the lit-review template.

## Interface

- lit_review_quality_system_prompt [lit_review_quality_prompts.py:15]
- sxs_lit_review_quality_system_prompt [sxs_quality_prompts.py:15]
- sxs_paper_quality_system_prompt [sxs_quality_prompts.py:48]

## Invariants

- lit_review_quality_system_prompt is a str.format template with exactly one named field, avg_citation_count; .format() without that keyword raises KeyError, .format(avg_citation_count=...) is the only valid call [lit_review_quality_prompts.py:21] [lit_review_quality_prompts.py:41] [lit_review_quality_prompts.py:79] [lit_review_quality_prompts.py:118] [lit_review_quality_prompts.py:131]
- Literal JSON braces in the lit-review template are escaped as {{ and }} so str.format does not consume them; any edit that introduces a bare { or } into the template breaks formatting [lit_review_quality_prompts.py:153] [lit_review_quality_prompts.py:200]
- The lit-review prompt is consumed only via .format(avg_citation_count=...) before being passed as a system instruction [autoraters/lit_review_quality.py:74]
- sxs_lit_review_quality_system_prompt and sxs_paper_quality_system_prompt contain no format placeholders and are passed verbatim as system_instruction; applying .format() to them is not part of the call contract [sxs_quality_prompts.py:15] [sxs_quality_prompts.py:48] [autoraters/sxs_lit_review_quality.py:44] [autoraters/sxs_paper_quality.py:105]
- Lit-review output must be strict JSON with no text before or after it, and every listed field must be filled (null only when genuinely unavailable) [lit_review_quality_prompts.py:46] [lit_review_quality_prompts.py:148]
- Lit-review citation_statistics.citation_density_assessment must be one of low, appropriate, high [lit_review_quality_prompts.py:157]
- Lit-review citation_statistics.breadth_across_subareas must be one of narrow, moderate, broad [lit_review_quality_prompts.py:158]
- Lit-review axis_scores must contain exactly the six named axes with score and justification, and overall_score must be a number [lit_review_quality_prompts.py:161] [lit_review_quality_prompts.py:199]
- Lit-review scoring is anti-inflated: default expectation is an overall score of 45-70, scores above 85 need strong evidence on all axes, and above 90 is extremely rare [lit_review_quality_prompts.py:52] [lit_review_quality_prompts.py:53] [lit_review_quality_prompts.py:54]
- Lit-review axis caps must be preserved: mostly-descriptive review caps Critical Analysis at 60, unsupported novelty caps Positioning at 60, sparse citations cap Citation Rigor at 60, sub-baseline citation count caps Citation Rigor at 55, and weak integration caps it at 65 [lit_review_quality_prompts.py:56] [lit_review_quality_prompts.py:57] [lit_review_quality_prompts.py:58] [lit_review_quality_prompts.py:96] [lit_review_quality_prompts.py:103] [lit_review_quality_prompts.py:118] [lit_review_quality_prompts.py:119]
- Lit-review overall score uses fixed weights: Coverage 20%, Relevance 15%, Critical Analysis 25%, Positioning 25%, Organization 10%, Citation Rigor 5% [lit_review_quality_prompts.py:139] [lit_review_quality_prompts.py:144]
- Lit-review positive adjustment of +3 to +7 is only permitted when citation count exceeds 150% of the baseline, Critical Analysis exceeds 60 and Relevance exceeds 65 [lit_review_quality_prompts.py:131] [lit_review_quality_prompts.py:134]
- Lit-review justifications must be 2-5 sentences and evidence-based, quote no more than 25 words total from the paper, and state 'Not evidenced in the text.' when evidence is missing [lit_review_quality_prompts.py:204] [lit_review_quality_prompts.py:205] [lit_review_quality_prompts.py:206]
- SxS lit-review output schema is paper_1_analysis, paper_2_analysis, comparison_justification, winner [sxs_quality_prompts.py:39] [sxs_quality_prompts.py:42]
- SxS paper output schema is paper_1_holistic_analysis, paper_2_holistic_analysis, comparison_justification, winner [sxs_quality_prompts.py:78] [sxs_quality_prompts.py:81]
- In both SxS prompts the winner field must be exactly one of paper_1, paper_2, or tie [sxs_quality_prompts.py:45] [sxs_quality_prompts.py:84]
- In both SxS prompts the paper ordering is arbitrary and carries no quality signal; each paper must be evaluated independently before comparison, and length or verbosity alone must not decide the winner [sxs_quality_prompts.py:18] [sxs_quality_prompts.py:19] [sxs_quality_prompts.py:52] [sxs_quality_prompts.py:53]

## Side Effects

- None

## Verification

- Run: `<test-command>`
