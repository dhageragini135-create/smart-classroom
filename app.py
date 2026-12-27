
from flask import (
    Flask, render_template, request, redirect,
    url_for, send_from_directory
)
import sqlite3
import os
import re
import pdfplumber
from datetime import date
from werkzeug.utils import secure_filename
from markupsafe import escape

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static")
)

DATABASE = os.path.join(BASE_DIR, "classroom.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
ALLOWED_EXTENSIONS = {"pdf"}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

DAYS = [
    "Monday", "Tuesday", "Wednesday",
    "Thursday", "Friday", "Saturday"
]

TIME_SLOTS = [
    (1, 5, "08:00", "09:00"),
    (5, 10, "09:00", "10:00"),
    (10, 15, "10:00", "11:00"),
    (15, 19, "11:00", "12:00"),
    (19, 23, "12:00", "13:00"),
    (23, 27, "13:00", "14:00"),
    (27, 31, "14:00", "15:00"),
    (31, 36, "15:00", "16:00"),
    (36, 41, "16:00", "17:00"),
    (41, 45, "17:00", "18:00"),
    (45, 47, "18:00", "19:00"),
    (47, 48, "19:00", "20:00")
]


# DATABASE
def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def create_table():
    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS lectures (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            room TEXT NOT NULL,
            batch TEXT NOT NULL,
            division TEXT NOT NULL,
            lecture_date TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS weekly_timetable (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            subject TEXT NOT NULL,
            room TEXT DEFAULT '',
            batch TEXT DEFAULT '',
            lecture_type TEXT DEFAULT '',
            UNIQUE(day, start_time, subject, batch, room)
        )
    """)

    conn.commit()
    conn.close()


# PDF VALIDATION
def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


# PDF EXTRACTION
def extract_weekly_timetable():

    pdf_path = os.path.join(UPLOAD_FOLDER, "ET-D.pdf")

    if not os.path.exists(pdf_path):
        raise FileNotFoundError("ET-D.pdf not found in uploads folder.")

    timetable_data = []
    seen = set()

    with pdfplumber.open(pdf_path) as pdf:

        if not pdf.pages:
            raise ValueError("PDF has no pages.")

        tables = pdf.pages[0].extract_tables()

        if not tables:
            raise ValueError("No timetable table found on Page 1.")

        current_day = None

        for row in tables[0]:

            if not row:
                continue

            cells = [
                str(cell).replace("\n", " ").strip()
                if cell else ""
                for cell in row
            ]

            if cells[0] in DAYS:
                current_day = cells[0]

            if current_day is None:
                continue

            for start_col, end_col, start, end in TIME_SLOTS:

                slot_cells = cells[start_col:end_col]

                subject_cell = next(
                    (v for v in slot_cells if v.startswith("ES")),
                    ""
                )

                if not subject_cell:
                    continue

                match = re.search(
                    r":\s*(B[123]|-)\s*$",
                    subject_cell
                )

                batch = match.group(1) if match else "-"

                subject = re.sub(
                    r":\s*(B[123]|-)\s*$",
                    "",
                    subject_cell
                ).strip()

                subject = re.sub(r"\s+", " ", subject)

                lecture_type = next(
                    (
                        v for v in slot_cells
                        if v in ["Theory", "Lab", "Tutorial"]
                    ),
                    ""
                )

                room = next(
                    (
                        v for v in slot_cells
                        if re.fullmatch(r"[ED]\d{3}", v)
                    ),
                    ""
                )

                key = (
                    current_day, start, end,
                    subject, batch, lecture_type, room
                )

                if key in seen:
                    continue

                seen.add(key)

                timetable_data.append({
                    "day": current_day,
                    "start_time": start,
                    "end_time": end,
                    "subject": subject,
                    "batch": batch,
                    "lecture_type": lecture_type,
                    "room": room
                })

    return timetable_data


# SERVICE WORKER
@app.route("/service-worker.js")
def service_worker():
    return send_from_directory(
        os.path.join(BASE_DIR, "static"),
        "service-worker.js",
        mimetype="application/javascript"
    )


# UPLOAD PDF
@app.route("/upload_timetable", methods=["POST"])
def upload_timetable():

    if "timetable" not in request.files:
        return "No file selected.", 400

    file = request.files["timetable"]

    if file.filename == "":
        return "Please select a PDF.", 400

    if not allowed_file(file.filename):
        return "Only PDF files are allowed.", 400

    filename = secure_filename(file.filename)
    file.save(os.path.join(UPLOAD_FOLDER, filename))

    return redirect(url_for("read_pdf"))


# PREVIEW PDF
@app.route("/read_pdf")
def read_pdf():

    try:
        timetable_data = extract_weekly_timetable()

        return render_template(
            "preview.html",
            timetable_data=timetable_data
        )

    except Exception as error:
        return "PDF reading error: " + str(escape(str(error))), 500


# IMPORT PDF DATA
@app.route("/import_timetable", methods=["POST"])
def import_timetable():

    conn = get_db()

    try:
        timetable_data = extract_weekly_timetable()
        imported = 0

        for item in timetable_data:

            cursor = conn.execute("""
                INSERT OR IGNORE INTO weekly_timetable
                (
                    day, start_time, end_time,
                    subject, room, batch, lecture_type
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                item["day"],
                item["start_time"],
                item["end_time"],
                item["subject"],
                item["room"],
                item["batch"],
                item["lecture_type"]
            ))

            imported += cursor.rowcount

        conn.commit()

        total = conn.execute(
            "SELECT COUNT(*) FROM weekly_timetable"
        ).fetchone()[0]

        return (
            f"Import successful! {imported} new entries. "
            f"Total entries: {total}. Duplicates skipped."
        )

    except Exception as error:
        conn.rollback()
        return "Import error: " + str(escape(str(error))), 500

    finally:
        conn.close()


# HOME PAGE
@app.route("/")
def home():

    selected_date = request.args.get(
        "date",
        date.today().isoformat()
    )

    try:
        selected_day = date.fromisoformat(selected_date).strftime("%A")
    except ValueError:
        selected_date = date.today().isoformat()
        selected_day = date.today().strftime("%A")

    conn = get_db()

    lectures = conn.execute("""
        SELECT *
        FROM lectures
        WHERE lecture_date = ?
        ORDER BY start_time
    """, (selected_date,)).fetchall()

    weekly_lectures = []

    if selected_day in DAYS:
        weekly_lectures = conn.execute("""
            SELECT *
            FROM weekly_timetable
            WHERE day = ?
            ORDER BY start_time
        """, (selected_day,)).fetchall()

    lectures = [dict(row) for row in lectures]
    weekly_lectures = [dict(row) for row in weekly_lectures]

    conn.close()

    return render_template(
        "index.html",
        lectures=lectures,
        weekly_lectures=weekly_lectures,
        selected_date=selected_date,
        selected_day=selected_day
    )


# ADD MANUAL LECTURE
@app.route("/add", methods=["POST"])
def add_lecture():

    subject = request.form.get("subject", "").strip()
    start_time = request.form.get("start_time", "")
    end_time = request.form.get("end_time", "")
    room = request.form.get("room", "").strip()
    batch = request.form.get("batch", "").strip()
    division = request.form.get("division", "").strip()
    lecture_date = request.form.get("lecture_date", "")

    if not all([
        subject, start_time, end_time,
        room, batch, division, lecture_date
    ]):
        return "Please fill in all fields.", 400

    if start_time >= end_time:
        return "End time must be after start time.", 400

    conn = get_db()

    conn.execute("""
        INSERT INTO lectures
        (
            subject, start_time, end_time,
            room, batch, division, lecture_date
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        subject, start_time, end_time,
        room, batch, division, lecture_date
    ))

    conn.commit()
    conn.close()

    return redirect(url_for("home", date=lecture_date))


# DELETE MANUAL LECTURE
@app.route("/delete/<int:lecture_id>", methods=["POST"])
def delete_lecture(lecture_id):

    conn = get_db()

    conn.execute(
        "DELETE FROM lectures WHERE id = ?",
        (lecture_id,)
    )

    conn.commit()
    conn.close()

    return redirect(url_for("home"))


# Create database tables when app starts
create_table()

if __name__ == "__main__":
    print("Project folder:", BASE_DIR)
    app.run(host="0.0.0.0", port=5000, debug=True)