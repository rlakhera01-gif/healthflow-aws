"""Small, deterministic SQLite example of the encounter logic. No AWS dependencies."""
from contextlib import closing
from pathlib import Path
import sqlite3

BATCH = "current"
QUERY = Path(__file__).with_name("features.sql").read_text(encoding="utf-8")


def seed(db):
    db.executescript("""
        CREATE TABLE patient (
            batch TEXT, patient_id TEXT, PRIMARY KEY (batch, patient_id)
        );
        CREATE TABLE encounter (
            batch TEXT, encounter_id TEXT, patient_id TEXT, kind TEXT,
            arrived TEXT, discharged TEXT, PRIMARY KEY (batch, encounter_id)
        );
        CREATE TABLE event (batch TEXT, encounter_id TEXT, kind TEXT);
        INSERT INTO patient VALUES ('old','p3'), ('current','p1'), ('current','p2');
        INSERT INTO encounter VALUES
            ('old',     'A', 'p3', 'inpatient',  '2024-11-01','2024-11-02'),
            ('current', 'V', 'p1', 'outpatient', '2024-12-10','2024-12-10'),
            ('current', 'A', 'p1', 'inpatient',  '2025-01-01','2025-01-02'),
            ('current', 'B', 'p1', 'inpatient',  '2025-02-01','2025-02-03'),
            ('current', 'C', 'p2', 'inpatient',  '2025-01-12','2025-01-14'),
            ('current', 'D', 'p2', 'inpatient',  '2025-02-14','2025-02-16');
        INSERT INTO event VALUES
            ('old', 'A', 'medication'),
            ('current','A','medication'), ('current','A','medication'),
            ('current','A','procedure'), ('current','A','procedure'),
            ('current','A','procedure'), ('current','C','condition');
    """)


def validate(db):
    # An ID in a prior run cannot satisfy a missing parent in the current run.
    errors = db.execute("""
        SELECT e.encounter_id FROM encounter e
        LEFT JOIN patient p ON e.batch = p.batch AND e.patient_id = p.patient_id
        WHERE e.batch = :batch AND p.patient_id IS NULL
        UNION ALL
        SELECT v.encounter_id FROM event v
        LEFT JOIN encounter e ON v.batch = e.batch AND v.encounter_id = e.encounter_id
        WHERE v.batch = :batch AND e.encounter_id IS NULL
    """, {"batch": BATCH}).fetchall()
    if errors:
        raise ValueError(f"Missing parent for {errors}")


def demo():
    with closing(sqlite3.connect(":memory:")) as db:
        seed(db)
        validate(db)
        cur = db.execute(QUERY, {"batch": BATCH})
        rows = cur.fetchall()
        expected = [
            ("A", 1, 0, 2, 3, 1),  # Returns on day 30.
            ("B", 2, 0, 0, 0, 0),
            ("C", 0, 1, 0, 0, 0),  # Returns on day 31.
            ("D", 1, 0, 0, 0, 0),
        ]
        if rows != expected:
            raise AssertionError(f"Unexpected feature output: {rows}")
        print(" | ".join(column[0] for column in cur.description))
        for row in rows:
            print(" | ".join(map(str, row)))
        # The patient exists only in the older batch. Prove this record is rejected.
        db.execute("UPDATE encounter SET patient_id = 'p3' WHERE batch = ? AND encounter_id = 'A'", (BATCH,))
        try:
            validate(db)
        except ValueError as error:
            if str(error) != "Missing parent for [('A',)]":
                raise
            print("PASS: rejected a patient from the wrong batch.")
        else:
            raise AssertionError("Batch check accepted a missing patient")


if __name__ == "__main__":
    demo()
