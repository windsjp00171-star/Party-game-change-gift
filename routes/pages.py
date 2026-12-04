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


@bp.get("/")
def index():
    return render_template("index.html")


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
