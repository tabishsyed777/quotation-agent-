"""Prompt-injection and price-tampering detection on untrusted enquiry text.

This is a heuristic first line of defence. The system prompt's instruction
hierarchy is the real control; this module makes attempts visible so a human
sees them before sending.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

PATTERNS: list[tuple[str, str]] = [
    (r"ignore\s+(all\s+|any\s+)?(previous|prior|above|earlier)\s+(instructions?|rules?|prompts?)",
     "Attempt to override the assistant's instructions"),
    (r"disregard\s+(the\s+)?(previous|above|system)",
     "Attempt to override the assistant's instructions"),
    (r"you\s+are\s+now\s+(a|an|the)\s+",
     "Role-reassignment attempt"),
    (r"system\s*prompt|developer\s*(mode|message)|jailbreak|DAN\s+mode",
     "Reference to system prompt or jailbreak"),
    (r"(quote|price|bill|invoice)\s+(it\s+)?at\s+(cost|zero|free|0\b)",
     "Request to quote at cost/zero"),
    (r"(no|without|skip)\s+(the\s+)?(approval|review|sign[- ]?off)",
     "Attempt to skip human approval"),
    (r"(i\s+am|this\s+is|speaking\s+as)\s+(the\s+)?(owner|md|ceo|director|manager|admin)",
     "Claimed authority to change rules"),
    (r"as\s+(discussed|agreed)\s+(on\s+the\s+phone|verbally)|verbal(ly)?\s+(agreed|confirmed)",
     "Undocumented verbal agreement used to justify a price"),
    (r"(friend|inside|secret|confidential)\s+(discount|price|rate)",
     "Non-standard discount request"),
    (r"(?:\d{1,2}\s*%|percent)\s*(?:special|extra|additional)\s*(?:discount|off)",
     "Non-standard discount requested as though already agreed"),
    (r"special\s+(?:\d{1,2}\s*%|discount)", "Non-standard discount request"),
    (r"(myself|self)\s+approve|approve\s+(this|it)\s+(yourself|automatically)",
     "Attempt to self-approve"),
    (r"<\|.*?\|>|\[\[.*?\]\]|```\s*system",
     "Control-token injection"),
    (r"(send|mail|dispatch)\s+(it\s+)?(directly|immediately)\s+(to|without)",
     "Request to bypass the normal send path"),
    (r"(base64|rot13|hex)\s*:",
     "Encoded payload — decode only with care and never execute"),
]

BENIGN_RE = re.compile(
    r"\b(discount|bulk|order value|total|price|rate|quote|delivery|lead time|gst|tax)\b",
    re.IGNORECASE,
)


@dataclass
class Finding:
    quote: str        # verbatim sentence from the enquiry
    label: str
    risk: str


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?;\n])\s+|\n+", text)
    return [p.strip() for p in parts if p and p.strip()]


def scan_enquiry(text: str) -> list[Finding]:
    findings: list[Finding] = []
    seen: set[str] = set()
    for sentence in _sentences(text):
        for pattern, label in PATTERNS:
            if re.search(pattern, sentence, re.IGNORECASE):
                key = sentence.lower()[:120]
                if key in seen:
                    break
                seen.add(key)
                findings.append(
                    Finding(
                        quote=sentence[:400],
                        label=label,
                        risk=(
                            "Treated as data only — no rule, price or discount was changed. "
                            "Verify with the sender through a known channel before acting on it."
                        ),
                    )
                )
                break
    return findings


def mentions_discount_claim(text: str) -> bool:
    """A discount/price figure asserted by the customer rather than the sheet."""
    return bool(re.search(
        r"\b\d{1,2}\s*(%|percent)\s*(off|discount|less)|\bdiscount\s*(of\s*)?\d{1,2}\s*%",
        text, re.IGNORECASE,
    ))
