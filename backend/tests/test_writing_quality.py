import io

from pypdf import PdfReader

from app.modules.writing import pdf, quality

GOOD = (
    "Hi Ana,\n\nI am a third-year computer science student and I built a FastAPI service that "
    "handles course registrations for my college. I read that Acme is expanding its platform "
    "team in Pune, and the work your team does on developer tooling is exactly what I want to "
    "learn. I have used Python and PostgreSQL in two projects and enjoy writing tests.\n\n"
    "Would you be open to a 15-minute chat next week about internships on your team?\n\n"
    "Thank you,\nRavi"
)


def test_good_email_has_no_errors() -> None:
    result = quality.check_email(
        "Internship on Acme's platform team",
        GOOD,
        recipient_first_name="Ana",
        company="Acme",
        grounding_text="15-minute",
    )
    assert [i for i in result["issues"] if i["severity"] == "error"] == []
    assert result["score"] >= 80


def test_problems_are_flagged() -> None:
    body = "Dear Sir/Madam, I increased revenue by 40% at [Company]! Act now!!! [F2]"
    result = quality.check_email(
        "", body, recipient_first_name="Ana", company="Acme", grounding_text="nothing about numbers"
    )
    codes = {i["code"] for i in result["issues"]}
    assert {
        "no_subject",
        "placeholder",
        "citation_left",
        "generic_phrase",
        "exclamations",
        "no_name",
        "no_company",
        "unsupported_number",
        "too_short",
        "no_ask",
    } <= codes
    assert result["score"] == 0


def test_numbers_from_the_facts_are_allowed() -> None:
    result = quality.check_email(
        "Hello",
        GOOD.replace("two projects", "3 years"),
        recipient_first_name="Ana",
        company="Acme",
        grounding_text="(experience) 3 years of tutoring",
    )
    assert "unsupported_number" not in {i["code"] for i in result["issues"]}


def test_pdf_renders_unicode_text_safely() -> None:
    body = (
        "Dear Hiring Manager,\n\nI\u2019m excited \u2014 truly \u2026 \u20b9 \u4f60\u597d."
        "\n\nSincerely,\nRavi"
    )
    data = pdf.render(body, name="Ravi Kumar", contact_line="Pune | +91 90000 00000")
    assert data.startswith(b"%PDF")
    text = PdfReader(io.BytesIO(data)).pages[0].extract_text()
    assert "Ravi Kumar" in text
    assert "I'm excited - truly ..." in text
