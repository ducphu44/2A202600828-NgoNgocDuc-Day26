import sqlite3
import os

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    cohort TEXT NOT NULL,
    score REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    credits INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS enrollments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    grade TEXT NOT NULL,
    FOREIGN KEY(student_id) REFERENCES students(id) ON DELETE CASCADE,
    FOREIGN KEY(course_id) REFERENCES courses(id) ON DELETE CASCADE
);
"""

SEED_SQL = """
-- Insert Students
INSERT INTO students (name, cohort, score) VALUES ('Nguyen Van A', 'A1', 8.5);
INSERT INTO students (name, cohort, score) VALUES ('Tran Thi B', 'A1', 9.0);
INSERT INTO students (name, cohort, score) VALUES ('Le Van C', 'A2', 7.2);
INSERT INTO students (name, cohort, score) VALUES ('Pham Thi D', 'A2', 8.8);
INSERT INTO students (name, cohort, score) VALUES ('Hoang Van E', 'B1', 6.5);

-- Insert Courses
INSERT INTO courses (title, credits) VALUES ('Introduction to Computer Science', 4);
INSERT INTO courses (title, credits) VALUES ('Database Systems', 3);
INSERT INTO courses (title, credits) VALUES ('Software Engineering', 3);

-- Insert Enrollments
INSERT INTO enrollments (student_id, course_id, grade) VALUES (1, 1, 'A');
INSERT INTO enrollments (student_id, course_id, grade) VALUES (1, 2, 'B+');
INSERT INTO enrollments (student_id, course_id, grade) VALUES (2, 1, 'A+');
INSERT INTO enrollments (student_id, course_id, grade) VALUES (2, 3, 'A');
INSERT INTO enrollments (student_id, course_id, grade) VALUES (3, 2, 'B');
INSERT INTO enrollments (student_id, course_id, grade) VALUES (4, 3, 'A');
"""

def create_database(db_path: str = "lab.db") -> str:
    """
    Creates and seeds the SQLite database.
    """
    # Ensure directory exists
    dir_name = os.path.dirname(db_path)
    if dir_name and not os.path.exists(dir_name):
        os.makedirs(dir_name)

    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        
        # Check if tables already exist and have data
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='students'")
        table_exists = cursor.fetchone()
        
        if not table_exists:
            cursor.executescript(SCHEMA_SQL)
            cursor.executescript(SEED_SQL)
            conn.commit()
            print(f"Database successfully initialized and seeded at: {db_path}")
        else:
            print(f"Database already exists at: {db_path}. Skipping initialization.")
    finally:
        conn.close()
    
    return os.path.abspath(db_path)

if __name__ == "__main__":
    # If run directly, initialize in current folder
    create_database("lab.db")
