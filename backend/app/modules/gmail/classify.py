"""Rule-based reply classification. Transparent and predictable; the user can override it."""

import re

RULES: tuple[tuple[str, float, tuple[str, ...]], ...] = (
    (
        "unsubscribe",
        0.9,
        (
            r"\bunsubscribe\b",
            r"\bremove me\b",
            r"\bstop (?:emailing|contacting|messaging)\b",
            r"\bdo not (?:contact|email)\b",
            r"\bdon'?t (?:contact|email)\b",
            r"\bplease stop\b",
            r"\btake me off\b",
        ),
    ),
    (
        "out_of_office",
        0.85,
        (
            r"\bout of (?:the )?office\b",
            r"\bautomatic reply\b",
            r"\bauto[- ]?reply\b",
            r"\bon (?:annual |parental )?leave\b",
            r"\bon vacation\b",
            r"\blimited access to email\b",
        ),
    ),
    (
        "referral",
        0.7,
        (
            r"\breach out to\b",
            r"\bcontact (?:my colleague|our recruiter|the recruiter)\b",
            r"\bcc'?(?:ing|ed)\b",
            r"\bforward(?:ed|ing)? (?:this|your)\b",
            r"\bright person\b",
            r"\bloop(?:ing|ed)? in\b",
        ),
    ),
    (
        "negative",
        0.75,
        (
            r"\bnot interested\b",
            r"\bno (?:open )?(?:positions|openings|roles)\b",
            r"\bnot hiring\b",
            r"\bunfortunately\b",
            r"\bnot (?:a )?(?:good )?fit\b",
            r"\bdecided to (?:move forward|go) with other\b",
            r"\bwill not be moving forward\b",
        ),
    ),
    (
        "positive",
        0.7,
        (
            r"\bhappy to\b",
            r"\bwould love to\b",
            r"\blet'?s (?:chat|talk|connect|set up)\b",
            r"\bsounds good\b",
            r"\bschedule\b",
            r"\bcalendly\b",
            r"\bavailable\b",
            r"\bsend (?:me )?your (?:resume|cv)\b",
            r"\binterested in (?:speaking|talking)\b",
        ),
    ),
)
BOUNCE_SENDERS = ("mailer-daemon", "postmaster")
BOUNCE_SUBJECTS = (
    r"delivery status notification",
    r"undeliver",
    r"mail delivery (?:failed|subsystem)",
    r"returned mail",
    r"delivery has failed",
    r"address not found",
)


def classify(
    sender: str, subject: str, text: str, auto_submitted: str | None = None
) -> tuple[str, float]:
    s = subject.lower()
    if any(b in sender for b in BOUNCE_SENDERS) or any(re.search(p, s) for p in BOUNCE_SUBJECTS):
        return "bounce", 0.95
    auto = bool(auto_submitted and auto_submitted.lower() != "no")
    if auto and re.search(r"out of (?:the )?office|automatic reply|auto", f"{s} {text.lower()}"):
        return "out_of_office", 0.9
    haystack = f"{s}\n{text.lower()}"
    for label, confidence, patterns in RULES:
        if any(re.search(p, haystack) for p in patterns):
            return label, confidence
    return "other", 0.4
