"""SEO công khai: canonical đúng, trang tìm kiếm noindex, sitemap đủ trang, JSON-LD hợp lệ. Không kiểm tra giao diện."""
import json
import os
import re
import unittest

os.environ.setdefault("ADMIN_2FA_BAT_BUOC", "0")

from tests.test_phan_hoi import Co                                      # noqa: E402


def _canonical(html):
    m = re.search(r'<link rel="canonical" href="([^"]*)"', html)
    return m.group(1).replace("&amp;", "&") if m else None


def _robots(html):
    return re.search(r'<meta name="robots" content="([^"]*)"', html).group(1)


def _json_ld(html):
    return [json.loads(x) for x in re.findall(r'<script type="application/ld\+json">\s*(.*?)\s*</script>', html, re.S)]


class SeoCongKhai(Co):
    def trang(self, url):
        r = self.client().get(url)
        self.assertEqual(r.status_code, 200, url)
        return r.get_data(as_text=True)

    def test_detail_canonical_drops_tracking_params(self):
        h = self.trang(f"/danh-muc-thuoc/thuoc/{self.ids['dmt']}?utm_source=zalo&q=abc")
        self.assertTrue(_canonical(h).endswith(f"/danh-muc-thuoc/thuoc/{self.ids['dmt']}"), _canonical(h))
        self.assertNotIn("utm_source", _canonical(h))

    def test_article_category_and_pagination_keep_their_own_canonical(self):
        h = self.trang("/bai-viet/")
        self.assertTrue(_canonical(h).endswith("/bai-viet/"))
        h = self.trang("/tra-cuu-thong-tin-thuoc/?page=2&utm=1")
        self.assertTrue(_canonical(h).endswith("/tra-cuu-thong-tin-thuoc/?page=2"), _canonical(h))
        self.assertIn("(Trang 2)", re.search(r"<title>(.*?)</title>", h, re.S).group(1))

    def test_search_results_are_noindex_and_have_no_canonical(self):
        for url in ("/danh-muc-thuoc/?q=lidocain", "/nha-thuoc-bv/?q=spray", "/bai-viet/?q=bai",
                    "/tra-cuu-thong-tin-thuoc/?q=para", "/tra-cuu-tuong-tac-thuoc/?q=aspirin"):
            h = self.trang(url)
            self.assertIn("noindex", _robots(h), url)
            self.assertIsNone(_canonical(h), url)

    def test_plain_listing_pages_stay_indexable(self):
        for url in ("/", "/danh-muc-thuoc/", "/nha-thuoc-bv/", "/tra-cuu-thong-tin-thuoc/", "/bai-viet/"):
            self.assertNotIn("noindex", _robots(self.trang(url)), url)

    def test_detail_pages_have_breadcrumb_and_open_graph(self):
        for url in (f"/danh-muc-thuoc/thuoc/{self.ids['dmt']}", f"/nha-thuoc-bv/thuoc/{self.ids['ntbv']}",
                    f"/tra-cuu-thong-tin-thuoc/{self.ids['tt']}", "/bai-viet/bai-da-dang"):
            h = self.trang(url)
            tipes = [d["@type"] for d in _json_ld(h)]
            self.assertIn("BreadcrumbList", tipes, url)
            self.assertIn('property="og:title"', h)
            self.assertIn('name="twitter:card"', h)
        h = self.trang("/bai-viet/bai-da-dang")
        self.assertIn("BlogPosting", [d["@type"] for d in _json_ld(h)])
        self.assertIn('content="article"', h)

    def test_sitemap_lists_every_public_page_type_and_skips_drafts(self):
        x = self.client().get("/sitemap.xml").get_data(as_text=True)
        for p in (f"/danh-muc-thuoc/thuoc/{self.ids['dmt']}", f"/nha-thuoc-bv/thuoc/{self.ids['ntbv']}",
                  f"/tra-cuu-thong-tin-thuoc/{self.ids['tt']}", f"/thong-tin-cho-benh-nhan/{self.ids['ttbn']}",
                  "/bai-viet/bai-da-dang"):
            self.assertIn(p + "</loc>", x, p)
        self.assertNotIn("bai-nhap", x)
        self.assertNotIn("?q=", x)
        self.assertIn("<lastmod>", x)

    def test_robots_has_no_duplicate_lines_and_points_to_sitemap(self):
        r = self.client().get("/robots.txt").get_data(as_text=True)
        self.assertEqual(r.count("Disallow: /api/"), 1)
        self.assertIn("Disallow: /admin/", r)
        self.assertIn("/sitemap.xml", r)

    def test_footer_has_address_phones_and_lazy_map(self):
        h = self.trang("/")
        foot = h[h.index('<footer class="tk-foot">'):]
        self.assertIn("Quốc lộ 45", foot)
        for tel in ("tel:0914788567", "tel:0912437858"):
            self.assertIn(tel, foot)
        self.assertRegex(foot, r'<iframe[^>]+maps[^>]+loading="lazy"')
        self.assertIn("maps.app.goo.gl/GW9tPPa9FmP1XKqi9", foot)


if __name__ == "__main__":
    unittest.main()
