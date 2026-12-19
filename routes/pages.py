"""頁面路由。頁面只是外殼，資料一律由前端向 API 拿。"""
import io

import qrcode
import qrcode.image.svg
from flask import Blueprint, Response, abort, render_template, request

from config import Config
from routes.decorators import room_page

bp = Blueprint("pages", __name__)


def _base_url() -> str:
    return Config.PUBLIC_BASE_URL or request.host_url.rstrip("/")


SITE_DESC = ("免費的線上聖誕交換禮物＋派對破冰遊戲：一台大螢幕顯示畫面，每個人用自己的手機掃 QR code 加入，"
             "不用下載 App。有猜猜這是誰、誰最可能、交換禮物大戰（道具卡搶禮物、天堂地獄玩法）與頒獎典禮。")


def _seo(extra_ld: list | None = None) -> dict:
    """首頁與玩法說明頁共用：網址、FAQ，以及給搜尋引擎與 AI 讀的結構化資料（schema.org JSON-LD）。"""
    from engine import rules
    base = _base_url()
    faq = rules.faq()
    app_ld = {
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": "派對房 PartyRoom",
        "alternateName": ["派對房", "PartyRoom"],
        "url": base + "/",
        "applicationCategory": "GameApplication",
        "operatingSystem": "任何有瀏覽器的手機、平板、電腦",
        "inLanguage": "zh-Hant-TW",
        "isAccessibleForFree": True,
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "TWD"},
        "description": SITE_DESC,
        "featureList": ["猜猜這是誰：猜匿名答案是誰寫的", "誰最可能：全場投票", "交換禮物大戰：搶奪卡、保護卡、交換卡",
                        "天堂地獄交換禮物", "頒獎典禮與最佳送禮人投票", "全體簽名聖誕卡"],
    }
    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [{"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": f["a"]}} for f in faq],
    }
    return {"site_url": base, "faq": faq, "site_desc": SITE_DESC, "ld": [app_ld, faq_ld] + (extra_ld or []),
            "google_site_verification": Config.GOOGLE_SITE_VERIFICATION}


@bp.get("/")
def index():
    return render_template("index.html", **_seo())


HOWTO_STEPS = (
    ("主持人開房", "主持人用手機打開派對房，選交換禮物玩法，按「開新派對」。這支手機就是主持控制台。"),
    ("打開大螢幕", "用電腦、電視或平板打開控制台上的大螢幕網址（或掃大螢幕 QR code），畫面投到大家看得到的地方。"),
    ("大家掃碼入場", "每個人用手機掃大螢幕上的 QR code：選頭像、簽名、回答 3 個小問題，拿到自己的禮物號碼，寫在禮物吊牌上。"),
    ("玩破冰遊戲", "猜猜這是誰、誰最可能：在手機上作答，答對加分，分數決定等一下誰先選禮物。"),
    ("交換禮物大戰", "照分數順序選號碼、當眾拆禮物，大家用道具卡搶、保護、交換禮物，實體禮物照大螢幕交換。"),
    ("頒獎、拿簽名卡", "自動頒發獎項、投票選出最佳送禮人，最後下載全體簽名聖誕卡留念。"),
)


@bp.get("/how-to-play")
def how_to_play():
    from engine import rules
    howto = {
        "@context": "https://schema.org",
        "@type": "HowTo",
        "name": "用派對房辦一場聖誕交換禮物派對",
        "inLanguage": "zh-Hant-TW",
        "step": [{"@type": "HowToStep", "position": i + 1, "name": n, "text": t} for i, (n, t) in enumerate(HOWTO_STEPS)],
    }
    return render_template("how_to_play.html", rules=rules.guide(), steps=HOWTO_STEPS, **_seo([howto]))


@bp.get("/robots.txt")
def robots():
    base = _base_url()
    body = "\n".join([
        "# 歡迎搜尋引擎與 AI 助理讀取公開頁面；私人房間不開放收錄",
        "User-agent: *",
        "Allow: /$",
        "Allow: /how-to-play",
        "Allow: /llms.txt",
        "Allow: /static/",
        "Disallow: /host/",
        "Disallow: /join/",
        "Disallow: /play/",
        "Disallow: /qr/",
        "Disallow: /api/",
        "",
        f"Sitemap: {base}/sitemap.xml",
        "",
    ])
    return Response(body, mimetype="text/plain")


@bp.get("/sitemap.xml")
def sitemap():
    base = _base_url()
    urls = "".join(f"<url><loc>{base}{p}</loc></url>" for p in ("/", "/how-to-play"))
    body = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'
    return Response(body, mimetype="application/xml")


@bp.get("/llms.txt")
def llms():
    """給 AI 助理讀的網站摘要（llms.txt 慣例：Markdown）。"""
    from engine import rules
    body = render_template("llms.txt", rules=rules.guide(), steps=HOWTO_STEPS, **_seo())
    return Response(body, mimetype="text/markdown; charset=utf-8")


@bp.get("/host/<code>/screen")
@room_page
def screen(code):
    return render_template("screen.html", code=code, join_url=f"{_base_url()}/join/{code}")


@bp.get("/host/<code>/control")
@room_page
def control(code):
    return render_template(
        "control.html",
        code=code,
        screen_url=f"{_base_url()}/host/{code}/screen",
        join_url=f"{_base_url()}/join/{code}",
    )


@bp.get("/host/<code>/setup")
@room_page
def setup(code):
    """主持人自訂題目。權限由 API（@host_required）把關，頁面本身只是外殼。"""
    return render_template("setup.html", code=code)


@bp.get("/join/<code>")
@room_page
def join(code):
    return render_template("join.html", code=code)


@bp.get("/play/<code>")
@room_page
def play(code):
    return render_template("play.html", code=code)


@bp.get("/qr/<code>/<kind>.svg")
@room_page
def qr(code, kind):
    """加入用（join）或開大螢幕用（screen）的 QR code。只編碼公開網址，不含任何 token。"""
    paths = {"join": f"/join/{code}", "screen": f"/host/{code}/screen"}
    if kind not in paths:
        abort(404)
    img = qrcode.make(
        _base_url() + paths[kind],
        image_factory=qrcode.image.svg.SvgPathFillImage,
        box_size=10,
        border=2,
    )
    buf = io.BytesIO()
    img.save(buf)
    return Response(buf.getvalue(), mimetype="image/svg+xml", headers={"Cache-Control": "public, max-age=3600"})
