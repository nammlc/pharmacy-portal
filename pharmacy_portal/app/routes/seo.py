"""robots.txt và sitemap.xml để công cụ tìm kiếm (Google, Bing...) lập chỉ mục đúng các trang công khai."""
from urllib.parse import quote
from xml.sax.saxutils import escape

from flask import Response, abort, current_app, request
from sqlalchemy import select

from app import db
from app.models.models import (BaiViet, DanhMucBaiViet, DanhMucThuoc, NhaThuocBV, NhomThuoc,
                               ThongTinBenhNhan, Thuoc, TuongTacHoatChat)

# Google giới hạn 50.000 URL / 1 file sitemap. Vượt ngưỡng này thì /sitemap.xml tự thành "sitemap index"
# trỏ tới /sitemap-1.xml, /sitemap-2.xml... (địa chỉ /sitemap.xml đã gửi Search Console vẫn giữ nguyên).
SO_URL_TOI_DA = 45000

TRANG_TINH = [
    "/",
    "/ve-chung-toi",
    "/bai-viet/",
    "/danh-muc-thuoc/",
    "/nha-thuoc-bv/",
    "/tra-cuu-thuoc-tiem-truyen/",
    "/tra-cuu-tuong-hop-tuong-ky/",
    "/tra-cuu-tuong-tac-thuoc/",
    "/tra-cuu-thong-tin-thuoc/",
    "/thong-tin-cho-benh-nhan/",
]


def _goc_trang():
    """Địa chỉ gốc ưu tiên tên miền chính (CANONICAL_HOST) để tránh trùng lặp với onrender.com."""
    host = current_app.config.get("CANONICAL_HOST")
    if host:
        return f"https://{host}"
    return request.host_url.rstrip("/")


def _ngay(dt):
    return dt.strftime("%Y-%m-%d") if dt else None


def _nhom_co_thuoc(loai, bang):
    """Id các nhóm thuốc (theo loại) có ít nhất 1 thuốc; nhóm rỗng không đưa vào sitemap (trang mỏng)."""
    co_thuoc = select(bang.nhom_thuoc_id).where(bang.nhom_thuoc_id.isnot(None))
    return [ma for (ma,) in NhomThuoc.query.with_entities(NhomThuoc.id)
            .filter(NhomThuoc.loai == loai, NhomThuoc.id.in_(co_thuoc)).order_by(NhomThuoc.id).all()]


def _thu_thap_url():
    """[(đường dẫn, ngày cập nhật 'YYYY-MM-DD' hoặc None)] của mọi trang công khai nên được index.
    Không đưa vào: trang tìm kiếm (?q=), /trang-chu (đã 301), trang hỗ trợ (noindex), bài nháp/ẩn."""
    ds = [(p, None) for p in TRANG_TINH]

    # Nhóm thuốc (trang danh sách thuốc theo nhóm)
    ds += [(f"/danh-muc-thuoc/nhom/{ma}", None) for ma in _nhom_co_thuoc("danh_muc_thuoc", DanhMucThuoc)]
    ds += [(f"/nha-thuoc-bv/nhom/{ma}", None) for ma in _nhom_co_thuoc("nha_thuoc_bv", NhaThuocBV)]

    # Từng thuốc
    for ma, ngay in DanhMucThuoc.query.with_entities(DanhMucThuoc.id, DanhMucThuoc.ngay_cap_nhat).order_by(DanhMucThuoc.id).all():
        ds.append((f"/danh-muc-thuoc/thuoc/{ma}", _ngay(ngay)))
    for ma, ngay in NhaThuocBV.query.with_entities(NhaThuocBV.id, NhaThuocBV.ngay_cap_nhat).order_by(NhaThuocBV.id).all():
        ds.append((f"/nha-thuoc-bv/thuoc/{ma}", _ngay(ngay)))
    for ma, ngay in Thuoc.query.with_entities(Thuoc.id, Thuoc.ngay_cap_nhat).order_by(Thuoc.id).all():
        ds.append((f"/tra-cuu-thong-tin-thuoc/{ma}", _ngay(ngay)))

    # Từng cặp tương tác thuốc (trước đây chỉ vào được qua ô tìm kiếm nên Google gần như không thấy)
    for ma, ngay in TuongTacHoatChat.query.with_entities(TuongTacHoatChat.id, TuongTacHoatChat.ngay_cap_nhat).order_by(TuongTacHoatChat.id).all():
        ds.append((f"/tra-cuu-tuong-tac-thuoc/{ma}", _ngay(ngay)))

    # Thông tin cho bệnh nhân
    for ma, ngay in ThongTinBenhNhan.query.with_entities(ThongTinBenhNhan.id, ThongTinBenhNhan.ngay_dang).order_by(ThongTinBenhNhan.id).all():
        ds.append((f"/thong-tin-cho-benh-nhan/{ma}", _ngay(ngay)))

    # Bài viết đã xuất bản + các chuyên mục có bài
    for slug, ngay, ngay_xb in BaiViet.query.with_entities(BaiViet.slug, BaiViet.ngay_cap_nhat, BaiViet.ngay_xuat_ban).filter(
            BaiViet.trang_thai == "da_xuat_ban", BaiViet.slug.isnot(None)).order_by(BaiViet.id).all():
        ds.append((f"/bai-viet/{slug}", _ngay(ngay or ngay_xb)))
    co_bai = select(BaiViet.danh_muc_id).where(BaiViet.trang_thai == "da_xuat_ban", BaiViet.danh_muc_id.isnot(None))
    for (slug,) in DanhMucBaiViet.query.with_entities(DanhMucBaiViet.slug).filter(
            DanhMucBaiViet.slug.isnot(None), DanhMucBaiViet.id.in_(co_bai)).order_by(DanhMucBaiViet.id).all():
        ds.append((f"/bai-viet/?danh_muc={quote(slug)}", None))
    return ds


def _phan_hoi_xml(noi_dung):
    r = Response(noi_dung, mimetype="application/xml")
    r.headers["Cache-Control"] = "public, max-age=3600"      # đỡ truy vấn CSDL mỗi lần bot ghé
    return r


def _urlset(goc, muc):
    dong = ['<?xml version="1.0" encoding="UTF-8"?>',
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for duong_dan, ngay in muc:
        lm = f"<lastmod>{ngay}</lastmod>" if ngay else ""
        dong.append(f"  <url><loc>{escape(goc + duong_dan)}</loc>{lm}</url>")
    dong.append("</urlset>")
    return "\n".join(dong)


def dang_ky_seo(app):
    @app.route("/robots.txt")
    def robots_txt():
        goc = _goc_trang()
        # /tim-kiem (có thể chứa danh sách thuốc từ mã QR đơn thuốc của bệnh nhân) và /ho-tro (chat riêng) giữ chặn crawl.
        # Các trang tìm kiếm còn lại (?q= trong từng mục tra cứu) KHÔNG chặn ở đây mà gắn <meta name="robots" content="noindex">
        # trong template: nếu Disallow thì Google không đọc được thẻ noindex và có thể vẫn giữ URL trong kết quả.
        noi_dung = "\n".join([
            "User-agent: *",
            "Disallow: /admin/",
            "Disallow: /tim-kiem",
            "Disallow: /ho-tro",
            "Disallow: /api/",
            "",
            f"Sitemap: {goc}/sitemap.xml",
            "",
        ])
        r = Response(noi_dung, mimetype="text/plain")
        r.headers["Cache-Control"] = "public, max-age=3600"
        return r

    @app.route("/sitemap.xml")
    def sitemap_xml():
        goc = _goc_trang()
        ds = _thu_thap_url()
        if len(ds) <= SO_URL_TOI_DA:
            return _phan_hoi_xml(_urlset(goc, ds))
        so_file = -(-len(ds) // SO_URL_TOI_DA)
        dong = ['<?xml version="1.0" encoding="UTF-8"?>',
                '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        dong += [f"  <sitemap><loc>{goc}/sitemap-{i}.xml</loc></sitemap>" for i in range(1, so_file + 1)]
        dong.append("</sitemapindex>")
        return _phan_hoi_xml("\n".join(dong))

    @app.route("/sitemap-<int:so>.xml")
    def sitemap_phan(so):
        ds = _thu_thap_url()
        tu = (so - 1) * SO_URL_TOI_DA
        if so < 1 or tu >= len(ds) or len(ds) <= SO_URL_TOI_DA:
            abort(404)
        return _phan_hoi_xml(_urlset(_goc_trang(), ds[tu:tu + SO_URL_TOI_DA]))
