"""Flask 進入點。本機：flask --app app run；Render：gunicorn app:app"""
import logging

from flask import Flask, jsonify, render_template, request, session
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config

csrf = CSRFProtect()


def _wants_json() -> bool:
    return request.path.startswith("/api/")


def create_app() -> Flask:
    logging.basicConfig(level=logging.INFO)
    app = Flask(__name__)
    app.config.from_object(Config)
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("請設定 SECRET_KEY 環境變數")

    # Render 前面有一層 proxy，讓 request.host_url 拿到正確的 https 網址
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    csrf.init_app(app)

    from routes.api import bp as api_bp
    from routes.pages import bp as pages_bp

    app.register_blueprint(api_bp)
    app.register_blueprint(pages_bp)

    @app.before_request
    def _permanent_session():
        session.permanent = True

    @app.context_processor
    def _inject_realtime_config():
        # anon / publishable key 本來就是給瀏覽器用的；service key 絕不送到前端
        return {
            "supabase_url": app.config["SUPABASE_URL"],
            "supabase_anon_key": app.config["SUPABASE_ANON_KEY"],
        }

    @app.errorhandler(CSRFError)
    def _csrf_error(exc):
        msg = "頁面放太久了，請重新整理後再試一次"
        if _wants_json():
            return jsonify(error=msg), 400
        return render_template("error.html", message=msg), 400

    @app.errorhandler(404)
    def _not_found(exc):
        msg = "找不到這個房間，可能已經過期或房號打錯了"
        if _wants_json():
            return jsonify(error="找不到"), 404
        return render_template("error.html", message=msg), 404

    @app.get("/healthz")
    def _healthz():
        return {"ok": True}

    return app


app = create_app()
