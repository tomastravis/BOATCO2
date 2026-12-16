"""Cold-start regression tests.

searoute (and its MARNET network) must be imported lazily, on the first
route calculation only, so health checks, ship search and the port list
do not pay for it on a serverless cold start. That can only be observed
in a fresh interpreter, hence the subprocess. Also guards uvicorn
staying out of the production requirements (Vercel loads the ASGI app
directly; uvicorn is a local-dev-only dependency).

Requires the backend dependencies for the subprocess test:
    pip install -r requirements.txt -r requirements-dev.txt
Skipped automatically when they are not installed.
"""

import subprocess
import sys
import textwrap
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))


class ColdStartTests(unittest.TestCase):
    def test_health_search_and_ports_do_not_import_searoute(self):
        try:
            import fastapi  # noqa: F401
            import httpx  # noqa: F401  (TestClient dependency)
        except ImportError as exc:  # pragma: no cover
            self.skipTest(f"backend dependencies not installed: {exc}")
        script = textwrap.dedent(
            """
            import sys
            from fastapi.testclient import TestClient
            from app.main import app

            assert "searoute" not in sys.modules, "imported at app import"
            client = TestClient(app)
            assert client.get("/api/health").status_code == 200
            body = client.get("/api/health",
                              params={"verbose": 1}).json()
            assert body["searoute_imported"] is False, body
            assert body["searoute_import_seconds"] is None, body
            assert client.get(
                "/api/search_boats",
                params={"q": "galeotta"}).status_code == 200
            assert client.get("/api/get_ports").status_code == 200
            assert "searoute" not in sys.modules, \\
                "health/search/ports imported searoute"
            print("lazy-ok")
            """)
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=BACKEND_DIR, capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0,
                         result.stdout + result.stderr)
        self.assertIn("lazy-ok", result.stdout)

    def test_uvicorn_not_in_production_requirements(self):
        requirements = (BACKEND_DIR / "requirements.txt").read_text(
            encoding="utf-8")
        packages = [line.split("==")[0].strip().lower()
                    for line in requirements.splitlines()
                    if line.strip() and not line.strip().startswith("#")]
        self.assertNotIn("uvicorn", packages)
        self.assertIn("fastapi", packages)
        self.assertIn("searoute", packages)


if __name__ == "__main__":
    unittest.main()
