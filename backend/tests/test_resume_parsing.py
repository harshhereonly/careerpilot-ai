import io
import zipfile

import pytest

from app.core.errors import InvalidRequestError
from app.modules.resumes import analysis, parsing
from tests.resume_files import docx_bytes, pdf_bytes


def test_type_comes_from_bytes_not_names() -> None:
    assert parsing.detect_kind(pdf_bytes()) == "pdf"
    assert parsing.detect_kind(docx_bytes()) == "docx"
    with pytest.raises(InvalidRequestError):
        parsing.detect_kind(b"MZ\x90\x00 an executable pretending to be a pdf")
    other_zip = io.BytesIO()
    with zipfile.ZipFile(other_zip, "w") as archive:
        archive.writestr("hello.txt", "not a word document")
    with pytest.raises(InvalidRequestError):
        parsing.detect_kind(other_zip.getvalue())


@pytest.mark.parametrize("make", [pdf_bytes, docx_bytes])
def test_text_and_literal_extraction(make: object) -> None:
    data = make()  # type: ignore[operator]
    text = parsing.extract_text(parsing.detect_kind(data), data)
    found = parsing.extract(text)
    assert found.name_guess == "Asha Verma"
    assert found.emails == ["asha.verma@example.test"]
    assert any("98765" in phone for phone in found.phones)
    assert any("github.com/ashaverma" in link for link in found.links)
    assert {"education", "skills", "projects", "experience", "achievements"} <= set(found.sections)
    assert "Python" in found.skills["language"]
    assert {"FastAPI", "React"} <= set(found.skills["framework"])
    # Every reported skill literally appears in the text.
    for skills in found.skills.values():
        for skill in skills:
            assert skill.lower() in text.lower()


def test_unreadable_files_are_reported_not_guessed() -> None:
    with pytest.raises(parsing.ParseError):
        parsing.extract_text("pdf", b"%PDF-1.4 garbage")
    with pytest.raises(parsing.ParseError):
        parsing.extract_text("pdf", pdf_bytes(["Hi"]))


def test_fact_candidates_are_resume_lines() -> None:
    data = pdf_bytes()
    text = parsing.extract_text("pdf", data)
    sections = parsing.extract(text).sections
    facts = parsing.fact_candidates(sections)
    categories = {category for category, _ in facts}
    assert {"education", "project", "experience", "award"} <= categories
    for _, line in facts:
        assert line in text
        assert not line.startswith("-")


def test_rule_analysis_is_explainable() -> None:
    text = parsing.extract_text("pdf", pdf_bytes())
    result = analysis.analyze(text, parsing.extract(text))
    assert result["method"] == "rules"
    assert result["checks"]["education"] is True
    assert result["checks"]["code_link"] is True
    assert 0 <= result["completeness"] <= 100
    assert "not a hiring prediction" in result["note"]

    bare = "Some Person\nI like computers and want a job in technology please. " * 3
    weak = analysis.analyze(bare, parsing.extract(bare))
    assert weak["checks"]["education"] is False
    assert any("Education" in s for s in weak["suggestions"])
