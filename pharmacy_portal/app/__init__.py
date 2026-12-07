from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_wtf import CSRFProtect
from config import Config, KHOA_DEV, la_moi_truong_dev

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()


def create_app(config_class=Config):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_class)

    import os
    os.makedirs(app.instance_path, exist_ok=True)

    # --- Khoá bí mật: production KHÔNG được chạy bằng khoá mặc định công khai trong mã nguồn ---
    dev = la_moi_truong_dev()
    if app.config.get("SECRET_KEY") in (None, "", KHOA_DEV) and not (dev or app.testing):
        raise RuntimeError(
            "Thiếu biến môi trường SECRET_KEY. Đặt một chuỗi ngẫu nhiên dài (>= 32 ký tự) trong cấu hình deploy "
            "(Coolify > Environment Variables), ví dụ tạo bằng: python -c \"import secrets; print(secrets.token_urlsafe(48))\". "
            "Chạy trên máy cá nhân thì đặt APP_ENV=development.")
    if not (dev or app.testing) and len(str(app.config.get("SECRET_KEY", ""))) < 32:
        raise RuntimeError("SECRET_KEY production phải có ít nhất 32 ký tự ngẫu nhiên.")

    # Cookie phiên luôn Secure ở production; chỉ cho tuỳ chọn HTTP trong môi trường dev/test.
    cookie_secure = os.environ.get("COOKIE_SECURE", "").strip()
    bat_secure = (cookie_secure == "1") if (dev or app.testing) else True
    app.config["SESSION_COOKIE_SECURE"] = bat_secure
    app.config["REMEMBER_COOKIE_SECURE"] = bat_secure

    # Đằng sau proxy (Traefik của Coolify) dùng ProxyFix để biết request gốc là https VÀ IP thật của khách.
    # TRUSTED_PROXIES = số lớp proxy do MÌNH kiểm soát nằm phía trước ứng dụng (Coolify/Traefik = 1; 0 = tắt).
    # ProxyFix lấy IP từ cuối chuỗi X-Forwarded-For (phần proxy của mình thêm vào), nên khách không giả được
    # bằng cách tự gửi header. lay_ip() (app/utils/nhat_ky.py) chỉ đọc request.remote_addr sau bước này.
    so_proxy = int(os.environ.get("TRUSTED_PROXIES", "1"))
    if so_proxy < 0 or so_proxy > 2:
        raise RuntimeError("TRUSTED_PROXIES phải từ 0 đến 2; Coolify/Traefik thường dùng 1.")
    if so_proxy > 0:
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=so_proxy, x_proto=so_proxy)

    # Chuyển hướng địa chỉ *.onrender.com cũ sang tên miền chính (chỉ bật khi đặt CANONICAL_HOST).
    if app.config.get("CANONICAL_HOST"):
        from flask import request, redirect

        @app.before_request
        def _chuyen_ve_ten_mien_chinh():
            host = request.host.split(":")[0].lower()
            chinh = app.config["CANONICAL_HOST"]
            # Gộp www / không www về MỘT địa chỉ duy nhất (301) để Google không lập chỉ mục trùng 2 phiên bản
            # (Search Console đang thấy cả www.tracuuduoc-... lẫn tracuuduoc-...).
            if host != chinh and (host == "www." + chinh or "www." + host == chinh):
                return redirect(
                    f"https://{chinh}{request.full_path.rstrip('?')}",
                    code=301,
                )
            if host.endswith(".onrender.com"):
                return redirect(
                    f"https://{app.config['CANONICAL_HOST']}{request.full_path.rstrip('?')}",
                    code=301,
                )

    db.init_app(app)
    csrf.init_app(app)

    # Security headers (HSTS, nosniff, Referrer-Policy, Permissions-Policy, chống nhúng khung, CSP nhẹ)
    from app.utils import bao_mat as _bao_mat
    _bao_mat.dang_ky(app)

    # Cache dài cho file tĩnh: url_for('static') tự gắn ?v=<mã băm nội dung>, trả immutable 1 năm (xem app/utils/tinh_cache.py)
    from app.utils import tinh_cache as _tinh_cache
    _tinh_cache.dang_ky(app)

    # Biến SEO dùng chung cho <head> (canonical, hậu tố "Trang N"): app/utils/seo_meta.py
    from app.utils import seo_meta as _seo_meta
    _seo_meta.dang_ky(app)

    @app.template_filter("chuan_hoa_url")
    def chuan_hoa_url(url):
        """
        Chuẩn hoá URL để dùng trong href="...": nếu người dùng nhập thiếu
        http://  hoặc https:// (vd: "nhathuoclongchau.com.vn/thuoc/abc.html"),
        trình duyệt sẽ hiểu nhầm thành link tương đối và nối vào domain hiện
        tại. Thêm "https://" phía trước nếu url chưa có scheme.
        """
        if not url:
            return url
        url = url.strip()
        if url.startswith(("http://", "https://", "//", "mailto:", "tel:")):
            return url
        return "https://" + url

    @app.template_filter("gio_vn")
    def gio_vn_filter(dt):
        """Chuyển datetime UTC lưu trong CSDL sang giờ Việt Nam (GMT+7) khi
        hiển thị ra giao diện. Dùng: {{ (item.ngay_tao | gio_vn).strftime('%d/%m/%Y %H:%M') }}"""
        from app.utils.thoi_gian import gio_vn
        return gio_vn(dt)

    login_manager.init_app(app)
    login_manager.login_view = "admin_auth.dang_nhap"
    login_manager.login_message = "Vui lòng đăng nhập để tiếp tục."
    login_manager.login_message_category = "warning"

    # Tự đăng xuất admin khi không hoạt động (đăng ký sớm để chạy trước các hook khác)
    from app.utils import phien_dang_nhap as _phien
    _phien.dang_ky(app)

    from app.models.models import NguoiDung

    @login_manager.user_loader
    def load_user(user_id):
        """Chỉ nạp phiên nếu dấu vân tay mật khẩu và security_version còn khớp database."""
        import hmac
        phan = str(user_id).split(":")
        try:
            nguoi_dung = db.session.get(NguoiDung, int(phan[0]))
        except ValueError:
            return None
        if (nguoi_dung is None or not nguoi_dung.dang_hoat_dong or len(phan) != 3
                or not hmac.compare_digest(phan[1], nguoi_dung.dau_van_tay_mat_khau())
                or not hmac.compare_digest(phan[2], str(nguoi_dung.security_version or 0))):
            return None
        return nguoi_dung

    # --- Trang công khai ---
    from app.routes.main import bp as main_bp
    app.register_blueprint(main_bp)

    from app.routes.anh import bp as anh_bp          # /uploads/... (ảnh lưu trên máy chủ)
    app.register_blueprint(anh_bp)

    from app.routes.tra_cuu_thuoc_tiem_truyen import bp as tttt_bp
    app.register_blueprint(tttt_bp)

    from app.routes.tra_cuu_tuong_hop_tuong_ky import bp as thtk_bp
    app.register_blueprint(thtk_bp)

    from app.routes.tra_cuu_tuong_tac_thuoc import bp as ttt_bp
    app.register_blueprint(ttt_bp)

    from app.routes.tra_cuu_thong_tin_thuoc import bp as ttth_bp
    app.register_blueprint(ttth_bp)

    from app.routes.thong_tin_benh_nhan import bp as ttbn_bp
    app.register_blueprint(ttbn_bp)

    from app.routes.danh_muc_thuoc import bp as dmt_bp
    app.register_blueprint(dmt_bp)

    from app.routes.nha_thuoc_bv import bp as ntbv_bp
    app.register_blueprint(ntbv_bp)

    from app.routes.bai_viet import bp as bv_bp
    app.register_blueprint(bv_bp)

    # --- Trang quản trị (admin) - yêu cầu đăng nhập ---
    from app.routes.admin_auth import bp as admin_auth_bp
    app.register_blueprint(admin_auth_bp)

    from app.routes.admin_dashboard import bp as admin_dashboard_bp
    app.register_blueprint(admin_dashboard_bp)

    from app.routes.admin_thuoc import bp as admin_thuoc_bp
    app.register_blueprint(admin_thuoc_bp)

    from app.routes.admin_nhom_thuoc import bp as admin_nhom_thuoc_bp
    app.register_blueprint(admin_nhom_thuoc_bp)

    from app.routes.admin_hoat_chat import bp as admin_hoat_chat_bp
    app.register_blueprint(admin_hoat_chat_bp)

    from app.routes.admin_danh_muc_thuoc import bp as admin_dmt_bp
    app.register_blueprint(admin_dmt_bp)

    from app.routes.admin_nha_thuoc_bv import bp as admin_ntbv_bp
    app.register_blueprint(admin_ntbv_bp)

    from app.routes.admin_tiem_truyen import bp as admin_tttt_bp
    app.register_blueprint(admin_tttt_bp)

    from app.routes.admin_tuong_hop_tuong_ky import bp as admin_thtk_bp
    app.register_blueprint(admin_thtk_bp)

    from app.routes.admin_tuong_tac import bp as admin_ttt_bp
    app.register_blueprint(admin_ttt_bp)

    from app.routes.admin_thong_tin_thuoc import bp as admin_ttth_bp
    app.register_blueprint(admin_ttth_bp)

    from app.routes.admin_benh_nhan import bp as admin_ttbn_bp
    app.register_blueprint(admin_ttbn_bp)

    from app.routes.admin_ve_chung_toi import bp as admin_vct_bp
    app.register_blueprint(admin_vct_bp)

    from app.routes.admin_hero import bp as admin_hero_bp
    app.register_blueprint(admin_hero_bp)

    from app.routes.admin_nhap_hang_loat import bp as admin_nhap_hang_loat_bp
    app.register_blueprint(admin_nhap_hang_loat_bp)

    from app.routes.admin_bai_viet import bp as admin_bv_bp
    app.register_blueprint(admin_bv_bp)

    from app.routes.admin_danh_muc_bai_viet import bp as admin_dmbv_bp
    app.register_blueprint(admin_dmbv_bp)

    from app.routes.admin_nhat_ky import bp as admin_nhat_ky_bp
    app.register_blueprint(admin_nhat_ky_bp)

    from app.routes.admin_otp import bp as admin_otp_bp
    app.register_blueprint(admin_otp_bp)

    from app.routes.admin_nguoi_dung import bp as admin_nguoi_dung_bp
    app.register_blueprint(admin_nguoi_dung_bp)

    from app.routes.admin_thung_rac import bp as admin_thung_rac_bp
    app.register_blueprint(admin_thung_rac_bp)

    # --- Hỏi đáp công khai, chat riêng với khách, thông báo cho admin ---
    from app.routes.hoi_dap import bp as hoi_dap_bp
    app.register_blueprint(hoi_dap_bp)
    from app.routes.ho_tro import bp as ho_tro_bp
    app.register_blueprint(ho_tro_bp)
    from app.routes.admin_y_kien import bp as admin_y_kien_bp
    app.register_blueprint(admin_y_kien_bp)
    from app.routes.admin_tin_nhan import bp as admin_tin_nhan_bp
    app.register_blueprint(admin_tin_nhan_bp)
    from app.routes.thong_bao import bp as thong_bao_bp, bp_admin as thong_bao_admin_bp
    app.register_blueprint(thong_bao_bp)
    app.register_blueprint(thong_bao_admin_bp)

    # --- Đếm người đang online: tín hiệu "còn ở đây" từ trình duyệt (không cần CSRF, chỉ ghi thời điểm) ---
    from app.routes.online import bp as online_bp
    app.register_blueprint(online_bp)
    csrf.exempt(online_bp)

    # Dược sĩ chỉ được thao tác trong các nhóm Danh mục, Tra cứu, Nội dung,
    # Phản hồi và các trang tự quản lý thông tin đăng nhập/OTP của chính mình.
    # Kiểm tra ở cấp ứng dụng để URL/API bị ẩn trong menu cũng không truy cập được.
    from flask import abort as _abort, request as _request
    from flask_login import current_user as _current_user
    blueprint_duoc_si = {
        "admin_dashboard",
        "admin_dmt", "admin_ntbv", "admin_nhom_thuoc", "admin_hoat_chat", "admin_nhap_hang_loat",
        "admin_thuoc", "admin_tttt", "admin_thtk", "admin_ttt", "admin_ttth", "admin_ttbn",
        "admin_bv", "admin_dmbv",
        "admin_y_kien", "admin_tin_nhan", "admin_thong_bao",
        "admin_auth", "admin_otp",
    }

    @app.before_request
    def _kiem_tra_quyen_duoc_si():
        if not _request.path.startswith("/admin") or not _current_user.is_authenticated:
            return None
        if _current_user.vai_tro == "quan_tri":
            return None
        if _current_user.vai_tro == "duoc_si" and _request.blueprint in blueprint_duoc_si:
            return None
        _abort(403)

    # --- Nhật ký truy cập: hook toàn cục + tự tạo bảng nếu chưa có ---
    from app.utils import nhat_ky as _nhat_ky
    _nhat_ky.dang_ky(app)

    # --- Thùng rác: hook chụp dữ liệu khi admin xoá + tự dọn mục quá hạn ---
    from app.utils import thung_rac as _thung_rac
    _thung_rac.dang_ky(app)

    # --- Xác thực 2 lớp OTP: ép thiết lập cho phiên cũ + tự thêm cột vào bảng nguoi_dung ---
    from app.utils import otp as _otp
    _otp.dang_ky(app)

    with app.app_context():
        # Tự tạo các bảng mới (nhat_ky, cài đặt, đếm lần nhập sai) nếu chưa có - không đụng bảng cũ
        try:
            from app.models.models import (NhatKy, CaiDatHeThong, GateLanThu, DangOnline,
                                           YKien, KhachHang, TinNhanRieng, ThongBao, ChatLanThu, ThungRac)
            for _bang in (NhatKy, CaiDatHeThong, GateLanThu, DangOnline, KhachHang, YKien, TinNhanRieng, ThongBao, ChatLanThu, ThungRac):
                _bang.__table__.create(bind=db.engine, checkfirst=True)
        except Exception as e:
            app.logger.warning(f"Không tạo được bảng mới (chạy them_bang_nhat_ky.sql / them_bang_cong_bao_mat.sql thủ công): {e}")
        _otp.khoi_tao(app)     # PHẢI chạy trước mọi truy vấn bảng nguoi_dung (thêm cột OTP nếu còn thiếu)

    _tao_tai_khoan_dau_tien_neu_can(app)

    # --- Xử lý lỗi DB connection (OperationalError) ---
    # Khi connection pool trả về connection chết, SQLAlchemy raise OperationalError.
    # pool_pre_ping đã xử lý hầu hết, nhưng thêm handler này làm lớp dự phòng:
    # thay vì trang trắng 500, user thấy thông báo và tự động reload.
    from sqlalchemy.exc import OperationalError, DisconnectionError
    from flask import render_template as _render

    @app.errorhandler(OperationalError)
    def xu_ly_loi_ket_noi_db(e):
        app.logger.error(f"DB OperationalError: {e}")
        # Thử đóng session hiện tại để request sau dùng connection mới
        try:
            db.session.remove()
        except Exception:
            pass
        return _render("loi_ket_noi.html"), 503

    @app.errorhandler(503)
    def xu_ly_503(e):
        return _render("loi_ket_noi.html"), 503

    # --- File/ảnh gửi lên quá lớn (413 Request Entity Too Large) ---
    # Mặc định Werkzeug trả về trang trắng khó hiểu "Request Entity Too Large".
    # Bắt lỗi này để thông báo rõ ràng bằng tiếng Việt và quay lại trang cũ,
    # thay vì màn hình trắng.
    from werkzeug.exceptions import RequestEntityTooLarge
    from flask import flash as _flash, redirect as _redirect, request as _request, url_for as _url_for

    @app.errorhandler(RequestEntityTooLarge)
    @app.errorhandler(413)
    def xu_ly_413(e):
        gioi_han_mb = app.config.get("MAX_CONTENT_LENGTH", 0) // (1024 * 1024)
        _flash(
            f"Dữ liệu gửi lên vượt quá giới hạn cho phép ({gioi_han_mb} MB), thường là do ảnh quá lớn. "
            f"Vui lòng chọn ảnh có dung lượng nhỏ hơn rồi thử lại (trình duyệt sẽ tự nén ảnh trước khi gửi).",
            "danger",
        )
        dich_den = _request.referrer or _url_for("admin_dashboard.trang_chinh")
        return _redirect(dich_den), 302

    # SEO: robots.txt và sitemap.xml
    from app.routes.seo import dang_ky_seo
    dang_ky_seo(app)

    return app


def _tao_tai_khoan_dau_tien_neu_can(app):
    """Tự tạo 1 tài khoản admin khi khởi động, nếu:
    - Chưa có tài khoản admin nào trong database, VÀ
    - Đã đặt 2 biến môi trường ADMIN_USERNAME + ADMIN_PASSWORD

    Dùng cho hosting free (như Render free tier) không có Shell/Console
    để chạy create_admin.py thủ công. Idempotent - chạy lại nhiều lần
    không tạo trùng, vì chỉ tạo khi bảng nguoi_dung đang rỗng.
    """
    import os
    from app.models.models import NguoiDung

    ten_dang_nhap = os.environ.get("ADMIN_USERNAME")
    mat_khau = os.environ.get("ADMIN_PASSWORD")

    if not ten_dang_nhap or not mat_khau:
        return

    with app.app_context():
        db.create_all()
        if NguoiDung.query.count() == 0:
            email_admin = (os.environ.get("ADMIN_EMAIL") or "").strip().lower() or None
            nguoi_dung = NguoiDung(ten_dang_nhap=ten_dang_nhap, vai_tro="quan_tri", email=email_admin)
            nguoi_dung.set_password(mat_khau)
            db.session.add(nguoi_dung)
            db.session.commit()
            app.logger.info(f"Đã tự tạo tài khoản admin '{ten_dang_nhap}' từ biến môi trường.")
