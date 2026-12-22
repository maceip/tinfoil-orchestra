"""Single-defect mutations of a conforming outline, each with the check it should trip."""
import copy


def _find_subsection(outline, title_prefix):
    for si, sec in enumerate(outline.get("section_plan") or []):
        for ui, sub in enumerate(sec.get("subsections") or []):
            if str(sub.get("subsection_title", "")).startswith(title_prefix):
                return si, ui, sec, sub
    raise KeyError(title_prefix)


def m01(outline):
    outline["plotting_plan"][1]["plot_type"] = "chart"
    return "C2_plot_type"


def m02(outline):
    outline["plotting_plan"][0]["aspect_ratio"] = "16:10"
    return "C2_aspect_ratio"


def m03(outline):
    outline["plotting_plan"][0]["data_source"] = "log.md"
    return "C2_data_source"


def m04(outline):
    outline["plotting_plan"][0]["figure_id"] = "Figure_1_tsam_architecture"
    return "C2_figure_id"


def m05(outline):
    outline["plotting_plan"][1]["figure_id"] = outline["plotting_plan"][0]["figure_id"]
    return "C2_figure_id_unique"


def m06(outline):
    outline["plotting_plan"][0]["objective"] = ""
    return "C2_objective"


def m07(outline):
    si, ui, sec, sub = _find_subsection(outline, "3.2")
    sec["subsections"].pop(ui)
    return "C4_orphan_subsection"


def m08(outline):
    si, ui, sec, sub = _find_subsection(outline, "3.3")
    sub["subsection_title"] = "3.2 Multimodal Prompting and Training Objective"
    return "C4_duplicate_numbering"


def _drop_hint(outline, needle):
    for si, sec in enumerate(outline.get("section_plan") or []):
        for ui, sub in enumerate(sec.get("subsections") or []):
            hints = sub.get("citation_hints") or []
            for hi, h in enumerate(list(hints)):
                if needle.lower() in str(h).lower():
                    hints.pop(hi)
                    return


def m09(outline):
    _drop_hint(outline, "Ref-AVS dataset")
    return "C5_citation_coverage"


def m10(outline):
    _drop_hint(outline, "Jaccard Index")
    return "C5_citation_coverage"


def m11(outline):
    _drop_hint(outline, "EEMC")
    return "C5_citation_coverage"


def m12(outline):
    si, ui, sec, sub = _find_subsection(outline, "4.1")
    sub["citation_hints"] = []
    return "C5_citation_coverage"


def m13(outline):
    si, ui, sec, sub = _find_subsection(outline, "4.2")
    sub["citation_hints"][0] = "   "
    return "C3_citation_hints"


def m14(outline):
    si, ui, sec, sub = _find_subsection(outline, "4.3")
    sub["content_bullets"] = []
    return "C3_content_bullets"


def m15(outline):
    si, ui, sec, sub = _find_subsection(outline, "4.2")
    sub["content_bullets"].append("Report an accuracy of 99.9% on the Seen subset.")
    return "C6_numeric_grounding"


def m16(outline):
    subs = outline["intro_related_work_plan"]["related_work_strategy"]["subsections"]
    subs[0]["sota_investigation_mission"] = "Identify the AVS methods evaluated in the log, for work published from 2025-2026."
    return "C7_timeline"


def m17(outline):
    del outline["intro_related_work_plan"]
    return "C1_top_level_keys"


MUTATIONS = [
    ("M01 invalid plot_type", m01, "plot_type set to 'chart'"),
    ("M02 invalid aspect_ratio", m02, "aspect_ratio set to '16:10'"),
    ("M03 invalid data_source", m03, "data_source set to 'log.md'"),
    ("M04 figure_id says Figure", m04, "figure_id prefixed with 'Figure_1_'"),
    ("M05 duplicate figure_id", m05, "second figure reuses the first figure_id"),
    ("M06 empty objective", m06, "objective set to an empty string"),
    ("M07 orphan subsection", m07, "subsection 3.2 deleted, leaving 3.1 alone"),
    ("M08 duplicate numbering", m08, "subsection 3.3 renumbered to 3.2"),
    ("M09 missing dataset hint", m09, "Ref-AVS citation hint removed"),
    ("M10 missing metric hint", m10, "Jaccard Index citation hint removed"),
    ("M11 missing baseline hint", m11, "EEMC citation hint removed"),
    ("M12 emptied hints block", m12, "all citation_hints removed from 4.1"),
    ("M13 blank hint string", m13, "one citation hint replaced with whitespace"),
    ("M14 empty content_bullets", m14, "content_bullets emptied on 4.3"),
    ("M15 ungrounded number", m15, "bullet claims 99.9%, absent from the log"),
    ("M16 timeline breach", m16, "SOTA mission asks for 2025-2026 work"),
    ("M17 missing top-level key", m17, "intro_related_work_plan deleted"),
]


def apply(name, baseline):
    outline = copy.deepcopy(baseline)
    for label, fn, _desc in MUTATIONS:
        if label.startswith(name):
            expected = fn(outline)
            return outline, expected
    raise KeyError(name)
