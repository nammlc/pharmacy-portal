# Thay đổi SEO (không đổi giao diện)

Chỉ sửa `<head>`, route SEO và thuộc tính meta; không đụng CSS/JS/bố cục.

## File mới
- `app/utils/seo_meta.py` – canonical (giữ ?danh_muc=, ?page>1; bỏ q, utm...), hậu tố "(Trang N)", filter `url_tuyet_doi`.
- `app/templates/_seo.html` – macro JSON-LD: BreadcrumbList, BlogPosting, MedicalWebPage/Drug.
- `tests/test_seo.py` – test hồi quy SEO.

## File sửa
- `app/__init__.py` – đăng ký seo_meta.
- `app/routes/seo.py` – sitemap đủ loại trang + lastmod + tự chia sitemap index khi > 45.000 URL; robots.txt bỏ dòng /api/ trùng.
- `app/templates/base.html` – canonical đúng, không canonical cho trang noindex, og:title/description mặc định theo trang, og:type/og:image/twitter:card theo block, logo trong JSON-LD, block `seo_extra`.
- Trang tìm kiếm / ?q= (9 template): noindex, follow.
- Trang nhóm thuốc, chi tiết thuốc (3 loại), tương tác, bài viết, thông tin bệnh nhân, về chúng tôi, bài viết theo chuyên mục: title / meta description / og / JSON-LD.

## Bổ sung: từ khoá "khoa dược tâm đức cầu quan"
- Trang chủ: title/og:title bổ sung nốt tên bệnh viện đang bị cụt (giữ nguyên phần đầu đã lên top cho "tra cứu thuốc tâm đức cầu quan"); meta description dùng tên đầy đủ "Khoa Dược Bệnh viện Đa khoa Tâm Đức Cầu Quan".
- Trang giới thiệu: title "Giới thiệu Khoa Dược Bệnh viện Đa khoa Tâm Đức Cầu Quan".
- JSON-LD: WebSite/Pharmacy thêm tên và tên gọi khác theo cụm từ khoá.
- Chân trang: dòng bản quyền dùng tên đầy đủ; liên kết "Giới thiệu Khoa Dược".
