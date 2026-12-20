import os

# auth_service.config modül yüklenirken ayarları okur; testler için sabit bir secret.
os.environ.setdefault("JWT_SECRET", "test-secret-please-change-0123456789")
