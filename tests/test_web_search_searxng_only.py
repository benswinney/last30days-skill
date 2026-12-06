"""Tests for the opt-in LAST30DAYS_SEARXNG_ONLY flag (local patch) in web_search_keyless."""

from unittest import mock

import pytest

from lib import web_search_keyless

_RANGE = ("2026-02-25", "2026-03-27")
_URL = "https://searxng.example"
_DDG_HTML = """
<div class="result">
  <a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fpost&amp;rut=x">First</a>
  <a class="result__snippet" href="//x">A snippet.</a>
</div>
"""
_SEARXNG = {"results": [{"url": "https://searxng.example/a", "title": "SX A", "content": "sx"}]}


@pytest.fixture(autouse=True)
def _no_ambient_flag(monkeypatch):
    monkeypatch.delenv(web_search_keyless.SEARXNG_ONLY_ENV, raising=False)


@pytest.fixture(autouse=True)
def _no_reddit_web_floor():
    """This module tests the real floor; override the suite-wide stub."""
    from lib import reddit_discover
    reddit_discover.reset_run_state()
    web_search_keyless.reset_rung_health()
    yield
    reddit_discover.reset_run_state()
    web_search_keyless.reset_rung_health()


def _search(config, query="topic"):
    with mock.patch.object(web_search_keyless.http, "get_text", return_value=_DDG_HTML) as html_rungs, \
         mock.patch.object(web_search_keyless.http, "get", return_value=_SEARXNG):
        items, artifact = web_search_keyless.keyless_search(query, _RANGE, config)
    return items, artifact, html_rungs


@pytest.mark.parametrize("flag", ["1", "true", "TRUE", "yes", "on"])
def test_url_and_only_skip_every_html_rung(flag):
    items, artifact, html_rungs = _search(
        {"LAST30DAYS_SEARXNG_URL": _URL, "LAST30DAYS_SEARXNG_ONLY": flag})
    html_rungs.assert_not_called()
    assert [i["url"] for i in items] == ["https://searxng.example/a"]
    assert artifact["keyless_backend"] == "searxng"
    assert artifact["keyless_rungs"] == {rung: "skipped" for rung in web_search_keyless.RUNGS[1:]}


def test_only_applies_to_reddit_queries_too():
    items, artifact, html_rungs = _search(
        {"LAST30DAYS_SEARXNG_URL": _URL, "LAST30DAYS_SEARXNG_ONLY": "1"}, query="site:reddit.com topic")
    html_rungs.assert_not_called()
    assert artifact["keyless_backend"] == "searxng"
    assert set(artifact["keyless_rungs"].values()) == {"skipped"}
    assert "brave" in artifact["keyless_rungs"]


def test_only_is_read_from_the_process_environment(monkeypatch):
    monkeypatch.setenv(web_search_keyless.SEARXNG_ONLY_ENV, "1")
    items, artifact, html_rungs = _search({"LAST30DAYS_SEARXNG_URL": _URL})
    html_rungs.assert_not_called()
    assert artifact["keyless_backend"] == "searxng"


def test_url_alone_runs_upstreams_ladder():
    items, artifact, html_rungs = _search({"LAST30DAYS_SEARXNG_URL": _URL})
    html_rungs.assert_called()
    assert items[0]["url"] == "https://example.com/post"
    assert artifact["keyless_backend"] == "ddg"


@pytest.mark.parametrize("flag", ["0", "false", "", "no"])
def test_falsy_flag_with_url_runs_upstreams_ladder(flag):
    items, artifact, html_rungs = _search(
        {"LAST30DAYS_SEARXNG_URL": _URL, "LAST30DAYS_SEARXNG_ONLY": flag})
    html_rungs.assert_called()
    assert artifact["keyless_backend"] == "ddg"


def test_only_without_url_leaves_the_ladder_unchanged():
    items, artifact, html_rungs = _search({"LAST30DAYS_SEARXNG_ONLY": "1"})
    html_rungs.assert_called()
    assert items[0]["url"] == "https://example.com/post"
    assert artifact["keyless_backend"] == "ddg"


def test_reddit_lane_hands_the_flag_to_the_search_with_the_url():
    from lib import reddit_discover
    seen = []

    def search(query, date_range, config, count=5, **kwargs):
        seen.append(dict(config))
        return [], {}

    reddit_discover.web_refs(
        "topic", search=search, from_date=_RANGE[0], to_date=_RANGE[1],
        config={"LAST30DAYS_SEARXNG_URL": _URL, "LAST30DAYS_SEARXNG_ONLY": "1"})
    reddit_discover.reset_run_state()
    reddit_discover.web_refs("topic", search=search, from_date=_RANGE[0], to_date=_RANGE[1], config={"LAST30DAYS_SEARXNG_URL": _URL})
    assert seen[0] == {"LAST30DAYS_SEARXNG_URL": _URL, "LAST30DAYS_SEARXNG_ONLY": "1"}
    assert seen[-1] == {"LAST30DAYS_SEARXNG_URL": _URL}
