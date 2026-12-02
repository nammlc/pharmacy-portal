import os

basedir = os.path.abspath(os.path.dirname(__file__))


# Khoá CHỈ dùng khi phát triển trên máy cá nhân. create_app() từ chối khởi động nếu production vẫn dùng khoá này.
KHOA_DEV = "khoa-chi-dung-khi-phat-trien-khong-dung-o-production"


def la_moi_truong_dev() -> bool:
    """True khi chạy trên máy phát triển (python run.py đặt APP_ENV=development; hoặc FLASK_DEBUG=1)."""
    return (os.environ.get("APP_ENV", "").strip().lower() == "development"
            or os.environ.get("FLASK_DEBUG", "").strip().lower() in ("1", "true", "yes"))


class Config:
    # Bí mật dùng cho session, CSRF token, link đặt lại mật khẩu, cookie chat... — PHẢI đặt qua biến môi trường
    # SECRET_KEY khi deploy (Coolify: Environment Variables). Thiếu thì production sẽ không khởi động (xem create_app).
    SECRET_KEY = os.environ.get("SECRET_KEY", "").strip() or KHOA_DEV

    # Token CSRF gắn với phiên nên không cần tự hết hạn sau 1 giờ (mặc định của Flask-WTF). Trước đây trang admin mở > 1 giờ
    # rồi bấm Lưu / Đăng xuất sẽ bị lỗi 400 "token hết hạn". Phiên admin vẫn tự hết sau ADMIN_IDLE_TIMEOUT_MINUTES.
    WTF_CSRF_TIME_LIMIT = None

    # --- Cookie phiên đăng nhập admin ---
    # Secure: chỉ gửi qua HTTPS (tự tắt khi chạy dev / test; đặt COOKIE_SECURE=0 nếu cần tắt thủ công).
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"

    # --- Security headers (app/utils/bao_mat.py) ---
    # HSTS: số giây trình duyệt BẮT BUỘC dùng https cho tên miền này (mặc định 1 năm; 0 = không gửi header).
    # Chỉ gửi khi request đến qua https. Không bật includeSubDomains/preload để an toàn.
    HSTS_MAX_AGE = int(os.environ.get("HSTS_MAX_AGE", "31536000"))
    # Nếu SAU NÀY đặt Cloudflare (hoặc proxy khác) phía trước và muốn lấy IP khách từ header riêng của nó,
    # đặt CLIENT_IP_HEADER=CF-Connecting-IP. Để trống (mặc định) = KHÔNG tin bất kỳ header IP nào do khách gửi.
    CLIENT_IP_HEADER = os.environ.get("CLIENT_IP_HEADER", "").strip()

    # --- Loại database ---
    # "sqlite" (mặc định - không cần cài server, chạy được ngay trên hosting free
    #           như Render free tier, dữ liệu lưu trong 1 file)
    # "mysql"  (dùng khi đã có server MySQL thật, đổi qua bằng biến môi trường DB_TYPE=mysql)
    DB_TYPE = os.environ.get("DB_TYPE", "sqlite")

    if DB_TYPE == "mysql":
        DB_USER = os.environ.get("DB_USER", "root")
        DB_PASSWORD = os.environ.get("DB_PASSWORD", "")
        DB_HOST = os.environ.get("DB_HOST", "localhost")
        DB_PORT = os.environ.get("DB_PORT", "3306")
        DB_NAME = os.environ.get("DB_NAME", "pharmacy_portal")
        SQLALCHEMY_DATABASE_URI = (
            f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
        )
    else:
        database_url = os.environ.get(
            "DATABASE_URL", f"sqlite:///{os.path.join(basedir, 'instance', 'pharmacy_portal.db')}"
        )
        if database_url.startswith("postgresql://"):
            database_url = database_url.replace("postgresql://", "postgresql+psycopg2://", 1)
        SQLALCHEMY_DATABASE_URI = database_url

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # --- Connection pool — fix lỗi "connection closed" sau thời gian không dùng ---
    # Neon (và nhiều PaaS) đóng kết nối idle sau ~5 phút.
    # pool_pre_ping=True: kiểm tra connection còn sống trước mỗi request.
    # pool_recycle=300: tái tạo connection sau 300 giây (trước khi Neon đóng).
    # pool_size + max_overflow: giới hạn số kết nối đồng thời (phù hợp free tier).
    # pool_pre_ping + recycle: fix lỗi "connection closed" sau idle
    # connect_args keepalives chỉ dùng cho PostgreSQL (psycopg2), không dùng cho SQLite/MySQL
    if DB_TYPE == "mysql":
        SQLALCHEMY_ENGINE_OPTIONS = {
            "pool_pre_ping": True,
            "pool_recycle": 280,
            "pool_size": 3,
            "max_overflow": 5,
            "pool_timeout": 20,
        }
    elif "postgresql" in (
        os.environ.get("DATABASE_URL", "")
    ):
        SQLALCHEMY_ENGINE_OPTIONS = {
            "pool_pre_ping": True,
            "pool_recycle": 280,
            "pool_size": 3,
            "max_overflow": 5,
            "pool_timeout": 20,
            "connect_args": {
                "connect_timeout": 10,
                "keepalives": 1,
                "keepalives_idle": 60,
                "keepalives_interval": 10,
                "keepalives_count": 5,
            },
        }
    else:
        # SQLite: không cần pool phức tạp
        SQLALCHEMY_ENGINE_OPTIONS = {
            "pool_pre_ping": True,
        }

    # Số kết quả tối đa hiển thị trên 1 trang tra cứu
    RESULTS_PER_PAGE = 20

    # --- Cloudinary (lưu ảnh thuốc / nhóm thuốc) ---
    # Đăng ký miễn phí tại https://cloudinary.com, lấy 3 giá trị này trong Dashboard
    # Nơi lưu ảnh upload MỚI: "cloudinary" (mặc định, như cũ) hoặc "local" (lưu trên máy chủ, trong UPLOAD_DIR).
    # Ảnh đã có dạng /uploads/... luôn được phục vụ bất kể giá trị này. UPLOAD_DIR nên nằm NGOÀI thư mục code và được sao lưu.
    ANH_LUU_TRU = os.environ.get("ANH_LUU_TRU", "cloudinary").strip().lower()
    UPLOAD_DIR = os.environ.get("UPLOAD_DIR", os.path.join(basedir, "uploads"))

    CLOUDINARY_CLOUD_NAME = os.environ.get("CLOUDINARY_CLOUD_NAME", "")
    CLOUDINARY_API_KEY = os.environ.get("CLOUDINARY_API_KEY", "")
    CLOUDINARY_API_SECRET = os.environ.get("CLOUDINARY_API_SECRET", "")

    # Kích thước file tối đa cho phép upload.
    # Ảnh đã được nén ở trình duyệt trước khi gửi lên (xem app/static/js/nen_anh.js)
    # nên thường chỉ còn vài trăm KB, nhưng màn hình "Nhập hàng loạt" có thể gửi
    # nhiều ảnh cùng lúc (nhiều thuốc trong 1 lần lưu) nên để dư ra 40 MB cho cả request.
    MAX_CONTENT_LENGTH = 40 * 1024 * 1024

    # --- Phiên đăng nhập admin: tự đăng xuất sau N phút KHÔNG hoạt động (mặc định 15) ---
    # Tính từ request gần nhất của admin (trình duyệt tự gửi tín hiệu "còn đang làm việc"
    # mỗi vài phút khi có thao tác chuột/bàn phím, nên đang soạn bài dài không bị đá ra).
    ADMIN_IDLE_TIMEOUT_MINUTES = max(1, int(os.environ.get("ADMIN_IDLE_TIMEOUT_MINUTES", "15")))

    # --- Gửi email qua Resend (chức năng quên mật khẩu) ---
    # RESEND_API_KEY : tạo tại https://resend.com/api-keys
    # MAIL_FROM      : địa chỉ gửi. Thử nghiệm dùng "Khoa Dược <onboarding@resend.dev>"
    #                  (chỉ gửi được tới email chủ tài khoản Resend). Muốn gửi cho
    #                  email khác phải verify domain riêng trên Resend.
    # APP_BASE_URL   : địa chỉ gốc của web, dùng để tạo link trong email,
    #                  vd https://tracuuduoc-bvdktamduccauquan.com (không có dấu / cuối)
    RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")
    MAIL_FROM = os.environ.get("MAIL_FROM", "Khoa Dược <onboarding@resend.dev>")
    APP_BASE_URL = os.environ.get("APP_BASE_URL", "").strip()
    # Tên miền chính (không có https://), vd tracuuduoc-bvdktamduccauquan.com.
    # Nếu đặt: ai vào bằng địa chỉ *.onrender.com cũ sẽ được chuyển hướng (301) sang tên miền này.
    # Để trống = tắt chuyển hướng.
    CANONICAL_HOST = os.environ.get("CANONICAL_HOST", "").strip().lower()
    # --- Báo cho admin NGOÀI hệ thống khi có ý kiến / tin nhắn mới (không cần mở trang quản trị) ---
    # TELEGRAM_BOT_TOKEN : token bot tạo ở @BotFather.  TELEGRAM_CHAT_ID : id nhóm/người nhận (nhiều nơi: cách nhau bằng dấu phẩy).
    # THONG_BAO_EMAIL    : 1 = gửi email cho TẤT CẢ admin đã đăng ký email (qua cách gửi mail đã cấu hình ở trên); 0 = tắt.
    #                      Mỗi ý kiến / tin nhắn mới = 1 email tới từng admin; khi có người trả lời, các admin còn lại nhận email "đã trả lời".
    # THONG_BAO_EMAIL_TOI_DA_GIO: chặn an toàn — mỗi admin tối đa N email / giờ (mặc định 20); vượt mức thì gom vào email kế tiếp,
    #                      tránh ngập hộp thư và quá hạn mức gửi mail trong ngày (Gmail / Apps Script).
    # NHAC_CHUA_TRA_LOI_GIO: lệnh "flask nhac-chua-tra-loi" nhắc các ý kiến / tin nhắn chưa ai trả lời quá N giờ (mặc định 4).
    TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    THONG_BAO_EMAIL = os.environ.get("THONG_BAO_EMAIL", "1").strip() != "0"
    THONG_BAO_EMAIL_TOI_DA_GIO = max(1, int(os.environ.get("THONG_BAO_EMAIL_TOI_DA_GIO", "20")))
    NHAC_CHUA_TRA_LOI_GIO = max(1, int(os.environ.get("NHAC_CHUA_TRA_LOI_GIO", "4")))

    # Link đặt lại mật khẩu có hiệu lực bao nhiêu giây (mặc định 30 phút)
    RESET_TOKEN_MAX_AGE = int(os.environ.get("RESET_TOKEN_MAX_AGE", "1800"))

    # --- Cách 2: gửi email qua Google Apps Script (không cần tên miền) ---
    # Render free chặn cổng SMTP nên không gửi Gmail trực tiếp được; thay vào đó
    # gọi 1 Apps Script (chạy trên tài khoản Gmail của bạn) qua HTTPS.
    # Xem hướng dẫn trong HUONG_DAN_GUI_MAIL_GMAIL.md. Nếu đặt GAS_MAIL_URL thì
    # ưu tiên dùng cách này, bỏ qua Resend.
    # .strip() để phòng trường hợp copy-paste giá trị vào Render bị dính thừa
    # khoảng trắng/xuống dòng ở đầu-cuối (rất dễ gặp, và sẽ khiến URL gọi tới
    # sai địa chỉ -> Apps Script trả về trang lỗi 404 dạng HTML thay vì JSON).
    GAS_MAIL_URL = os.environ.get("GAS_MAIL_URL", "").strip()
    GAS_MAIL_SECRET = os.environ.get("GAS_MAIL_SECRET", "").strip()
    MAIL_NAME = os.environ.get("MAIL_NAME", "Cổng Tra Cứu Dược").strip()

    # --- Nhật ký truy cập: giữ bao lâu (ngày; 0 = không tự xoá) ---
    # Lượt xem trang (nhiều, nhẹ) giữ ngắn; tìm kiếm giữ vừa; thao tác admin/tài khoản giữ lâu nhất.
    NHAT_KY_GIU_NGAY_TRUY_CAP = int(os.environ.get("NHAT_KY_GIU_NGAY_TRUY_CAP", "14"))
    NHAT_KY_GIU_NGAY_TIM_KIEM = int(os.environ.get("NHAT_KY_GIU_NGAY_TIM_KIEM", "90"))
    NHAT_KY_GIU_NGAY = int(os.environ.get("NHAT_KY_GIU_NGAY", "365"))
    # Trần tổng số dòng nhật ký (mặc định 100.000 dòng ≈ 50 MB, an toàn cho gói free 500 MB): vượt thì xoá bớt lượt xem cũ nhất.
    NHAT_KY_TOI_DA = int(os.environ.get("NHAT_KY_TOI_DA", "100000"))

    # --- Thùng rác admin: mục đã xoá được giữ bao nhiêu ngày rồi tự xoá vĩnh viễn (tối đa 30, mặc định 30) ---
    THUNG_RAC_GIU_NGAY = min(30, max(1, int(os.environ.get("THUNG_RAC_GIU_NGAY", "30"))))

    # --- Đếm người đang trực tuyến (ô thống kê góc dưới trang quản trị) ---
    # Ai có tín hiệu "còn ở đây" trong N giây gần nhất thì tính là đang online (trình duyệt báo mỗi ~45 giây).
    # Trình duyệt báo mỗi ~20 giây và báo "tôi rời trang" ngay khi đóng tab, nên cửa sổ 60 giây là đủ → số liệu gần thời gian thực.
    ONLINE_CUA_SO_GIAY = max(40, int(os.environ.get("ONLINE_CUA_SO_GIAY", "60")))

    # --- Xác thực 2 lớp OTP (Google Authenticator) khi đăng nhập admin ---
    # Đúng mật khẩu xong còn phải nhập mã 6 số trong app. Xem app/utils/otp.py.
    # ADMIN_2FA_BAT_BUOC=1 (mặc định): tài khoản chưa bật OTP sẽ bị buộc thiết lập ngay lần đăng nhập kế tiếp.
    #                      =0        : tài khoản chưa bật OTP vẫn đăng nhập bằng mật khẩu như cũ (OTP là tuỳ chọn).
    ADMIN_2FA_BAT_BUOC = os.environ.get("ADMIN_2FA_BAT_BUOC", "1") != "0"
    # Tên hiển thị trong app Authenticator. Nên viết không dấu cho app nào cũng đọc được.
    OTP_ISSUER = os.environ.get("OTP_ISSUER", "Cong Tra Cuu Duoc").strip() or "Cong Tra Cuu Duoc"
    # Khoá mã hoá secret OTP trong DB. Để trống = dẫn xuất từ SECRET_KEY (khi đó ĐỪNG đổi SECRET_KEY, nếu đổi thì
    # mọi người phải thiết lập lại OTP). Đặt riêng (chuỗi ngẫu nhiên dài) nếu muốn tách khỏi SECRET_KEY.
    OTP_ENC_KEY = os.environ.get("OTP_ENC_KEY", "").strip()
    OTP_CHO_PHUT = int(os.environ.get("OTP_CHO_PHUT", "5"))        # đúng mật khẩu -> có N phút để nhập OTP
    OTP_MAX_SAI = int(os.environ.get("OTP_MAX_SAI", "5"))          # sai OTP quá N lần / 1 tài khoản ...
    OTP_MAX_SAI_IP = int(os.environ.get("OTP_MAX_SAI_IP", "20"))   # ... hoặc N lần / 1 IP ...
    OTP_KHOA_PHUT = int(os.environ.get("OTP_KHOA_PHUT", "15"))     # ... thì khoá N phút
    # Chống dò mật khẩu ở trang đăng nhập (trước đây có cổng 6 số chặn giúp, nay thay bằng giới hạn này)
    DANG_NHAP_MAX_SAI = int(os.environ.get("DANG_NHAP_MAX_SAI", "8"))          # sai mật khẩu quá N lần / 1 tên đăng nhập
    DANG_NHAP_MAX_SAI_IP = int(os.environ.get("DANG_NHAP_MAX_SAI_IP", "30"))   # hoặc N lần / 1 IP
