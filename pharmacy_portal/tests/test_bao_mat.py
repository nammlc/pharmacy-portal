"""Bảo mật đợt 1: SECRET_KEY bắt buộc, IP không giả được, security headers, cookie, chống CSV Formula Injection."""
import csv
import io
import os
import tempfile
import unittest

os.environ.setdefault("ADMIN_2FA_BAT_BUOC", "0")

from app import create_app, db                         # noqa: E402
from app.models.models import NguoiDung, NhatKy       # noqa: E402
from app.routes.admin_nhat_ky import an_toan_csv       # noqa: E402
from config import Config, KHOA_DEV                    # noqa: E402


class _Cfg(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SERVER_NAME = None


def _tao_app(**extra):
    tmp = tempfile.mkdtemp()
    thuoc_tinh = {"SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp}/t.db", "SQLALCHEMY_ENGINE_OPTIONS": {}}
    thuoc_tinh.update(extra)
    app = create_app(type("Cfg", (_Cfg,), thuoc_tinh))
    with app.app_context():
        db.create_all()
        u = NguoiDung(ten_dang_nhap="admin1", vai_tro="quan_tri")
        u.set_password("mat-khau-123456")
        db.session.add(u)
        db.session.commit()
    return app


class SecretKeyTests(unittest.TestCase):
    def setUp(self):
        self._cu = {k: os.environ.get(k) for k in ("APP_ENV", "FLASK_DEBUG")}
        for k in self._cu:
            os.environ.pop(k, None)

    def tearDown(self):
        for k, v in self._cu.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def _cfg(self, **kw):
        return type("Cfg", (Config,), {"SQLALCHEMY_DATABASE_URI": "sqlite://", "SQLALCHEMY_ENGINE_OPTIONS": {}, **kw})

    def test_production_thieu_khoa_thi_tu_choi_khoi_dong(self):
        with self.assertRaises(RuntimeError) as cm:
            create_app(self._cfg(SECRET_KEY=KHOA_DEV))
        self.assertIn("SECRET_KEY", str(cm.exception))

    def test_production_khoa_rong_cung_bi_tu_choi(self):
        with self.assertRaises(RuntimeError):
            create_app(self._cfg(SECRET_KEY=""))

    def test_production_co_khoa_that_thi_chay(self):
        app = create_app(self._cfg(SECRET_KEY="x" * 48))
        self.assertTrue(app.config["SESSION_COOKIE_SECURE"])
        self.assertTrue(app.config["SESSION_COOKIE_HTTPONLY"])
        self.assertEqual(app.config["SESSION_COOKIE_SAMESITE"], "Lax")

    def test_dev_duoc_dung_khoa_dev_va_cookie_khong_secure(self):
        os.environ["APP_ENV"] = "development"
        app = create_app(self._cfg(SECRET_KEY=KHOA_DEV))
        self.assertFalse(app.config["SESSION_COOKIE_SECURE"])


class IpVaHeaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _tao_app()

    def _lay_ip(self, headers=None, remote="203.0.113.9", app=None):
        from app.utils.nhat_ky import lay_ip
        app = app or self.app
        with app.test_request_context("/", headers=headers or {}, environ_base={"REMOTE_ADDR": remote}):
            return lay_ip()

    def test_khong_tin_header_khach_tu_gui(self):
        gia = {"CF-Connecting-IP": "8.8.8.8", "True-Client-IP": "8.8.4.4", "X-Forwarded-For": "1.2.3.4"}
        self.assertEqual(self._lay_ip(gia), "203.0.113.9")

    def test_tin_header_chi_khi_duoc_cau_hinh(self):
        app = _tao_app(CLIENT_IP_HEADER="CF-Connecting-IP")
        self.assertEqual(self._lay_ip({"CF-Connecting-IP": "8.8.8.8"}, app=app), "8.8.8.8")
        self.assertEqual(self._lay_ip({"CF-Connecting-IP": "rac"}, app=app), "203.0.113.9")

    def test_proxyfix_lay_ip_cuoi_chuoi_xff(self):
        """Sau Traefik: XFF = '<khách tự điền>, <IP thật Traefik thấy>' → phải lấy phần cuối, không phải phần đầu."""
        app = _tao_app()                       # app riêng: route thử phải đăng ký TRƯỚC request đầu tiên
        captured = {}

        @app.route("/_ip_test")
        def _ip_test():
            from app.utils.nhat_ky import lay_ip
            captured["ip"] = lay_ip()
            return "ok"
        app.test_client().get("/_ip_test", headers={"X-Forwarded-For": "1.2.3.4, 198.51.100.7",
                                                    "X-Forwarded-Proto": "https"},
                              environ_base={"REMOTE_ADDR": "10.0.0.2"})
        self.assertEqual(captured["ip"], "198.51.100.7")

    def test_security_headers_co_mat(self):
        r = self.app.test_client().get("/", headers={"X-Forwarded-Proto": "https"})
        h = r.headers
        self.assertEqual(h["X-Content-Type-Options"], "nosniff")
        self.assertEqual(h["X-Frame-Options"], "SAMEORIGIN")
        self.assertEqual(h["Referrer-Policy"], "strict-origin-when-cross-origin")
        self.assertIn("camera=()", h["Permissions-Policy"])
        self.assertIn("frame-ancestors 'self'", h["Content-Security-Policy"])
        self.assertIn("object-src 'none'", h["Content-Security-Policy"])
        self.assertNotIn("script-src", h["Content-Security-Policy"])    # CSP nhẹ: không chặn script inline
        self.assertTrue(h["Strict-Transport-Security"].startswith("max-age="))

    def test_hsts_khong_gui_qua_http(self):
        r = self.app.test_client().get("/")
        self.assertNotIn("Strict-Transport-Security", r.headers)

    def test_hsts_tat_khi_dat_0(self):
        app = _tao_app(HSTS_MAX_AGE=0)
        r = app.test_client().get("/", headers={"X-Forwarded-Proto": "https"})
        self.assertNotIn("Strict-Transport-Security", r.headers)


class CsvTests(unittest.TestCase):
    def test_an_toan_csv(self):
        for doc in ("=HYPERLINK(\"http://x\")", "+1+1", "-2+3", "@SUM(A1)", "\tcmd", "\rcmd"):
            self.assertTrue(an_toan_csv(doc).startswith("'"), doc)
        for ok in ("paracetamol", "12/03/2026 10:00", "", None, 5):
            self.assertEqual(an_toan_csv(ok), ok)

    def test_xuat_csv_khong_con_cong_thuc(self):
        app = _tao_app()
        with app.app_context():
            db.session.add(NhatKy(loai="tim_kiem", tu_khoa='=HYPERLINK("http://evil","x")', ip="1.1.1.1"))
            db.session.commit()
        c = app.test_client()
        r = c.post("/admin/dang-nhap", data={"ten_dang_nhap": "admin1", "mat_khau": "mat-khau-123456"})
        self.assertIn(r.status_code, (302, 303))
        r = c.get("/admin/nhat-ky/xuat-csv")
        self.assertEqual(r.status_code, 200, r.data[:200])
        rows = list(csv.reader(io.StringIO(r.data.decode("utf-8-sig"))))
        o_tu_khoa = [row[9] for row in rows[1:]]
        self.assertIn("'=HYPERLINK(\"http://evil\",\"x\")", o_tu_khoa)
        self.assertFalse(any(x.startswith("=") for row in rows[1:] for x in row))


if __name__ == "__main__":
    unittest.main()
