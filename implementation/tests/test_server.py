import unittest
import os
import sys
import tempfile
import sqlite3

# Add parent directories to sys.path to allow imports
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from db import SQLiteAdapter, ValidationError

class TestSQLiteAdapter(unittest.TestCase):
    def setUp(self):
        # Create a temporary file for the database
        self.db_fd, self.db_path = tempfile.mkstemp()
        # Initialize adapter
        self.adapter = SQLiteAdapter(self.db_path)

    def tearDown(self):
        os.close(self.db_fd)
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_list_tables(self):
        tables = self.adapter.list_tables()
        self.assertIn("students", tables)
        self.assertIn("courses", tables)
        self.assertIn("enrollments", tables)

    def test_search_all(self):
        results = self.adapter.search("students")
        self.assertEqual(len(results), 5)

    def test_search_with_filter(self):
        results = self.adapter.search("students", filters={"cohort": "A1"})
        self.assertEqual(len(results), 2)
        for r in results:
            self.assertEqual(r["cohort"], "A1")

    def test_search_with_complex_filter(self):
        results = self.adapter.search("students", filters=[{"column": "score", "operator": ">=", "value": 8.5}])
        self.assertEqual(len(results), 3)  # Van A (8.5), Thi B (9.0), Thi D (8.8)

    def test_insert_success(self):
        payload = {"name": "Test User", "cohort": "C1", "score": 9.9}
        inserted = self.adapter.insert("students", payload)
        self.assertEqual(inserted["name"], "Test User")
        self.assertEqual(inserted["cohort"], "C1")
        self.assertEqual(inserted["score"], 9.9)
        self.assertIn("id", inserted)

    def test_aggregate_avg(self):
        # average score for cohort A1: (8.5 + 9.0) / 2 = 8.75
        res = self.adapter.aggregate("students", "avg", "score", filters={"cohort": "A1"})
        self.assertEqual(res[0]["value"], 8.75)

    def test_aggregate_group_by(self):
        res = self.adapter.aggregate("students", "count", "*", group_by="cohort")
        cohort_counts = {r["cohort"]: r["value"] for r in res}
        self.assertEqual(cohort_counts["A1"], 2)
        self.assertEqual(cohort_counts["A2"], 2)
        self.assertEqual(cohort_counts["B1"], 1)

    def test_invalid_table(self):
        with self.assertRaises(ValidationError):
            self.adapter.search("invalid_table")

    def test_invalid_column(self):
        with self.assertRaises(ValidationError):
            self.adapter.search("students", columns=["invalid_column"])

    def test_invalid_filter_operator(self):
        with self.assertRaises(ValidationError):
            self.adapter.search("students", filters=[{"column": "score", "operator": "INJECT", "value": "1"}])

    def test_adapter_inheritance(self):
        from db import BaseDatabaseAdapter
        self.assertTrue(issubclass(SQLiteAdapter, BaseDatabaseAdapter))

    def test_pagination_format(self):
        # We can test the tool directly by importing mcp_server's search tool
        from mcp_server import search
        
        # Call the search tool
        res_str = search(table="students", limit=2)
        import json
        res = json.loads(res_str)
        
        self.assertIn("results", res)
        self.assertIn("pagination", res)
        self.assertEqual(len(res["results"]), 2)
        self.assertEqual(res["pagination"]["limit_applied"], 2)
        self.assertEqual(res["pagination"]["records_returned"], 2)
        self.assertTrue(res["pagination"]["has_more"])
        self.assertEqual(res["pagination"]["next_offset_guidance"], 2)

if __name__ == "__main__":
    unittest.main()
