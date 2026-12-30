"""FDA drug labels through openFDA (U.S. FDA, public domain, free, no key needed).

Only the safety sections are kept (boxed warning, warnings, adverse reactions,
drug interactions), split into short chunks that the evidence search can rank.
"""
from __future__ import annotations

import logging
import re

import httpx

from ..core.config import get_settings

log = logging.getLogger(__name__)

SECTIONS = [  # (openFDA field, title shown to clinicians)
    ("boxed_warning", "Boxed warning"),
    ("warnings_and_cautions", "Warnings and precautions"),
    ("warnings", "Warnings"),
    ("precautions", "Precautions"),
    ("adverse_reactions", "Adverse reactions"),
    ("drug_interactions", "Drug interactions"),
]
CHUNK_CHARS = 600
MAX_CHUNKS = 160


def normalise(name: str) -> str:
    """'Glipizide 5 mg tablet (Glucotrol)' -> 'glipizide'."""
    n = re.sub(r"\(.*?\)", " ", name.lower())
    n = re.split(r"\d", n, maxsplit=1)[0]
    n = re.sub(r"\b(tablets?|capsules?|oral|injection|solution|er|xr|xl|sr|extended release)\b", " ", n)
    words = re.sub(r"[^a-z\- ]", " ", n).split()
    return " ".join(words) if words else name.lower().strip()


def chunk_text(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    sentences = re.split(r"(?<=[.;])\s+(?=[A-Z0-9(])", text)
    chunks, cur = [], ""
    for s in sentences:
        if cur and len(cur) + len(s) > CHUNK_CHARS:
            chunks.append(cur.strip())
            cur = ""
        cur += " " + s
        while len(cur) > CHUNK_CHARS * 2:  # one very long "sentence" (a table): cut it
            chunks.append(cur[:CHUNK_CHARS].strip())
            cur = cur[CHUNK_CHARS:]
    if cur.strip():
        chunks.append(cur.strip())
    return chunks


def label_url(set_id: str) -> str:
    return f"https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={set_id}" if set_id else ""


def fetch_label(name: str, client: httpx.Client | None = None) -> dict | None:
    """{set_id, title, effective_time, chunks:[{id, section, text}]} or None (not found or unreachable)."""
    s = get_settings()
    key = normalise(name)
    if not s.openfda_enabled or len(key) < 3:
        return None
    own = client is None
    client = client or httpx.Client(timeout=10)
    try:
        for term in dict.fromkeys([key, key.split()[0]]):
            q = f'openfda.generic_name:"{term}" OR openfda.brand_name:"{term}" OR openfda.substance_name:"{term}"'
            r = client.get(f"{s.openfda_base_url}/drug/label.json", params={"search": q, "limit": 10})
            if r.status_code == 404:
                continue
            r.raise_for_status()
            results = [x for x in r.json().get("results", []) if x.get("adverse_reactions")]
            if not results:
                continue
            # Prefer a single-ingredient label, then the most recent one.
            results.sort(key=lambda x: (len((x.get("openfda") or {}).get("generic_name", [""])[0].split(" and ")),
                                        -int(x.get("effective_time", "0") or 0)))
            lab = results[0]
            chunks = []
            for field, title in SECTIONS:
                for part in lab.get(field) or []:
                    for text in chunk_text(part):
                        chunks.append({"id": len(chunks), "section": title, "text": text})
            of = lab.get("openfda") or {}
            title = ", ".join((of.get("brand_name") or [])[:1] + (of.get("generic_name") or [])[:1]) or term
            return {"set_id": lab.get("set_id", ""), "title": title[:300],
                    "effective_time": lab.get("effective_time", ""), "chunks": chunks[:MAX_CHUNKS]}
        return None
    except Exception as exc:  # openFDA down or changed: the rest of the evidence still works
        log.warning("openFDA label fetch failed for %s: %s", name, exc)
        return None
    finally:
        if own:
            client.close()
