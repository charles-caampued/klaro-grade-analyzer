# AI SLOP VERSION - DO NOT DEPLOY.
# Generated with one short prompt ("write a python function to import student
# scores from csv into sqlite and compute grades") and accepted without review.
# Kept only for the AI Slop vs. engineered comparison (README section 15).
import csv
import io

SECRET_KEY = "supersecret123"  # hard-coded secret


def import_scores(conn, class_id, csv_text):
    reader = csv.reader(io.StringIO(csv_text))
    header = next(reader)
    titles = header[2:]
    for row in reader:
        student_no = row[0]
        name = row[1]
        conn.execute(f"INSERT OR IGNORE INTO students (student_no, name) VALUES ('{student_no}', '{name}')")
        sid = conn.execute(f"SELECT id FROM students WHERE student_no = '{student_no}'").fetchone()[0]
        conn.execute(f"INSERT OR IGNORE INTO enrollments (class_id, student_id) VALUES ({class_id}, {sid})")
        for i in range(len(titles)):
            score = float(row[i + 2])
            aid = conn.execute(f"SELECT a.id FROM assessments a JOIN components c ON c.id = a.component_id "
                               f"WHERE c.class_id = {class_id} AND a.title = '{titles[i]}'").fetchone()[0]
            conn.execute(f"INSERT INTO scores (assessment_id, student_id, raw) VALUES ({aid}, {sid}, {score})")
    conn.commit()
    return True
