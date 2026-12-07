"""Thông báo dùng chung giữa các tài khoản quản trị và dược sĩ."""
import random
from datetime import datetime, timedelta
from types import SimpleNamespace

from sqlalchemy import func

from app import db
from app.models.models import KhachHang, NguoiDung, ThongBao, TinNhanRieng, YKien

TOI_DA_HIEN = 8


def _admin_dang_hoat_dong():
    return (NguoiDung.query.filter(db.or_(NguoiDung.dang_hoat_dong.is_(True), NguoiDung.dang_hoat_dong.is_(None)))
            .order_by(NguoiDung.id.asc()).all())


def tao_cho_admin(loai, tieu_de, noi_dung, url, khoa_gop=None):
    """Tạo một thông báo dùng chung; sự kiện cùng khóa chưa đọc được gộp vào một dòng."""
    bay_gio = datetime.utcnow()
    if random.random() < 0.02:                                  # thỉnh thoảng dọn thông báo ĐÃ ĐỌC cũ hơn 90 ngày
        ThongBao.query.filter(ThongBao.da_doc.is_(True), ThongBao.ngay_tao < bay_gio - timedelta(days=90)).delete(synchronize_session=False)
    tai_khoan_giu = _admin_dang_hoat_dong()
    if not tai_khoan_giu:
        return
    cu = None
    if khoa_gop:
        cac_ban_ghi = ThongBao.query.filter_by(khoa_gop=khoa_gop).order_by(ThongBao.id.desc()).all()
        if cac_ban_ghi and any(not t.da_doc for t in cac_ban_ghi):
            cu = cac_ban_ghi[0]
    if cu:
        cu.so_luong = (cu.so_luong or 1) + 1
        cu.tieu_de, cu.noi_dung, cu.url, cu.ngay_tao = tieu_de[:200], (noi_dung or "")[:300], url, bay_gio
        cu.da_doc = False
    else:
        db.session.add(ThongBao(nguoi_nhan_id=tai_khoan_giu[0].id, loai=loai, tieu_de=tieu_de[:200],
                                noi_dung=(noi_dung or "")[:300], url=url, khoa_gop=khoa_gop, ngay_tao=bay_gio))


def truy_van_chung(chua_doc=False):
    """Một dòng đại diện cho mỗi sự kiện; gộp bản sao cũ theo từng tài khoản."""
    ids = db.session.query(func.max(ThongBao.id).label("id")).filter(ThongBao.khoa_gop.isnot(None))
    ids = ids.group_by(ThongBao.khoa_gop)
    if chua_doc:
        from sqlalchemy import case
        ids = ids.having(func.max(case((ThongBao.da_doc.is_(False), 1), else_=0)) == 1)
        dieu_kien_le = db.and_(ThongBao.khoa_gop.is_(None), ThongBao.da_doc.is_(False))
    else:
        dieu_kien_le = ThongBao.khoa_gop.is_(None)
    return ThongBao.query.filter(db.or_(dieu_kien_le, ThongBao.id.in_(ids.subquery())))


def _trang_thai_doc_chung(muc):
    khoa = {t.khoa_gop for t in muc if t.khoa_gop}
    if not khoa:
        return list(muc)
    chua_doc = {k for (k,) in db.session.query(ThongBao.khoa_gop).filter(
        ThongBao.khoa_gop.in_(khoa), ThongBao.da_doc.is_(False)).distinct().all()}
    ket_qua = []
    for t in muc:
        if t.khoa_gop:
            ban_ghi = {cot.key: getattr(t, cot.key) for cot in ThongBao.__mapper__.column_attrs}
            ban_ghi["da_doc"] = t.khoa_gop not in chua_doc
            ket_qua.append(SimpleNamespace(**ban_ghi))
        else:
            ket_qua.append(t)
    return ket_qua


def dem_chua_doc() -> int:
    return truy_van_chung(chua_doc=True).count()


def gan_day(n=TOI_DA_HIEN):
    muc = (truy_van_chung().order_by(ThongBao.da_doc.asc(), ThongBao.ngay_tao.desc(), ThongBao.id.desc())
           .limit(n).all())
    return _trang_thai_doc_chung(muc)


def danh_dau_da_doc(thong_bao_id=None):
    """Đánh dấu một thông báo dùng chung hoặc toàn bộ thông báo là đã đọc."""
    q = ThongBao.query.filter_by(da_doc=False)
    if thong_bao_id is not None:
        tb = db.session.get(ThongBao, thong_bao_id)
        if tb is None:
            return 0
        q = q.filter(ThongBao.khoa_gop == tb.khoa_gop) if tb.khoa_gop else q.filter_by(id=tb.id)
    n = q.update({"da_doc": True}, synchronize_session=False)
    db.session.commit()
    return n


def xoa_thong_bao(thong_bao_id):
    """Xóa một sự kiện chung và mọi bản sao cũ của sự kiện đó."""
    return xoa_nhieu_thong_bao([thong_bao_id]) > 0


def xoa_nhieu_thong_bao(thong_bao_ids):
    ids = set()
    for raw_id in thong_bao_ids:
        value = str(raw_id)
        if value.isdigit() and len(value) <= 12 and int(value) > 0:
            ids.add(int(value))
    if not ids:
        return 0
    muc = ThongBao.query.filter(ThongBao.id.in_(ids)).all()
    khoa = {t.khoa_gop for t in muc if t.khoa_gop}
    id_le = {t.id for t in muc if not t.khoa_gop}
    dieu_kien = []
    if khoa:
        dieu_kien.append(ThongBao.khoa_gop.in_(khoa))
    if id_le:
        dieu_kien.append(ThongBao.id.in_(id_le))
    if not dieu_kien:
        return 0
    so_su_kien = len(khoa) + len(id_le)
    ThongBao.query.filter(db.or_(*dieu_kien)).delete(synchronize_session=False)
    db.session.commit()
    return so_su_kien


def xoa_tat_ca_thong_bao():
    ThongBao.query.delete(synchronize_session=False)
    db.session.commit()


def dong_bo_da_doc_theo_khoa(khoa_gop):
    """Khi xử lý xong, đánh dấu thông báo dùng chung của sự kiện là đã đọc."""
    if khoa_gop:
        ThongBao.query.filter_by(khoa_gop=khoa_gop, da_doc=False).update({"da_doc": True}, synchronize_session=False)


def _ten_nguoi(admin_id, cache):
    if admin_id not in cache:
        a = db.session.get(NguoiDung, admin_id) if admin_id else None
        cache[admin_id] = ((a.ho_ten or a.ten_dang_nhap) if a else "") or ""
    return cache[admin_id]


def trang_thai_tra_loi(muc, gio_vn):
    """Cho danh sách thông báo: cái nào ĐÃ ĐƯỢC TRẢ LỜI (và bởi ai, lúc nào). Suy ra trực tiếp từ nguồn nên luôn đúng:
      - ý kiến công khai (khoa_gop 'yk:<id>')  : có câu trả lời công khai
      - chat riêng      (khoa_gop 'chat:<id>') : tin cuối cùng của cuộc trò chuyện là của Khoa Dược
    Trả về {thong_bao_id: {"da": bool, "boi": str, "luc": 'HH:MM dd/mm'}} (chỉ có các thông báo thuộc 2 loại trên)."""
    kq, cache = {}, {}
    yk_ids = {t.id: int(t.khoa_gop[3:]) for t in muc if (t.khoa_gop or "").startswith("yk:") and t.khoa_gop[3:].isdigit()}
    chat_ids = {t.id: int(t.khoa_gop[5:]) for t in muc if (t.khoa_gop or "").startswith("chat:") and t.khoa_gop[5:].isdigit()}
    yks = {y.id: y for y in YKien.query.filter(YKien.id.in_(set(yk_ids.values()))).all()} if yk_ids else {}
    for tid, yid in yk_ids.items():
        y = yks.get(yid)
        if y is None:
            continue
        da = bool((y.tra_loi or "").strip())
        t = gio_vn(y.ngay_tra_loi) if da and y.ngay_tra_loi else None
        kq[tid] = {"da": da, "boi": _ten_nguoi(y.nguoi_tra_loi_id, cache) if da else "", "luc": t.strftime("%H:%M %d/%m") if t else ""}
    for tid, kid in chat_ids.items():
        cuoi = TinNhanRieng.query.filter_by(khach_id=kid).order_by(TinNhanRieng.id.desc()).first()
        if cuoi is None:
            continue
        da = cuoi.tu == "admin"
        t = gio_vn(cuoi.ngay_tao) if da else None
        kq[tid] = {"da": da, "boi": _ten_nguoi(cuoi.admin_id, cache) if da else "", "luc": t.strftime("%H:%M %d/%m") if t else ""}
    return kq


def thanh_dict(tb, gio_vn, tra_loi=None):
    t = gio_vn(tb.ngay_tao)
    d = {"id": tb.id, "loai": tb.loai, "tieu_de": tb.tieu_de, "noi_dung": tb.noi_dung or "", "so_luong": tb.so_luong or 1,
         "da_doc": bool(tb.da_doc), "gio": t.strftime("%H:%M %d/%m") if t else "", "url": tb.url or ""}
    if tra_loi is not None:
        d["tra_loi"] = tra_loi                              # {"da": bool, "boi": "...", "luc": "..."}
    return d
