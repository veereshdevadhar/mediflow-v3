import os, tempfile, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmp = tempfile.mkdtemp(prefix="mediflow_test_")
os.environ.setdefault("MEDIFLOW_SEED_DEMO_USERS", "true")
os.environ.setdefault("MEDIFLOW_SEED_SAMPLE_DATA", "true")
os.environ.setdefault("MEDIFLOW_AUTH_SECRET", "test-secret-test-secret-test-secret-0123456789")
os.environ.setdefault("MEDIFLOW_UPLOAD_DIR", os.path.join(_tmp, "uploads"))
os.environ.setdefault("MEDIFLOW_AI_USE_LLM", "false")
os.environ["MEDIFLOW_DEVICE_ALLOWED_SOURCES"] = "monitor-gw-01"
os.environ["MEDIFLOW_DEVICE_SHARED_SECRET"] = "0123456789abcdef0123456789abcdef0123"
