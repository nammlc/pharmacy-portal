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
