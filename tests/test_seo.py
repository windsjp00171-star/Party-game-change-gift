"""GEO／SEO：公開頁可收錄、有結構化資料；私人房間頁不收錄。"""
import json
import re

from tests.test_lobby import _room


def _ld(html: str) -> list[dict]:
    return [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]


def test_home_is_indexable_with_structured_data(client):
    html = client.get("/").get_data(as_text=True)
    assert 'content="index, follow"' in html
    assert 'name="description"' in html and 'rel="canonical"' in html
    types = {d["@type"] for d in _ld(html)}
    assert {"WebApplication", "FAQPage"} <= types


def test_how_to_play_page(client):
    r = client.get("/how-to-play")
    html = r.get_data(as_text=True)
    assert r.status_code == 200 and "猜猜這是誰" in html and "常見問題" in html
    assert "HowTo" in {d["@type"] for d in _ld(html)}
    assert "{seconds}" not in html  # 數字都帶入了


def test_room_pages_are_noindex(client):
    code = _room(client)["code"]
    for path in (f"/join/{code}", f"/play/{code}", f"/host/{code}/screen", f"/host/{code}/control"):
        html = client.get(path).get_data(as_text=True)
        assert 'content="noindex, nofollow"' in html, path


def test_robots_sitemap_llms(client):
    robots = client.get("/robots.txt").get_data(as_text=True)
    assert "Disallow: /host/" in robots and "Sitemap:" in robots
    assert "/how-to-play" in client.get("/sitemap.xml").get_data(as_text=True)
    llms = client.get("/llms.txt")
    assert llms.mimetype == "text/markdown" and "# 派對房" in llms.get_data(as_text=True)


def test_google_site_verification_meta(client, monkeypatch):
    from routes import pages
    assert "google-site-verification" not in client.get("/").get_data(as_text=True)  # 沒設就不輸出
    monkeypatch.setattr(pages.Config, "GOOGLE_SITE_VERIFICATION", "abc123")
    for path in ("/", "/how-to-play"):
        assert '<meta name="google-site-verification" content="abc123">' in client.get(path).get_data(as_text=True)
