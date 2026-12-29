"""Exercise the same read-only SQL with synthetic partitions in SQLite.

This is a dialect-compatible logic test, not an Athena deployment.
"""
import sqlite3
import unittest
from pathlib import Path

QUERY = (Path(__file__).resolve().parents[1] / "sql" / "14_batch_quality_checks.sql").read_text()
QUERY = QUERY.replace("<INGEST_DATE>", "2026-12-01").replace("<RUN_ID>", "active")
TABLES = {
    "patients": "id TEXT",
    "encounters": "id TEXT, patient TEXT",
    "conditions": "encounter TEXT, patient TEXT",
    "medications": "encounter TEXT, patient TEXT",
    "procedures": "encounter TEXT, patient TEXT",
}
CURRENT = ("2026-12-01", "active")
OTHER = ("2026-12-01", "older")


class BatchQuality(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        for schema in ("healthflow_raw", "healthflow_processed"):
            self.db.execute(f"ATTACH ':memory:' AS {schema}")
            for table, columns in TABLES.items():
                self.db.execute(f"CREATE TABLE {schema}.{table} ({columns}, ingest_date TEXT, run_id TEXT)")
            self.insert(schema, "patients", ("p1",))
            self.insert(schema, "encounters", ("e1", "p1"))
            for table in ("conditions", "medications", "procedures"):
                self.insert(schema, table, ("e1", "p1"))

    def insert(self, schema, table, values, partition=CURRENT):
        params = (*values, *partition)
        self.db.execute(f"INSERT INTO {schema}.{table} VALUES ({','.join('?' for _ in params)})", params)

    def check(self):
        return dict(self.db.execute(QUERY))

    def test_clean_batch(self):
        result = self.check()
        self.assertEqual(len(result), 19)
        self.assertFalse(any(result.values()))

    def test_detects_count_difference(self):
        self.db.execute("DELETE FROM healthflow_processed.medications")
        self.assertEqual(self.check()["medications_count_delta"], 1)

    def test_equal_counts_do_not_prove_key_reconciliation(self):
        self.db.execute("UPDATE healthflow_processed.patients SET id='replacement'")
        result = self.check()
        self.assertEqual(result["patients_count_delta"], 0)
        self.assertEqual(result["patient_keys_missing_in_processed"], 1)
        self.assertEqual(result["patient_keys_missing_in_raw"], 1)

    def test_duplicate_key(self):
        self.insert("healthflow_processed", "patients", ("p1",))
        self.assertEqual(self.check()["duplicate_patient_keys"], 1)

    def test_null_key(self):
        self.db.execute("UPDATE healthflow_processed.encounters SET id=NULL")
        self.assertEqual(self.check()["null_encounter_key"], 1)

    def test_patient_from_other_run_does_not_pass(self):
        self.insert("healthflow_processed", "patients", ("p2",), OTHER)
        self.db.execute("UPDATE healthflow_processed.encounters SET patient='p2'")
        self.assertEqual(self.check()["encounter_patient_missing_in_batch"], 1)

    def test_event_from_other_partition_does_not_pass(self):
        self.insert("healthflow_processed", "encounters", ("e2", "p1"), ("2026-11-30", "active"))
        self.db.execute("UPDATE healthflow_processed.conditions SET encounter='e2'")
        self.assertEqual(self.check()["condition_encounter_patient_mismatch"], 1)

    def test_mismatched_patient_is_rejected(self):
        self.insert("healthflow_processed", "patients", ("p2",))
        self.db.execute("UPDATE healthflow_processed.procedures SET patient='p2'")
        self.assertEqual(self.check()["procedure_encounter_patient_mismatch"], 1)

    def test_missing_batch_has_nonzero_violations(self):
        empty = QUERY.replace("2026-12-01", "2026-12-02")
        result = dict(self.db.execute(empty))
        self.assertEqual(result["empty_patients"], 1)
        self.assertEqual(result["empty_encounters"], 1)


if __name__ == "__main__":
    unittest.main()
