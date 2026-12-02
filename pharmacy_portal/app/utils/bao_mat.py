"""Security headers cho mọi response. Đăng ký ở create_app().

- X-Content-Type-Options: nosniff        — trình duyệt không đoán lại kiểu file
- Referrer-Policy                        — không lộ đường dẫn đầy đủ (vd /admin/...) sang trang ngoài
- Permissions-Policy                     — tắt camera, micro, vị trí, thanh toán... (web không dùng)
- X-Frame-Options + CSP frame-ancestors  — chống nhúng web vào trang lạ (clickjacking)
- CSP NHẸ: base-uri / object-src / form-action — KHÔNG đặt script-src / style-src vì giao diện đang dùng nhiều
  <script>, style="", onclick= inline; CSP chặt phần đó sẽ làm vỡ web. Có thể siết dần sau khi bỏ inline.
- HSTS (chỉ khi request đến qua https; mặc định 1 năm, cấu hình HSTS_MAX_AGE; 0 = tắt)

Header nào route đã tự đặt (vd /uploads/... đã có nosniff) thì giữ nguyên, không ghi đè.
"""

CSP_NHE = "base-uri 'self'; object-src 'none'; frame-ancestors 'self'; form-action 'self'"
PERMISSIONS_POLICY = ("camera=(), microphone=(), geolocation=(), payment=(), usb=(), "
                      "accelerometer=(), gyroscope=(), magnetometer=()")


def dang_ky(app):
    from flask import request

    @app.after_request
    def _them_header_bao_mat(resp):
        h = resp.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        h.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        h.setdefault("X-Frame-Options", "SAMEORIGIN")
        h.setdefault("Content-Security-Policy", CSP_NHE)
        hsts = int(app.config.get("HSTS_MAX_AGE") or 0)
        if hsts > 0 and request.is_secure:
            h.setdefault("Strict-Transport-Security", f"max-age={hsts}")
        return resp
