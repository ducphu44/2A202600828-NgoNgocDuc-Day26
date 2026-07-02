import os
import sys

# Ensure import works
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

from db import SQLiteAdapter, ValidationError

def run_verification():
    db_path = os.path.join(current_dir, "lab.db")
    
    # Reset/Create Database
    if os.path.exists(db_path):
        os.remove(db_path)
        print("Existing database removed for verification run.")

    adapter = SQLiteAdapter(db_path)
    print("\n--- Listing Tables ---")
    tables = adapter.list_tables()
    print("Tables:", tables)
    assert "students" in tables
    assert "courses" in tables
    assert "enrollments" in tables

    print("\n--- Schema of 'students' ---")
    schema = adapter.get_table_schema("students")
    for col in schema:
        print(f"  Col: {col['name']} ({col['type']}) {'[PK]' if col['pk'] else ''}")

    print("\n--- Search 1: All students in cohort A1 ---")
    results = adapter.search("students", filters={"cohort": "A1"})
    print(results)
    assert len(results) == 2

    print("\n--- Search 2: Filter by score >= 8.0 ---")
    results = adapter.search("students", filters=[{"column": "score", "operator": ">=", "value": 8.0}])
    print(results)
    assert len(results) == 3

    print("\n--- Insert: New Student ---")
    new_student = adapter.insert("students", {"name": "Test Student", "cohort": "A2", "score": 9.5})
    print("Inserted Row:", new_student)
    assert new_student["name"] == "Test Student"
    
    # Confirm it is in db
    results = adapter.search("students", filters={"name": "Test Student"})
    print("Search Verification:", results)
    assert len(results) == 1

    print("\n--- Aggregate: Average score in cohort A1 ---")
    results = adapter.aggregate("students", "avg", "score", filters={"cohort": "A1"})
    print("Avg Score A1:", results)
    
    print("\n--- Aggregate: Student count by cohort ---")
    results = adapter.aggregate("students", "count", "*", group_by="cohort")
    print("Count by Cohort:", results)

    print("\n--- Validation Test 1: Querying non-existent table ---")
    try:
        adapter.search("non_existent_table")
        print("FAIL: Expected ValidationError")
    except ValidationError as e:
        print("SUCCESS (ValidationError caught):", e)

    print("\n--- Validation Test 2: Querying non-existent column ---")
    try:
        adapter.search("students", columns=["non_existent_column"])
        print("FAIL: Expected ValidationError")
    except ValidationError as e:
        print("SUCCESS (ValidationError caught):", e)

    print("\n--- Validation Test 3: Unsafe/bad operator ---")
    try:
        adapter.search("students", filters=[{"column": "score", "operator": "DELETE FROM students; --", "value": 1}])
        print("FAIL: Expected ValidationError")
    except ValidationError as e:
        print("SUCCESS (ValidationError caught):", e)

    print("\nVerification successfully completed!")

if __name__ == "__main__":
    run_verification()
