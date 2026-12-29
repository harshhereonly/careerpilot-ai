"""Rule-based quality checks for generated emails and cover letters.

They flag problems for the reviewer; they never block a human from editing and approving.
"""

import re
from typing import Any

SPAM_PHRASES = (
    "act now",
    "guaranteed",
    "100%",
    "risk-free",
    "urgent",
    "click here",
    "limited time",
    "dear sir/madam",
    "to whom it may concern",
    "i am writing to express my interest",
)
PLACEHOLDER = re.compile(
    r"\[[^\]]{2,40}\]|\{\{[^}]+\}\}|<[A-Z][A-Z _]{2,30}>|XXX|lorem ipsum", re.I
)
CITATION = re.compile(r"\[(?:[PFR]\d+)(?:\s*,\s*[PFR]\d+)*\]")
NUMBER_CLAIM = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:%|(?:percent|x|users|customers|people|clients|years?)\b)", re.I
)


def _issue(code: str, severity: str, message: str) -> dict[str, str]:
    return {"code": code, "severity": severity, "message": message}


def check_email(
    subject: str,
    body: str,
    *,
    recipient_first_name: str | None,
    company: str | None,
    grounding_text: str = "",
    min_words: int = 60,
    max_words: int = 220,
) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    words = len(body.split())
    text = f"{subject}\n{body}"
    lower = text.lower()
    if not subject.strip():
        issues.append(_issue("no_subject", "error", "The subject is empty."))
    elif len(subject) > 80:
        issues.append(_issue("long_subject", "warning", "Subjects over 80 characters get cut off."))
    if words < min_words:
        issues.append(_issue("too_short", "warning", f"Only {words} words; it may feel abrupt."))
    if words > max_words:
        issues.append(_issue("too_long", "warning", f"{words} words; aim for under {max_words}."))
    if PLACEHOLDER.search(text):
        issues.append(_issue("placeholder", "error", "Contains a placeholder such as [Name]."))
    if CITATION.search(text):
        issues.append(
            _issue("citation_left", "error", "Remove the fact ids like [F1] before sending.")
        )
    for phrase in SPAM_PHRASES:
        if phrase in lower:
            issues.append(_issue("generic_phrase", "warning", f"Avoid \u201c{phrase}\u201d."))
    if text.count("!") > 2:
        issues.append(_issue("exclamations", "warning", "Too many exclamation marks."))
    if len(re.findall(r"https?://", body)) > 2:
        issues.append(_issue("links", "warning", "More than two links can look like spam."))
    if recipient_first_name and recipient_first_name.lower() not in lower:
        issues.append(_issue("no_name", "warning", "It does not address the recipient by name."))
    if company and company.lower() not in lower:
        issues.append(_issue("no_company", "warning", "It does not mention the company."))
    if grounding_text:
        known = grounding_text.lower()
        for claim in NUMBER_CLAIM.findall(body):
            if claim.lower() not in known:
                issues.append(
                    _issue(
                        "unsupported_number", "error", f"\u201c{claim}\u201d is not in your facts."
                    )
                )
    if not re.search(r"\?|\b(?:would you|could we|open to|happy to|let me know)\b", lower):
        issues.append(_issue("no_ask", "warning", "There is no clear question or next step."))
    errors = sum(i["severity"] == "error" for i in issues)
    warnings = len(issues) - errors
    return {"score": max(0, 100 - 25 * errors - 8 * warnings), "words": words, "issues": issues}


def check_letter(body: str, *, company: str | None, grounding_text: str = "") -> dict[str, Any]:
    result = check_email(
        "Cover letter",
        body,
        recipient_first_name=None,
        company=company,
        grounding_text=grounding_text,
        min_words=180,
        max_words=450,
    )
    result["issues"] = [i for i in result["issues"] if i["code"] not in ("no_ask", "links")]
    errors = sum(i["severity"] == "error" for i in result["issues"])
    result["score"] = max(0, 100 - 25 * errors - 8 * (len(result["issues"]) - errors))
    return result
