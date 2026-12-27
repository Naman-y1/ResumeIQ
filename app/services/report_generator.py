"""Downloadable PDF analysis report builder using ReportLab."""

from __future__ import annotations

import io
from html import escape
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.models.analysis import Analysis

NAVY = colors.HexColor("#0F172A")
SLATE = colors.HexColor("#475569")
MUTED = colors.HexColor("#64748B")
INDIGO = colors.HexColor("#4F46E5")
INDIGO_SOFT = colors.HexColor("#EEF2FF")
SURFACE = colors.HexColor("#F8FAFC")
BORDER = colors.HexColor("#E2E8F0")
EMERALD = colors.HexColor("#059669")
EMERALD_SOFT = colors.HexColor("#ECFDF5")
AMBER = colors.HexColor("#B45309")
AMBER_SOFT = colors.HexColor("#FFFBEB")
ROSE = colors.HexColor("#BE123C")
ROSE_SOFT = colors.HexColor("#FFF1F2")


def _safe(text: Any) -> str:
    return escape(str(text or "").strip())


def _footer_canvas(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.5)
    canvas.line(0.65 * inch, 0.58 * inch, LETTER[0] - 0.65 * inch, 0.58 * inch)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(0.65 * inch, 0.42 * inch, "ResumeIQ — Transparent Resume Alignment Report (Not an official ATS score)")
    canvas.drawRightString(LETTER[0] - 0.65 * inch, 0.42 * inch, f"Page {doc.page}")
    canvas.restoreState()


def generate_analysis_pdf(analysis: Analysis) -> bytes:
    """Render a clean, structured commercial PDF report for a persisted Analysis record."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=LETTER,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.75 * inch,
        title=f"ResumeIQ Report - {analysis.display_title}",
        author="ResumeIQ",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "RIQTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=19,
        leading=24,
        textColor=NAVY,
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "RIQSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=SLATE,
        spaceAfter=12,
    )
    section_heading = ParagraphStyle(
        "RIQSection",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=16,
        textColor=NAVY,
        spaceBefore=14,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "RIQBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.2,
        leading=13.2,
        textColor=NAVY,
        spaceAfter=4,
    )
    muted_style = ParagraphStyle(
        "RIQMuted",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=12,
        textColor=SLATE,
    )
    brand_style = ParagraphStyle(
        "RIQBrand",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        textColor=INDIGO,
        spaceAfter=4,
    )

    story: list[Any] = []
    usable_width = LETTER[0] - 1.3 * inch

    # Header block
    story.append(Paragraph("ResumeIQ  |  Make your next career move count.", brand_style))
    story.append(Paragraph(_safe(analysis.display_title), title_style))

    created_str = analysis.created_at.strftime("%B %d, %Y at %H:%M UTC") if analysis.created_at else ""
    resume_name = analysis.resume.original_filename if analysis.resume else "Uploaded resume"
    story.append(
        Paragraph(
            f"Resume analyzed: <b>{_safe(resume_name)}</b> &nbsp;|&nbsp; Generated: {_safe(created_str)}",
            subtitle_style,
        )
    )

    # Score summary banner table
    score_color = EMERALD if analysis.overall_score >= 75 else (AMBER if analysis.overall_score >= 50 else ROSE)
    kpi_data = [
        [
            Paragraph("<font size='8' color='#64748B'>Overall Alignment</font>", body_style),
            Paragraph("<font size='8' color='#64748B'>Skill Match</font>", body_style),
            Paragraph("<font size='8' color='#64748B'>Keyword Coverage</font>", body_style),
            Paragraph("<font size='8' color='#64748B'>Contextual (TF-IDF)</font>", body_style),
            Paragraph("<font size='8' color='#64748B'>Structure & Evidence</font>", body_style),
        ],
        [
            Paragraph(f"<font size='16' color='{score_color.hexval()}'><b>{analysis.overall_score:.1f}%</b></font>", body_style),
            Paragraph(f"<font size='12'><b>{analysis.skill_match_score:.1f}%</b></font>", body_style),
            Paragraph(f"<font size='12'><b>{analysis.keyword_coverage_score:.1f}%</b></font>", body_style),
            Paragraph(f"<font size='12'><b>{analysis.text_similarity_score:.1f}%</b></font>", body_style),
            Paragraph(f"<font size='12'><b>{analysis.section_completeness_score:.1f}%</b></font>", body_style),
        ],
    ]
    kpi_table = Table(kpi_data, colWidths=[usable_width * 0.24, usable_width * 0.19, usable_width * 0.19, usable_width * 0.19, usable_width * 0.19])
    kpi_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), SURFACE),
            ("BOX", (0, 0), (-1, -1), 0.75, BORDER),
            ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ])
    )
    story.append(kpi_table)
    story.append(Spacer(1, 10))

    # Methodology & disclaimer box
    explanation = analysis.score_explanation_json or {}
    formula_text = explanation.get("formula", "")
    disclaimer_text = explanation.get(
        "disclaimer",
        "ResumeIQ provides a transparent text-and-skill alignment estimate, not an official ATS score or hiring prediction.",
    )
    notice_table = Table(
        [[
            Paragraph(
                f"<b>Scoring formula:</b> {_safe(formula_text)}<br/>"
                f"<b>Important notice:</b> {_safe(disclaimer_text)}",
                muted_style,
            )
        ]],
        colWidths=[usable_width],
    )
    notice_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), INDIGO_SOFT),
            ("BOX", (0, 0), (-1, -1), 0.6, INDIGO),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ])
    )
    story.append(notice_table)

    # Matched & Missing Skills
    matched_skills = analysis.matched_skills
    missing_skills = analysis.missing_skills

    story.append(Paragraph(f"Skill Comparison ({len(matched_skills)} matched, {len(missing_skills)} missing)", section_heading))

    if matched_skills or missing_skills:
        skill_rows = [
            [
                Paragraph("<b>Skill</b>", body_style),
                Paragraph("<b>Category</b>", body_style),
                Paragraph("<b>Importance</b>", body_style),
                Paragraph("<b>Status</b>", body_style),
            ]
        ]
        for skill in matched_skills:
            skill_rows.append([
                Paragraph(_safe(skill.skill_name), body_style),
                Paragraph(_safe(skill.category), muted_style),
                Paragraph(_safe(skill.importance.capitalize()), muted_style),
                Paragraph("<font color='#059669'><b>Matched</b></font>", body_style),
            ])
        for skill in missing_skills:
            skill_rows.append([
                Paragraph(_safe(skill.skill_name), body_style),
                Paragraph(_safe(skill.category), muted_style),
                Paragraph(_safe(skill.importance.capitalize()), muted_style),
                Paragraph("<font color='#BE123C'><b>Missing</b></font>", body_style),
            ])

        skill_table = Table(
            skill_rows,
            colWidths=[usable_width * 0.30, usable_width * 0.34, usable_width * 0.18, usable_width * 0.18],
            repeatRows=1,
        )
        skill_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), SURFACE),
                ("LINEBELOW", (0, 0), (-1, 0), 0.9, NAVY),
                ("LINEBELOW", (0, 1), (-1, -1), 0.4, BORDER),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ])
        )
        story.append(skill_table)
    else:
        story.append(Paragraph("No taxonomy skills were detected in the supplied job description.", muted_style))

    # Keyword coverage summary
    kw = analysis.keyword_analysis_json or {}
    matched_kw = kw.get("matched_keywords") or []
    missing_kw = kw.get("missing_keywords") or []
    story.append(Paragraph("Keyword Coverage", section_heading))
    story.append(
        Paragraph(
            f"<b>Matched keywords ({len(matched_kw)}):</b> {_safe(', '.join(matched_kw) if matched_kw else 'None detected')}",
            body_style,
        )
    )
    story.append(
        Paragraph(
            f"<b>Missing job-description keywords ({len(missing_kw)}):</b> {_safe(', '.join(missing_kw) if missing_kw else 'None')}",
            body_style,
        )
    )

    # Section feedback
    section_feedback = analysis.section_feedback_json or []
    if section_feedback:
        story.append(Paragraph("Resume Section Audit", section_heading))
        sec_rows = [[Paragraph("<b>Section</b>", body_style), Paragraph("<b>Status</b>", body_style), Paragraph("<b>Findings</b>", body_style)]]
        for item in section_feedback:
            st = str(item.get("status", "moderate")).lower()
            st_color = "#059669" if st == "strong" else ("#B45309" if st == "moderate" else "#BE123C")
            sec_rows.append([
                Paragraph(_safe(item.get("section")), body_style),
                Paragraph(f"<font color='{st_color}'><b>{_safe(st.capitalize())}</b></font>", body_style),
                Paragraph(_safe(item.get("detail")), muted_style),
            ])
        sec_table = Table(sec_rows, colWidths=[usable_width * 0.24, usable_width * 0.14, usable_width * 0.62], repeatRows=1)
        sec_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), SURFACE),
                ("LINEBELOW", (0, 0), (-1, 0), 0.9, NAVY),
                ("LINEBELOW", (0, 1), (-1, -1), 0.4, BORDER),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ])
        )
        story.append(sec_table)

    # Improvement Suggestions
    suggestions = analysis.suggestions_json or []
    story.append(Paragraph("Evidence-Based Improvement Suggestions", section_heading))
    story.append(
        Paragraph(
            "Reminder: Apply these recommendations truthfully using verified skills and real accomplishments. Never fabricate experience.",
            muted_style,
        )
    )
    story.append(Spacer(1, 6))

    for idx, suggestion in enumerate(suggestions, start=1):
        prio = str(suggestion.get("priority", "medium")).upper()
        prio_bg = ROSE_SOFT if prio == "HIGH" else (AMBER_SOFT if prio == "MEDIUM" else EMERALD_SOFT)
        prio_fg = "#BE123C" if prio == "HIGH" else ("#B45309" if prio == "MEDIUM" else "#059669")
        card = Table(
            [[
                Paragraph(
                    f"<font color='{prio_fg}'><b>[{_safe(prio)} PRIORITY]</b></font> "
                    f"<b>{idx}. {_safe(suggestion.get('title'))}</b> "
                    f"<font color='#64748B'>({_safe(suggestion.get('category'))})</font><br/>"
                    f"<b>Evidence:</b> {_safe(suggestion.get('evidence'))}<br/>"
                    f"<b>Recommended action:</b> {_safe(suggestion.get('action'))}",
                    body_style,
                )
            ]],
            colWidths=[usable_width],
        )
        card.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), prio_bg),
                ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 9),
            ])
        )
        story.append(card)
        story.append(Spacer(1, 6))

    doc.build(story, onFirstPage=_footer_canvas, onLaterPages=_footer_canvas)
    return buffer.getvalue()
