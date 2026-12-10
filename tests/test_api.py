"""REST API tests with the Flask test client: status codes and JSON bodies."""
import io
import os
import unittest
from unittest.mock import patch

from app import create_app
from tests.helpers import GOOD_CSV, PASSWORD, assessment_id, make_db, temp_db_path


class ApiTestCase(unittest.TestCase):
    def setUp(self):
        self.db_path = temp_db_path()
        conn, self.ids = make_db(self.db_path)
        self.quiz1 = assessment_id(conn, self.ids["class"], "Quiz 1")
        conn.close()
        self.app = create_app({"TESTING": True, "DATABASE_PATH": self.db_path, "AUTO_SEED": False})
        self.client = self.app.test_client()

    def tearDown(self):
        os.remove(self.db_path)

    def login(self, identifier="ana@test.ph", password=PASSWORD):
        return self.client.post("/api/auth/login", json={"identifier": identifier, "password": password})

    def upload(self, text, name="scores.csv"):
        return self.client.post(f"/api/classes/{self.ids['class']}/imports",
                                data={"file": (io.BytesIO(text.encode()), name)},
                                content_type="multipart/form-data")


class TestAuth(ApiTestCase):
    def test_register_instructor_and_duplicate(self):
        body = {"role": "instructor", "first_name": "Carlo", "last_name": "Ramos", "email": "carlo@test.ph", "password": "abc12345"}
        res = self.client.post("/api/auth/register", json=body)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.get_json()["redirect"], "/instructor")
        res = self.client.post("/api/auth/register", json=body)
        self.assertEqual(res.status_code, 409)
        self.assertIn("error", res.get_json())

    def test_register_validation(self):
        res = self.client.post("/api/auth/register", json={"role": "instructor", "first_name": "Al", "last_name": "Cruz", "email": "x",
                                                            "password": "abc12345"})
        self.assertEqual(res.status_code, 400)
        res = self.client.post("/api/auth/register", json={"role": "student", "first_name": "Al", "last_name": "Cruz",
                                                            "email": "al@test.ph", "password": "short",
                                                            "student_no": "2023-55555"})
        self.assertEqual(res.status_code, 400)
        self.assertEqual(self.client.post("/api/auth/register", data="nope").status_code, 400)

    def test_register_combines_name_parts(self):
        body = {"role": "student", "first_name": "  juan ", "middle_name": "santos", "last_name": "DELA CRUZ",
                "suffix": "Jr.", "email": "juan@test.ph", "password": "abc12345", "student_no": "2023-44444"}
        res = self.client.post("/api/auth/register", json=body)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.get_json()["user"]["name"], "Juan Santos Dela Cruz Jr.")
        conn = make_db.__globals__["connect"](self.db_path)
        roster = conn.execute("SELECT name FROM students WHERE student_no = '2023-44444'").fetchone()["name"]
        conn.close()
        self.assertEqual(roster, "Dela Cruz, Juan S. Jr.")

    def test_register_name_part_errors(self):
        base = {"role": "instructor", "email": "n@test.ph", "password": "abc12345"}
        cases = [{"first_name": "Ana"}, {"last_name": "Cruz"},
                 {"first_name": "Ana1", "last_name": "Cruz"},
                 {"first_name": "Ana", "last_name": "Cruz", "suffix": "Esq."}]
        for extra in cases:
            res = self.client.post("/api/auth/register", json={**base, **extra})
            self.assertEqual(res.status_code, 400, extra)
            self.assertIn("error", res.get_json())

    def test_student_claiming_roster_number_needs_class_code(self):
        body = {"role": "student", "first_name": "New", "last_name": "Person", "email": "np@test.ph", "password": "abc12345",
                "student_no": "2023-77777"}
        conn = make_db.__globals__["connect"](self.db_path)
        conn.execute("INSERT INTO students (student_no, name) VALUES ('2023-77777', 'Person, New')")
        sid = conn.execute("SELECT id FROM students WHERE student_no = '2023-77777'").fetchone()["id"]
        conn.execute("INSERT INTO enrollments (class_id, student_id) VALUES (?, ?)", (self.ids["class"], sid))
        conn.commit()
        conn.close()
        self.assertEqual(self.client.post("/api/auth/register", json=body).status_code, 403)
        res = self.client.post("/api/auth/register", json={**body, "access_code": "abc123"})
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.get_json()["user"]["student_no"], "2023-77777")

    def test_login_logout(self):
        self.assertEqual(self.login(password="wrong").status_code, 401)
        self.assertEqual(self.client.get("/api/me").status_code, 401)
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(self.client.get("/api/me").get_json()["user"]["role"], "instructor")
        self.assertEqual(self.client.post("/api/auth/logout").status_code, 204)
        self.assertEqual(self.client.get("/api/me").status_code, 401)

    def test_student_logs_in_with_student_number(self):
        res = self.login("2023-00001")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["redirect"], "/student")


class TestClasses(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.login()

    def test_create_list_update_delete(self):
        res = self.client.post("/api/classes", json={"code": "IAS 102", "title": "Info Assurance",
                                                     "section": "IV-BSIT-A", "term": "1st Sem"})
        self.assertEqual(res.status_code, 201)
        new_id = res.get_json()["class"]["id"]
        self.assertEqual(len(self.client.get(f"/api/classes/{new_id}/components").get_json()["components"]), 8)
        self.assertEqual(len(self.client.get("/api/classes").get_json()["classes"]), 2)
        res = self.client.put(f"/api/classes/{new_id}", json={"code": "IAS 102", "title": "Info Assurance",
                                                              "section": "IV-BSIT-B", "term": "1st Sem",
                                                              "transmutation": "base50"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["class"]["transmutation"], "base50")
        self.assertEqual(self.client.delete(f"/api/classes/{new_id}").status_code, 204)
        self.assertEqual(self.client.get(f"/api/classes/{new_id}").status_code, 404)

    def test_validation_and_ownership(self):
        res = self.client.post("/api/classes", json={"code": "X", "title": "Title", "section": "A", "term": "T",
                                                     "transmutation": "curve"})
        self.assertEqual(res.status_code, 400)
        self.assertEqual(self.client.post("/api/classes", json={"code": ""}).status_code, 400)
        self.client.post("/api/auth/logout")
        self.login("ben@test.ph")
        self.assertEqual(self.client.get(f"/api/classes/{self.ids['class']}").status_code, 403)

    def test_student_cannot_use_instructor_api(self):
        self.client.post("/api/auth/logout")
        self.login("2023-00001")
        self.assertEqual(self.client.get("/api/classes").status_code, 403)

    def test_component_weight_rules(self):
        cls = self.ids["class"]
        res = self.client.post(f"/api/classes/{cls}/components", json={"name": "Extra", "weight": 10})
        self.assertEqual(res.status_code, 400)  # top level is already 100%
        self.assertIn("110%", res.get_json()["error"])
        comps = self.client.get(f"/api/classes/{cls}/components").get_json()["components"]
        quizzes = next(c for c in comps if c["name"] == "Quizzes")
        res = self.client.post(f"/api/classes/{cls}/components",
                               json={"name": "Sub", "weight": 10, "parent_id": quizzes["id"]})
        self.assertEqual(res.status_code, 409)  # Quizzes holds assessments
        res = self.client.put(f"/api/components/{quizzes['id']}", json={"weight": 20})
        self.assertEqual(res.status_code, 200)
        self.assertIn("warning", res.get_json())  # Midterm now adds to 90%
        self.assertEqual(self.client.put(f"/api/components/{quizzes['id']}", json={"weight": 0}).status_code, 400)

    def test_assessment_rules(self):
        cls = self.ids["class"]
        comps = self.client.get(f"/api/classes/{cls}/components").get_json()["components"]
        quizzes = next(c for c in comps if c["name"] == "Quizzes")
        midterm = next(c for c in comps if c["name"] == "Midterm")
        res = self.client.post(f"/api/classes/{cls}/assessments",
                               json={"title": "Quiz 1", "max_score": 10, "component_id": quizzes["id"]})
        self.assertEqual(res.status_code, 409)
        res = self.client.post(f"/api/classes/{cls}/assessments",
                               json={"title": "Seatwork", "max_score": 10, "component_id": midterm["id"]})
        self.assertEqual(res.status_code, 409)
        res = self.client.post(f"/api/classes/{cls}/assessments",
                               json={"title": "Quiz 5", "max_score": -1, "component_id": quizzes["id"]})
        self.assertEqual(res.status_code, 400)
        res = self.client.post(f"/api/classes/{cls}/assessments",
                               json={"title": "Quiz 5", "max_score": 15, "component_id": quizzes["id"]})
        self.assertEqual(res.status_code, 201)
        new_id = res.get_json()["assessment"]["id"]
        student = self.ids["students"][0]
        self.client.put(f"/api/assessments/{new_id}/scores/{student}", json={"raw": 14})
        self.assertEqual(self.client.put(f"/api/assessments/{new_id}", json={"max_score": 10}).status_code, 409)
        self.assertEqual(self.client.delete(f"/api/assessments/{new_id}").status_code, 204)


class TestScoresAndRoster(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.login()

    def test_put_score_returns_new_grade(self):
        student = self.ids["students"][0]
        res = self.client.put(f"/api/assessments/{self.quiz1}/scores/{student}", json={"raw": 20})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["grade"]["initial"], 100.0)
        self.assertEqual(self.client.put(f"/api/assessments/{self.quiz1}/scores/{student}",
                                         json={"raw": 21}).status_code, 400)
        self.assertEqual(self.client.put(f"/api/assessments/{self.quiz1}/scores/{student}",
                                         json={"raw": "abc"}).status_code, 400)
        self.assertEqual(self.client.put(f"/api/assessments/{self.quiz1}/scores/9999",
                                         json={"raw": 5}).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/assessments/{self.quiz1}/scores/{student}").status_code, 204)
        self.assertEqual(self.client.delete(f"/api/assessments/{self.quiz1}/scores/{student}").status_code, 404)

    def test_enroll_duplicate_and_remove(self):
        cls = self.ids["class"]
        res = self.client.post(f"/api/classes/{cls}/students", json={"student_no": "2023-12345", "name": "cruz, ana"})
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.get_json()["student"]["name"], "Cruz, Ana")
        res = self.client.post(f"/api/classes/{cls}/students", json={"student_no": "2023-12345", "name": "Cruz, Ana"})
        self.assertEqual(res.status_code, 409)
        self.assertEqual(self.client.post(f"/api/classes/{cls}/students",
                                          json={"student_no": "bad no", "name": "X Y Z"}).status_code, 400)
        sid = res.get_json() and self.client.get(f"/api/classes/{cls}/students").get_json()["students"]
        target = next(s for s in sid if s["student_no"] == "2023-12345")
        self.assertEqual(self.client.delete(f"/api/classes/{cls}/students/{target['id']}").status_code, 204)
        self.assertEqual(self.client.delete(f"/api/classes/{cls}/students/{target['id']}").status_code, 404)


class TestImportsGradesNotices(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.login()

    def test_import_good_file(self):
        res = self.upload(GOOD_CSV)
        self.assertEqual(res.status_code, 201)
        run = res.get_json()["run"]
        self.assertEqual(run["status"], "done")
        grades = self.client.get(f"/api/classes/{self.ids['class']}/grades").get_json()["grades"]
        self.assertEqual(len(grades), 3)
        stats = self.client.get(f"/api/classes/{self.ids['class']}/stats").get_json()["stats"]
        self.assertEqual(stats["count"], 3)
        runs = self.client.get("/api/pipeline/runs").get_json()["runs"]
        self.assertEqual(len(runs), 1)
        detail = self.client.get(f"/api/pipeline/runs/{runs[0]['id']}").get_json()["run"]
        self.assertEqual(len(detail["stages"]), 6)

    def test_import_errors(self):
        res = self.upload("bad,header\n1,2\n")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.get_json()["run"]["status"], "failed")
        self.assertEqual(self.upload("a", name="scores.txt").status_code, 400)
        res = self.client.post(f"/api/classes/{self.ids['class']}/imports", data={},
                               content_type="multipart/form-data")
        self.assertEqual(res.status_code, 400)

    def test_pipeline_runs_validation_and_privacy(self):
        self.assertEqual(self.client.get("/api/pipeline/runs?limit=abc").status_code, 400)
        self.assertEqual(self.client.get("/api/pipeline/runs/latest").status_code, 404)
        self.upload(GOOD_CSV)
        self.client.post("/api/auth/logout")
        self.login("ben@test.ph")
        self.assertEqual(self.client.get("/api/pipeline/runs").get_json()["runs"], [])

    def test_notices_are_simulated_without_key(self):
        self.assertEqual(self.client.post(f"/api/classes/{self.ids['class']}/notices", json={}).status_code, 400)
        self.upload(GOOD_CSV)
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("BREVO_API_KEY", None)
            res = self.client.post(f"/api/classes/{self.ids['class']}/notices", json={})
        self.assertEqual(res.status_code, 201)
        result = res.get_json()["result"]
        self.assertEqual(result["simulated"], 2)  # the new student has no account email
        self.assertEqual(result["failed"], 1)
        self.assertEqual(len(self.client.get(f"/api/classes/{self.ids['class']}/notices").get_json()["notices"]), 3)


class TestStudentApi(ApiTestCase):
    def test_student_grades_breakdown_and_join(self):
        self.login()
        self.upload(GOOD_CSV)
        self.client.post("/api/auth/logout")
        self.login("s1@test.ph")
        grades = self.client.get("/api/me/grades").get_json()["grades"]
        self.assertEqual(len(grades), 1)
        res = self.client.get(f"/api/me/grades/{self.ids['class']}")
        self.assertEqual(res.status_code, 200)
        self.assertIn("children", res.get_json()["breakdown"]["tree"])
        self.assertEqual(self.client.get("/api/me/grades/9999").status_code, 404)
        self.assertEqual(self.client.post("/api/me/classes", json={"access_code": "ABC123"}).status_code, 409)
        self.assertEqual(self.client.post("/api/me/classes", json={"access_code": "NOPE99"}).status_code, 404)

    def test_instructor_blocked_from_student_api(self):
        self.login()
        self.assertEqual(self.client.get("/api/me/grades").status_code, 403)


class TestPagesAndErrors(ApiTestCase):
    def test_unknown_api_route_is_json(self):
        res = self.client.get("/api/nothing-here")
        self.assertEqual(res.status_code, 404)
        self.assertIn("error", res.get_json())

    def test_pages_render(self):
        for path in ("/", "/login", "/register", "/architecture", "/compare"):
            self.assertEqual(self.client.get(path).status_code, 200, path)
        self.assertEqual(self.client.get("/instructor").status_code, 302)
        self.login()
        cls = self.ids["class"]
        for path in ("/instructor", f"/classes/{cls}", f"/classes/{cls}/criteria", f"/classes/{cls}/import",
                     f"/classes/{cls}/stats", f"/classes/{cls}/settings", "/pipeline", f"/classes/{cls}/template.csv"):
            self.assertEqual(self.client.get(path).status_code, 200, path)
        self.assertEqual(self.client.get("/classes/9999").status_code, 404)

    def test_criteria_and_settings_are_separate_pages(self):
        self.login()
        cls = self.ids["class"]
        criteria = self.client.get(f"/classes/{cls}/criteria").get_data(as_text=True)
        settings = self.client.get(f"/classes/{cls}/settings").get_data(as_text=True)
        self.assertIn("Grading criteria", criteria)
        self.assertNotIn('id="settings-form"', criteria)
        self.assertIn('id="settings-form"', settings)
        self.assertIn('id="delete-class"', settings)
        self.assertIn(f'href="/classes/{cls}/settings"', criteria)

    def test_architecture_page_has_app_navigation(self):
        html = self.client.get("/architecture").get_data(as_text=True)
        self.assertIn('class="kn-topbar"', html)
        self.assertIn('href="/login"', html)
        self.login()
        html = self.client.get("/architecture").get_data(as_text=True)
        self.assertIn('href="/instructor"', html)
        self.assertIn('href="/pipeline"', html)


if __name__ == "__main__":
    unittest.main()
