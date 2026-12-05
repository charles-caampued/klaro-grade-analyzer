import unittest

from models.user import Instructor, Student, User
from tests.helpers import hashed


class TestUsers(unittest.TestCase):
    def test_password_is_hashed_and_private(self):
        user = Instructor(1, "Ana", "ana@test.ph", hashed("Secret123"))
        self.assertTrue(user.check_password("Secret123"))
        self.assertFalse(user.check_password("wrong"))
        self.assertFalse(hasattr(user, "__password_hash"))
        self.assertNotIn("password", str(user.to_dict()))

    def test_home_url_is_overridden(self):
        self.assertEqual(User(1, "x", "x@x.ph", "h").home_url(), "/")
        self.assertEqual(Instructor(1, "x", "x@x.ph", "h").home_url(), "/instructor")
        self.assertEqual(Student(1, "x", "x@x.ph", "h").home_url(), "/student")

    def test_can_manage_class(self):
        teacher = Instructor(7, "x", "x@x.ph", "h")
        self.assertTrue(teacher.can_manage_class({"instructor_id": 7}))
        self.assertFalse(teacher.can_manage_class({"instructor_id": 8}))
        self.assertFalse(Student(7, "x", "x@x.ph", "h").can_manage_class({"instructor_id": 7}))

    def test_from_row_builds_right_subclass(self):
        row = {"id": 3, "role": "student", "name": "S", "email": "s@x.ph", "password_hash": "h"}
        user = User.from_row(row, {"id": 9, "student_no": "2023-00009"})
        self.assertIsInstance(user, Student)
        self.assertEqual(user.to_dict()["student_no"], "2023-00009")
        with self.assertRaises(ValueError):
            User.from_row({**row, "role": "admin"})


if __name__ == "__main__":
    unittest.main()
