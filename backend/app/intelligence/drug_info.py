"""Medicine facts shown to clinicians, each with its source."""
from __future__ import annotations

from urllib.parse import quote

from .side_effect_rules import match_rule

RULE_SOURCE = ("Curated drug-class side-effect table from the T2DM medication-safety screening "
               "project (clinician-written vignettes, IEEE Healthcon 2026)")


def drug_info(name: str, rxcui: str | None = None) -> dict:
    rule = match_rule(name)
    info = {
        "name": name,
        "rxcui": rxcui,
        "drug_class": rule.get("label", "") if rule else "",
        "common_side_effects": list(rule.get("common", [])) if rule else [],
        "important_side_effects": list(rule.get("important", [])) if rule else [],
        "side_effect_source": RULE_SOURCE if rule else None,
        "links": [
            {"label": "FDA label (DailyMed)",
             "url": f"https://dailymed.nlm.nih.gov/dailymed/search.cfm?labeltype=all&query={quote(name)}"},
        ],
    }
    if rxcui:
        info["links"].append({"label": "RxNorm (RxNav)",
                              "url": f"https://mor.nlm.nih.gov/RxNav/search?searchBy=RXCUI&searchTerm={quote(rxcui)}"})
    return info
