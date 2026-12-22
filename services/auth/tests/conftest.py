import os

# auth_service.config reads settings at import time; use a fixed secret for tests.
os.environ.setdefault("JWT_SECRET", "test-secret-please-change-0123456789")
