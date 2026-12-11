"""Optional LLM extraction adapter.

The deterministic parser in `enquiry.py` is the default and needs no network.
When an LLM is available, this module builds the full prompt and validates the
model's extraction against the enquiry text before it can reach pricing. The
model never computes money — `pricing.py` does that from the sheet.

Usage (with any chat-completion client you supply):

    from quote_agent import llm
    bundle = llm.build_bundle(enquiry_text, sheet_items, cfg)
    raw = my_client.complete(bundle["system"], bundle["user"])
    enquiry = llm.parse_model_output(raw, enquiry_text)   # validates
"""

from __future__ import annotations

import json
from pathlib import Path

from .enquiry import Enquiry, ExtractedItem, extract_enquiry
from .enquiry import build_prompt_bundle, validate_extraction

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "system_prompt.md"


def load_system_prompt(cfg: dict) -> str:
    text = PROMPT_PATH.read_text(encoding="utf-8")
    for token, value in {
        "{company_name}": cfg["company"]["name"],
        "{company_role}": cfg["company"].get("role", "supplier"),
        "{company_products}": cfg["company"].get("products", "products"),
    }.items():
        text = text.replace(token, value)
    return text


def build_bundle(enquiry_text: str, sheet_items: list, cfg: dict) -> dict:
    return {
        "system": load_system_prompt(cfg),
        "user": json.dumps(build_prompt_bundle(enquiry_text, [i.to_dict() for i in sheet_items], cfg),
                           indent=2, ensure_ascii=False),
        "schema_file": "schemas/quote_draft.schema.json",
    }


def parse_model_output(raw: str, enquiry_text: str) -> Enquiry:
    """Parse the model's JSON, validate it against the source text, and fall
    back to the deterministic parser on any doubt. No partial trust."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return extract_enquiry(enquiry_text)

    data.setdefault("raw_text", enquiry_text)
    cleaned, problems = validate_extraction(data)
    if problems:
        fallback = extract_enquiry(enquiry_text)
        fallback.notes.append(
            "Model extraction rejected and replaced by the deterministic parser: "
            + "; ".join(problems[:5])
        )
        return fallback

    return Enquiry(
        customer_name=cleaned.get("customer_name"),
        contact_person=cleaned.get("contact_person"),
        contact_email=cleaned.get("contact_email"),
        contact_phone=cleaned.get("contact_phone"),
        delivery_location=cleaned.get("delivery_location"),
        required_date=cleaned.get("required_date"),
        required_date_raw=cleaned.get("required_date_raw"),
        language=cleaned.get("language") or "en",
        items=[ExtractedItem(**i) for i in cleaned.get("items", [])],
        raw_text=enquiry_text,
    )
