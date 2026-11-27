"""Generate realistic synthetic data, with known errors planted, so the pipeline can be demoed
without touching any real client records. Clients are IDs only: no names or NRICs."""
from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

from .config import Config, expected_subsidy

PERIODS = ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"]
CENTRES = ["Centre North", "Centre East", "Centre West", "Centre Central"]
PROGRAMME_MIX = [("DAY_ACTIVITY", 0.5), ("HOSTEL", 0.2), ("SCHOOL", 0.3)]
GL_ACCOUNT = "4100"


def _month_days(period: str) -> list[date]:
    y, m = map(int, period.split("-"))
    d = date(y, m, 1)
    days = []
    while d.month == m:
        if d.weekday() < 5:  # weekdays only
            days.append(d)
        d += timedelta(days=1)
    return days


def _write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def generate(cfg: Config, n_clients: int = 240, seed: int = 42) -> dict[str, int]:
    rng = random.Random(seed)
    out = cfg.path("raw")
    first_day = date(2026, 5, 1)

    # ---- clients -------------------------------------------------------------
    clients = []
    for i in range(1, n_clients + 1):
        programme = rng.choices([p for p, _ in PROGRAMME_MIX], [w for _, w in PROGRAMME_MIX])[0]
        clients.append({
            "client_id": f"C{i:04d}",
            "programme": programme,
            "centre": rng.choice(CENTRES),
            "pchi": round(rng.uniform(600, 6000), 2),
            "means_test_date": first_day - timedelta(days=rng.randint(30, 600)),
            "enrol_date": first_day - timedelta(days=rng.randint(60, 2000)),
            "exit_date": None,
            "_attend_rate": 0.2 if rng.random() < 0.05 else rng.uniform(0.75, 0.97),
        })

    # Planted data problems (each one should be caught by a check)
    for c in clients[0:3]:
        c["means_test_date"] = first_day - timedelta(days=900)   # expired means test
    for c in clients[3:5]:
        c["pchi"] = None                                          # missing income
    exited = clients[5]
    exited["exit_date"] = date(2026, 8, 31)                       # left, but still invoiced in Sep
    wrong_tier = {c["client_id"] for c in clients[10:16]}         # subsidy keyed in wrongly
    not_billed = {(clients[20]["client_id"], "2026-10"), (clients[21]["client_id"], "2026-09")}
    duplicate = (clients[30]["client_id"], "2026-10")
    arithmetic = (clients[40]["client_id"], "2026-07")

    # ---- attendance & invoices --------------------------------------------------
    attendance, invoices, payments = [], [], []
    inv_no = 1000
    for period in PERIODS:
        for c in clients:
            cid, prog_cfg = c["client_id"], cfg.programmes[c["programme"]]
            active = c["exit_date"] is None or c["exit_date"] >= date(*map(int, period.split("-")), 1)
            if active:
                for d in _month_days(period):
                    attendance.append({
                        "client_id": cid,
                        "attend_date": d.isoformat(),
                        "status": "P" if rng.random() < c["_attend_rate"] else "A",
                    })

            if (cid, period) in not_billed:
                continue
            if not active and cid != exited["client_id"]:
                continue
            if not active and period != "2026-09":
                continue

            gross = prog_cfg["gross_monthly_fee"]
            pchi_for_billing = c["pchi"] if c["pchi"] is not None else 2000.0
            subsidy = expected_subsidy(prog_cfg, pchi_for_billing)
            if cid in wrong_tier and period in ("2026-09", "2026-10"):
                # keyed in wrongly: too little subsidy, or too much where there is room
                subsidy = round(subsidy - 100 if subsidy >= 100 else subsidy + min(100, gross - subsidy), 2)
            net = round(gross - subsidy, 2)
            if (cid, period) == arithmetic:
                net = round(net + 50, 2)

            copies = 2 if (cid, period) == duplicate else 1
            for _ in range(copies):
                inv_no += 1
                inv_id = f"INV{inv_no}"
                invoices.append({
                    "invoice_id": inv_id,
                    "tran_id": f"IN-{period.replace('-', '')}-{inv_no}",
                    "client_id": cid,
                    "period": period,
                    "programme": c["programme"],
                    "gross_fee": f"{gross:.2f}",
                    "subsidy_amount": f"{subsidy:.2f}",
                    "net_fee": f"{net:.2f}",
                    "status": "Open" if period == PERIODS[-1] else "Paid In Full",
                })
                if period != PERIODS[-1] and rng.random() < 0.95:
                    y, m = map(int, period.split("-"))
                    payments.append({
                        "payment_id": f"PAY{inv_no}",
                        "invoice_id": inv_id,
                        "payment_date": (date(y, m, 1) + timedelta(days=rng.randint(30, 50))).isoformat(),
                        "amount": f"{net:.2f}",
                    })

    # ---- general ledger -----------------------------------------------------------
    gl = []
    for period in PERIODS:
        total = sum(float(i["gross_fee"]) for i in invoices if i["period"] == period)
        if period == "2026-09":
            total -= 350.00  # an unexplained manual journal
        gl.append({"period": period, "account": GL_ACCOUNT, "amount": f"{total:.2f}"})

    for c in clients:
        c.pop("_attend_rate")
        for k in ("means_test_date", "enrol_date", "exit_date"):
            c[k] = c[k].isoformat() if c[k] else ""
        c["pchi"] = "" if c["pchi"] is None else f"{c['pchi']:.2f}"

    tables = {
        "clients": clients,
        "attendance": attendance,
        "invoices": invoices,
        "payments": payments,
        "gl_revenue": gl,
    }
    for name, rows in tables.items():
        _write(out / f"{name}.csv", rows)
    return {name: len(rows) for name, rows in tables.items()}
