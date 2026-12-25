"""check_stub_url must look at src/stub.py, not installer/stub.py."""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_check_stub_url_finds_src_stub():
    script = ROOT / "installer" / "check_stub_url.py"
    result = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
    # stub.py ships a real DOWNLOAD_URL, so the check passes (exit 0).
    # Before the fix it read installer/stub.py and crashed with FileNotFoundError.
    assert result.returncode == 0, result.stderr
