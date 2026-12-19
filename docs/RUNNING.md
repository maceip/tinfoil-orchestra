# Running the pipeline

## Environment

| Variable | Required | Purpose |
| --- | --- | --- |
| `TINKER_API_KEY` | yes | text and multimodal calls go to Tinker |
| `TINKER_MODEL` | no | text model, default `Qwen/Qwen3.5-397B-A17B:peft:262144` |
| `TINKER_VL_MODEL` | no | vision model for image inputs |
| `TINKER_TEXT` | no | set `0` to send text calls back to Gemini |
| `GEMINI_API_KEY` | no | diagram figures only (image generation) |
| `TINFOIL_S2_API_KEY` | no | citation verification; this project's name for the Semantic Scholar key |
| `SEMANTIC_SCHOLAR_API_KEY` | no | upstream name for the same key; used when `TINFOIL_S2_API_KEY` is unset |
| `S2_MIN_INTERVAL` | no | seconds between Semantic Scholar calls, default `1.05` |
| `S2_MAX_ATTEMPTS` | no | retries on a Semantic Scholar 429, default `4` |
| `OPENALEX_FALLBACK` | no | set `0` to disable the OpenAlex, arXiv and Crossref fallbacks |
| `OPENALEX_MAILTO` | no | contact email for the OpenAlex polite pool |
| `OPENALEX_MAX_ATTEMPTS` | no | retries on an OpenAlex 429, default `3` |

The Semantic Scholar key is read on every call, so exporting it after the process
has started still works. Neither module prints the key.

## Citation verification

Every candidate paper the literature agent proposes is verified before it can be
cited. Sources are tried in order and the first record that carries an abstract wins:

1. Semantic Scholar (key recommended)
2. OpenAlex (no key)
3. arXiv (no key)
4. Crossref (no key)

Semantic Scholar's rate limit is **1 request per second, cumulative across all
endpoints**. `utils/scholar_utils.py` throttles itself to one call per
`S2_MIN_INTERVAL` seconds with a lock, so concurrent callers queue rather than get
rejected. The limit is per key, so run items sequentially; `tools/run_items.py`
does that.

Without a key the Semantic Scholar step is unauthenticated and mostly returns 429, so
verification falls through to the other three sources. That works, but it is slower
and returns fewer abstracts, and the literature agent drops any candidate it cannot
verify.

## Commands

Single item:

    python paper_writing_cli.py \
      --raw_materials_dir datasets/iclr2025/papers/<paper_id>/raw_materials \
      --latex_template_dir templates/iclr2025 \
      --output_dir ./runs/<paper_id> \
      --writer_model_name "$TINKER_MODEL" \
      --reflection_model_name "$TINKER_MODEL" \
      --use_plotting true

Every item, resumable:

    python tools/run_items.py

Items that already have `final_paper.pdf` in their output directory are skipped, so
the script is safe to re-run. Logs are written next to each output directory.
