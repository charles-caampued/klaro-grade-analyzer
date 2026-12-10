# Klaro: Class Record and Grade Computation Analyzer

## 1. Project title, description and live URL

Klaro computes class grades from imported scores and shows every student how their grade was computed. **CS-01 · ELEC 4 Python Case Study · PSU Lingayen · SY 2026-2027**

**Live URL:** https://klaro-tm6s.onrender.com · **Architecture:** `/architecture` · **Pipeline:** `/pipeline`

---

## 2. Problem statement, objectives and intended users

**Problem.** Instructors compute grades in spreadsheets whose formulas break when columns are added or copied, and students cannot see how their grade was computed.

**Objectives**
1. Let instructors define weighted grading criteria (for example Midterm 50% → Quizzes, Activities, Exam) without formulas.
2. Import scores from CSV through a validated pipeline that rejects bad rows with a reason.
3. Compute and transmute every grade automatically and recompute instantly when a score changes.
4. Give each student a step-by-step breakdown of their own grade.
5. Show class statistics and send grade notices.

**Intended users:** Instructors and students.

## 3. Features

| Feature | Where |
|---|---|
| Two-state landing hero (masked text reveal, wipe transition) | `/` |
| Register with separate first, middle, last name and suffix (combined by the server); log in with email or student number | `/register`, `/login` |
| Class list with averages and failing counts; create class from a standard template | `/instructor` |
| Class record grid: edit a score inline, grade recomputes immediately; add/remove students | `/classes/<id>` |
| Grading criteria tree on its own full-width page: add/edit/delete components and assessments, weight validation | `/classes/<id>/criteria` |
| Class settings page: subject code, section, term, title, transmutation method, delete class | `/classes/<id>/settings` |
| CSV import that runs the pipeline and shows each stage with rejected rows | `/classes/<id>/import` |
| Statistics (mean, median, std. deviation, pass rate), QuickChart grade distribution, CSV report, grade notices | `/classes/<id>/stats` |
| Student grade list, join class by access code, recursive breakdown | `/student`, `/student/classes/<id>` |
| Pipeline page: Mermaid diagram and the last run per stage | `/pipeline` |
| System architecture page | `/architecture` |
| AI slop vs. engineered comparison | `/compare` |

**Instructor dashboard:** classes with averages and failing counts

![Instructor dashboard](docs/screenshots/01-instructor-dashboard.jpg)

**Class record:** click a score to edit it; the grade recomputes right away

![Class record grid](docs/screenshots/02-class-record.jpg)

**Grading criteria:** component tree with weights checked at each level

![Grading criteria tree](docs/screenshots/03-grading-criteria.jpg)

**Class settings:** subject details, transmutation method and delete class, on their own tab

![Class settings page](docs/screenshots/08-class-settings.jpg)

**CSV import:** the pipeline runs stage by stage and lists every rejected row with its reason

![Import result with rejected rows](docs/screenshots/04-import-rejected-rows.jpg)

**Stats and notices:** QuickChart grade distribution and Brevo grade notices

![Stats with QuickChart and grade notices](docs/screenshots/05-stats-quickchart-notices.jpg)

**Student view:** the step-by-step "How was my grade computed?" breakdown

![Student grade breakdown](docs/screenshots/07-student-breakdown.jpg)

**Pipeline page:** diagram and the latest run per stage

![Pipeline page](docs/screenshots/06-pipeline-page.jpg)

## 4. Tech stack

| Part | Choice |
|---|---|
| Language / runtime | Python 3.11+ (developed on 3.13; Render uses 3.12) |
| Framework | Flask 3.1 |
| Database | SQLite through the built-in `sqlite3` module (no ORM, `?` placeholders) |
| Frontend | Jinja2 templates, plain CSS (light and dark), vanilla JavaScript, Mermaid (CDN), Manrope font (Google Fonts) |
| Testing | `unittest` + `unittest.mock` + Flask test client |
| Hosting | Render (free web service), `gunicorn` |

**Installed Python modules** (`pip freeze`, same as `requirements.txt`):

```
blinker==1.9.0
certifi==2026.10.18
charset-normalizer==3.5.1
click==8.5.0
Flask==3.1.3
gunicorn==23.0.0
idna==3.20
itsdangerous==2.2.0
Jinja2==3.1.6
MarkupSafe==3.0.3
python-dotenv==1.2.3
requests==2.34.2
urllib3==2.8.0
Werkzeug==3.1.9
```

Directly used: Flask (web app), Werkzeug (password hashing), requests (external APIs), python-dotenv (`.env`), gunicorn (production server). The rest are their dependencies. Run `pip freeze > requirements.txt` again after you install anything.

## 5. System architecture

Open `/architecture` on the live site or `docs/architecture.html` in a browser.

```
Users (Instructor, Student)
  │ HTTPS
Render web service (gunicorn) ── GitHub (auto-deploy)
  │ HTML pages + fetch() JSON
Frontend: Jinja templates, CSS, JS
  │ REST /api (session cookie)
Backend: Flask · api/ · pipeline/ · models/ · services/
  │ sqlite3 (? placeholders)
SQLite: users, students, classes, enrollments, components, assessments, scores, grades, pipeline_runs, stage_logs, notices
  │ HTTPS from the backend only
External: QuickChart (charts) · Brevo (email, inactive until a key is set)
```

## 6. Pipeline

```mermaid
flowchart LR
  A["Acquire<br/>CSV upload"] --> B["Validate<br/>rule classes"]
  B -->|valid rows| C["Clean<br/>trim + dedupe"]
  B -->|invalid rows| X["Rejected rows<br/>with reasons"]
  C --> D["Process<br/>recursive grade + transmute"]
  D --> E[("SQLite")]
  E --> F["Serve<br/>REST API + CSV report"]
  F --> G["Class record, stats<br/>+ QuickChart"]
  F --> H["Grade notices<br/>Brevo email API"]
```

| Stage | Input → output |
|---|---|
| **Acquire** (`pipeline/acquire.py`) | Wide CSV (`student_no,name,Quiz 1,...`) → one row per score cell. Bad header raises `CSVFormatError`. |
| **Validate** (`pipeline/validate.py`) | Rows → rows that pass four rule classes. Each bad row is rejected with its row number and reason. |
| **Clean** (`pipeline/clean.py`) | Trims/title-cases names, upper-cases student numbers, drops blank cells and duplicates (set). |
| **Process** (`pipeline/process.py`) | Merges with stored scores, computes grades recursively, transmutes. |
| **Store** (`pipeline/store.py`) | Saves students, enrollments, scores, grades. |
| **Serve** (`pipeline/serve.py`) | Writes `data/processed/class_<id>_grades.csv`, clears the chart cache; API and pages serve results. |

Every run is logged per stage (rows in/out, errors, time) in `pipeline_runs`, `stage_logs` and `logs/pipeline.log`. A failed stage skips the rest and rolls back. Details: `docs/pipeline.md`.

```bash
python -m pipeline.run --class-id 1 --file data/raw/scores_with_errors.csv
```

### How a grade is computed

1. Each assessment → percentage (`score / max × 100`).
2. A component that holds assessments = the average of its percentages (**base case** of the recursion).
3. Any other component = Σ(child value × child weight / total weight of children with scores) (**recursive step**).
4. The top-level result is the computed grade, transmuted with the class's method:
   - **Direct table:** 97–100 = 1.00, 94 = 1.25, 91 = 1.50, 88 = 1.75, 85 = 2.00, 82 = 2.25, 79 = 2.50, 76 = 2.75, 75 = 3.00, below 75 = 5.00
   - **Base-50:** `percentage / 2 + 50`, then the same table.
5. A missing score counts as 0 once anyone in the class has a score for that assessment; assessments nobody has taken yet are left out and the remaining weights are scaled up.

_Check these cut-offs against your instructor's grading policy; the table is in `models/transmute.py` (`DEFAULT_TABLE`)._

## 7. Course topics map

| Syllabus topic | File and function |
|---|---|
| Variables, data types, comments, `input()`, arithmetic `+ - * / // % **` | `models/grading.py` `GradeCalculator.compute` (weighted sums); `services/stats.py` `population_stdev` (`**`), `histogram_bins` (`//`); `scripts/seed.py` `seed` (`%`, `//`); `pipeline/run.py` `ask_class_id` (`input()`) |
| Strings, string methods, selection, loops (`while`, `for`, `break`, `continue`) | `pipeline/clean.py` `clean_name` (`split`, `islower`, `upper`), `CleanStage.run` (`continue`); `models/rules.py` (`strip`, `upper`, `lower`, regex); `models/transmute.py` `TableTransmuter.transmute` (`for … break`); `pipeline/run.py` `ask_class_id` (`while`, `continue`) |
| Lists, tuples, dictionaries | `models/transmute.py` `DEFAULT_TABLE` (tuple of tuples); `services/criteria.py` `STANDARD_TEMPLATE`; `services/grade_service.py` `load_scores` (nested dict); API JSON responses |
| Functions, modules, sets | One module per stage in `pipeline/`; `pipeline/clean.py` `CleanStage.run` (`seen` set for duplicates); `services/grade_service.py` `compute_grades` (`given` set union); `models/rules.py` `KnownAssessmentRule` (set membership) |
| Exceptions, file I/O, recursion | `exceptions.py` (7 custom exceptions); `pipeline/base.py` `PipelineStage.execute` (`try/except/else/finally`); `pipeline/acquire.py` `read_source` (read CSV); `pipeline/serve.py` `write_report` and `pipeline/run.py` `append_log` (write files); recursion in `models/grading.py` `GradeCalculator.compute` and `validate_weights`, `services/criteria.py` `apply_template` |
| OOP: classes, objects, instance variables, methods, constructors, `_protected`, `__private` | `models/user.py` `User` (`self._id`, `self.__password_hash`), `models/grading.py` `GradeCalculator` (`self._tree`, `self._transmuter`), `pipeline/base.py` `StageResult` |
| Inheritance and polymorphism | `pipeline/base.py` `PipelineStage` → six stages override `run()`; `models/rules.py` `Rule` → four rules override `check()`; `models/transmute.py` `Transmuter` → `TableTransmuter` → `Base50Transmuter` override `transmute()`; `models/user.py` `User` → `Instructor`, `Student` override `home_url()` |
| Git and GitHub | This repository (feature branches + pull requests) |

## 8. RESTful API

All endpoints are under `/api`, take and return JSON, and report errors as `{"error": "message"}`. Auth is a session cookie set by `/api/auth/login`.

| Method | Path | Description | Body | Sample response | Role |
|---|---|---|---|---|---|
| POST | `/api/auth/register` | Create account and log in | `{role, name, email, password, student_no?, access_code?}` | `201 {"user": {...}, "redirect": "/student"}` | public |
| POST | `/api/auth/login` | Log in with email or student number | `{identifier, password}` | `200 {"user": {...}, "redirect": "/instructor"}` / `401` | public |
| POST | `/api/auth/logout` | Log out | – | `204` | any |
| GET | `/api/me` | Current user | – | `200 {"user": {...}}` / `401` | any |
| GET | `/api/classes` | My classes | – | `200 {"classes": [{"id": 1, "code": "ELEC 4", "students": 20, "average": 81.79}]}` | instructor |
| POST | `/api/classes` | Create class | `{code, title, section, term, transmutation?, use_template?}` | `201 {"class": {...}}` | instructor |
| GET | `/api/classes/:id` | Class with criteria | – | `200 {"class", "components", "assessments"}` / `403` / `404` | instructor (owner) |
| PUT | `/api/classes/:id` | Update class | `{code, title, section, term, transmutation}` | `200 {"class", "grades_computed"}` | instructor (owner) |
| DELETE | `/api/classes/:id` | Delete class | – | `204` | instructor (owner) |
| GET / POST | `/api/classes/:id/components` | List / add component | `{name, weight, parent_id?}` | `201 {"component", "warning"?}` / `400` over 100% / `409` | instructor |
| PUT / DELETE | `/api/components/:id` | Edit / delete component | `{name?, weight?}` | `200` / `204` | instructor |
| GET / POST | `/api/classes/:id/assessments` | List / add assessment | `{component_id, title, max_score}` | `201 {"assessment"}` / `409` duplicate title | instructor |
| PUT / DELETE | `/api/assessments/:id` | Edit / delete assessment | `{title?, max_score?}` | `200` / `204` / `409` max below a score | instructor |
| GET / POST | `/api/classes/:id/students` | Roster / enroll | `{student_no, name}` | `201 {"student"}` / `409` already enrolled | instructor |
| DELETE | `/api/classes/:id/students/:sid` | Remove from class | – | `204` / `404` | instructor |
| PUT | `/api/assessments/:aid/scores/:sid` | Set a score (0 ≤ raw ≤ max) | `{raw}` | `200 {"score", "grade": {"initial": 84.5, "transmuted": 2.25, "remarks": "PASSED"}}` | instructor |
| DELETE | `/api/assessments/:aid/scores/:sid` | Clear a score | – | `204` / `404` | instructor |
| POST | `/api/classes/:id/imports` | Upload CSV, run pipeline | multipart `file` | `201 {"run": {"status": "done", "stages": [...]}}` / `400 {"error", "run"}` | instructor |
| GET | `/api/classes/:id/grades` | All grades | – | `200 {"grades": [...]}` | instructor |
| GET | `/api/classes/:id/stats` | Statistics | – | `200 {"stats": {"mean": 81.79, "pass_rate": 75.0, ...}}` | instructor |
| GET / POST | `/api/classes/:id/notices` | List / send grade notices | `{student_ids?}` | `201 {"result": {"sent": 0, "simulated": 20, "failed": 0}}` | instructor |
| GET | `/api/pipeline/runs` | Recent runs (`?class_id=&limit=`) | – | `200 {"runs": [...]}` | instructor |
| GET | `/api/pipeline/runs/latest`, `/api/pipeline/runs/:id` | Run with per-stage log | – | `200 {"run": {"stages": [...]}}` / `404` | instructor |
| GET | `/api/me/grades` | My classes and grades | – | `200 {"grades": [...]}` | student |
| GET | `/api/me/grades/:class_id` | My breakdown | – | `200 {"grade", "breakdown"}` / `404` | student |
| POST | `/api/me/classes` | Join class by code | `{access_code}` | `201 {"class"}` / `404` / `409` | student |

Status codes used: 200, 201, 204, 400, 401, 403, 404, 409, 413, 500.

## 9. External APIs

| API | Link | Used for | Key? |
|---|---|---|---|
| QuickChart | https://quickchart.io | Grade distribution chart on the stats page (`services/quickchart.py`). 5 s timeout, 1 h in-memory cache, HTML bar fallback when it fails. | No |
| Brevo transactional email | https://developers.brevo.com | Grade notices (`services/email_notice.py`). 8 s timeout. Without a key, notices are recorded as "simulated". | Yes (`BREVO_API_KEY`, verified `MAIL_SENDER`) |

**Payments:** none. CS-01 collects no money.

## 10. Installation and run

```bash
git clone https://github.com/<owner>/<repo>.git
cd <repo>
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux/Git Bash: source .venv/bin/activate  (Git Bash on Windows: source .venv/Scripts/activate)
pip install -r requirements.txt
pip list
python -m unittest discover -s tests -v
python -m scripts.seed          # optional: the app also seeds itself when the database is empty
python -m flask --app app run --port 8000   # → http://127.0.0.1:8000 (Windows may block port 5000)
python -m pipeline.run          # run the pipeline from the terminal
```

## 11. Environment variables

| Variable | Example | Purpose |
|---|---|---|
| `SECRET_KEY` | long random string | Signs the session cookie |
| `DATABASE_PATH` | `data/klaro.db` | SQLite file |
| `AUTO_SEED` | `1` | Load sample data when the database is empty |
| `SITE_URL` | `https://klaro-tm6s.onrender.com` | Link inside grade notices |
| `SESSION_COOKIE_SECURE` | `1` on Render | Send the cookie over HTTPS only |
| `BREVO_API_KEY` | (secret) | Brevo email API key; blank = simulated notices |
| `MAIL_SENDER` | `you@example.com` | Verified Brevo sender |

## 12. Database setup and sample data

Tables: `users`, `students`, `classes`, `enrollments`, `components` (tree through `parent_id`), `assessments`, `scores`, `grades` (with breakdown JSON), `pipeline_runs`, `stage_logs`, `notices`. Schema: `services/schema.sql`.

```
users 1─0..1 students ─< enrollments >─ classes ─< components ─< components (children)
                 │                         │            └─< assessments ─< scores >─ students
                 └─< grades >──────────────┘
classes ─< pipeline_runs ─< stage_logs      classes ─< notices >─ students
```

Seed: `python -m scripts.seed` (made-up names; every password hashed; it also writes one CSV per class to `data/raw/` and imports each one through the real pipeline).

| Role / table | Count |
|---|---|
| Instructors | 20 |
| Students (accounts) | 45 |
| Classes | 22 |
| Enrollments | 440 |
| Components | 176 |
| Assessments | 220 |
| Scores | 4,100 |
| Grades | 440 |
| Pipeline runs | 22 (132 stage logs) |
| Notices | 24 |
| Sample CSVs in `data/raw/` | 22 files × 20 rows, plus `scores_with_errors.csv` |

**Test accounts** (sample data only, password `Password123!`):
- Instructor: `instructor1@klaro.test` … `instructor20@klaro.test`
- Student: `student1@klaro.test` or student number `2023-00001` … `student45@klaro.test`

## 13. Testing

```bash
python -m unittest discover -s tests -v 2> docs/test-results.txt
```

112 tests covering every pipeline stage (positive, negative and boundary cases), the full pipeline run and rollback, all model classes including inherited and overridden methods, every custom exception (`assertRaises`), every API endpoint group (status codes and JSON) with the Flask test client, and the external APIs replaced by `unittest.mock.patch` (success, timeout, non-200). Results: `docs/test-results.txt`. 

![Test run: Ran 112 tests, OK](docs/screenshots/test-results.png)

## 14. Deployment (Render)

1. Push to GitHub. On Render: **New → Blueprint** and pick the repo (uses `render.yaml`), or **New → Web Service** with build `pip install -r requirements.txt` and start `gunicorn app:app --workers 1 --threads 4`.
2. Set `SITE_URL` to the real URL; add `BREVO_API_KEY` and `MAIL_SENDER` if you want real emails.
3. Free-tier limits: the service sleeps after 15 minutes idle (open it a few minutes before presenting) and has no permanent disk, so the SQLite file resets on restart. Klaro seeds itself again when the database is empty; anything added during a demo is lost on restart.

## 15. AI slop vs. engineered

The one-prompt versions are in `ai-slop/` (never deployed): `dashboard_slop.html` (UI) and `import_slop.py` (CSV import feature). Screenshots and this table are also on the `/compare` page. Both screens were taken at the same sizes (desktop and phone).

| | AI slop (one prompt) | Engineered (Klaro) |
|---|---|---|
| Desktop | ![AI slop dashboard, desktop](static/compare/slop-desktop.png) | ![Klaro dashboard, desktop](static/compare/after-desktop.png) |
| Phone | ![AI slop dashboard, phone](static/compare/slop-phone.png) | ![Klaro dashboard, phone](static/compare/after-phone.png) |

| Area | AI slop | Engineered |
|---|---|---|
| Code structure | One function reads, checks and saves | Six stage classes, each with one job |
| Readability | No names for steps | Named stages, rule classes, docstrings |
| Validation | None | Four rule classes; reasons per row |
| Error handling | Crashes on bad input | Custom exceptions, friendly messages, rollback |
| Security | f-string SQL (injection), hard-coded secret | `?` placeholders, `.env`, hashed passwords, owner checks |
| Accessibility | Placeholder-only inputs, low contrast | Labels, focus styles, live regions |
| Responsiveness | Fixed 1400 px width | Fluid layout; table scrolls in its frame |
| Performance | One query per cell | One computation per import, one transaction |
| Tests | None | 112 unit tests |
| Documentation | None | README, pipeline doc, architecture page |

**Proof with tests:** `python -m unittest discover -s ai-slop -v` runs the same 8 import checks against both versions. The engineered pipeline passes all 8; the slop version fails 6 (over-max score, negative score, text score, blank cell, duplicate row, name with an apostrophe).

## 16. AI usage disclosure

| Tool | Used for |
|---|---|
| Claude (claude.ai) | Code and page design |

## 17. Contributors

| Name | GitHub | Role |
|---|---|---|
| Charles Caampued | [@charles-caampued](https://github.com/charles-caampued) | Project setup, database schema, user accounts, login and registration |
| Samantha Ondoy | [@samixieeee](https://github.com/samixieeee) | Grading engine, transmutation, import pipeline, statistics, QuickChart and Brevo notices |
| Harold Canilang | [@canilang0909-source](https://github.com/canilang0909-source) | REST API, API tests, instructor and student pages, README, architecture page, AI slop comparison |
