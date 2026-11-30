// Chi tiết thuốc: tô đậm mục lục theo mục đang đọc (không có JS thì mục lục vẫn là các liên kết neo bình thường).
// Mục "đang đọc" = mục CUỐI CÙNG có mép trên đã đi qua vạch dò, vạch dò nằm ngay dưới menu dính (đúng chỗ trình duyệt đặt mục khi bấm mục lục).
(function () {
  "use strict";
  var toc = document.querySelector(".thx-toc");
  if (!toc) return;
  var ds = [].slice.call(toc.querySelectorAll('a[href^="#"]')).map(function (a) {
    return { a: a, el: document.getElementById(a.getAttribute("href").slice(1)) };
  }).filter(function (d) { return d.el; });
  if (!ds.length) return;

  var dangCho = false, hienTai = null;
  function vachDo() {
    var pad = parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 88;   // vị trí mục nằm sau khi nhảy neo
    return pad + 24;
  }
  function capNhat() {
    dangCho = false;
    var v = vachDo(), cur = null;
    for (var i = ds.length - 1; i >= 0; i--) {
      if (ds[i].el.getBoundingClientRect().top <= v) { cur = ds[i]; break; }
    }
    if (cur === hienTai) return;
    hienTai = cur;
    ds.forEach(function (d) {
      if (d === cur) d.a.setAttribute("aria-current", "true"); else d.a.removeAttribute("aria-current");
    });
  }
  function yeuCau() { if (!dangCho) { dangCho = true; requestAnimationFrame(capNhat); } }

  window.addEventListener("scroll", yeuCau, { passive: true });
  window.addEventListener("resize", yeuCau);
  capNhat();
})();
