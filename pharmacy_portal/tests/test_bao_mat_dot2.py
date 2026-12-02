"""Bảo mật đợt 2: thu hồi phiên khi đổi / đặt lại mật khẩu, đăng xuất chỉ qua POST + CSRF, giới hạn dò SĐT theo IP."""
import os
import re
import tempfile
import unittest

os.environ.setdefault("ADMIN_2FA_BAT_BUOC", "0")

from app import create_app, db                                   # noqa: E402
from app.models.models import ChatLanThu, NguoiDung              # noqa: E402
from config import Config                                        # noqa: E402

MK = "mat-khau-123456"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"


def _tao_app(csrf=False):
    tmp = tempfile.mkdtemp()
    cfg = type("Cfg", (Config,), {"TESTING": True, "WTF_CSRF_ENABLED": csrf, "SERVER_NAME": None,
                                  "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp}/t.db", "SQLALCHEMY_ENGINE_OPTIONS": {}})
    app = create_app(cfg)
    with app.app_context():
        db.create_all()
        u = NguoiDung(ten_dang_nhap="admin1", vai_tro="quan_tri", email="a@example.com")
        u.set_password(MK)
        db.session.add(u)
        db.session.commit()
    return app


def _client(app, ip="27.64.1.1"):
    c = app.test_client()
    c.environ_base["HTTP_USER_AGENT"] = UA
    c.environ_base["REMOTE_ADDR"] = ip
    return c


def _dang_nhap(c, mk=MK):
    r = c.post("/admin/dang-nhap", data={"ten_dang_nhap": "admin1", "mat_khau": mk})
    assert r.status_code in (302, 303), r.data[:200]


def _con_dang_nhap(c):
    """Phiên còn hiệu lực = vào được trang quản trị (không bị chuyển về trang đăng nhập)."""
    r = c.get("/admin/")
    return r.status_code == 200


class ThuHoiPhienTests(unittest.TestCase):
    def setUp(self):
        self.app = _tao_app()

    def test_doi_mat_khau_dang_xuat_thiet_bi_khac_nhung_giu_thiet_bi_dang_dung(self):
        may_a, may_b = _client(self.app), _client(self.app, "27.64.9.9")
        _dang_nhap(may_a); _dang_nhap(may_b)
        self.assertTrue(_con_dang_nhap(may_a)); self.assertTrue(_con_dang_nhap(may_b))
        r = may_a.post("/admin/doi-mat-khau", data={"mat_khau_hien_tai": MK, "mat_khau_moi": "mat-khau-moi-9999",
                                                   "xac_nhan_mat_khau_moi": "mat-khau-moi-9999"})
        self.assertIn(r.status_code, (302, 303), r.data[:300])
        self.assertTrue(_con_dang_nhap(may_a), "thiết bị vừa đổi mật khẩu không được bị đá ra")
        self.assertFalse(_con_dang_nhap(may_b), "thiết bị khác phải bị đăng xuất")

    def test_dat_lai_mat_khau_qua_email_vo_hieu_phien_cu(self):
        from app.routes.admin_auth import _tao_token
        may_b = _client(self.app, "27.64.9.9")
        _dang_nhap(may_b)
        self.assertTrue(_con_dang_nhap(may_b))
        with self.app.app_context():
            token = _tao_token(NguoiDung.query.filter_by(ten_dang_nhap="admin1").first())
        r = _client(self.app).post(f"/admin/dat-lai-mat-khau/{token}", data={
            "mat_khau_moi": "mat-khau-moi-9999", "xac_nhan_mat_khau_moi": "mat-khau-moi-9999"})
        self.assertIn(r.status_code, (302, 303), r.data[:300])
        self.assertFalse(_con_dang_nhap(may_b))

    def test_phien_kieu_cu_chi_co_id_khong_con_hop_le(self):
        c = _client(self.app)
        with c.session_transaction() as s:
            s["_user_id"] = "1"                       # định dạng cũ trước khi nâng cấp
            s["_last_active"] = 9e12
        self.assertFalse(_con_dang_nhap(c))

    def test_phien_gia_dau_van_tay_sai(self):
        c = _client(self.app)
        with c.session_transaction() as s:
            s["_user_id"] = "1:0000000000000000"
            s["_last_active"] = 9e12
        self.assertFalse(_con_dang_nhap(c))

    def test_dang_nhap_binh_thuong_van_hoat_dong_sau_nhieu_request(self):
        c = _client(self.app)
        _dang_nhap(c)
        for _ in range(3):
            self.assertTrue(_con_dang_nhap(c))


class DangXuatPostTests(unittest.TestCase):
    def test_get_khong_dang_xuat_chi_hien_trang_xac_nhan(self):
        app = _tao_app()
        c = _client(app); _dang_nhap(c)
        r = c.get("/admin/dang-xuat")
        self.assertEqual(r.status_code, 200)
        self.assertIn('method="POST"', r.get_data(as_text=True))
        self.assertTrue(_con_dang_nhap(c), "GET không được đăng xuất")

    def test_post_dang_xuat_thanh_cong(self):
        app = _tao_app()
        c = _client(app); _dang_nhap(c)
        r = c.post("/admin/dang-xuat")
        self.assertIn(r.status_code, (302, 303))
        self.assertFalse(_con_dang_nhap(c))

    def test_post_thieu_csrf_bi_chan_va_co_csrf_thi_duoc(self):
        app = _tao_app(csrf=True)
        c = _client(app)
        html = c.get("/admin/dang-nhap").get_data(as_text=True)
        tok = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html).group(1)
        r = c.post("/admin/dang-nhap", data={"ten_dang_nhap": "admin1", "mat_khau": MK, "csrf_token": tok})
        self.assertIn(r.status_code, (302, 303), r.data[:200])
        self.assertTrue(_con_dang_nhap(c))
        r = c.post("/admin/dang-xuat")                                   # giống trang lạ ép đăng xuất: không có token
        self.assertEqual(r.status_code, 400)
        self.assertTrue(_con_dang_nhap(c), "thiếu CSRF thì vẫn phải còn đăng nhập")
        tok = re.search(r'name="csrf-token" content="([^"]+)"', c.get("/admin/").get_data(as_text=True)).group(1)
        r = c.post("/admin/dang-xuat", headers={"X-CSRFToken": tok})     # cách phien_het_han.js gửi
        self.assertIn(r.status_code, (302, 303))
        self.assertFalse(_con_dang_nhap(c))

    def test_trang_admin_co_form_dang_xuat_post(self):
        app = _tao_app()
        c = _client(app); _dang_nhap(c)
        html = c.get("/admin/").get_data(as_text=True)
        self.assertRegex(html, r'<form id="loForm" method="post" action="/admin/dang-xuat"')


class GioiHanTheoIpTests(unittest.TestCase):
    def setUp(self):
        self.app = _tao_app()

    def _vao(self, c, sdt, **kw):
        # có cookie đồng ý nhưng KHÔNG gửi pp_vid → server cấp mã thiết bị mới ở MỖI request (kẽ hở dùng để né giới hạn theo thiết bị)
        c.set_cookie("pp_dongy", "1")
        return c.post("/api/ho-tro/dang-nhap", json=dict(sdt=sdt, ten="An Bình", **kw))

    def test_xoa_cookie_van_bi_chan_theo_ip(self):
        from app.utils import chat_rieng as CR
        c = _client(self.app, "6.6.6.6")
        gioi_han = CR.THU_TOI_DA_IP_15_PHUT
        ket_qua = []
        for i in range(gioi_han + 1):
            c.delete_cookie("pp_vid")
            ket_qua.append(self._vao(c, f"09{i:08d}").status_code)
        self.assertIn(429, ket_qua, "dò số liên tục từ 1 IP phải bị chặn dù xoá cookie ở mọi request")

    def test_ip_khac_khong_bi_anh_huong(self):
        from app.utils import chat_rieng as CR
        ke_tan_cong = _client(self.app, "6.6.6.6")
        for i in range(CR.THU_TOI_DA_IP_15_PHUT + 2):
            ke_tan_cong.delete_cookie("pp_vid")
            self._vao(ke_tan_cong, f"09{i:08d}")
        nguoi_that = _client(self.app, "203.0.113.77")
        self.assertEqual(self._vao(nguoi_that, "0912345678").status_code, 200)

    def test_header_ip_gia_khong_ne_duoc_gioi_han(self):
        """Qua Traefik: IP thật của kẻ tấn công (6.6.6.6) luôn nằm CUỐI X-Forwarded-For; phần khách tự điền nằm phía trước."""
        from app.utils import chat_rieng as CR
        c = _client(self.app, "10.0.0.2")                                  # REMOTE_ADDR = địa chỉ Traefik trong mạng Docker
        bi_chan = False
        for i in range(CR.THU_TOI_DA_IP_15_PHUT + 2):
            c.delete_cookie("pp_vid")
            c.set_cookie("pp_dongy", "1")
            r = c.post("/api/ho-tro/dang-nhap", json=dict(sdt=f"09{i:08d}", ten="An Bình"),
                       headers={"X-Forwarded-For": f"1.1.{i // 250}.{i % 250 + 1}, 6.6.6.6",
                                "CF-Connecting-IP": f"2.2.2.{i % 250 + 1}", "True-Client-IP": f"3.3.3.{i % 250 + 1}"})
            bi_chan = bi_chan or r.status_code == 429
        self.assertTrue(bi_chan)

    def test_qua_gioi_han_ip_cho_y_kien(self):
        from app.utils import phan_hoi as PH
        with self.app.app_context():
            self.assertFalse(PH.qua_gioi_han_ip("i:abc"))
            for _ in range(PH.GIOI_HAN_IP_GIO):
                db.session.add(ChatLanThu(khoa="i:abc", loai="y_kien"))
            db.session.commit()
            self.assertTrue(PH.qua_gioi_han_ip("i:abc"))
            self.assertFalse(PH.qua_gioi_han_ip("i:khac"))


if __name__ == "__main__":
    unittest.main()
