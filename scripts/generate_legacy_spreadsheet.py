#!/usr/bin/env python3
"""Create a messy weekly spreadsheet update from the synthetic milestone export."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "exports" / "parquet" / "fact_site_milestones.parquet"
OUT_DIR = ROOT / "data" / "legacy"


def messy_date(value, style: int) -> str:
    if pd.isna(value) or value is None:
        return ""
    stamp = pd.Timestamp(value)
    if style == 0:
        return stamp.strftime("%Y-%m-%d")
    if style == 1:
        return stamp.strftime("%m/%d/%Y")
    return stamp.strftime("%d-%b-%Y")


def main() -> None:
    milestones = pd.read_parquet(SOURCE).sort_values("project_id").head(36).copy()
    rows = []
    for i, row in enumerate(milestones.itertuples(index=False)):
        project_id = f"  {row.project_id} " if i % 5 == 0 else row.project_id
        status = row.sla_status
        if i % 4 == 0:
            status = f" {status.lower()} "
        on_air = messy_date(row.on_air_date, i % 3)
        actual = "" if pd.isna(row.actual_cycle_days) else str(int(row.actual_cycle_days))
        if i % 7 == 0 and actual:
            actual = f" {actual} "
        rows.append(
            {
                "project_id": project_id,
                "update_ts": messy_date(pd.Timestamp("2026-12-08") + pd.Timedelta(days=i % 6), i % 3),
                "sla_status": status,
                "on_air_date": on_air,
                "actual_cycle_days": actual,
                "delay_reason_category": "" if pd.isna(row.delay_reason_category) else f" {row.delay_reason_category} ",
                "spreadsheet_note": "weekly field update",
            }
        )

    # Later duplicate for the first project: this row should win after dedupe.
    first = milestones.iloc[0]
    rows.append(
        {
            "project_id": f"{first.project_id}  ",
            "update_ts": "12/14/2026",
            "sla_status": "On Track",
            "on_air_date": "14-Dec-2026",
            "actual_cycle_days": "41",
            "delay_reason_category": "",
            "spreadsheet_note": "corrected weekly update",
        }
    )
    # Exact duplicate of the correction, which cleaning should drop.
    rows.append(dict(rows[-1]))
    # Blank key, which cleaning should reject.
    rows.append(
        {
            "project_id": "   ",
            "update_ts": "2026-12-14",
            "sla_status": "On Track",
            "on_air_date": "",
            "actual_cycle_days": "",
            "delay_reason_category": "",
            "spreadsheet_note": "missing project id",
        }
    )

    frame = pd.DataFrame(rows)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUT_DIR / "weekly_milestone_updates.csv"
    xlsx_path = OUT_DIR / "weekly_milestone_updates.xlsx"
    frame.to_csv(csv_path, index=False)
    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        frame.to_excel(writer, sheet_name="milestone_updates", index=False)
        pd.DataFrame(
            {
                "po_code": [" PO-90012 ", "PO-91001", "PO-91001"],
                "update_ts": ["12/12/2026", "2026-12-11", "13-Dec-2026"],
                "po_status": [" Received ", "Shipped", "received"],
            }
        ).to_excel(writer, sheet_name="po_status_updates", index=False)
    print(f"Wrote {len(frame)} milestone update rows to {xlsx_path} and {csv_path}")


if __name__ == "__main__":
    main()
