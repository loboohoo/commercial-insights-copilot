"""
Synthetic CRM seed script.

Generates realistic sales/CRM data for the built-in demo dataset and
loads it into DuckDB. Safe to run multiple times (idempotent via DROP IF EXISTS).

Run standalone:  python -m app.db.seed
"""
from __future__ import annotations
import random
from datetime import date

import duckdb

# ── Seed constants ────────────────────────────────────────────────────────────
RANDOM_SEED = 42
NUM_REPS = 30
START_YEAR = 2022
END_YEAR = 2024

REGIONS = [
    (1, "Northeast",     "USA"),
    (2, "Southeast",     "USA"),
    (3, "Midwest",       "USA"),
    (4, "West",          "USA"),
    (5, "International", "Global"),
]

PRODUCTS = [
    (1, "CloudCore Suite",      "SaaS",                 2_500.0,  True),
    (2, "DataPulse Analytics",  "SaaS",                 1_800.0,  True),
    (3, "SecureVault Pro",      "SaaS",                   950.0,  True),
    (4, "Strategy Blueprint",   "Professional Services", 8_000.0, False),
    (5, "Implementation Plus",  "Professional Services", 5_500.0, False),
    (6, "Training Accelerator", "Professional Services", 2_200.0, False),
    (7, "EdgeGateway Device",   "Hardware",              3_400.0, False),
    (8, "SensorGrid Module",    "Hardware",              1_200.0, False),
]

SENIORITIES = ["Junior", "Mid", "Senior", "Principal"]
SEGMENTS    = ["SMB", "Mid-Market", "Enterprise"]

REP_NAMES = [
    "Alex Rivera",    "Jordan Chen",    "Morgan Patel",  "Casey Williams",
    "Taylor Brooks",  "Sam Nguyen",     "Drew Martinez", "Quinn Thompson",
    "Blake Johnson",  "Avery Davis",    "Reese Wilson",  "Skyler Anderson",
    "Dakota Thomas",  "Hayden Jackson", "Cameron White", "Rowan Harris",
    "Finley Martin",  "Riley Garcia",   "Sage Robinson", "Parker Lewis",
    "Emery Walker",   "Kendall Hall",   "Peyton Young",  "Lennon King",
    "Remy Scott",     "Phoenix Green",  "Sloane Baker",  "Ellis Adams",
    "Harlow Nelson",  "Sutton Carter",
]


def _quarter_end(year: int, q: int) -> date:
    """Return the last day of the given quarter."""
    end = {1: (3, 31), 2: (6, 30), 3: (9, 30), 4: (12, 31)}
    m, d = end[q]
    return date(year, m, d)


def seed(conn: duckdb.DuckDBPyConnection) -> None:
    """Create and populate all CRM tables. Idempotent."""
    rng = random.Random(RANDOM_SEED)

    # ── dim_region ────────────────────────────────────────────────────────────
    conn.execute("DROP TABLE IF EXISTS dim_region")
    conn.execute("""
        CREATE TABLE dim_region (
            region_id   INTEGER PRIMARY KEY,
            region_name VARCHAR NOT NULL,
            country     VARCHAR NOT NULL
        )
    """)
    conn.executemany("INSERT INTO dim_region VALUES (?, ?, ?)", REGIONS)

    # ── dim_product ───────────────────────────────────────────────────────────
    conn.execute("DROP TABLE IF EXISTS dim_product")
    conn.execute("""
        CREATE TABLE dim_product (
            product_id      INTEGER PRIMARY KEY,
            product_name    VARCHAR NOT NULL,
            category        VARCHAR NOT NULL,
            unit_price      DOUBLE  NOT NULL,
            is_subscription BOOLEAN NOT NULL
        )
    """)
    conn.executemany("INSERT INTO dim_product VALUES (?, ?, ?, ?, ?)", PRODUCTS)

    # ── dim_rep ───────────────────────────────────────────────────────────────
    conn.execute("DROP TABLE IF EXISTS dim_rep")
    conn.execute("""
        CREATE TABLE dim_rep (
            rep_id     INTEGER PRIMARY KEY,
            rep_name   VARCHAR NOT NULL,
            region_id  INTEGER NOT NULL,
            seniority  VARCHAR NOT NULL,
            hire_date  DATE    NOT NULL,
            manager_id INTEGER
        )
    """)
    reps: list[tuple] = []
    for i, name in enumerate(REP_NAMES[:NUM_REPS], start=1):
        region_id  = rng.choice([r[0] for r in REGIONS])
        seniority  = rng.choices(SENIORITIES, weights=[30, 40, 20, 10])[0]
        hire_date  = date(rng.randint(2015, 2023), rng.randint(1, 12), 1)
        manager_id = rng.randint(1, 5) if i > 5 else None
        reps.append((i, name, region_id, seniority, hire_date, manager_id))
    conn.executemany("INSERT INTO dim_rep VALUES (?, ?, ?, ?, ?, ?)", reps)

    # ── fact_sales ────────────────────────────────────────────────────────────
    conn.execute("DROP TABLE IF EXISTS fact_sales")
    conn.execute("""
        CREATE TABLE fact_sales (
            sale_id          INTEGER PRIMARY KEY,
            rep_id           INTEGER NOT NULL,
            product_id       INTEGER NOT NULL,
            region_id        INTEGER NOT NULL,
            quarter          VARCHAR NOT NULL,
            year             INTEGER NOT NULL,
            quarter_num      INTEGER NOT NULL,
            revenue          DOUBLE  NOT NULL,
            deals_closed     INTEGER NOT NULL,
            pipeline_value   DOUBLE  NOT NULL,
            churn_flag       BOOLEAN NOT NULL,
            customer_segment VARCHAR NOT NULL,
            sale_date        DATE    NOT NULL
        )
    """)

    quarters = [(y, q) for y in range(START_YEAR, END_YEAR + 1) for q in range(1, 5)]
    rep_perf  = {r[0]: rng.uniform(0.5, 2.0) for r in reps}  # performance multiplier

    sale_rows: list[tuple] = []
    sale_id = 1
    for rep_id, _, region_id, _, _, _ in reps:
        mult = rep_perf[rep_id]
        for year, q in quarters:
            num_prods = rng.randint(1, 4)
            for prod in rng.sample(PRODUCTS, num_prods):
                pid, _, category, unit_price, is_sub = prod
                seasonal  = 1.30 if q == 4 else (0.88 if q == 1 else 1.0)
                deals     = max(1, int(rng.gauss(8, 3) * mult * seasonal))
                revenue   = round(deals * unit_price * rng.uniform(0.85, 1.15), 2)
                pipeline  = round(revenue * rng.uniform(2.0, 5.0), 2)
                churn_p   = 0.08 if is_sub else 0.15
                if category == "Hardware":
                    churn_p += 0.10
                churn   = rng.random() < churn_p
                weights = [20, 35, 45] if mult >= 1.0 else [40, 35, 25]
                segment = rng.choices(SEGMENTS, weights=weights)[0]
                sale_rows.append((
                    sale_id, rep_id, pid, region_id,
                    f"{year}-Q{q}", year, q,
                    revenue, deals, pipeline,
                    churn, segment, _quarter_end(year, q),
                ))
                sale_id += 1

    conn.executemany(
        "INSERT INTO fact_sales VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        sale_rows,
    )

    # ── fact_crm_activity ─────────────────────────────────────────────────────
    conn.execute("DROP TABLE IF EXISTS fact_crm_activity")
    conn.execute("""
        CREATE TABLE fact_crm_activity (
            activity_id   INTEGER PRIMARY KEY,
            rep_id        INTEGER NOT NULL,
            quarter       VARCHAR NOT NULL,
            year          INTEGER NOT NULL,
            quarter_num   INTEGER NOT NULL,
            calls_made    INTEGER NOT NULL,
            emails_sent   INTEGER NOT NULL,
            meetings_held INTEGER NOT NULL,
            demos_given   INTEGER NOT NULL
        )
    """)
    act_rows: list[tuple] = []
    act_id = 1
    for rep_id, _, _, _, _, _ in reps:
        mult = rep_perf[rep_id]
        for year, q in quarters:
            calls    = max(5,  int(rng.gauss(60,  15) * mult))
            emails   = max(10, int(rng.gauss(120, 30) * mult))
            meetings = max(1,  int(rng.gauss(15,   5) * mult))
            demos    = max(0,  int(meetings * rng.uniform(0.3, 0.7)))
            act_rows.append((
                act_id, rep_id, f"{year}-Q{q}", year, q,
                calls, emails, meetings, demos,
            ))
            act_id += 1

    conn.executemany(
        "INSERT INTO fact_crm_activity VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        act_rows,
    )

    print(
        f"[seed] Seeded {len(reps)} reps | "
        f"{len(sale_rows)} sales rows | "
        f"{len(act_rows)} activity rows."
    )


if __name__ == "__main__":
    from app.db.connection import get_connection
    seed(get_connection())
