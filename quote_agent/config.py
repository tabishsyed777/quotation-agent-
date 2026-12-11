"""Load and validate the business-rules configuration."""

from __future__ import annotations

import json
from pathlib import Path

REQUIRED_TOP = [
    "company", "currency", "discount", "freight",
    "payment_terms", "validity_days", "approval",
]

PLACEHOLDER = "["


class ConfigError(ValueError):
    pass


def _find_placeholders(obj, path="") -> list[str]:
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.startswith("_"):       # _comment / documentation keys
                continue
            found += _find_placeholders(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            found += _find_placeholders(v, f"{path}[{i}]")
    elif isinstance(obj, str) and PLACEHOLDER in obj:
        found.append(path)
    return found


def load_config(path: str | Path) -> dict:
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"config not found: {path}")
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ConfigError(f"config is not valid JSON: {e}") from e

    missing = [k for k in REQUIRED_TOP if k not in cfg]
    if missing:
        raise ConfigError(f"config missing required sections: {', '.join(missing)}")

    for k in ("above_amount", "approver"):
        if k not in cfg["approval"]:
            raise ConfigError(f"config.approval.{k} is required")

    if not cfg["discount"].get("slabs"):
        raise ConfigError("config.discount.slabs must contain at least one slab")

    slabs = sorted(cfg["discount"]["slabs"], key=lambda s: float(s["min_value"]))
    for prev, cur in zip(slabs, slabs[1:]):
        if float(prev.get("max_value") or 1e18) > float(cur["min_value"]):
            raise ConfigError(
                "discount slabs overlap or are not ascending: "
                f"{prev} then {cur}"
            )

    # Working calendar (optional). A calendar we cannot read is refused here,
    # not defaulted: wrong holidays produce wrong delivery dates.
    if "calendar" in cfg:
        from .leadtime import CalendarError, calendar_from_config
        try:
            calendar_from_config(cfg)
        except CalendarError as e:
            raise ConfigError(f"config.calendar: {e}") from e

    if cfg["freight"]["mode"] in ("flat", "free_above") and cfg["freight"].get("flat_amount") is None:
        raise ConfigError("freight.flat_amount is required for flat/free_above modes")

    return cfg


def validate_config(path: str | Path) -> list[str]:
    """Return placeholder warnings (template not yet filled)."""
    cfg = load_config(path)
    return _find_placeholders(cfg)
