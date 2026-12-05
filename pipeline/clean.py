"""Stage 3 - Clean: tidy names and numbers, drop blank scores and duplicates."""
from pipeline.base import PipelineStage


def clean_name(name):
    """'  dela cruz,   JUAN ' -> 'Dela Cruz, Juan'. Mixed-case words like 'McArthur' stay as typed."""
    words = str(name).split()
    fixed = []
    for word in words:
        if word.islower() or word.isupper():
            word = word[:1].upper() + word[1:].lower()
        fixed.append(word)
    return " ".join(fixed)


def clean_student_no(value):
    return str(value).strip().upper()


class CleanStage(PipelineStage):
    name = "Clean"
    description = "Trim and title-case names, normalize student numbers, drop blank cells and duplicates"

    def run(self, data, ctx):
        if not isinstance(data, list):
            raise TypeError("Clean expects a list of rows")
        seen = set()          # (student_no, assessment) pairs already kept
        names = {}            # first name seen for each student number
        cleaned = []
        for row in data:
            raw_text = str(row["raw"]).strip()
            if raw_text == "":
                continue  # not taken yet: leave the score empty
            student_no = clean_student_no(row["student_no"])
            assessment = " ".join(str(row["assessment"]).split())
            key = (student_no, assessment.lower())
            if key in seen:
                self.reject({"row": row["row_no"], "field": "student_no",
                             "reason": f"Duplicate score for {student_no} in '{assessment}' (kept the first)"})
                continue
            seen.add(key)
            name = names.setdefault(student_no, clean_name(row["name"]))
            cleaned.append({"row_no": row["row_no"], "student_no": student_no, "name": name,
                            "assessment": assessment, "raw": round(float(raw_text), 2)})
        return cleaned, len(data), len(cleaned)
