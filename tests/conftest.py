import os
import sys

# Ensure tests run with in-memory Celery eager execution and without rate-limit interference
os.environ.setdefault("MOCK_CELERY", "true")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")

# Add the backend directory to sys.path so tests can import app modules directly
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../backend")))
