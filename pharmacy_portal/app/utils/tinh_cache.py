"""Cache dài hạn cho file tĩnh (CSS / JS / ảnh trong static/), đăng ký ở create_app().

Vấn đề trước đây: Flask trả file tĩnh với "Cache-Control: no-cache" → mỗi lần mở trang, trình duyệt phải hỏi lại server
từng file (style.css 214 KB + vài CSS khác + nhiều JS...). Trên mạng di động chậm, đó là nhiều vòng hỏi-đáp thừa.

Cách làm:
  1. Mọi url_for('static', filename=...) TỰ động có thêm ?v=<mã băm nội dung file> (không cần sửa 76 chỗ trong template).
  2. Request có ?v= ĐÚNG với nội dung hiện tại → trả "public, max-age=1 năm, immutable": trình duyệt dùng thẳng bản đã lưu,
     không hỏi lại. Sửa file → mã băm đổi → URL đổi → trình duyệt tự tải bản mới (không bao giờ bị kẹt bản cũ).
     ?v= sai / thiếu thì KHÔNG được cache dài (giữ hành vi cũ).
  3. Font (static/fonts/) cố ý KHÔNG gắn ?v=: font được tải từ CSS bằng đường dẫn tương đối (url(../fonts/...)) và
     được <link rel=preload> trong base.html; hai URL phải GIỐNG HỆT nhau, nếu không trình duyệt tải font hai lần.
     Font chỉ cache 30 ngày. Ảnh không có ?v= (vd gọi từ CSS) cache 1 ngày.
"""
import hashlib
import os

from flask import request
from werkzeug.security import safe_join

NAM_GIAY = 365 * 24 * 3600
_BO_NHO = {}                         # (đường dẫn, mtime_ns, kích thước) -> mã băm; sửa file thì khoá đổi nên tự băm lại


def _phien_ban(app, ten_file):
    """Mã băm ngắn (10 ký tự) của nội dung file trong static/; None nếu không có file."""
    duong_dan = safe_join(app.static_folder, ten_file)
    if not duong_dan or not os.path.isfile(duong_dan):
        return None
    try:
        st = os.stat(duong_dan)
        khoa = (duong_dan, st.st_mtime_ns, st.st_size)
        ma = _BO_NHO.get(khoa)
        if ma is None:
            with open(duong_dan, "rb") as f:
                ma = hashlib.sha1(f.read()).hexdigest()[:10]
            _BO_NHO[khoa] = ma
        return ma
    except OSError:
        return None


def dang_ky(app):
    @app.url_defaults
    def _gan_ma_phien_ban(endpoint, values):
        if endpoint != "static" or "v" in values:
            return
        ten = values.get("filename") or ""
        if ten.startswith("fonts/"):
            return                                   # xem ghi chú (3) ở đầu file
        ma = _phien_ban(app, ten)
        if ma:
            values["v"] = ma

    @app.after_request
    def _cache_file_tinh(resp):
        if request.endpoint != "static" or resp.status_code not in (200, 304):
            return resp
        ten = (request.view_args or {}).get("filename", "")
        v = request.args.get("v")
        if v and v == _phien_ban(app, ten):
            resp.headers["Cache-Control"] = f"public, max-age={NAM_GIAY}, immutable"
        elif ten.startswith("fonts/"):
            resp.headers["Cache-Control"] = f"public, max-age={30 * 24 * 3600}"
        elif ten.startswith("images/"):
            resp.headers["Cache-Control"] = f"public, max-age={24 * 3600}"
        return resp
