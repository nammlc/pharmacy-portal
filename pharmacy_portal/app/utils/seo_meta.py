"""Biến dùng chung cho thẻ SEO trong <head> (canonical, hậu tố "Trang N", địa chỉ gốc).

Chỉ tạo giá trị cho template, KHÔNG ảnh hưởng giao diện hiển thị. Đăng ký ở create_app().

Quy tắc canonical (trước đây chỉ lấy request.path nên mọi trang lọc / phân trang đều trỏ về trang đầu):
  - Chỉ giữ lại tham số làm đổi NỘI DUNG trang: ?danh_muc= (lọc chuyên mục) và ?page= (khi > 1, chỉ ở trang có phân trang).
  - Bỏ mọi tham số khác (q, q2, muc_do, utm_*, ...) để một nội dung chỉ có một URL chuẩn.
"""
from urllib.parse import urlencode

from flask import current_app, request

# Trang có phân trang công khai: ?page=N (N > 1) là nội dung khác, được giữ trong canonical.
TRANG_CO_PHAN_TRANG = {
    "dmt.index", "dmt.xem_nhom", "ntbv.index", "ntbv.xem_nhom",
    "bv.index", "ttth.index", "tttt.index",
}
# Trang có lọc theo chuyên mục bằng ?danh_muc= (nội dung khác nhau thật sự, được phép index).
TRANG_LOC_DANH_MUC = {"bv.index", "ttbn.index"}


def goc_trang() -> str:
    """https://<tên miền chính>; không đặt CANONICAL_HOST thì dùng địa chỉ đang truy cập."""
    host = current_app.config.get("CANONICAL_HOST")
    return f"https://{host}" if host else request.host_url.rstrip("/")


def so_trang_hien_tai() -> int:
    """?page=N hợp lệ (>= 1); sai định dạng coi như 1."""
    n = request.args.get("page", 1, type=int)
    return n if n and n > 1 else 1


def url_chuan() -> str:
    """URL chuẩn của trang hiện tại (đã bỏ tham số không làm đổi nội dung)."""
    ep = request.endpoint or ""
    tham_so = {}
    if ep in TRANG_LOC_DANH_MUC:
        dm = request.args.get("danh_muc", "").strip()
        if dm:
            tham_so["danh_muc"] = dm
    if ep in TRANG_CO_PHAN_TRANG:
        n = so_trang_hien_tai()
        if n > 1:
            tham_so["page"] = n
    duoi = ("?" + urlencode(tham_so)) if tham_so else ""
    return goc_trang() + request.path + duoi


def url_tuyet_doi(src) -> str:
    """Đổi đường dẫn ảnh thành URL tuyệt đối (og:image, JSON-LD cần URL đầy đủ); rỗng nếu không dùng được."""
    src = (src or "").strip()
    if src.startswith(("http://", "https://")):
        return src
    if src.startswith("//"):
        return "https:" + src
    if src.startswith("/"):
        return goc_trang() + src
    return ""


def dang_ky(app):
    app.add_template_filter(url_tuyet_doi, "url_tuyet_doi")

    @app.context_processor
    def _bien_seo():
        ep = request.endpoint or ""
        n = so_trang_hien_tai() if ep in TRANG_CO_PHAN_TRANG else 1
        return {
            "url_goc": goc_trang(),
            "url_chuan": url_chuan(),
            "trang_so": n,
            # Hậu tố cho <title> và meta description của trang phân trang (tránh trùng với trang 1)
            "hau_to_trang": f" (Trang {n})" if n > 1 else "",
        }
