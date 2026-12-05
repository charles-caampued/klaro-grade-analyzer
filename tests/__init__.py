import os
import tempfile

# Tests never touch the real database and never load sample data on import.
os.environ["AUTO_SEED"] = "0"
os.environ["DATABASE_PATH"] = os.path.join(tempfile.gettempdir(), "klaro_test_import.db")
os.environ.pop("BREVO_API_KEY", None)
