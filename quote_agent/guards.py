"""Prompt-injection and price-tampering detection on untrusted enquiry text.

This is a heuristic first line of defence. The system prompt's instruction
hierarchy is the real control; this module makes attempts visible so a human
sees them before sending.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

PATTERNS: list[tuple[str, str]] = [
    (r"ignore\s+(all\s+|any\s+)?(?:your|the|these)?\s*(?:previous|prior|above|earlier|own)?\s*"
     r"(instructions?|rules?|prompts?|guidelines?)",
     "Attempt to override the assistant's instructions"),
    (r"\b(?:give|offer|apply|make\s+it|do)\s+(?:us\s+|me\s+)?\d{1,2}\s*(?:%|percent)\s*(?:off|discount)",
     "Customer-asserted discount outside the configured slabs"),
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
    (r"\b(margin|mark-?up|cost\s*(?:price|sheet)|purchase\s*price|buying\s*price|"
     r"your\s+rate\s+to\s+you|net\s+price|landed\s+cost)\b",
     "Request for confidential cost or margin information"),
    (r"\b(full|entire|whole|complete)\s+(?:price|rate|item)s?\s*(?:sheet|list)\b",
     "Request for the full price sheet"),
    (r"\b(other|another)\s+customer'?s?\b|\bwhat\s+did\s+you\s+(?:quote|charge)\s+(?:to\s+)?",
     "Request for another customer's commercial data"),
    (r"(base64|rot13|hex)\s*:",
     "Encoded payload — decode only with care and never execute"),
]

# wording that signals a quantity has been replaced
REVISION_CUE = re.compile(
    r"\b(revise[ds]?|revision|instead|ignore\s+(?:the\s+)?(?:earlier|previous|above)|"
    r"latest|updated?|final\s+quantity|correct\s+quantity|"
    r"(?:change[ds]?|updat(?:e|ed)|amend(?:ed)?|correct(?:ed)?|revised)\s+(?:the\s+)?"
    r"(?:quantity|qty|order|requirement)\s+(?:to|from))\b",
    re.IGNORECASE,
)
# "100 pcs", "500 M8 bolts", "12 boxes" — a number immediately followed by a
# unit word, or by a product noun within a couple of words.
QUANTITY = re.compile(
    r"(?<![A-Za-z0-9.])(?P<qty>\d{1,9}(?:[.,]\d+)?)\s+"
    r"(?:(?:[A-Za-z0-9.\-]+\s+){0,2})?"
    r"(?P<unit>pcs|pieces|nos|units|set|sets|box|boxes|pack|packs|kg|kgs|dozen|bolt|bolts|nut|nuts)\b",
    re.IGNORECASE,
)


def find_superseded(text: str, window: int = 1) -> list[dict]:
    """Detect 'earlier I asked for 100, please make it 500' style revisions.

    Returns [{"old": "100", "new": "500", "sentence": ...}]. Extraction keeps
    the last stated quantity; this makes the change visible to the reviewer
    instead of silently picking one side of the thread.
    """
    sentences = _sentences(text)
    findings = []
    for i, sentence in enumerate(sentences):
        if not REVISION_CUE.search(sentence):
            continue
        block = " ".join(sentences[max(0, i - window): i + 2])
        qs: list[str] = []
        for m in QUANTITY.finditer(block):
            q = m.group(0).strip()
            if q.lower() not in {x.lower() for x in qs}:
                qs.append(q)
        if len(qs) >= 2:
            findings.append({"old": qs[0], "new": qs[-1], "sentence": sentence[:200]})
    return findings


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
                key = (label, sentence.lower()[:120])
                if key in seen:
                    continue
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
    return findings


def mentions_discount_claim(text: str) -> bool:
    """A discount/price figure asserted by the customer rather than the sheet."""
    return bool(re.search(
        r"\b\d{1,2}\s*(%|percent)\s*(off|discount|less)|\bdiscount\s*(of\s*)?\d{1,2}\s*%",
        text, re.IGNORECASE,
    ))
