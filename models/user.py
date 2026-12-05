"""User accounts: a base User class with Instructor and Student subclasses."""
from werkzeug.security import check_password_hash, generate_password_hash


class User:
    role = "user"

    def __init__(self, user_id, name, email, password_hash):
        self._id = user_id                    # protected: read through .id
        self.name = name
        self.email = email
        self.__password_hash = password_hash  # private: never leaves the object

    @property
    def id(self):
        return self._id

    @staticmethod
    def hash_password(plain):
        return generate_password_hash(plain)

    def check_password(self, plain):
        return check_password_hash(self.__password_hash, plain)

    def home_url(self):
        """Where this user lands after logging in. Subclasses override it."""
        return "/"

    def can_manage_class(self, class_row):
        return False

    def to_dict(self):
        return {"id": self._id, "role": self.role, "name": self.name, "email": self.email}

    @classmethod
    def from_row(cls, row, student_row=None):
        """Build the right subclass from a users table row."""
        if row["role"] == "instructor":
            return Instructor(row["id"], row["name"], row["email"], row["password_hash"])
        if row["role"] == "student":
            student_id = student_row["id"] if student_row else None
            student_no = student_row["student_no"] if student_row else None
            return Student(row["id"], row["name"], row["email"], row["password_hash"],
                           student_id=student_id, student_no=student_no)
        raise ValueError(f"Unknown role: {row['role']}")


class Instructor(User):
    role = "instructor"

    def home_url(self):
        return "/instructor"

    def can_manage_class(self, class_row):
        return class_row is not None and class_row["instructor_id"] == self._id


class Student(User):
    role = "student"

    def __init__(self, user_id, name, email, password_hash, student_id=None, student_no=None):
        super().__init__(user_id, name, email, password_hash)
        self.student_id = student_id
        self.student_no = student_no

    def home_url(self):
        return "/student"

    def to_dict(self):
        data = super().to_dict()
        data["student_no"] = self.student_no
        return data
