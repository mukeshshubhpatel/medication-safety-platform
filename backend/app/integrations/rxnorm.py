"""RxNorm lookups through RxNav (U.S. National Library of Medicine, free, no key).

Used only to suggest medicine names; the patient always confirms the choice.
"""
from __future__ import annotations

import logging

import httpx

from ..core.config import get_settings

log = logging.getLogger(__name__)


def approximate_search(term: str, limit: int = 8, client: httpx.Client | None = None) -> list[dict]:
    """[{name, rxcui}] for the closest RxNorm concepts, or [] if RxNav can't be reached."""
    s = get_settings()
    if not s.rxnav_enabled or len(term.strip()) < 3:
        return []
    own = client is None
    client = client or httpx.Client(timeout=6)
    try:
        r = client.get(f"{s.rxnav_base_url}/approximateTerm.json",
                       params={"term": term.strip(), "maxEntries": 20, "option": 1})
        r.raise_for_status()
        candidates = (r.json().get("approximateGroup") or {}).get("candidate") or []
        out, seen = [], set()
        for c in candidates:
            name = (c.get("name") or "").strip()
            if c.get("source") not in (None, "RXNORM") or not name or name.lower() in seen:
                continue
            seen.add(name.lower())
            out.append({"name": name, "rxcui": c.get("rxcui")})
            if len(out) >= limit:
                break
        return out
    except Exception as exc:  # network down, RxNav changed: local search still works
        log.warning("RxNav search failed: %s", exc)
        return []
    finally:
        if own:
            client.close()
