"""Regression tests for the local SQLite example. No AWS access required."""
import sqlite3
import unittest

from .demo import BATCH, QUERY, seed, validate


class EncounterFeatures(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        seed(self.db)

    def rows(self):
        validate(self.db)
        return self.db.execute(QUERY, {"batch": BATCH}).fetchall()

    def test_preserve_one_row_per_admission(self):
        # A cartesian product of medications and procedures would give six of each.
        rows = self.rows()
        self.assertEqual([r[0] for r in rows], ["A", "B", "C", "D"])
        self.assertEqual(rows[0][2:5], (0, 2, 3))
        self.assertEqual(rows[1][2:5], (0, 0, 0))

    def test_earlier_patient_cannot_validate_a_new_encounter(self):
        self.db.execute("UPDATE encounter SET patient_id='p3' WHERE batch=? AND encounter_id='A'", (BATCH,))
        with self.assertRaisesRegex(ValueError, "Missing parent.*'A'"):
            self.rows()

    def test_earlier_encounter_cannot_validate_a_new_event(self):
        # Removing only the current A leaves an older encounter with the same ID.
        self.db.execute("DELETE FROM encounter WHERE batch=? AND encounter_id='A'", (BATCH,))
        with self.assertRaisesRegex(ValueError, "Missing parent.*'A'"):
            self.rows()

    def test_readmission_boundary(self):
        labels = {row[0]: row[-1] for row in self.rows()}
        self.assertEqual(labels["A"], 1)  # Day 30
        self.assertEqual(labels["C"], 0)  # Day 31
        self.assertEqual(labels["D"], 0)  # No later admission

    def test_outpatient_visit_counts_as_history_only(self):
        self.db.execute(
            "INSERT INTO encounter VALUES (?, 'W', 'p2', 'outpatient', '2025-01-15', '2025-01-15')",
            (BATCH,),
        )
        rows = {row[0]: row for row in self.rows()}
        self.assertNotIn("W", rows)
        self.assertEqual(rows["C"][-1], 0)
        self.assertEqual(rows["D"][1], 2)

    def test_only_a_later_arrival_qualifies_on_discharge_day(self):
        self.db.execute(
            "UPDATE encounter SET discharged='2025-01-14 12:00' WHERE batch=? AND encounter_id='C'",
            (BATCH,),
        )
        for time, label in (("11:59", 0), ("12:00", 0), ("12:01", 1)):
            with self.subTest(arrival=time):
                self.db.execute(
                    "UPDATE encounter SET arrived=? WHERE batch=? AND encounter_id='D'",
                    ("2025-01-14 " + time, BATCH),
                )
                labels = {row[0]: row[-1] for row in self.rows()}
                self.assertEqual(labels["C"], label)

    def test_reading_a_batch_twice_is_stable(self):
        before = self.rows()
        self.db.execute("INSERT INTO event VALUES ('old','A','condition')")
        self.assertEqual(self.rows(), before)
        self.assertEqual(self.rows(), before)


if __name__ == "__main__":
    unittest.main()
