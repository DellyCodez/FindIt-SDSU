"""Checks for the shared page shell: security headers, scripts and the favicon."""

import re

import pytest

from app import create_app
from app.init_db import initialize_database
from app.storage import SQLiteStore


@pytest.fixture
def client(tmp_path):
    path = initialize_database(tmp_path / "shell.sqlite3")
    return create_app(SQLiteStore(path)).test_client()


@pytest.mark.parametrize("page", ["/", "/items", "/about", "/product", "/blog", "/resources"])
def test_pages_have_no_inline_scripts_or_cdns(client, page):
    response = client.get(page)
    assert response.status_code == 200
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    html = response.get_data(as_text=True)
    inline = [tag for tag in re.findall(r"<script\b[^>]*>", html) if "src=" not in tag]
    assert inline == [], "the CSP blocks inline scripts, so they have to be static files"
    assert "cdn." not in html


def test_database_tour_is_linked_in_local_mode(client):
    assert client.get("/database").status_code == 200
    assert 'href="/database"' in client.get("/").get_data(as_text=True)


def test_database_tour_is_unavailable_in_public_mode(tmp_path, monkeypatch):
    monkeypatch.setenv("FINDIT_PUBLIC", "1")
    monkeypatch.setenv("FINDIT_DEMO", "0")
    monkeypatch.setenv("SECRET_KEY", "test-only-secret")
    monkeypatch.setenv("FINDIT_ALLOWED_HOSTS", "localhost")
    path = initialize_database(tmp_path / "public.sqlite3", seed_demo=False)
    client = create_app(SQLiteStore(path)).test_client()
    assert client.get("/database", base_url="https://localhost").status_code == 404
    for url in ("/", "/items", "/resources"):
        response = client.get(url, base_url="https://localhost")
        assert response.status_code == 200
        assert 'href="/database"' not in response.get_data(as_text=True)


def test_favicon_request_redirects_to_the_svg_icon(client):
    response = client.get("/favicon.ico")
    assert response.status_code == 301 and response.headers["Location"].endswith("/static/favicon.svg")


def test_home_page_shows_live_counts(client):
    html = client.get("/").get_data(as_text=True)
    assert 'data-count="0"' in html  # fresh database: no reports yet
