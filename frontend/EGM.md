# frontend

## Overview

The frontend directory is the Streamlit UI layer for the PaperOrchestra paper-writing pipeline: app.py collects an idea, an experimental log and figure uploads, then launches paper_writing_cli.py as a subprocess and parses its stdout to drive a live 4-step progress timeline, rendering artifacts (outline, citation map, refinement worklogs, PDFs, LaTeX zip) out of the per-run demo_logs directory. frontend_utils.py isolates the SMTP notification helper that mails the finished PDF and source archive to the user. The UI is stateful and rerun-driven, with the child process, its output parsing, and the email send all living outside the two files that define the visible contract.

## Interface

- apply_custom_css() [app.py:53]
- initialize_session_state() [app.py:81]
- render_sidebar() [app.py:110]
- render_gallery_tab() [app.py:194]
- render_json_file(file_name, title, failure_message) [app.py:251]
- render_pdf_and_snapshots(pdf_path, snapshots_directory, download_key) [app.py:267]
- handle_live_execution(steps, email_input, selected_template, selected_model, enable_plotting) [app.py:302]
- send_notification_email(recipient_email, paper_name, attachments=None) [frontend_utils.py:26]
- Streamlit entry point: app.py is a top-level script (no main guard) whose module body drives the app — st.set_page_config(page_title="Paper Orchestra - AI Paper Writer", page_icon="🎻", layout="wide", initial_sidebar_state="expanded") [app.py:45]; run via `streamlit run frontend/app.py` [frontend/README.md:16]
- Module-level side effects on import: load_dotenv() [app.py:38], sys.path.append(dirname(dirname(abspath(__file__)))) [app.py:40], apply_custom_css() invoked [app.py:77], initialize_session_state() invoked [app.py:107], render_sidebar() invoked and unpacked into selected_model, selected_template, enable_plotting, email_input [app.py:187], handle_live_execution(steps, email_input, selected_template, selected_model, enable_plotting) invoked at end of script [app.py:1080]
- Session-state contract keys (defaults) [app.py:82-101]: locked, running, progress, hide_inputs, logs, current_step, figures, figure_counter, generated_figures, run_directory, email_confirmed, error_message
- st.session_state.logs sub-keys required: "Outline Generation", "Literature Review", "Figure Plotting", "Section Writing", "Content Refinement" [app.py:88-92]
- steps = ["Outline Generation", "Literature Review", "Section Writing", "Content Refinement"] (4 entries) [app.py:558-563]
- tabs_list = ["📊 Progress Timeline", "📥 Inputs", "🖼️ Figures Gallery", "📝 Outline", "🔗 Citation Map", "📈 Refinement Progress"] (6 tabs) [app.py:734-741]
- Model choices [app.py:145]: "gemini-3.1-pro-preview", "gemini-3-flash-preview"
- Template choices [app.py:150]: "cvpr2025", "iclr2025" (both exist under templates/ in the repo root)
- Plotting choice [app.py:155]: "Yes" | "No"; "Yes" enables the plotting CLI flags and the image model "gemini-3-pro-image-preview" [app.py:358-367]
- Subprocess CLI contract passed to paper_writing_cli.py [app.py:338-367]: --raw_materials_dir, --output_dir, --latex_template_dir, --writer_model_name, --reflection_model_name, --idea_filename (idea_sparse.md), --experimental_log_filename (experimental_log.md), and conditionally --use_plotting True, --plotting_model_name, --image_model_name
- Run artifact filenames read by the UI: plotting_results.json [app.py:231], outline.json [app.py:872], literature_agent_output/citation_map.json [app.py:876-879], content_refinement_workdir/content_refinement_worklog.json [app.py:889-893], content_refinement_workdir/format_refinement_worklog.json [app.py:976-980], content_refinement_workdir/initial_draft.pdf [app.py:895-899], refined_paper_{version_key}.pdf [app.py:951], formatted_candidate_{version_key}.pdf [app.py:1000], final_refined_paper.pdf [app.py:1053-1057], final_paper.pdf [app.py:464], latex_writeup/ [app.py:469], content_refinement_workdir/final_refined_paper.tex [app.py:470-474], pdf_screenshots/content_refinement/{v0,version_key} and pdf_screenshots/format_refinement/{version_key} [app.py:930-940, 996-1004]
- Example-input schema read from examples/cvpr_example.json [app.py:121-132]: keys "idea", "log", "figure_path", "figure_caption"
- write_single_paper [app.py:42 — imported from methods.paper_writer, never referenced elsewhere in app.py; dead import]
- pdf_to_grid_images [app.py:43 — imported from utils.pdf_utils, never referenced elsewhere in app.py; dead import]
- SMTP config read from environment: SMTP_EMAIL, SMTP_PASSWORD [frontend_utils.py:27-28]

## Invariants

- st.session_state.logs must contain exactly the five keys defined at [app.py:88-92]; the run loop writes st.session_state.logs[current_step_name] += line where current_step_name is taken from steps_list [app.py:423, 455] and unconditionally writes st.session_state.logs["Figure Plotting"] [app.py:440]. steps_list must therefore be a subset of the logs keys, and "Figure Plotting" must exist even though it is not in steps [app.py:558-563]
- steps_list must have at least 4 elements: it is indexed as steps_list[0], [1], [2], [3] [app.py:422, 444, 447, 453]
- current_step semantics: 0..len(steps)-1 means in-progress, and current_step == len(steps) means complete — set at process exit [app.py:458] and compared at [app.py:729-730]; the timeline treats index < current_step as finished and index == current_step as active [app.py:751-762]
- A run may only start when saved_idea, saved_log and the widget value email_input are all truthy; otherwise the app resets running=False, locked=False, hide_inputs=False and reruns [app.py:308-321]. Note it validates session_state["email_input"] [app.py:311], not the email_confirmed flag set by the Confirm Email button [app.py:172-177]
- st.session_state.thread_started gates the whole launch block [app.py:307]; it is set True before the thread starts [app.py:322] and reset to False in the finally clause of the worker [app.py:527]. It must be reset even on failure or no further run can be started
- st.session_state.locked disables every sidebar control and the figure/begin buttons [app.py:112, 146, 151, 156, 167, 172, 205, 220, 590, 628, 655, 664, 680, 706]; it is set True on Begin Writing [app.py:708] and only cleared on validation failure [app.py:317]
- Entries in st.session_state.figures must be dicts with keys "file", "name", "caption" [app.py:126-132, 683-689]; "file" may be a filesystem path string or an uploaded-file object, since the writer branches on isinstance(figure["file"], str) and otherwise calls figure["file"].getvalue() [app.py:407-411]
- st.session_state.run_directory must be set before the gallery, outline, citation and refinement tabs render — each is guarded by st.session_state.get("run_directory") [app.py:230, 253, 802, 886]
- generated_figures is derived state: it is overwritten from plotting_results.json on every gallery render [app.py:230-236], so that file is the source of truth
- Run directory layout: <parent-of-repo-root>/demo_logs/paper_orchestra_run_<YYYYmmdd_HHMMSS>, with raw_materials/ and raw_materials/figures/ inside it [app.py:324-336]; the timestamp granularity is one second [app.py:326]
- The child process is launched with cwd=base_directory (the repo root) and argv[0] pointing at base_directory/paper_writing_cli.py [app.py:339-341, 417]
- The CLI flags must match paper_writing_cli.py's argparse definitions [paper_writing_cli.py:28-84]; --use_plotting is sent as the literal string "True" and is parsed by a lambda accepting "true"/"1"/"yes" [app.py:359-362; paper_writing_cli.py:68-72]
- --latex_template_dir is composed as base_directory/templates/<selected_template>, so selected_template must be one of the two declared names [app.py:150, 346-347]
- --raw_materials_dir must exist on disk before the CLI runs, since the CLI errors out if it is missing [paper_writing_cli.py:95-97]; the frontend guarantees this by creating it beforehand [app.py:334-336, 391-392]
- Content-refinement worklog schema: a JSON object keyed by version key, each entry must expose "round" and an "outcome" drawn from {ACCEPTED_SCORE_INCREASE, ACCEPTED_NEUTRAL_IMPROVEMENT} for the selected version to resolve; optional "scores_before"/"scores_after" maps are read for Overall/Originality/Quality/Clarity [app.py:920-921, 933-949, 963-972]
- Content-refinement version files must be named refined_paper_{version_key}.pdf alongside the worklog [app.py:951]; the initial draft is fixed at initial_draft.pdf and is the fallback source for format refinement V0 [app.py:895-899, 1027-1032]
- Format-refinement worklog schema: a JSON object whose keys are parsed as int(version_key[1:]) [app.py:993], so a key must be a single leading character followed by digits (e.g. "v1"); each entry should carry "formatting_feedback" and may contain "figure_and_tables" inside it [app.py:995-998, 1043-1045]; candidate PDFs must be named formatted_candidate_{version_key}.pdf [app.py:1000]
- send_notification_email returns a 2-tuple (ok, message): (False, "SMTP password not configured.") when SMTP_PASSWORD is unset [frontend_utils.py:29-31], (True, "Email sent successfully!") on success [frontend_utils.py:70], and (False, str(e)) on any exception [frontend_utils.py:71-72]. The caller ignores the return value [app.py:516-520]
- SMTP sender credentials come from SMTP_EMAIL/SMTP_PASSWORD [frontend_utils.py:27-28]; only the password is presence-checked, so a missing SMTP_EMAIL yields a None From header rather than an error [frontend_utils.py:29-31, 36]
- Attachments passed to send_notification_email must be existing file paths — missing files are skipped with a printed warning [frontend_utils.py:53-65]; the caller only appends paths it has already existence-checked [app.py:464-467, 476-478, 506-507]
- Sidebar widget values must be stable across Streamlit reruns because the module re-renders the sidebar on every script run and the pipeline args are captured from those values [app.py:110-187, 338-367]

## Side Effects

- Reads .env from disk via load_dotenv() at import time [app.py:38] and [frontend_utils.py:23]
- Mutates sys.path by appending the repository root so that methods.* and utils.* resolve [app.py:40]
- Applies global Streamlit page configuration and injects raw CSS with unsafe_allow_html=True [app.py:45-51, 53-77]
- Creates directories on disk: run_directory, raw_materials_directory, figures_directory (exist_ok=True) [app.py:334-336] and again inside the worker thread [app.py:385-392]
- Writes idea_sparse.md and experimental_log.md into raw_materials/ from the saved session text [app.py:394-404]
- Copies uploaded figure bytes onto disk: shutil.copy for path-backed figures, open(...,'wb').write(figure['file'].getvalue()) for uploaded ones [app.py:406-411]
- Spawns a child process: subprocess.Popen(sys.executable, '-u', paper_writing_cli.py, ...) with stdout=PIPE and stderr=STDOUT [app.py:413-420]
- Installs a Linux-only parent-death signal in the child via ctypes prctl(1, SIGKILL) as preexec_fn, so the pipeline dies with the Streamlit server [app.py:381-383, 419]
- Runs the pipeline in a background Python thread and attaches the Streamlit script-run context with add_script_run_ctx before start() [app.py:529-542]
- Polls the child stdout line by line and mutates st.session_state.logs / current_step from the worker thread [app.py:426-455]
- Builds a LaTeX source archive on disk: shutil.copytree of latex_writeup into a temp dir, os.remove of template.tex and raw_draft_paper.tex inside that copy, shutil.copy of final_refined_paper.tex to main.tex, and shutil.make_archive producing latex_source.zip in the run directory [app.py:479-508]
- Sends outbound email over SSL via smtplib.SMTP_SSL('smtp.gmail.com', 465), server.login and server.send_message [frontend_utils.py:67-69]; called from app.py after a successful child exit with the final PDF and/or LaTeX zip attached [app.py:457-520]
- Reads result JSON from disk: examples/cvpr_example.json [app.py:121-123], plotting_results.json [app.py:235-236], outline.json and literature_agent_output/citation_map.json via render_json_file [app.py:255-258, 872-880], content_refinement_worklog.json [app.py:920-921], format_refinement_worklog.json [app.py:989-990]
- Reads PDF bytes from disk to serve download buttons [app.py:269-270, 812-814, 1029-1031]
- Builds an in-memory zip of latex_writeup with zipfile.ZipFile over a BytesIO for the download button [app.py:823-841]
- Renders images from disk via st.image for user figures, generated figures and PDF snapshots [app.py:210, 247, 289-293]
- Lists snapshot directories with os.listdir filtered to .jpg/.png and shows only the first three [app.py:281-295]
- Reads uploaded file bytes into session state for the idea and experimental log uploaders [app.py:604-612, 641-649]
- Mutates st.session_state extensively: initialization [app.py:102-104], example load [app.py:124-132], figure caption edits and deletions [app.py:198-225], validation error and run flags [app.py:313-330], log accumulation and step tracking [app.py:440-455], figure append and figure_counter increment [app.py:683-690], Begin Writing snapshot of saved_idea/saved_log and locked/running/hide_inputs [app.py:705-713]
- Triggers Streamlit reruns and blocking sleeps: time.sleep(1)+st.rerun() after example load [app.py:140-141], st.rerun() on validation failure and after thread start [app.py:321, 543], time.sleep(2)+st.rerun() polling loop [app.py:545-546], time.sleep(3)+st.rerun() after adding a figure [app.py:692-693], st.rerun() on figure delete [app.py:225] and after Begin Writing [app.py:713]
- Prints to stdout on the LaTeX-zip failure path [app.py:511] and for missing email attachments [frontend_utils.py:65]
- Loads the environment (.env) and performs external SMTP login/send as the module-level side effect of the notification helper [frontend_utils.py:23, 67-69]

## Verification

- Run: `<test-command>`
