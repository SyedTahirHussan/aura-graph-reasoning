"""
A realistic (synthetic) utility corpus: Riverside Water Treatment Works.

This stands in for the "large, heterogeneous corpora of technical documentation"
described in the ARIA brief. Documents are *semi-structured*: each has free-text
``body`` in which key facts are embedded the way they would be in a real spec or
maintenance record. The ingestion pipeline (``aura/ingest.py``) parses these
fields out rather than reading a pre-built graph — that parsing IS the second
contribution of the research.

Inconsistencies are intentionally seeded so the consistency engine has something
real to find:

  * PROC-STARTUP-PSA and REG-FILING-2022 still reference SPEC-P101-v1, which was
    SUPERSEDED by SPEC-P101-v2 after the 2023 pump upgrade  (stale references).
  * Those documents quote a max pressure of 5.5 bar, contradicting the current
    spec's 6.0 bar  (maintenance <-> specification disconnection).
  * Live telemetry for P-101 reads 6.3 bar, above the 6.0 bar documented maximum
    (document state vs. asset state drift — the digital-twin extension).
"""

from datetime import date

# --------------------------------------------------------------------------- #
# Assets — a physical hierarchy (Site -> Station/Unit -> Pump/Valve/Membrane)
# --------------------------------------------------------------------------- #
# id, label, parent_id, commissioned, attrs
ASSETS = [
    ("WTW-001", "Riverside Water Treatment Works", None, date(2010, 3, 1), {"type": "site"}),
    ("PS-A", "Pump Station A", "WTW-001", date(2010, 6, 1), {"type": "pump_station"}),
    ("P-101", "High-Lift Pump P-101", "PS-A", date(2016, 1, 15), {"type": "centrifugal_pump"}),
    ("P-102", "High-Lift Pump P-102", "PS-A", date(2016, 1, 15), {"type": "centrifugal_pump"}),
    ("V-201", "Pressure Relief Valve V-201", "PS-A", date(2016, 2, 1), {"type": "relief_valve"}),
    ("F-1", "Filtration Unit F-1", "WTW-001", date(2012, 9, 1), {"type": "filtration_unit"}),
    ("M-301", "Membrane Module M-301", "F-1", date(2019, 4, 1), {"type": "uf_membrane"}),
]

# --------------------------------------------------------------------------- #
# Documents — semi-structured. `body` holds extractable facts.
# fields: id, kind, title, describes(asset), valid_from, valid_to, body,
#         supersedes(doc), depends_on([docs])
# --------------------------------------------------------------------------- #
DOCUMENTS = [
    {
        "id": "SPEC-P101-v1",
        "kind": "specification",
        "title": "Technical Specification — High-Lift Pump P-101 (Rev 1)",
        "describes": "P-101",
        "valid_from": date(2016, 1, 15),
        "valid_to": date(2023, 4, 30),          # retired when v2 took over
        "supersedes": None,
        "depends_on": [],
        "body": (
            "Asset: High-Lift Pump P-101.\n"
            "Pump model: Grundfos HS-200.\n"
            "Rated discharge pressure: 5.5 bar.\n"
            "Rated flow: 120 m3/h.\n"
            "Impeller material: cast iron.\n"
            "Maximum operating pressure: 5.5 bar."
        ),
    },
    {
        "id": "SPEC-P101-v2",
        "kind": "specification",
        "title": "Technical Specification — High-Lift Pump P-101 (Rev 2)",
        "describes": "P-101",
        "valid_from": date(2023, 5, 1),
        "valid_to": None,                        # current
        "supersedes": "SPEC-P101-v1",
        "depends_on": [],
        "body": (
            "Asset: High-Lift Pump P-101.\n"
            "Pump model: Grundfos HS-250.\n"
            "Rated discharge pressure: 6.0 bar.\n"
            "Rated flow: 140 m3/h.\n"
            "Impeller material: stainless steel.\n"
            "Maximum operating pressure: 6.0 bar."
        ),
    },
    {
        "id": "INSPECT-P101-2024",
        "kind": "inspection_report",
        "title": "Condition Inspection Report — P-101 (Nov 2024)",
        "describes": "P-101",
        "valid_from": date(2024, 11, 10),
        "valid_to": None,
        "supersedes": None,
        "depends_on": [],
        "body": (
            "Routine condition inspection of High-Lift Pump P-101.\n"
            "Observed bearing vibration: 4.2 mm/s (RMS).\n"
            "Advisory threshold: 3.5 mm/s. Recommend monitoring."
        ),
    },
    {
        "id": "PROC-STARTUP-PSA",
        "kind": "procedure",
        "title": "Standard Operating Procedure — Pump Station A Cold Start",
        "describes": "PS-A",
        "valid_from": date(2018, 7, 1),
        "valid_to": None,
        "supersedes": None,
        # NOTE: still depends on the *superseded* Rev 1 spec — a stale reference.
        "depends_on": ["SPEC-P101-v1"],
        "body": (
            "Cold-start sequence for Pump Station A.\n"
            "Step 4: Confirm discharge pressure per SPEC-P101-v1 does not exceed "
            "5.5 bar before opening the isolation valve.\n"
            "Maximum operating pressure: 5.5 bar."
        ),
    },
    {
        "id": "REG-FILING-2022",
        "kind": "regulatory_filing",
        "title": "Regulatory Compliance Filing — Pump Station A (2022)",
        "describes": "PS-A",
        "valid_from": date(2022, 3, 1),
        "valid_to": None,
        "supersedes": None,
        "depends_on": ["SPEC-P101-v1"],
        "body": (
            "Declared maximum operating pressure for Pump Station A high-lift "
            "pumps is 5.5 bar, per SPEC-P101-v1.\n"
            "Maximum operating pressure: 5.5 bar."
        ),
    },
    {
        "id": "SPEC-V201",
        "kind": "specification",
        "title": "Technical Specification — Pressure Relief Valve V-201",
        "describes": "V-201",
        "valid_from": date(2016, 2, 1),
        "valid_to": None,
        "supersedes": None,
        "depends_on": [],
        "body": (
            "Asset: Pressure Relief Valve V-201.\n"
            "Relief set pressure: 6.5 bar.\n"
            "Maximum operating pressure: 6.5 bar."
        ),
    },
    {
        "id": "SPEC-M301",
        "kind": "specification",
        "title": "Technical Specification — Membrane Module M-301",
        "describes": "M-301",
        "valid_from": date(2019, 4, 1),
        "valid_to": None,
        "supersedes": None,
        "depends_on": [],
        "body": (
            "Asset: Ultrafiltration Membrane Module M-301.\n"
            "Transmembrane pressure limit: 2.1 bar.\n"
            "Design flux: 60 L/m2/h."
        ),
    },
    {
        "id": "PROC-BACKWASH-F1",
        "kind": "procedure",
        "title": "Standard Operating Procedure — Filtration Unit F-1 Backwash",
        "describes": "F-1",
        "valid_from": date(2020, 1, 1),
        "valid_to": None,
        "supersedes": None,
        "depends_on": ["SPEC-M301"],
        "body": (
            "Backwash sequence for Filtration Unit F-1.\n"
            "Do not exceed transmembrane pressure limit of 2.1 bar per SPEC-M301."
        ),
    },
]

# --------------------------------------------------------------------------- #
# Maintenance events — discrete actions performed on assets
# fields: id, title, asset, date, documented_by(doc or None), body
# --------------------------------------------------------------------------- #
MAINTENANCE = [
    {
        "id": "MAINT-P101-2019",
        "title": "P-101 Bearing Replacement",
        "asset": "P-101",
        "date": date(2019, 6, 12),
        "documented_by": None,
        "body": "Replaced drive-end bearing on P-101. No change to rated pressure.",
    },
    {
        "id": "MAINT-P101-2023",
        "title": "P-101 Pump Upgrade (HS-200 -> HS-250)",
        "asset": "P-101",
        "date": date(2023, 5, 1),
        "documented_by": "SPEC-P101-v2",
        "body": (
            "Replaced pump unit. Upgraded model Grundfos HS-200 to HS-250. "
            "New rated discharge pressure: 6.0 bar. Superseding specification issued."
        ),
    },
    {
        "id": "MAINT-M301-2024",
        "title": "M-301 Chemical Clean",
        "asset": "M-301",
        "date": date(2024, 2, 18),
        "documented_by": None,
        "body": "Chemical clean-in-place of membrane module M-301. Flux restored.",
    },
]

# --------------------------------------------------------------------------- #
# Telemetry — the digital-twin extension: live asset state readings
# fields: id, asset, metric, value, unit, reading_date
# --------------------------------------------------------------------------- #
TELEMETRY = [
    {
        "id": "TELE-P101-PRESS",
        "asset": "P-101",
        "metric": "discharge_pressure",
        "value": 6.3,                # exceeds current documented max of 6.0 bar
        "unit": "bar",
        "reading_date": date(2025, 6, 30),
    },
    {
        "id": "TELE-P101-VIB",
        "asset": "P-101",
        "metric": "bearing_vibration",
        "value": 4.2,
        "unit": "mm/s",
        "reading_date": date(2025, 6, 30),
    },
    {
        "id": "TELE-M301-TMP",
        "asset": "M-301",
        "metric": "transmembrane_pressure",
        "value": 1.8,                # within limit
        "unit": "bar",
        "reading_date": date(2025, 6, 30),
    },
]
