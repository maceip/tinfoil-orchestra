# Running the pipeline

## Environment

| Variable | Required | Purpose |
| --- | --- | --- |
| `TINKER_API_KEY` | yes | text and multimodal calls go to Tinker |
| `TINKER_MODEL` | no | text model, default `Qwen/Qwen3.5-397B-A17B:peft:262144` |
| `TINKER_VL_MODEL` | no | vision model for image inputs |
| `TINKER_TEXT` | no | set `0` to send text calls back to Gemini |
| `GEMINI_API_KEY` | no | only used if `IMAGE_BACKEND` is not `h3` |
| `IMAGE_BACKEND` | no | `h3` routes diagram figures away from Gemini (set by `tools/run_items.py`) |
| `H3_TRANSPORT` | no | `cli`, `http`, or `auto` (default: cli when `mcode-tools` exists) |
| `MINIMAX_API_KEY` | for http transport | MiniMax account key for image generation |
| `MINIMAX_IMAGE_URL` | no | default `https://api.minimax.io/v1/image_generation` |
| `MINIMAX_IMAGE_MODEL` | no | default `image-01` |
| `TINFOIL_S2_API_KEY` | no | citation verification; this project's name for the Semantic Scholar key |
| `SEMANTIC_SCHOLAR_API_KEY` | no | upstream name for the same key; used when `TINFOIL_S2_API_KEY` is unset |
| `S2_MIN_INTERVAL` | no | seconds between Semantic Scholar calls, default `1.05` |
| `S2_MAX_ATTEMPTS` | no | retries on a Semantic Scholar 429, default `4` |
| `OPENALEX_FALLBACK` | no | set `0` to disable the OpenAlex, arXiv and Crossref fallbacks |
| `OPENALEX_MAILTO` | no | contact email for the OpenAlex polite pool |
| `OPENALEX_MAX_ATTEMPTS` | no | retries on an OpenAlex 429, default `3` |

The Semantic Scholar key is read on every call, so exporting it after the process
has started still works. Neither module prints the key.

## Image generation

Diagram figures go through `utils/h3_image_utils.py` when `IMAGE_BACKEND=h3`,
which keeps them off the Gemini quota. Two transports:

- **cli** - the MiniMax H3 connector through `mcode-tools`. Only available inside
  the MiniMax Code runtime.
- **http** - MiniMax's public image API over plain HTTP. Works anywhere with
  `MINIMAX_API_KEY`. Aspect ratios are mapped to the nearest value the API accepts.

With neither available, a diagram raises a clear error and is skipped; plots still
render, because they are generated as matplotlib code rather than as images.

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

Finish items that already have a draft (or a finished literature stage), without
re-running the expensive earlier stages:

    python tools/resume_items.py
    python tools/resume_items.py --dry-run

Check the environment before spending anything:

    python tools/doctor.py
