"""Exit 0 when stub.py has a real DOWNLOAD_URL, else exit 1.

Used by build.bat to decide whether the stub installer can be built.

v3.1.20: the old check grepped the WHOLE file for "REPLACE-ME",
but stub.py itself contains that string in its runtime guard
(`if "REPLACE-ME" in DOWNLOAD_URL:` -- the stub refuses to run
with a placeholder URL), so the check ALWAYS exited 1 and
build.bat ALWAYS skipped the stub build, even with a real URL.
This now parses the DOWNLOAD_URL assignment itself: exit 0
only when the assigned value is a real https:// URL with no
placeholder left in it.
"""

import pathlib
import re
import sys

stub = pathlib.Path(__file__).resolve().parent / "stub.py"
text = stub.read_text(encoding="utf-8")
m = re.search(r'^DOWNLOAD_URL\s*=\s*"([^"]+)"', text, re.MULTILINE)
url = m.group(1) if m else ""
ok = bool(url) and url.startswith("https://") and "REPLACE-ME" not in url
sys.exit(0 if ok else 1)
