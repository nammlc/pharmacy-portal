import csv
import io
import re
from datetime import datetime, timedelta

from flask import Blueprint, render_template, request, redirect, url_for, flash, Response, abort, current_app
from flask_login import login_required, current_user
from sqlalchemy import func

from app import db
from app.models.models import NhatKy
from app.utils.nhat_ky import doc_thiet_bi

bp = Blueprint("admin_nhat_ky", __name__, url_prefix="/admin/nhat-ky")

NHAN_LOAI = {
    "truy_cap": "Truy cập",
    "xem_thuoc": "Xem thuốc",
    "tim_kiem": "Tìm kiếm",
    "admin_truy_cap": "Admin mở trang",
    "sua_du_lieu": "Sửa dữ liệu",
    "dang_nhap": "Đăng nhập",
    "dang_nhap_that_bai": "Đăng nhập sai",
    "dang_xuat": "Đăng xuất",
    "tai_khoan": "Tài khoản",
    "ma_bao_mat_dung": "Mã bảo mật đúng",
    "ma_bao_mat_sai": "Mã bảo mật sai",
    "doi_ma_bao_mat": "Đổi mã bảo mật",
    "otp_sai": "OTP sai",
    "otp_bat": "Bật OTP",
    "doi_otp": "Đổi/tắt OTP",
}
NHAN_HANH_DONG = {
    "them": "Thêm", "sua": "Sửa", "xoa": "Xoá", "xoa_hang_loat": "Xoá hàng loạt",
    "xoa_tat_ca": "Xoá tất cả", "nhap": "Nhập hàng loạt",
    "khoi_phuc": "Khôi phục", "khoi_phuc_nhieu": "Khôi phục nhiều mục",
    "huy_vinh_vien": "Xoá vĩnh viễn", "huy_nhieu": "Xoá vĩnh viễn nhiều mục", "don_sach": "Dọn sạch thùng rác",
}
TRANG_MOI_TRANG = 15
_RE_IP_DAY_DU = re.compile(r"^(\d{1,3}\.){3}\d{1,3}$")


@bp.before_request
@login_required
def _chi_quan_tri():
    # Nhật ký chứa IP nên chỉ tài khoản quản trị mới xem được
    if current_user.vai_tro != "quan_tri":
        abort(403)


def _gio_vn_sang_utc(chuoi, cuoi_ngay=False):
    """'2026-10-22' (giờ VN) -> datetime UTC naive để so sánh với cột thoi_gian."""
    try:
        d = datetime.strptime(chuoi, "%Y-%m-%d")
    except (TypeError, ValueError):
        return None
    if cuoi_ngay:
        d += timedelta(days=1)
    return d - timedelta(hours=7)


def _loc():
    q = NhatKy.query
    a = request.args
    if a.get("loai") in NHAN_LOAI:
        q = q.filter(NhatKy.loai == a["loai"])
    ip = (a.get("ip") or "").strip()
    if ip:
        q = q.filter(NhatKy.ip == ip) if (_RE_IP_DAY_DU.match(ip) or ":" in ip) else q.filter(NhatKy.ip.like(ip + "%"))
    cookie = (a.get("cookie") or "").strip()
    if cookie:
        q = q.filter(NhatKy.cookie_id.like(cookie + "%"))
    tu_khoa = (a.get("q") or "").strip()
    if tu_khoa:
        m = f"%{tu_khoa}%"
        q = q.filter(db.or_(NhatKy.tu_khoa.ilike(m), NhatKy.doi_tuong_ten.ilike(m),
                            NhatKy.doi_tuong.ilike(m), NhatKy.ten_nguoi_dung.ilike(m),
                            NhatKy.mo_ta.ilike(m)))
    tu = _gio_vn_sang_utc(a.get("tu_ngay"))
    den = _gio_vn_sang_utc(a.get("den_ngay"), cuoi_ngay=True)
    if tu:
        q = q.filter(NhatKy.thoi_gian >= tu)
    if den:
        q = q.filter(NhatKy.thoi_gian < den)
    return q


def _thong_ke():
    bay_ngay = datetime.utcnow() - timedelta(days=7)
    # "hôm nay" theo giờ VN: mốc 00:00 VN = 17:00 UTC hôm trước
    now_vn = datetime.utcnow() + timedelta(hours=7)
    dau_ngay_utc = now_vn.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=7)
    cong_khai = ("truy_cap", "xem_thuoc", "tim_kiem")

    so_xem_hom_nay = NhatKy.query.filter(NhatKy.loai.in_(cong_khai), NhatKy.thoi_gian >= dau_ngay_utc).count()
    so_tim_hom_nay = NhatKy.query.filter(NhatKy.loai == "tim_kiem", NhatKy.thoi_gian >= dau_ngay_utc).count()
    so_ip_hom_nay = (db.session.query(func.count(func.distinct(NhatKy.ip)))
                     .filter(NhatKy.loai.in_(cong_khai), NhatKy.thoi_gian >= dau_ngay_utc).scalar() or 0)
    so_sua_7_ngay = NhatKy.query.filter(NhatKy.loai == "sua_du_lieu", NhatKy.thoi_gian >= bay_ngay).count()
    so_dn_sai_7_ngay = NhatKy.query.filter(NhatKy.loai == "dang_nhap_that_bai", NhatKy.thoi_gian >= bay_ngay).count()
    so_sai_ma_7_ngay = NhatKy.query.filter(NhatKy.loai.in_(("otp_sai", "ma_bao_mat_sai")), NhatKy.thoi_gian >= bay_ngay).count()
    tong_dong = NhatKy.query.count()

    top_tu_khoa = (db.session.query(NhatKy.tu_khoa, func.count(NhatKy.id).label("n"))
                   .filter(NhatKy.loai == "tim_kiem", NhatKy.thoi_gian >= bay_ngay, NhatKy.tu_khoa.isnot(None))
                   .group_by(NhatKy.tu_khoa).order_by(func.count(NhatKy.id).desc()).limit(5).all())
    top_thuoc = (db.session.query(NhatKy.doi_tuong_ten, func.count(NhatKy.id).label("n"))
                 .filter(NhatKy.loai == "xem_thuoc", NhatKy.thoi_gian >= bay_ngay, NhatKy.doi_tuong_ten.isnot(None))
                 .group_by(NhatKy.doi_tuong_ten).order_by(func.count(NhatKy.id).desc()).limit(5).all())
    top_ip = (db.session.query(NhatKy.ip, func.count(NhatKy.id).label("n"))
              .filter(NhatKy.thoi_gian >= bay_ngay, NhatKy.ip.isnot(None), NhatKy.loai.in_(cong_khai))
              .group_by(NhatKy.ip).order_by(func.count(NhatKy.id).desc()).limit(5).all())
    return dict(so_xem_hom_nay=so_xem_hom_nay, so_tim_hom_nay=so_tim_hom_nay, so_ip_hom_nay=so_ip_hom_nay,
                so_sua_7_ngay=so_sua_7_ngay, so_dn_sai_7_ngay=so_dn_sai_7_ngay, so_sai_ma_7_ngay=so_sai_ma_7_ngay,
                tong_dong=tong_dong, uoc_tinh_mb=round(tong_dong * 0.5 / 1024, 1),
                top_tu_khoa=top_tu_khoa, top_thuoc=top_thuoc, top_ip=top_ip)


@bp.route("/")
def danh_sach():
    trang = request.args.get("trang", 1, type=int)
    phan_trang = (_loc().order_by(NhatKy.thoi_gian.desc(), NhatKy.id.desc())
                  .paginate(page=trang, per_page=TRANG_MOI_TRANG, error_out=False))
    tham_so = {k: v for k, v in request.args.items() if k != "trang" and v}
    return render_template("admin/nhat_ky/danh_sach.html",
                           items=phan_trang.items, phan_trang=phan_trang,
                           tham_so=tham_so, nhan_loai=NHAN_LOAI, nhan_hanh_dong=NHAN_HANH_DONG,
                           thiet_bi=doc_thiet_bi, tk=_thong_ke(), f=request.args,
                           loi_ghi=current_app.extensions.get("nhat_ky_loi_cuoi"))


def an_toan_csv(v):
    """Chống CSV/Formula Injection: ô văn bản bắt đầu bằng = + - @ (hoặc tab / xuống dòng) sẽ bị Excel / Google Sheets
    hiểu là công thức. Từ khoá tìm kiếm của khách công khai được ghi vào nhật ký nên có thể chứa nội dung độc →
    thêm dấu ' phía trước để ô luôn được hiển thị như văn bản."""
    if isinstance(v, str) and v and v[0] in ("=", "+", "-", "@", "\t", "\r", "\n"):
        return "'" + v
    return v


@bp.route("/xuat-csv")
def xuat_csv():
    from app.utils.thoi_gian import gio_vn
    dong = _loc().order_by(NhatKy.thoi_gian.desc()).limit(50000).all()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Thời gian (GMT+7)", "Loại", "IP", "Cookie ẩn danh", "Người dùng", "Hành động",
                "Đối tượng", "ID", "Tên", "Từ khoá tìm", "Mô tả", "Đường dẫn", "Thiết bị"])
    for r in dong:
        w.writerow([an_toan_csv(c) for c in (
                    gio_vn(r.thoi_gian).strftime("%d/%m/%Y %H:%M:%S"), NHAN_LOAI.get(r.loai, r.loai),
                    r.ip, r.cookie_id, r.ten_nguoi_dung,
                    NHAN_HANH_DONG.get(r.hanh_dong, r.hanh_dong or ""), r.doi_tuong,
                    r.doi_tuong_id, r.doi_tuong_ten, r.tu_khoa, r.mo_ta, r.duong_dan,
                    " · ".join(x for x in doc_thiet_bi(r.trinh_duyet)[1:] if x))])
    ten_file = f"nhat_ky_{datetime.utcnow().strftime('%Y%m%d_%H%M')}.csv"
    return Response("\ufeff" + out.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={ten_file}"})


@bp.route("/xoa-cu", methods=["POST"])
def xoa_cu():
    ngay = request.form.get("ngay", type=int)
    if not ngay or ngay < 1:
        flash("Số ngày không hợp lệ.", "danger")
        return redirect(url_for("admin_nhat_ky.danh_sach"))
    moc = datetime.utcnow() - timedelta(days=ngay)
    so = NhatKy.query.filter(NhatKy.thoi_gian < moc).delete(synchronize_session=False)
    db.session.commit()
    flash(f"Đã xoá {so} dòng nhật ký cũ hơn {ngay} ngày.", "success")
    return redirect(url_for("admin_nhat_ky.danh_sach"))
