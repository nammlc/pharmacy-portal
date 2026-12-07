"""Quản lý tài khoản người dùng; chỉ tài khoản quản trị được phép truy cập."""
from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy.exc import IntegrityError

from app import db
from app.models.models import NguoiDung
from app.utils import otp
from app.utils.nhat_ky import ghi

bp = Blueprint("admin_nguoi_dung", __name__, url_prefix="/admin/tai-khoan")
TAI_KHOAN_MOI_TRANG = 10


@bp.before_request
def chi_quan_tri():
    if not current_user.is_authenticated:
        from app import login_manager
        return login_manager.unauthorized()
    if current_user.vai_tro != "quan_tri":
        abort(403)


def _email_hop_le(email):
    if not email:
        return True
    from email_validator import EmailNotValidError, validate_email
    try:
        validate_email(email, check_deliverability=False)
        return True
    except EmailNotValidError:
        return False


def _xac_nhan_admin_hien_tai():
    """Require fresh proof before changing accounts, roles, login state, or OTP."""
    ma = otp.khoa_tai_khoan_otp(current_user.id)
    if otp.da_vuot(ma, current_app.config["OTP_MAX_SAI"]):
        return False
    password_ok = current_user.check_password(request.form.get("mat_khau_xac_nhan") or "")
    otp_code = (request.form.get("ma_otp_xac_nhan") or "").strip()
    otp_ok = otp.kiem_tra_ma(current_user, otp_code) if current_user.totp_bat and password_ok else False
    if (not password_ok
            or (current_app.config["ADMIN_2FA_BAT_BUOC"] and not current_user.totp_bat)
            or (current_user.totp_bat and not otp_ok)):
        otp.ghi_sai(ma)
        ghi("otp_sai", nguoi_dung_id=current_user.id, ten_nguoi_dung=current_user.ten_dang_nhap,
            mo_ta="Xác nhận lại thất bại khi quản lý tài khoản", ma_trang_thai=403)
        return False
    otp.xoa_sai(ma)
    return True


@bp.get("/")
def danh_sach():
    tong = NguoiDung.query.count()
    so_trang = max(1, (tong + TAI_KHOAN_MOI_TRANG - 1) // TAI_KHOAN_MOI_TRANG)
    try:
        trang = max(1, int(request.args.get("page", 1)))
    except (TypeError, ValueError):
        trang = 1
    trang = min(trang, so_trang)
    users = (NguoiDung.query.order_by(NguoiDung.id.asc())
             .offset((trang - 1) * TAI_KHOAN_MOI_TRANG)
             .limit(TAI_KHOAN_MOI_TRANG).all())
    return render_template("admin/nguoi_dung/danh_sach.html", users=users,
                           tong=tong, trang=trang, so_trang=so_trang,
                           moi_trang=TAI_KHOAN_MOI_TRANG)


@bp.post("/them")
def them():
    username = (request.form.get("ten_dang_nhap") or "").strip()
    full_name = (request.form.get("ho_ten") or "").strip()
    email = (request.form.get("email") or "").strip().lower() or None
    password = request.form.get("mat_khau") or ""
    role = request.form.get("vai_tro")
    if not username or len(username) > 100 or len(full_name) > 150:
        flash("Tên đăng nhập hoặc họ tên không hợp lệ.", "error")
    elif len(password) < 12:
        flash("Mật khẩu tài khoản mới cần ít nhất 12 ký tự.", "error")
    elif role not in {"quan_tri", "duoc_si"} or not _email_hop_le(email):
        flash("Vai trò hoặc email không hợp lệ.", "error")
    elif not _xac_nhan_admin_hien_tai():
        flash("Xác nhận thất bại. Kiểm tra mật khẩu và mã OTP hiện tại (nếu đã bật).", "error")
    else:
        user = NguoiDung(ten_dang_nhap=username, ho_ten=full_name or None, email=email,
                         vai_tro=role, dang_hoat_dong=True)
        user.set_password(password)
        db.session.add(user)
        try:
            db.session.commit()
            ghi("tai_khoan", nguoi_dung_id=current_user.id,
                ten_nguoi_dung=current_user.ten_dang_nhap,
                mo_ta=f"Tạo tài khoản {username} ({role})", ma_trang_thai=200)
            flash(f"Đã tạo tài khoản {username}.", "success")
        except IntegrityError:
            db.session.rollback()
            flash("Tên đăng nhập hoặc email này đã được sử dụng.", "error")
    return redirect(url_for("admin_nguoi_dung.danh_sach", page=request.form.get("page", 1, type=int) or 1))


@bp.post("/<int:user_id>/cap-nhat")
def cap_nhat(user_id):
    user = db.session.get(NguoiDung, user_id)
    if user is None:
        abort(404)
    username = (request.form.get("ten_dang_nhap") or "").strip()
    full_name = (request.form.get("ho_ten") or "").strip()
    email = (request.form.get("email") or "").strip().lower() or None
    role = request.form.get("vai_tro")
    active = request.form.get("dang_hoat_dong") == "1"
    mat_khau_moi = request.form.get("mat_khau_moi") or ""
    xac_nhan_mat_khau = request.form.get("xac_nhan_mat_khau_moi") or ""
    if not username or len(username) > 100 or len(full_name) > 150:
        flash("Tên đăng nhập hoặc họ tên không hợp lệ.", "error")
    elif role not in {"quan_tri", "duoc_si"} or not _email_hop_le(email):
        flash("Vai trò hoặc email không hợp lệ.", "error")
    elif bool(mat_khau_moi) != bool(xac_nhan_mat_khau):
        flash("Nhập mật khẩu mới và xác nhận để đổi mật khẩu.", "error")
    elif mat_khau_moi and len(mat_khau_moi) < 12:
        flash("Mật khẩu mới cần ít nhất 12 ký tự.", "error")
    elif mat_khau_moi and mat_khau_moi != xac_nhan_mat_khau:
        flash("Mật khẩu nhập lại không khớp.", "error")
    elif user.id == current_user.id and (role != "quan_tri" or not active):
        flash("Không thể tự gỡ quyền quản trị hoặc khóa tài khoản đang sử dụng.", "error")
    elif user.vai_tro == "quan_tri" and user.dang_hoat_dong and (role != "quan_tri" or not active) and NguoiDung.query.filter_by(vai_tro="quan_tri", dang_hoat_dong=True).count() <= 1:
        flash("Không thể hạ quyền hoặc khóa quản trị viên hoạt động cuối cùng.", "error")
    elif not _xac_nhan_admin_hien_tai():
        flash("Xác nhận thất bại. Kiểm tra mật khẩu và mã OTP hiện tại (nếu đã bật).", "error")
    else:
        thay_doi = []
        if user.ten_dang_nhap != username:
            thay_doi.append("tên đăng nhập")
        if user.ho_ten != (full_name or None):
            thay_doi.append("họ tên")
        if user.email != email:
            thay_doi.append("email khôi phục")
        if user.vai_tro != role:
            thay_doi.append(f"vai trò {user.vai_tro}→{role}")
        if user.dang_hoat_dong != active:
            thay_doi.append(f"trạng thái đăng nhập→{'hoạt động' if active else 'bị khóa'}")
        if mat_khau_moi:
            thay_doi.append("mật khẩu")
        quyen_thay_doi = user.vai_tro != role or user.dang_hoat_dong != active or bool(mat_khau_moi)
        user.ten_dang_nhap = username
        user.ho_ten = full_name or None
        user.email = email  # để trống email sẽ xóa email khôi phục
        user.vai_tro = role
        user.dang_hoat_dong = active
        if mat_khau_moi:
            user.set_password(mat_khau_moi)
        if quyen_thay_doi:
            user.security_version = (user.security_version or 0) + 1
        try:
            db.session.commit()
            ghi("tai_khoan", nguoi_dung_id=current_user.id,
                ten_nguoi_dung=current_user.ten_dang_nhap,
                mo_ta=f"Cập nhật tài khoản {username}: " + (", ".join(thay_doi) or "không đổi thông tin"),
                ma_trang_thai=200)
            flash(f"Đã cập nhật tài khoản {username}.", "success")
        except IntegrityError:
            db.session.rollback()
            flash("Tên đăng nhập hoặc email này đã được tài khoản khác sử dụng.", "error")
    return redirect(url_for("admin_nguoi_dung.danh_sach", page=request.form.get("page", 1, type=int) or 1))


@bp.post("/<int:user_id>/go-otp")
def go_otp(user_id):
    user = db.session.get(NguoiDung, user_id)
    if user is None:
        abort(404)
    if user.id == current_user.id:
        flash("Không thể gỡ OTP của chính tài khoản đang đăng nhập tại đây.", "error")
    elif not user.totp_bat:
        flash("Tài khoản này chưa liên kết OTP.", "warning")
    else:
        if not _xac_nhan_admin_hien_tai():
            flash("Xác nhận thất bại. Kiểm tra mật khẩu và mã OTP hiện tại (nếu đã bật).", "error")
        else:
            otp.tat_otp(user)
            ghi("doi_otp", nguoi_dung_id=current_user.id,
                ten_nguoi_dung=current_user.ten_dang_nhap,
                mo_ta=f"Gỡ liên kết OTP của tài khoản {user.ten_dang_nhap}", ma_trang_thai=200)
            thong_bao = f"Đã gỡ liên kết OTP của {user.ten_dang_nhap}."
            if current_app.config["ADMIN_2FA_BAT_BUOC"]:
                thong_bao += " Tài khoản này sẽ cần thiết lập OTP lại khi đăng nhập."
            flash(thong_bao, "success")
    return redirect(url_for("admin_nguoi_dung.danh_sach", page=request.form.get("page", 1, type=int) or 1))
