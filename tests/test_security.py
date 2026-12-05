import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from web import config, security
from web.main import _download, app

TEMPLATES = Path(__file__).parent.parent / "web" / "templates"


@pytest.mark.parametrize("url, expected", [
    ("https://tile.openstreetmap.org/{z}/{x}/{y}.png", "https://tile.openstreetmap.org"),
    ("https://{s}.tile.example.org/{z}/{x}/{y}.png", "https://*.tile.example.org"),
    ("http://localhost:8080/{z}/{x}/{y}.png", "http://localhost:8080"),
    ("ftp://example.org/x", None), ("", None), ("javascript:alert(1)", None),
    ("//tiles.example.org/{z}", None)])
def test_tile_origin(url, expected):
    assert security.tile_origin(url) == expected


def test_the_policy_forbids_inline_scripts_and_other_sites():
    policy = security.content_security_policy()
    assert "script-src 'self';" in policy and "'unsafe-eval'" not in policy
    assert "script-src 'self' 'unsafe-inline'" not in policy
    for directive in ("object-src 'none'", "frame-ancestors 'none'", "form-action 'self'",
                      "base-uri 'self'", "style-src 'self';"):
        assert directive in policy, directive
    assert "https://tile.openstreetmap.org" in policy


def test_the_policy_follows_the_tile_provider(monkeypatch):
    monkeypatch.setattr(config, "TILE_URL", "https://tiles.example.org/{z}/{x}/{y}.png")
    policy = security.content_security_policy()
    assert "https://tiles.example.org" in policy and "tile.openstreetmap.org" not in policy

def test_every_response_carries_the_security_headers():
    client = TestClient(app)
    for path in ("/", "/grid", "/open", "/static/style.css", "/missing-page"):
        headers = client.get(path).headers
        assert headers["x-content-type-options"] == "nosniff", path
        assert headers["x-frame-options"] == "DENY", path
        assert headers["referrer-policy"] == "strict-origin-when-cross-origin", path
        assert "geolocation=(self)" in headers["permissions-policy"], path
        assert "content-security-policy" in headers, path
        assert "content-security-policy-report-only" not in headers, path


def test_the_policy_can_be_set_to_report_only(monkeypatch):
    monkeypatch.setattr(config, "CSP_MODE", "report-only")
    headers = TestClient(app).get("/").headers
    assert "content-security-policy-report-only" in headers
    assert "content-security-policy" not in headers


def test_an_unknown_mode_falls_back_to_enforcing(monkeypatch):
    monkeypatch.setattr(config, "CSP_MODE", "weird")
    headers = TestClient(app).get("/").headers
    assert "content-security-policy" in headers
    assert "content-security-policy-report-only" not in headers

def test_oversized_requests_are_refused_before_they_are_read():
    client = TestClient(app)
    for path in ("/offgrid", "/grid", "/report/pdf", "/open"):
        r = client.post(path, data={"junk": "x" * 3_000_000})
        assert r.status_code == 413, path
        assert r.headers["x-content-type-options"] == "nosniff"


def test_downloads_are_not_cached():
    assert _download(b"x", "text/plain", "a.txt").headers["cache-control"] == "no-store"


def test_templates_have_no_inline_scripts_handlers_or_style_blocks():
    """The policy only allows scripts and styles from files: this test finds anything else."""
    problems = []
    for path in sorted(TEMPLATES.glob("*.html")):
        text = path.read_text(encoding="utf-8")
        for number, line in enumerate(text.splitlines(), start=1):
            if (re.search(r"<script(?![^>]*\bsrc=)", line) or re.search(r"\son[a-z]+\s*=", line)
                    or "javascript:" in line or "<style" in line):
                problems.append(f"{path.name}:{number}: {line.strip()[:90]}")
    assert not problems, "\n".join(problems) 