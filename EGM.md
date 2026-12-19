# tinfoil-orchestra Blueprint

## System Overview

tinfoil-orchestra is a Python pipeline that writes research papers end to end and then scores them with LLM-as-judge autoraters. The repository root holds the command-line entry point; `methods/` orchestrates the paper-writing stages, `methods/agents/` implements the per-stage agents, `methods/prompts/` holds their system prompts, `utils/` wraps the LLM providers, PDF/LaTeX tooling and shared helpers, `frontend/` is a Streamlit UI that drives the CLI as a subprocess, and `autoraters/` evaluates finished papers (citation coverage, literature-review quality, and side-by-side paper quality).

Non-code directories (`assets/`, `templates/`, `frontend/examples/`) contain no source files, so they are outside the contract scope and have no contract file.

## Local Interface & Invariants

### Interface

- main [paper_writing_cli.py:main]
- --raw_materials_dir [paper_writing_cli.py:--raw_materials_dir]
- --output_dir [paper_writing_cli.py:--output_dir]
- --latex_template_dir [paper_writing_cli.py:--latex_template_dir]
- --idea_filename [paper_writing_cli.py:--idea_filename]
- --experimental_log_filename [paper_writing_cli.py:--experimental_log_filename]
- --writer_model_name [paper_writing_cli.py:--writer_model_name]
- --reflection_model_name [paper_writing_cli.py:--reflection_model_name]
- --research_cutoff [paper_writing_cli.py:--research_cutoff]
- --use_plotting [paper_writing_cli.py:--use_plotting]
- --plotting_model_name [paper_writing_cli.py:--plotting_model_name]
- --image_model_name [paper_writing_cli.py:--image_model_name]
- --plotting_max_critic_rounds [paper_writing_cli.py:--plotting_max_critic_rounds]
- MY_ENV [paper_writing_cli.sh:MY_ENV]
- PAPER_ID [paper_writing_cli.sh:PAPER_ID]

### Invariants

- --raw_materials_dir and --latex_template_dir are required; argparse aborts the process with a usage error if either is omitted [paper_writing_cli.py:--raw_materials_dir], [paper_writing_cli.py:--latex_template_dir]
- --research_cutoff is normalized to a Year-Month string: when it is None it is set to datetime.now().strftime('%Y-%m'), so callers must supply a value in 'YYYY-MM' form (e.g. '2024-11') to control the literature-review cutoff [paper_writing_cli.py:92-93]
- --use_plotting uses a truthy-string parser, so only 'true', '1' or 'yes' (case-insensitive) enable plotting; every other value (including 'false', 'no', '0') evaluates to False and the flag must be passed by presence alone to stay off [paper_writing_cli.py:67-72]
- --plotting_max_critic_rounds is typed as int, so any non-numeric value raises an argparse type error before main() proceeds [paper_writing_cli.py:83-88]
- The raw materials directory must already exist; a missing directory prints an error and terminates with exit code 1 before any output directory or copy is created [paper_writing_cli.py:95-99]
- base_dir is args.output_dir when supplied, otherwise the auto-generated relative path './paper_output_<YYYYMMDD_HHMMSS>' (local time); it is created with exist_ok=True, so an existing directory is reused rather than rejected [paper_writing_cli.py:101-107]
- The raw materials snapshot at <base_dir>/raw_materials is skipped only when its abspath equals the abspath of --raw_materials_dir; this guard is what prevents shutil.copytree from copying a directory into itself when --output_dir points at the source directory [paper_writing_cli.py:109-113]
- <base_dir>/raw_materials is destroyed and recreated on every run, so anything else previously stored in that subdirectory does not survive to the next run [paper_writing_cli.py:111-113]
- The no-figures warning inspects <raw_materials_dir>/figures in the ORIGINAL source directory, not the <base_dir>/raw_materials copy, and only looks for filenames ending in .pdf/.png/.jpg/.jpeg case-insensitively [paper_writing_cli.py:115-122]
- The no-figures warning is advisory only: it prints a banner and execution continues into the non-plotting writer even when no figures are found [paper_writing_cli.py:124-139]
- Exactly one write_single_paper variant is imported and invoked per run, selected by args.use_plotting: methods.paper_writer_with_plotting.write_single_paper for the plotting path and methods.paper_writer.write_single_paper otherwise [paper_writing_cli.py:141-142], [paper_writing_cli.py:157-158]
- The plotting call passes 10 keyword arguments (base_dir, latex_template_dir, idea_filename, experimental_log_filename, writer_model_name, reflection_model_name, plotting_model_name, image_model_name, research_cutoff, plotting_max_critic_rounds) while the non-plotting call passes only the 7 shared ones; plotting_model_name, image_model_name and plotting_max_critic_rounds are never forwarded to the non-plotting writer [paper_writing_cli.py:145-156], [paper_writing_cli.py:164-172]
- The CLI always passes idea_filename explicitly, so the writer's own default ('idea_dense.md') is shadowed: the effective default here is 'idea_sparse.md' [paper_writing_cli.py:42-46], [paper_writing_cli.py:148], [paper_writing_cli.py:168]
- main() is only invoked under the __main__ guard, so importing paper_writing_cli performs no pipeline work [paper_writing_cli.py:175-176]
- paper_writing_cli.sh resolves every path relative to the current working directory (datasets/, templates/, ./paper_output_*, ./paper_writing_*.log) and must therefore be run from the repository root [paper_writing_cli.sh:19-23]
- paper_writing_cli.sh hardcodes the conda environment name 'paper_orchestra' and the template 'templates/cvpr2025'; a missing conda environment or template directory makes the run fail [paper_writing_cli.sh:15], [paper_writing_cli.sh:18], [paper_writing_cli.sh:20]
- paper_writing_cli.sh sets no 'set -e' and checks no exit status, so a failing CLI run still returns a zero status to the caller [paper_writing_cli.sh:18-23]

### Side Effects

- Creates the output directory tree with os.makedirs(base_dir, exist_ok=True) [paper_writing_cli.py:107]
- Destructively deletes any pre-existing <base_dir>/raw_materials via shutil.rmtree before re-copying [paper_writing_cli.py:111-112]
- Copies the entire raw materials tree into <base_dir>/raw_materials via shutil.copytree, including the figures/ subdirectory [paper_writing_cli.py:113]
- Reads the source figures directory with os.listdir to decide whether to print the no-figures warning [paper_writing_cli.py:119]
- Terminates the process with sys.exit(1) when the raw materials directory is missing [paper_writing_cli.py:99]
- Writes progress and warning text to stdout via print(), including the warning banner and the two pipeline-start banners [paper_writing_cli.py:96-98], [paper_writing_cli.py:125-139], [paper_writing_cli.py:144], [paper_writing_cli.py:161-163]
- Delegates to the pipeline through write_single_paper(...), which is the boundary at which LLM/network calls, LaTeX compilation subprocesses and output artifact writes occur [paper_writing_cli.py:145-156], [paper_writing_cli.py:164-172]
- Spawns a detached background process via nohup conda run --no-capture-output -n $MY_ENV python paper_writing_cli.py, so the CLI keeps running after the shell returns [paper_writing_cli.sh:18-23]
- Redirects the child's stdout and stderr to ./paper_writing_<PAPER_ID>.log, creating or truncating that log file [paper_writing_cli.sh:23]
- Sets PYTHONUNBUFFERED=1 in the child process environment and relies on the 'paper_orchestra' conda environment for its interpreter and installed dependencies [paper_writing_cli.sh:15], [paper_writing_cli.sh:18]

## Subdirectories & System Boundaries

- autoraters: [autoraters/EGM.md](./autoraters/EGM.md) - citation_f1.py is the citation-coverage autorater: it resolves a paper's references to Semantic Scholar IDs, has an LLM label each as P0/P1, and reports precision/recall/F1 against a ground-truth PDF with a model-scoped JSON cache.
- frontend: [frontend/EGM.md](./frontend/EGM.md) - The frontend directory is the Streamlit UI layer for the PaperOrchestra paper-writing pipeline: app.py collects an idea, an experimental log and figure uploads, then launches paper_writing_cli.py as a subprocess and parses its stdout to drive a live 4-step pro
- methods: [methods/EGM.md](./methods/EGM.md) - These two modules are the orchestration layer of the Paper Orchestra pipeline: they sequence the agents (outline -> literature review + plotting -> section writing -> content refinement) into a single-paper pipeline, own the on-disk layout of each paper workin
- utils: [utils/EGM.md](./utils/EGM.md) - This chunk is the I/O and provider-adapter layer of tinfoil-orchestra: gemini_utils wraps the google-genai SDK behind retrying, parser-aware call helpers and a lazily created, Vertex-or-API-key client; pdf_utils handles PDF text extraction, reference extractio

## Global Invariants

- (autoraters/prompts) The lit-review prompt is consumed only via .format(avg_citation_count=...) before being passed as a system instruction [autoraters/lit_review_quality.py:74]
- (autoraters/prompts) sxs_lit_review_quality_system_prompt and sxs_paper_quality_system_prompt contain no format placeholders and are passed verbatim as system_instruction; applying .format() to them is not part of the call contract [autoraters/prompts/sxs_quality_prompts.py:15] [autoraters/prompts/sxs_quality_prompts.py:48] [autoraters/sxs_lit_review_quality.py:44] [autoraters/sxs_paper_quality.py:105]
- (autoraters) The returned review is a dict keyed by the mandated JSON field names; the consumer reads review["Overall"] as the numeric score [methods/agents/content_refinement_agent.py:96 review.get("Overall", 0)]
- (autoraters) temperature=0.0 is forwarded to call_llm_with_pdf, but that parameter only reaches Gemini; the OpenAI branch of call_llm_with_pdf builds its own generation_configs and ignores it [autoraters/lit_review_quality.py:rate_single_paper] [utils/llm_backend_utils.py:call_llm_with_pdf]
- (methods/prompts) The no-leakage suffix MUST remain the terminal block of every prompt; it imposes strict knowledge isolation, forbids using training-data knowledge, and requires full double-blind anonymization [utils/prompt_utils.py:15]
- (methods/prompts) The no-leakage constraint explicitly states it 'overrides all other instructions', so it must remain the final block of the concatenated prompt to retain precedence over the preceding role/task text [utils/prompt_utils.py:~40]
- (methods/prompts) min_cite_paper_count is computed as int(len(papers) * 0.9) by the caller, so the prompt's 'cite at least {min_cite_paper_count} of {paper_count}' bound tracks 90% of the collected set [methods/agents/literature_review_agent.py:494]
- (methods/agents) The refinement response must parse to a JSON object with keys 'json' and 'latex'; an empty 'latex' value aborts the loop [methods/agents/content_refinement_agent.py:run, utils/gemini_utils.py:parse_gemini_json_latex_response]
- (methods/agents) Score ranges are enforced upstream: sub-axes 1-4, Overall 1-10, Confidence 1-5, and 'Decision' must be exactly 'Accept' or 'Reject' [autoraters/agent_review.py:AGENTREVIEW_INSTRUCTIONS, autoraters/agent_review.py:perform_review_agentreview]
- (methods/agents) A paper enters the registry only if the Semantic Scholar match scores >70, passes the cutoff-date filter, and has a non-empty abstract [methods/agents/literature_review_agent.py:_enrich_and_register_paper, utils/scholar_utils.py:s2_title_search]
- (methods/agents) The writer prompt is .format()ed with exactly paper_count, min_cite_paper_count and cutoff_date; any other placeholder in literature_review_agent_writter_prompt raises KeyError [methods/agents/literature_review_agent.py:_synthesize_content, methods/prompts/literature_review_agent.py:literature_review_agent_writter_prompt]
- (methods/agents) OutlineAgent.run returns a parsed JSON object (dict), not raw model text: it takes response_dict['parsed_response'] from call_gemini_with_contents, whose default parser is parse_gemini_json_results [methods/agents/outline_agent.py:OutlineAgent.run] [utils/gemini_utils.py:call_gemini_with_contents]
- (methods/agents) The outline system prompt is rendered with str.format(cutoff_date=...), and the template contains exactly one placeholder '{cutoff_date}'; adding any other literal brace to the prompt would make .format() raise KeyError [methods/agents/outline_agent.py:OutlineAgent.run] [methods/prompts/outline_agent.py:outline_agent_system_prompt]
- (methods/agents) All four outline inputs must exist before run() is called: load_md_file returns None for a missing path and OutlineAgent.run passes that value straight into types.Part.from_text(text=...) with no None check [methods/agents/outline_agent.py:OutlineAgent.run] [utils/common_utils.py:load_md_file]
- (methods/agents) Figure task_name must be normalized to exactly 'plot' or 'diagram': a plot_type outside that set becomes 'plot' only if it contains 'chart' or 'plot', otherwise 'diagram'; downstream helpers branch on that exact string [methods/agents/plotting_agent.py:process_single_figure] [utils/paper_banana_utils.py:generate_figure_visuals]
- (methods/agents) critique_and_revise_figure returns the tuple (revised_description, critic_suggestions); the unpacking order at the call site must not be swapped [methods/agents/plotting_agent.py:process_single_figure] [utils/paper_banana_utils.py:critique_and_revise_figure]
- (methods/agents) When the critic reports 'No changes needed.' as revised_description, the helper substitutes the previous figure_desc, so the description stays stable across rounds [utils/paper_banana_utils.py:critique_and_revise_figure]
- (methods/agents) The value returned by run and the content written to output_path are the same string: response_dict['parsed_response'] is written verbatim, and the parser extracts the &#96;&#96;&#96;latex fenced block or falls back to the whole raw response when no fence is present [methods/agents/section_writing_agent.py:SectionWritingAgent.run] [utils/gemini_utils.py:parse_gemini_latex_results]
- (methods/agents) The configured system prompt and temperature 0.7 only take effect on the Gemini path: call_llm_with_images routes to OpenAI when the model name contains 'gpt', 'o1' or 'o3', and in that branch system_instruction is popped out of generation_configs and temperature is dropped [methods/agents/section_writing_agent.py:SectionWritingAgent.run] [utils/llm_backend_utils.py:call_llm_with_images]
- (methods) run_batch_writeup returns the path of paper_writing_log.json, and only creates a fresh timestamped log directory (via create_log_folder) when output_dir == ''; passing output_dir resumes an existing run [methods/paper_writer.py:run_batch_writeup][methods/paper_writer_with_plotting.py:run_batch_writeup][utils/common_utils.py:create_log_folder]
- (frontend) The child process is launched with cwd=base_directory (the repo root) and argv[0] pointing at base_directory/paper_writing_cli.py [frontend/app.py:339-341, 417]
- (frontend) The CLI flags must match paper_writing_cli.py's argparse definitions [paper_writing_cli.py:28-84]; --use_plotting is sent as the literal string "True" and is parsed by a lambda accepting "true"/"1"/"yes" [frontend/app.py:359-362; paper_writing_cli.py:68-72]
- (frontend) --raw_materials_dir must exist on disk before the CLI runs, since the CLI errors out if it is missing [paper_writing_cli.py:95-97]; the frontend guarantees this by creating it beforehand [frontend/app.py:334-336, 391-392]
- (utils) load_md_file returns None rather than raising when the file is missing; callers that concatenate the result into a string will raise TypeError on None (e.g. methods/agents/plotting_agent.py:66 does `raw_content += load_md_file(filepath)`), so callers must handle the None case themselves [utils/common_utils.py:load_md_file]

## Global Side Effects

- (autoraters) Creates a timestamped log directory via create_log_folder (os.makedirs under ./logs/paper_writing/<date>) when no log_folder is supplied [autoraters/citation_f1.py:ReferenceF1V1Evaluator.__init__; utils/common_utils.py:create_log_folder]
- (autoraters) agent_review.py performs no file I/O itself — persisting the review dict is done by the caller [methods/agents/content_refinement_agent.py:103 json.dump(review, ...)]
- (methods/agents) Subprocess LaTeX build via compile_latex: pdflatex/bibtex/pdflatex/pdflatex with cwd=work_dir, 30s timeout per command [methods/agents/content_refinement_agent.py:run, utils/pdf_utils.py:compile_latex]
- (methods/agents) Renders PDF pages to 2x2 grid PNGs under pdf_screenshots/{content_refinement,format_refinement}/v{N} via pymupdf + cv2.imwrite [methods/agents/content_refinement_agent.py:run, utils/pdf_utils.py:pdf_to_grid_images]
- (methods/agents) Extracts paper text from the PDF with pymupdf/pypdf before peer review [methods/agents/content_refinement_agent.py:_get_peer_review, utils/pdf_utils.py:load_paper]
- (methods/agents) Network LLM calls for peer review: perform_review_agentreview issues a 3-reviewer ensemble plus a meta-review, each a separate Gemini request [methods/agents/content_refinement_agent.py:_get_peer_review, autoraters/agent_review.py:perform_review_agentreview]
- (methods/agents) Network REST calls to the Semantic Scholar graph API (api.semanticscholar.org/graph/v1/paper/search) with an X-API-KEY header from SEMANTIC_SCHOLAR_API_KEY, 5s timeout [methods/agents/literature_review_agent.py:_enrich_and_register_paper, utils/scholar_utils.py:s2_title_search]
- (methods/agents) Network: one Gemini text generation call per outline, via call_gemini_with_contents with up to 5 attempts and exponential backoff; token-overflow/400 errors are re-raised without retry [methods/agents/outline_agent.py:OutlineAgent.run] [utils/gemini_utils.py:call_gemini_with_contents]
- (methods/agents) Network credential read: the Gemini client is constructed from GEMINI_API_KEY or VERTEX_AI_PROJECT/VERTEX_AI_LOCATION environment variables [utils/gemini_utils.py:get_genai_client]
- (methods/agents) Disk read: the four outline inputs (idea, experimental log, template.tex, guidelines) are read from disk via load_md_file [methods/agents/outline_agent.py:OutlineAgent.run] [utils/common_utils.py:load_md_file]
- (methods/agents) Code execution: for task_name 'plot' the model's generated matplotlib source is executed in-process by execute_plot_code_worker, which renders a JPEG and returns it base64-encoded; execution failures return None instead of raising [methods/agents/plotting_agent.py:process_single_figure] [utils/paper_banana_utils.py:generate_figure_visuals] [utils/paper_banana_utils.py:execute_plot_code_worker]
- (methods/agents) Network: one multimodal model call (prompt plus attached images) via call_llm_with_images, which dispatches to the Gemini or the OpenAI backend depending on model_name [methods/agents/section_writing_agent.py:SectionWritingAgent.run] [utils/llm_backend_utils.py:call_llm_with_images]
- (methods) Creates a timestamped log directory via create_log_folder, which calls os.makedirs(log_path) [methods/paper_writer.py:run_batch_writeup][utils/common_utils.py:create_log_folder]
- (frontend) Spawns a child process: subprocess.Popen(sys.executable, '-u', paper_writing_cli.py, ...) with stdout=PIPE and stderr=STDOUT [frontend/app.py:413-420]
- (utils) Importing gemini_utils calls dotenv.load_dotenv(dot_file) at module load, mutating os.environ from utils/../.env [utils/gemini_utils.py:dotenv.load_dotenv]

## System Verification

- Run: `<test-command>`
