# methods

## Overview

These two modules are the orchestration layer of the Paper Orchestra pipeline: they sequence the agents (outline -> literature review + plotting -> section writing -> content refinement) into a single-paper pipeline, own the on-disk layout of each paper working directory, and wrap that pipeline in a resumable, parallel batch driver. paper_writer.py is the no-plotting variant that reuses figures shipped in raw_materials, while paper_writer_with_plotting.py adds a PlottingAgent (run in parallel with the literature agent), a figures/info.json manifest, and a time_breakdown.json timing report. Both expose the same public surface (write_single_paper, process_paper_task, run_batch_writeup) and share duplicated private helpers (_load_papers_from_config, _load_logs, _filter_and_prepare_papers) rather than a common module.

## Interface

- write_single_paper(base_dir, latex_template_dir, idea_filename='idea_dense.md', experimental_log_filename='experimental_log.md', writer_model_name='gemini-3.1-pro-preview', reflection_model_name='gemini-3.1-pro-preview', research_cutoff='2024-11') -> bool [paper_writer.py:write_single_paper]
- process_paper_task(paper, output_dir, latex_template_dir, idea_filename, experimental_log_filename, writer_model_name, research_cutoff) -> dict [paper_writer.py:process_paper_task]
- run_batch_writeup(latex_template_dir, process_root_folder=True, root_input_folder='', paper_info_path='', output_dir='', output_dir_prefix='', date_str='', idea_filename='idea_sparse.md', experimental_log_filename='experimental_log.md', writer_model_name='gemini-3.1-pro-preview', research_cutoff='2024-11', n_papers=-1, max_workers=4) -> str (path to paper_writing_log.json) [paper_writer.py:run_batch_writeup]
- write_single_paper(base_dir, latex_template_dir, idea_filename='idea_dense.md', experimental_log_filename='experimental_log.md', writer_model_name='gemini-3.1-pro-preview', reflection_model_name='gemini-3.1-pro-preview', plotting_model_name='gemini-3.1-pro-preview', image_model_name='gemini-3-pro-image-preview', research_cutoff='2024-11', plotting_max_critic_rounds=3) -> bool [paper_writer_with_plotting.py:write_single_paper]
- process_paper_task(paper, output_dir, latex_template_dir, idea_filename, experimental_log_filename, writer_model_name, plotting_model_name, image_model_name, plotting_max_critic_rounds, research_cutoff) -> dict [paper_writer_with_plotting.py:process_paper_task]
- run_batch_writeup(latex_template_dir, process_root_folder=True, root_input_folder='', paper_info_path='', output_dir='', output_dir_prefix='', date_str='', idea_filename='idea_sparse.md', experimental_log_filename='experimental_log.md', writer_model_name='gemini-3.1-pro-preview', plotting_model_name='gemini-3.1-pro-preview', image_model_name='gemini-3-pro-image-preview', plotting_max_critic_rounds=3, research_cutoff='2024-11', n_papers=-1, max_workers=4) -> str (path to paper_writing_log.json) [paper_writer_with_plotting.py:run_batch_writeup]
- _load_papers_from_config(process_root_folder, root_input_folder, paper_info_path, n_papers) -> list[dict] (module-private, underscore-prefixed) [paper_writer.py:_load_papers_from_config]
- _load_logs(output_dir) -> dict (module-private) [paper_writer.py:_load_logs]
- _filter_and_prepare_papers(all_papers, write_log, process_root_folder, paper_info_path) -> list[dict] (module-private) [paper_writer.py:_filter_and_prepare_papers]
- _load_papers_from_config / _load_logs / _filter_and_prepare_papers (module-private, duplicated per file rather than shared) [paper_writer_with_plotting.py:_load_papers_from_config]
- write_single_paper is the only symbol imported by external callers: paper_writing_cli.py imports it from methods.paper_writer_with_plotting (plotting path) and from methods.paper_writer (no-plotting path) [paper_writing_cli.py:142][paper_writing_cli.py:158]; frontend/app.py imports it from methods.paper_writer [frontend/app.py:42]
- create_log_folder(prefix='', date_str='', log_dir='./logs/paper_writing') -> str (dependency used by both writers to mint the default output directory) [utils/common_utils.py:create_log_folder]
- Agent classes consumed by the writers: OutlineAgent [methods/agents/outline_agent.py:OutlineAgent], HybridLiteratureAgent [methods/agents/literature_review_agent.py:HybridLiteratureAgent], SectionWritingAgent [methods/agents/section_writing_agent.py:SectionWritingAgent], ContentRefinementAgent [methods/agents/content_refinement_agent.py:ContentRefinementAgent], PlottingAgent [methods/agents/plotting_agent.py:PlottingAgent]

### Subdirectories

- [agents](./agents/EGM.md)
- [prompts](./prompts/EGM.md)

## Invariants

- write_single_paper returns True only after ContentRefinementAgent.run returned a path that exists (asserted) and that PDF was copied to <base_dir>/final_paper.pdf; it returns False after the retry budget is exhausted [paper_writer.py:write_single_paper][paper_writer_with_plotting.py:write_single_paper]
- The pipeline is retried at most max_n_tries = 3 times; every exception inside the try block is caught, printed via traceback.format_exc(), and the loop continues until succeed is True [paper_writer.py:write_single_paper][paper_writer_with_plotting.py:write_single_paper]
- Hard preconditions asserted before any agent runs: <base_dir>/raw_materials exists, <base_dir>/latex_writeup/guidelines.md exists, <base_dir>/latex_writeup/template.tex exists, <base_dir>/raw_materials/<idea_filename> exists, <base_dir>/raw_materials/<experimental_log_filename> exists [paper_writer.py:write_single_paper][paper_writer_with_plotting.py:write_single_paper]
- write_single_paper is destructive on entry: any existing <base_dir>/latex_writeup tree is rmtree'd and <base_dir>/final_paper.pdf is removed before the first attempt [paper_writer.py:write_single_paper][paper_writer_with_plotting.py:write_single_paper]
- Step order and file hand-off are fixed: OutlineAgent writes outline.json -> HybridLiteratureAgent consumes outline.json and writes outline_v1.json / updated_template.tex / references.bib / citation_map.json -> SectionWritingAgent consumes the updated template + citation_map and writes raw_draft_paper.tex -> ContentRefinementAgent consumes raw_draft_paper.tex and returns a PDF path [paper_writer.py:write_single_paper][paper_writer_with_plotting.py:write_single_paper]
- SectionWritingAgent must receive the literature agent's updated_template.tex (copied over latex_writeup/template.tex) and not the original template [paper_writer.py:write_single_paper][paper_writer_with_plotting.py:write_single_paper]
- process_paper_task returns a dict containing 'paper_id', 'status' and 'paper_path'; 'status' is one of 'success', 'failed', or 'error', and the 'error' variant additionally carries an 'error' string [paper_writer.py:process_paper_task][paper_writer_with_plotting.py:process_paper_task]
- process_paper_task wipes and recreates the per-paper destination directory before staging inputs, so the output is always regenerated from scratch and never partially resumed [paper_writer.py:process_paper_task][paper_writer_with_plotting.py:process_paper_task]
- run_batch_writeup persists paper_writing_log.json after each completed future, so the log file is the authoritative resume state [paper_writer.py:run_batch_writeup][paper_writer_with_plotting.py:run_batch_writeup]
- A paper is skipped on resume only when its log entry has status == 'success' AND the recorded paper_path still exists on disk [paper_writer.py:_filter_and_prepare_papers][paper_writer_with_plotting.py:_filter_and_prepare_papers]
- Relative content_folder and pdf_path are resolved against dirname(paper_info_path); when process_root_folder is True, base_info_dir is '' so they resolve against the process CWD [paper_writer.py:_filter_and_prepare_papers][paper_writer_with_plotting.py:_filter_and_prepare_papers]
- n_papers < 0 means 'process all candidates'; otherwise the count is min(n_papers, len(candidates)) and the list is sliced [paper_writer.py:_load_papers_from_config][paper_writer_with_plotting.py:_load_papers_from_config]
- process_root_folder=True requires a non-empty root_input_folder and process_root_folder=False requires a non-empty paper_info_path; otherwise ValueError is raised [paper_writer.py:_load_papers_from_config][paper_writer_with_plotting.py:_load_papers_from_config]
- Root-folder discovery admits a paper only when <root>/<paper_id>/raw_materials and <root>/<paper_id>/<paper_id>.pdf both exist; otherwise the entry is skipped [paper_writer.py:_load_papers_from_config][paper_writer_with_plotting.py:_load_papers_from_config]
- run_batch_writeup returns the path of paper_writing_log.json, and only creates a fresh timestamped log directory (via create_log_folder) when output_dir == ''; passing output_dir resumes an existing run [paper_writer.py:run_batch_writeup][paper_writer_with_plotting.py:run_batch_writeup][utils/common_utils.py:create_log_folder]
- process_paper_task must stay a module-level, picklable function taking picklable arguments because it is submitted to a ProcessPoolExecutor [paper_writer.py:run_batch_writeup][paper_writer_with_plotting.py:run_batch_writeup]
- In the non-plotting variant the pre-existing figures are copied from <base_dir>/raw_materials/figures into <base_dir>/latex_writeup/figures and consumed as-is [paper_writer.py:write_single_paper]
- In the non-plotting variant nothing writes <base_dir>/latex_writeup/figures/info.json, yet SectionWritingAgent is handed exactly that path as figures_info_path; the agent tolerates its absence by returning {} for the missing JSON [paper_writer.py:write_single_paper][methods/agents/section_writing_agent.py:SectionWritingAgent._read_json]
- In the plotting variant the literature agent and the plotting agent run concurrently in a ThreadPoolExecutor(max_workers=2) and both futures' results are awaited, so an exception in either re-raises and aborts the attempt [paper_writer_with_plotting.py:write_single_paper]
- The plotting agent reads the outline.json produced by the outline agent in the same call, so Step 1 must complete before Step 2 starts [paper_writer_with_plotting.py:write_single_paper]
- PlottingAgent result image_path values are relative to base_dir ('figures/<figure_id>.jpg'); the writer copies them into latex_writeup/figures/ and records {'name', 'caption'} entries in latex_writeup/figures/info.json, which is the same file later passed as figures_info_path [paper_writer_with_plotting.py:write_single_paper][methods/agents/plotting_agent.py:PlottingAgent.run]
- The plotting variant writes <base_dir>/time_breakdown.json holding per-stage durations (OutlineAgent, Parallel_Lit_and_Plot, SectionWritingAgent, ContentRefinementAgent, Total_Time_Span) [paper_writer_with_plotting.py:write_single_paper]
- The plotting variant's process_paper_task forwards plotting_model_name, image_model_name and plotting_max_critic_rounds to write_single_paper, which is the only place they are consumed [paper_writer_with_plotting.py:process_paper_task]
- The plotting variant never copies pre-existing raw_materials/figures into latex_writeup; figures come exclusively from the plotting agent's output [paper_writer_with_plotting.py:write_single_paper]

## Side Effects

- Deletes the previous run's artifacts: shutil.rmtree(<base_dir>/latex_writeup) and os.remove(<base_dir>/final_paper.pdf) at entry [paper_writer.py:write_single_paper][paper_writer_with_plotting.py:write_single_paper]
- Copies the LaTeX template directory into <base_dir>/latex_writeup (copytree, dirs_exist_ok=True) on every attempt [paper_writer.py:write_single_paper][paper_writer_with_plotting.py:write_single_paper]
- Copies <base_dir>/raw_materials/figures into <base_dir>/latex_writeup/figures (copytree) in the non-plotting variant only [paper_writer.py:write_single_paper]
- Creates and re-creates <base_dir>/content_refinement_workdir (rmtree + makedirs) and copytree's latex_writeup into it [paper_writer.py:write_single_paper][paper_writer_with_plotting.py:write_single_paper]
- Writes per-paper artifacts under base_dir: outline.json, raw_draft_paper.tex, final_paper.pdf; agents additionally write literature_agent_output/* and the refinement workdir files [paper_writer.py:write_single_paper][paper_writer_with_plotting.py:write_single_paper]
- Writes <base_dir>/plotting_results.json (via PlottingAgent output_filepath) and <base_dir>/latex_writeup/figures/info.json in the plotting variant [paper_writer_with_plotting.py:write_single_paper]
- Writes <base_dir>/time_breakdown.json with timing data in the plotting variant [paper_writer_with_plotting.py:write_single_paper]
- Stages inputs in the batch path: rmtree + makedirs of <output_dir>/<paper_id>, copytree of the source content folder into raw_materials, and copy of the original PDF to raw_materials/original_paper.pdf [paper_writer.py:process_paper_task][paper_writer_with_plotting.py:process_paper_task]
- Creates the output directory (os.makedirs) and writes paper_writing_log.json after each completed paper [paper_writer.py:run_batch_writeup][paper_writer_with_plotting.py:run_batch_writeup]
- Creates a timestamped log directory via create_log_folder, which calls os.makedirs(log_path) [paper_writer.py:run_batch_writeup][utils/common_utils.py:create_log_folder]
- Spawns worker processes with ProcessPoolExecutor(max_workers=4 default) for the batch [paper_writer.py:run_batch_writeup][paper_writer_with_plotting.py:run_batch_writeup]
- Spawns threads with ThreadPoolExecutor(max_workers=2) to run the literature and plotting agents concurrently [paper_writer_with_plotting.py:write_single_paper]
- Triggers external network calls via the agents: Gemini model calls from OutlineAgent, SectionWritingAgent and ContentRefinementAgent, and the literature agent which enables Google Search grounding (types.GoogleSearch) [paper_writer.py:write_single_paper][paper_writer_with_plotting.py:write_single_paper][methods/agents/literature_review_agent.py:HybridLiteratureAgent.__init__]
- Triggers LaTeX compilation subprocesses indirectly: ContentRefinementAgent.run calls compile_latex, which spawns pdflatex/bibtex via subprocess [methods/agents/content_refinement_agent.py:ContentRefinementAgent.run][utils/pdf_utils.py:compile_latex]
- PlottingAgent writes decoded figure JPGs under its output directory's figures/ and spawns its own ThreadPoolExecutor(max_workers=5) [methods/agents/plotting_agent.py:PlottingAgent.run]
- Writes progress and error output to stdout, including traceback.format_exc() dumps on failure [paper_writer.py:write_single_paper][paper_writer.py:process_paper_task][paper_writer_with_plotting.py:write_single_paper][paper_writer_with_plotting.py:process_paper_task]

## Verification

- Run: `<test-command>`
