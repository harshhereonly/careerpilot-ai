"""Plain, ATS-friendly PDF for a cover letter (fpdf2, no native libraries needed on Render)."""

from datetime import date

from fpdf import FPDF

# fpdf2's built-in fonts are Latin-1 only; map common typography to safe equivalents.
_REPLACE = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2013": "-",
    "\u2014": "-",
    "\u2026": "...",
    "\u2022": "-",
    "\u00a0": " ",
    "\u2192": "->",
    "\u20b9": "INR ",
    "\u20ac": "EUR ",
}


def latin1(text: str) -> str:
    for src, dst in _REPLACE.items():
        text = text.replace(src, dst)
    return text.encode("latin-1", "replace").decode("latin-1")


def render(
    body: str, *, name: str | None, contact_line: str | None, today: date | None = None
) -> bytes:
    pdf = FPDF(format="A4")
    pdf.set_margins(22, 22, 22)
    pdf.set_auto_page_break(auto=True, margin=22)
    pdf.set_title(latin1(f"Cover letter - {name}" if name else "Cover letter"))
    pdf.set_creator("CareerPilot")
    pdf.add_page()
    if name:
        pdf.set_font("Helvetica", style="B", size=14)
        pdf.cell(0, 8, latin1(name), new_x="LMARGIN", new_y="NEXT")
    if contact_line:
        pdf.set_font("Helvetica", size=9)
        pdf.cell(0, 5, latin1(contact_line), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font("Helvetica", size=10)
    pdf.cell(0, 6, (today or date.today()).strftime("%d %B %Y"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font("Helvetica", size=11)
    for paragraph in latin1(body).replace("\r\n", "\n").split("\n\n"):
        pdf.multi_cell(0, 6, paragraph.strip(), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)
    return bytes(pdf.output())
