"""Cache file tĩnh: url_for('static') tự có ?v=<mã băm>, immutable 1 năm khi v đúng, font không bị gắn ?v=."""
import os
import re
import tempfile
import unittest

os.environ.setdefault("ADMIN_2FA_BAT_BUOC", "0")

from app import create_app, db            # noqa: E402
from app.utils.tinh_cache import _phien_ban   # noqa: E402
from config import Config                 # noqa: E402


def _tao_app():
    tmp = tempfile.mkdtemp()
    cfg = type("Cfg", (Config,), {"TESTING": True, "WTF_CSRF_ENABLED": False,
                                  "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp}/t.db", "SQLALCHEMY_ENGINE_OPTIONS": {}})
    app = create_app(cfg)
    with app.app_context():
        db.create_all()
    return app


class TinhCacheTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _tao_app()
        cls.c = cls.app.test_client()

    def test_url_for_static_tu_gan_ma_phien_ban(self):
        with self.app.test_request_context("/"):
            from flask import url_for
            u = url_for("static", filename="css/style.css")
        self.assertRegex(u, r"^/static/css/style\.css\?v=[0-9a-f]{10}$")

    def test_font_khong_gan_ma(self):
        with self.app.test_request_context("/"):
            from flask import url_for
            self.assertEqual(url_for("static", filename="fonts/newsreader-latin-400-normal.woff2"),
                             "/static/fonts/newsreader-latin-400-normal.woff2")

    def test_v_dung_thi_immutable_mot_nam(self):
        with self.app.test_request_context("/"):
            from flask import url_for
            u = url_for("static", filename="css/style.css")
        r = self.c.get(u)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["Cache-Control"], "public, max-age=31536000, immutable")

    def test_v_sai_hoac_thieu_khong_duoc_cache_dai(self):
        for u in ("/static/css/style.css?v=deadbeef00", "/static/css/style.css"):
            cc = self.c.get(u).headers.get("Cache-Control", "")
            self.assertNotIn("immutable", cc, u)

    def test_font_va_anh_khong_ma_co_cache_vua_phai(self):
        self.assertEqual(self.c.get("/static/fonts/newsreader-latin-400-normal.woff2").headers["Cache-Control"],
                         "public, max-age=2592000")
        self.assertEqual(self.c.get("/static/images/logo.png").headers["Cache-Control"], "public, max-age=86400")

    def test_304_van_giu_cache_control(self):
        with self.app.test_request_context("/"):
            from flask import url_for
            u = url_for("static", filename="js/main.js")
        etag = self.c.get(u).headers["ETag"]
        r = self.c.get(u, headers={"If-None-Match": etag})
        self.assertEqual(r.status_code, 304)
        self.assertIn("immutable", r.headers["Cache-Control"])

    def test_trang_chu_dung_link_co_ma_va_preload_font_khop_css(self):
        html = self.c.get("/", headers={"User-Agent": "Mozilla/5.0 Chrome/124"}).get_data(as_text=True)
        self.assertRegex(html, r'href="/static/css/style\.css\?v=[0-9a-f]{10}"')
        self.assertRegex(html, r'<link rel="preload" href="/static/fonts/[^"?]+\.woff2"')       # preload font: KHÔNG có ?v=
        css = open(os.path.join(self.app.static_folder, "css", "taste-fonts.css"), encoding="utf-8").read()
        self.assertIn("url(../fonts/newsreader-latin-400-normal.woff2)", css)                    # CSS cũng không có ?v= → cùng URL

    def test_ma_doi_khi_noi_dung_doi(self):
        ten = "css/__thu_cache_tam__.css"
        p = os.path.join(self.app.static_folder, ten)
        try:
            open(p, "w").write("a{color:red}"); v1 = _phien_ban(self.app, ten)
            open(p, "w").write("a{color:blue;margin:0}"); v2 = _phien_ban(self.app, ten)
            self.assertNotEqual(v1, v2)
        finally:
            os.remove(p)

    def test_khong_doc_file_ngoai_thu_muc_static(self):
        self.assertIsNone(_phien_ban(self.app, "../../config.py"))
        self.assertIsNone(_phien_ban(self.app, "css/khong-ton-tai.css"))


if __name__ == "__main__":
    unittest.main()
