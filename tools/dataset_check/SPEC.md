# Research folder spec (Tin Foil Orchestra inputs)

This mirrors the upstream dataset layout that PaperOrchestra expects, with our own
content in place of theirs. Upstream ships no dataset (README: "The dataset used for
paper generation is not included"), and .gitignore excludes datasets/*, so the
structure below is reconstructed from the code paths and the paper.

## Layout

    datasets/
      <venue>/                          e.g. iclr2025, cvpr2025 (must match templates/<venue>)
        papers/
          <paper_id>/
            <paper_id>.pdf              source paper; required by batch mode and by the autoraters
            raw_materials/
              idea_sparse.md            default --idea_filename
              idea_dense.md             richer variant, same content with the maths kept
              experimental_log.md       default --experimental_log_filename
              figures/
                <images>.png|pdf|jpg
                info.json               [{"name": "fig_x.png", "caption": "..."}]

Evidence for each path:
- datasets/<venue>/papers/<paper_id>/raw_materials comes from paper_writing_cli.sh,
  which calls the CLI with --raw_materials_dir datasets/cvpr2025/papers/${PAPER_ID}/raw_materials.
- <paper_id>/<paper_id>.pdf is required by methods/paper_writer.py:_load_papers_from_config,
  which skips any item whose content_folder or pdf_path is missing.
- figures/info.json entries are {"name", "caption"} per
  methods/paper_writer_with_plotting.py:160-174 and
  methods/agents/section_writing_agent.py:_format_figures_context. A missing file is
  tolerated and degrades to "No figures provided."
- templates/<venue>/ must contain template.tex and guidelines.md; both ship in the repo.

## Scope per item (PaperWritingBench, paper Table 8, mean +/- sd)

| Artifact | CVPR 2025 | ICLR 2025 |
| --- | --- | --- |
| Experimental log | 1529.91 +/- 364.87 words | 2386.71 +/- 1484.56 |
| Dense idea | 1082.82 +/- 263.45 | 1056.78 +/- 165.62 |
| Sparse idea | 591.42 +/- 52.68 | 586.96 +/- 53.81 |
| Figures in the source paper | 5.20 +/- 1.73 | 9.19 +/- 5.39 |
| Tables in the source paper | 4.20 +/- 1.65 | 8.13 +/- 5.19 |

The sparse idea is the same research content with the mathematics abstracted away; the
dense idea keeps formal definitions, loss functions and LaTeX variables.

## Self-containment rules

The paper strips authors, titles, citations, URLs and explicit figure or table
references from the raw materials to prevent leakage (paper, App. C.2). Our inputs
must follow the same rules, because the pipeline's anti-leakage prompt assumes
self-contained materials. The validator flags:

- URLs, arXiv identifiers and DOIs
- explicit "Figure N" / "Table N" references inside the idea or the log
- "et al." author references

## Running

Single paper (no batch, no source PDF needed):

    python paper_writing_cli.py \
      --raw_materials_dir datasets/<venue>/papers/<paper_id>/raw_materials \
      --latex_template_dir templates/<venue> \
      --output_dir ./paper_output_<paper_id> \
      --use_plotting true

Batch over a venue folder (needs <paper_id>/<paper_id>.pdf for every item):

    from methods.paper_writer import run_batch_writeup
    run_batch_writeup(latex_template_dir="templates/<venue>",
                      process_root_folder=True,
                      root_input_folder="datasets/<venue>/papers")

Validate an item before running:

    python tools/dataset_check/check_dataset.py datasets/<venue>/papers/<paper_id>

Scaffold a new item:

    python tools/dataset_check/check_dataset.py --init <venue> <paper_id>
