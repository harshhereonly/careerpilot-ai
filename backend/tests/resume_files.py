"""Build small, real PDF and DOCX resumes in memory for tests."""

import io

SAMPLE_LINES = [
    "Asha Verma",
    "asha.verma@example.test | +91 98765 43210 | github.com/ashaverma",
    "Education",
    "B.Tech in Computer Science, Example Institute of Technology, 2022 - 2026",
    "Skills",
    "Python, FastAPI, React, PostgreSQL, Docker, Git",
    "Projects",
    "- Built a course planner used by 300 students with React and FastAPI",
    "- Designed a PostgreSQL schema and reduced query time by 40%",
    "Experience",
    "- Developed REST APIs during a summer internship at Example Labs, 2025",
    "- Automated test runs in CI and improved release speed by 2x",
    "Achievements",
    "- Won second place at the Example Hackathon 2024 out of 120 teams",
]


def pdf_bytes(lines: list[str] | None = None) -> bytes:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", size=11)
    for line in lines or SAMPLE_LINES:
        pdf.cell(0, 7, line, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def docx_bytes(lines: list[str] | None = None) -> bytes:
    from docx import Document

    document = Document()
    for line in lines or SAMPLE_LINES:
        document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
