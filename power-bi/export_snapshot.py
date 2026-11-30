"""Embed the validated OpenFEMA capture in the Power BI project."""

import base64
import csv
import io
from pathlib import Path
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from awards import CATEGORIES, load_awards
from check import june_comparison, reconcile, round_dollars


def expression(name, fields, rows):
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow(fields)
    writer.writerows(rows)
    compressor = zlib.compressobj(wbits=-15)
    payload = compressor.compress(output.getvalue().encode("utf-8")) + compressor.flush()
    encoded = base64.b64encode(payload).decode("ascii")
    return f'expression {name} = "{encoded}"\n'


def main():
    source = ROOT / "data"
    records, _ = load_awards(source / "openfema")
    snapshots = reconcile(records, source)
    june = june_comparison(records, source)
    for code, amount in june["category_cents"].items():
        if round_dollars(amount) != june["published_category_dollars"][code]:
            raise ValueError(f"June does not reconcile for category {code}")
    snapshots.append(june)

    summary = []
    ledger = []
    for snapshot in snapshots:
        cutoff = snapshot["cutoff"]
        paper = snapshot["published_source"]
        whole_dollars = snapshot["published_precision"] == "dollar"
        for code, rebuilt in snapshot["category_cents"].items():
            published = snapshot["published_category_dollars"][code] * 100 if whole_dollars else rebuilt
            comparable = round_dollars(rebuilt) * 100 if whole_dollars else rebuilt
            summary.append((
                cutoff, f"{code} · {CATEGORIES[code]}", rebuilt, published,
                comparable - published, snapshot["published_precision"],
                ", ".join(map(str, paper["printed_pages"])), paper["url"],
            ))
        for row in records:
            code = row["category_code"]
            ledger.append((
                cutoff, str(row["worksheet"]), f"{code} · {CATEGORIES[code]}",
                row["date"], "Through cutoff" if row["date"] <= cutoff else "After cutoff",
                row["amount_cents"], row["applicant"], row["version"],
                row["id"], row["source_url"],
            ))

    model = Path(__file__).parent / "Helene Award Check.SemanticModel" / "definition"
    model.mkdir(parents=True, exist_ok=True)
    (model / "expressions.tmdl").write_text(
        expression("CategorySnapshot", [
            "Cutoff", "Category", "Rebuilt Cents", "Published Cents",
            "Difference Cents", "Published Precision", "Printed Page", "Appendix URL",
        ], summary)
        + "\n"
        + expression("ActivitySnapshot", [
            "Cutoff", "Worksheet", "Category", "Obligation Date", "Timing", "Signed Cents",
            "Applicant", "Version", "FEMA Record ID", "OpenFEMA URL",
        ], ledger),
        encoding="utf-8",
    )
    print(f"{len(summary)} category checks and {len(ledger)} cutoff/transaction rows")


if __name__ == "__main__":
    main()
