from datetime import datetime, timedelta, timezone
import json
from unittest.mock import Mock

import pytest
import requests

import main
from sources import discovery


URL = "https://example.org/ai"
PERMALINK = "https://aihot.news/items/test123"


def selected(**changes):
    return {
        "originalTitle": "New AI release", "title": "平台译题", "summary": "平台摘要",
        "selected": True, "publishedAt": datetime.now(timezone.utc).isoformat(),
        "links": {"original": URL, "aihot": PERMALINK}, "source": {"name": "Example"},
        "attribution": {"name": "AIHOT", "url": PERMALINK}, **changes,
    }


@pytest.fixture
def get(monkeypatch):
    request = Mock()
    request.return_value.status_code = 200
    request.return_value.json.return_value = {"schemaVersion": 1, "items": [selected()]}
    monkeypatch.setattr(requests, "get", request)
    return request


def test_selected_preserves_original_and_credit(get):
    cfg = main.load_config()
    item, = main.collect({"aihot": cfg["aihot"]})
    get.assert_called_once()
    args, kwargs = get.call_args
    assert args == ("https://aihot.news/api/v1/items",)
    assert kwargs["params"]["mode"] == "selected"
    assert kwargs["headers"]["Accept-Encoding"] == "gzip"
    assert kwargs["timeout"] > 0
    assert item["url"] == item["id"] == URL
    assert item["section"] == "AI" and item["title"] == "New AI release"
    assert "Example" in item["source"] and "AIHOT" in item["source"]
    assert "平台" not in str(item)
    assert item["_published_dt"].tzinfo == timezone.utc
    for text in (main.digest_mod.build_markdown([item], cfg), main.site_builder._card(item)):
        assert URL in text and PERMALINK in text and "AIHOT" in text


def test_disabled_is_offline(get):
    assert main.collect({"aihot": {"enabled": False}}) == []
    get.assert_not_called()


@pytest.mark.parametrize("status", [304, 406, 429, 503])
def test_aihot_failure_isolated(get, status, monkeypatch):
    get.return_value.status_code = status
    if status >= 400:
        get.return_value.raise_for_status.side_effect = requests.HTTPError(str(status))
    monkeypatch.setattr(main, "fetch_feed", lambda *_: [{"title": "Existing"}])
    cfg = {"rss": [{"name": "RSS", "url": URL}], "aihot": {"enabled": True}}
    assert main.collect(cfg) == [{"title": "Existing"}]
    get.assert_called_once()


def test_timeout_and_bad_response(get):
    get.side_effect = requests.Timeout()
    assert discovery.fetch_aihot() == []
    get.side_effect = None
    get.return_value.json.side_effect = requests.JSONDecodeError("bad", "", 0)
    assert discovery.fetch_aihot() == []
    get.return_value.json.side_effect = None
    for payload in (None, [], {"schemaVersion": 1, "items": {}}, {"schemaVersion": 2, "items": [selected()]}):
        get.return_value.json.return_value = payload
        assert discovery.fetch_aihot() == []


def test_skip_broken_articles_and_apply_limits(get):
    get.return_value.json.return_value["items"] = [
        None, selected(links=None), selected(selected=False), selected(originalTitle=None),
        selected(source=[]), selected(attribution={"name": "Other", "url": URL}), selected(publishedAt=None), selected(publishedAt="bad-date"),
        selected(publishedAt="2099-01-01T00:00:00Z"),
        selected(links={"original": "javascript:alert(1)", "aihot": PERMALINK}),
        selected(links={"original": "https://[broken", "aihot": PERMALINK}),
        selected(links={"original": URL, "aihot": "https://aihot.news.evil.invalid/items/id"}),
        selected(originalTitle="Blocked"), selected(), selected(originalTitle="Overflow", publishedAt="2020-01-01T00:00:00Z"),
    ]
    cfg = {"aihot": {"enabled": True, "max_items": 1, "block_keywords": ["Blocked"]}}
    item, = main.collect(cfg)
    assert item["title"] == "New AI release"


def test_last30days_offline_import(tmp_path, monkeypatch, get):
    cfg = {"last30days": {**main.load_config()["last30days"], "enabled": True}}
    monkeypatch.delenv("LAST30DAYS_EXPORT", raising=False)
    assert main.collect(cfg) == []
    path = tmp_path / "export.json"
    monkeypatch.setenv("LAST30DAYS_EXPORT", str(path))
    assert main.collect(cfg) == []
    for bad in ("{", "null", '{"schema_version":"1.4","results":{}}'):
        path.write_text(bad)
        assert main.collect(cfg) == []
    row = {"title": "New AI release", "url": URL, "source": "hn",
           "published_at": datetime.now(timezone.utc).date().isoformat(), "summary": "private snippet"}
    data = {"schema_version": "1.4", "query": "private topic", "results": [
        None, {**row, "source": "corpus"}, {**row, "url": "file:///private"},
        {**row, "published_at": None}, {**row, "source": "x"}, row,
    ]}
    path.write_text(json.dumps(data))
    item, = main.collect(cfg)
    assert item["id"] == URL and item["section"] == "AI"
    assert "Last30Days" in item["source"] and "private" not in str(item)
    assert item["_published_dt"].tzinfo == timezone.utc
    for change in ({"schema_version": "2.0"}, {"kind": "discovery"}, {"comparison": True}):
        path.write_text(json.dumps({**data, **change}))
        assert main.collect(cfg) == []
    get.assert_not_called()


def test_pipeline_window_dedupe_and_seen(get, monkeypatch, tmp_path):
    old = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    get.return_value.json.return_value["items"] = [
        selected(), selected(links={"original": URL + "/old", "aihot": PERMALINK}, publishedAt=old),
        selected(links={"original": URL + "/other", "aihot": PERMALINK}),
    ]
    rss = {"url": URL, "id": "feed:1", "source": "RSS", "title": "AI release", "section": "AI"}
    monkeypatch.setattr(main, "fetch_feed", lambda *_: [rss])
    cfg = {"rss": [{"name": "RSS", "url": URL}], "aihot": {"enabled": True, "section": "AI"},
           "lookback_hours": 48}
    monkeypatch.setattr(main, "load_config", lambda: cfg)
    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setattr(main, "SEEN_PATH", tmp_path / "seen.json")
    for key in ("SMTP_USER", "GEMINI_API_KEY", "FORCE_REPROCESS"):
        monkeypatch.delenv(key, raising=False)
    site = Mock()
    monkeypatch.setattr(main.site_builder, "build", site)
    main.main()
    items = site.call_args.args[0]
    assert [(i["url"], i["source"]) for i in items] == [(URL, "RSS"), (URL + "/other", "Example · AIHOT")]
    assert URL in main.load_seen()
    main.main()
    site.assert_called_once()


def test_two_sources_through_ai_and_renderers(get, tmp_path, monkeypatch):
    import markdown

    cfg = main.load_config()
    cfg.update(youtube=[], rss=[], tavily={})
    cfg["last30days"]["enabled"] = True
    row = {"title": "New AI release", "source": "github", "url": URL,
           "published_at": datetime.now(timezone.utc).isoformat(), "summary": "private snippet"}
    path = tmp_path / "input.json"
    path.write_text(json.dumps({"schema_version": "1.4", "query": "private topic", "results": [
        row, {**row, "url": URL + "/paper", "title": "Research on model evaluations", "source": "arxiv"},
    ]}))
    monkeypatch.setenv("LAST30DAYS_EXPORT", str(path))
    monkeypatch.setenv("GEMINI_API_KEY", "mock")
    monkeypatch.delenv("SMTP_USER", raising=False)
    monkeypatch.setattr(main, "load_config", lambda: cfg)
    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setattr(main, "SEEN_PATH", tmp_path / "seen.json")
    monkeypatch.setattr(main.site_builder, "DOCS", tmp_path / "docs")
    monkeypatch.setattr(main.site_builder, "DIGEST_DIR", tmp_path / "docs/digests")
    generate = Mock(side_effect=[
        {"analyses": [{"score": 80, "topic": "AI", "summary": s} for s in ("模型发布", "评测研究")]},
        {"groups": []},
    ])
    monkeypatch.setattr(main.digest_mod, "generate", generate)
    main.main()
    prompt = generate.call_args_list[0].args[0]
    assert prompt.count("仅有原文标题") == 2
    md = next((tmp_path / "state/digests").glob("*.md")).read_text()
    page = (tmp_path / "docs/index.html").read_text()
    assert set(main.load_seen()) == {URL, URL + "/paper"}
    for html in (page, markdown.markdown(md, extensions=["extra"])):
        for link in (PERMALINK, URL, URL + "/paper"):
            assert html.count(f'href="{link}"') == 1
        assert "AIHOT" in html and "Last30Days" in html
        assert "模型发布" in html and "评测研究" in html
    for text in (prompt, md, page):
        assert "平台" not in text and "private" not in text


def test_config_skips_last30days_even_with_path(monkeypatch, get):
    cfg = main.load_config()
    monkeypatch.setenv("LAST30DAYS_EXPORT", "unused.json")
    reader = Mock()
    monkeypatch.setattr(discovery, "load_last30days", reader)
    assert cfg["last30days"]["enabled"] is False
    assert main.collect({"last30days": cfg["last30days"]}) == []
    reader.assert_not_called()
    get.assert_not_called()


@pytest.mark.parametrize("status", [302, 307])
def test_aihot_does_not_follow_redirects(get, status):
    get.return_value.status_code = status
    assert discovery.fetch_aihot() == []
    assert get.call_args.kwargs["allow_redirects"] is False


@pytest.mark.parametrize("rss_first", [True, False])
def test_staggered_guid_and_url(monkeypatch, tmp_path, get, rss_first):
    rss = {"url": URL, "id": "feed:1", "source": "RSS", "title": "Article", "section": "AI"}
    cfg = {"rss": [{"name": "RSS", "url": URL}], "aihot": {"enabled": True}}
    monkeypatch.setattr(main, "load_config", lambda: cfg)
    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setattr(main, "SEEN_PATH", tmp_path / "seen.json")
    for key in ("SMTP_USER", "GEMINI_API_KEY", "FORCE_REPROCESS"):
        monkeypatch.delenv(key, raising=False)
    site = Mock()
    monkeypatch.setattr(main.site_builder, "build", site)
    feed = Mock(return_value=[rss] if rss_first else [])
    monkeypatch.setattr(main, "fetch_feed", feed)
    response = get.return_value.json.return_value
    response["items"] = [] if rss_first else [selected()]
    main.main()
    site.assert_called_once()
    if rss_first:
        assert URL not in main.load_seen()
    feed.return_value = [] if rss_first else [rss]
    response["items"] = [selected()] if rss_first else []
    main.main()
    site.assert_called_once()
    assert {"feed:1", URL} <= main.load_seen().keys()
    monkeypatch.setenv("FORCE_REPROCESS", "1")
    main.main()
    assert site.call_count == 2


def test_existing_rss_guid_blocks_new_discovery_link(monkeypatch, tmp_path, get):
    cfg = {"rss": [{"name": "RSS", "url": URL}], "aihot": {"enabled": True}}
    monkeypatch.setattr(main, "load_config", lambda: cfg)
    monkeypatch.setattr(main, "SEEN_PATH", tmp_path / "seen.json")
    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setattr(main, "fetch_feed", lambda *_: [{"id": "feed:1", "url": URL, "title": "Article"}])
    for key in ("SMTP_USER", "GEMINI_API_KEY", "FORCE_REPROCESS"):
        monkeypatch.delenv(key, raising=False)
    site = Mock()
    monkeypatch.setattr(main.site_builder, "build", site)
    main.save_seen({"feed:1": None})
    main.main()
    site.assert_not_called()
    assert URL in main.load_seen()


def test_overview_excludes_unpublished_leads(monkeypatch, tmp_path, get):
    cfg = main.load_config()
    cfg.update(rss=[], youtube=[], tavily={})
    monkeypatch.setattr(main, "load_config", lambda: cfg)
    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setattr(main, "SEEN_PATH", tmp_path / "seen.json")
    monkeypatch.setattr(main.site_builder, "DOCS", tmp_path / "docs")
    monkeypatch.setattr(main.site_builder, "DIGEST_DIR", tmp_path / "docs/digests")
    monkeypatch.setenv("GEMINI_API_KEY", "mock")
    monkeypatch.delenv("SMTP_USER", raising=False)
    item, = discovery.fetch_aihot()
    leads = [
        {"url": URL + "/a", "title": "Robot control", "ai_score": 89, "ai_summary": "控制系统"},
        {"url": URL + "/b", "title": "Chip production", "ai_score": 88, "ai_summary": "芯片生产"},
        {**item, "ai_score": 80, "ai_summary": "未入选线索"},
    ]
    monkeypatch.setattr(main.digest_mod, "analyse", lambda *_: [dict(i, ai_topic="AI") for i in leads])
    monkeypatch.setattr(main.digest_mod, "generate", Mock(return_value={"groups": []}))
    main.main()
    md = next((tmp_path / "state/digests").glob("*.md")).read_text()
    for text in (md, (tmp_path / "docs/index.html").read_text()):
        assert "今日判断" in text and "控制系统" in text and "芯片生产" in text
        assert "未入选线索" not in text and PERMALINK not in text
