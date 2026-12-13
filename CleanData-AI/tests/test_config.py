"""Phase 1 config/utils smoke tests (no DB required)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.helpers import safe_filename, sha256_file  # noqa: E402
from utils.validators import validate_upload_filename  # noqa: E402


def test_validate_upload_accepts_supported_and_rejects_others():
    assert validate_upload_filename("data.csv", 10**7)[0] is True
    assert validate_upload_filename("data.parquet", 10**7)[0] is True
    ok, msg = validate_upload_filename("../../evil.exe", 10**7)
    assert ok is False and "Unsupported" in msg


def test_safe_filename_stripsTraversal():
    assert safe_filename("../../etc/passwd.csv") == "passwd.csv"


def test_sha256_file_changes_with_content(tmp_path):
    a = tmp_path / "a.txt"; a.write_text("hello")
    b = tmp_path / "b.txt"; b.write_text("different")
    assert sha256_file(a) != sha256_file(b)
    assert len(sha256_file(a)) == 64


def test_settings_url_shape():
    from config.settings import settings
    assert settings.database_url.startswith("postgresql+psycopg://")
    assert settings.postgres_db in settings.database_url
