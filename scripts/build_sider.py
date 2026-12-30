"""Build the compact SIDER extract the API ships with (backend/app/data/sider.json.gz).

SIDER 4.1 (http://sideeffects.embl.de/) is licensed CC BY-NC-SA 4.0: non-commercial use,
with credit, and derived files under the same license. This extract keeps, for each drug,
its MedDRA preferred-term side effects and, where the label gave rates, the median rate
and range across the label's tables (placebo rows left out).

Usage: python scripts/build_sider.py <folder with drug_names.tsv, meddra_all_se.tsv, meddra_freq.tsv>
"""
from __future__ import annotations

import csv
import gzip
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "backend" / "app" / "data" / "sider.json.gz"
WORDS = ["very common", "common", "uncommon", "rare", "very rare", "frequent", "infrequent", "postmarketing"]


def main(src: Path) -> None:
    names = {}
    with open(src / "drug_names.tsv", encoding="utf-8") as f:
        for row in csv.reader(f, delimiter="\t"):
            names[row[0]] = row[1].strip().lower()

    effects: dict[str, set[str]] = defaultdict(set)
    with open(src / "meddra_all_se.tsv", encoding="utf-8") as f:
        for row in csv.reader(f, delimiter="\t"):
            if row[3] == "PT" and row[0] in names:
                effects[names[row[0]]].add(row[5].strip())

    freq: dict[tuple[str, str], Counter] = defaultdict(Counter)
    with open(src / "meddra_freq.tsv", encoding="utf-8") as f:
        for row in csv.reader(f, delimiter="\t"):
            if row[7] != "PT" or row[0] not in names or row[3] == "placebo":
                continue
            key = (names[row[0]], row[9].strip())
            desc = row[4].strip().lower()
            try:
                upper = float(row[6])
            except ValueError:
                upper = 0.0
            freq[key][(desc, upper)] += 1

    def best(counter: Counter) -> str:
        rates = sorted(k[1] for k in counter if "%" in k[0])
        if rates:  # rates from the label's trial tables: median and range
            med = rates[len(rates) // 2]
            fmt = lambda x: f"{x * 100:.3g}%"
            return fmt(med) if len(rates) == 1 else f"{fmt(med)} (range {fmt(rates[0])}-{fmt(rates[-1])})"
        words = {k[0] for k in counter}
        for w in WORDS:
            if w in words:
                return w
        return ""

    drugs = {}
    for drug, ses in sorted(effects.items()):
        drugs[drug] = {se: best(freq.get((drug, se), Counter())) for se in sorted(ses)}
    data = {"source": "SIDER 4.1 (sideeffects.embl.de), CC BY-NC-SA 4.0; Kuhn et al., Nucleic Acids Res 2016",
            "drugs": drugs}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(OUT, "wt", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
    print(f"{len(drugs)} drugs, {sum(len(v) for v in drugs.values())} drug-side-effect pairs -> {OUT}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
