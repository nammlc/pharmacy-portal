// Chi tiết thuốc: mục lục. (1) tô đậm mục đang đọc, (2) trên điện thoại/máy tính bảng thanh chip DÍNH dưới menu:
// đổi kiểu khi đang dính, tự cuộn ngang để chip của mục đang đọc luôn nằm trong tầm nhìn, mép mờ khi còn chip bị che.
// Không có JS thì mục lục vẫn là các liên kết neo bình thường (và vẫn dính được bằng CSS).
// Mục "đang đọc" = mục CUỐI CÙNG có mép trên đã đi qua vạch dò, vạch dò nằm ngay dưới menu + thanh mục lục (đúng chỗ trình duyệt đặt mục khi bấm mục lục).
(function () {
  "use strict";
  var toc = document.querySelector(".thx-toc");
  if (!toc) return;
  var list = toc.querySelector(".thx-toc__list");
  var ds = [].slice.call(toc.querySelectorAll('a[href^="#"]')).map(function (a) {
    return { a: a, el: document.getElementById(a.getAttribute("href").slice(1)) };
  }).filter(function (d) { return d.el; });
  if (!ds.length) return;

  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var dangCho = false, hienTai = null, root = document.documentElement;

  function vachDo() {
    var pad = parseFloat(getComputedStyle(root).scrollPaddingTop) || 88;   // vị trí mục nằm sau khi nhảy neo
    return pad + 24;
  }
  function dangDinh() { return getComputedStyle(toc).position === "sticky"; }

  // thanh dính: bật kiểu "đang dính" khi mép trên chạm menu
  function capNhatDinh() {
    var dinh = false;
    if (dangDinh()) {
      var top = parseFloat(getComputedStyle(toc).top) || 0;
      dinh = toc.getBoundingClientRect().top <= top + 0.5;
    }
    toc.classList.toggle("is-stuck", dinh);
    return dinh;
  }

  // mép mờ trái/phải theo vị trí cuộn của hàng chip
  function capNhatMep() {
    if (!list) return;
    var tran = list.scrollWidth - list.clientWidth > 2;
    toc.classList.toggle("co-trai", tran && list.scrollLeft > 2);
    toc.classList.toggle("co-phai", tran && list.scrollLeft + list.clientWidth < list.scrollWidth - 2);
  }

  // đưa chip đang đọc vào giữa hàng chip (chỉ cuộn ngang hàng chip, không động tới cuộn của trang)
  function giuChip(a) {
    if (!list || list.scrollWidth - list.clientWidth <= 2) return;
    var dich = a.parentNode.offsetLeft - (list.clientWidth - a.parentNode.offsetWidth) / 2;
    list.scrollTo({ left: Math.max(0, dich), behavior: reduce ? "auto" : "smooth" });
  }

  function capNhat() {
    dangCho = false;
    var dinh = capNhatDinh();
    var v = vachDo(), cur = null;
    for (var i = ds.length - 1; i >= 0; i--) {
      if (ds[i].el.getBoundingClientRect().top <= v) { cur = ds[i]; break; }
    }
    // thanh đã dính mà chưa mục nào đi qua vạch dò (còn đang ở bảng thông tin chung): coi như đang ở mục đầu
    if (!cur && dinh) cur = ds[0];
    if (cur === hienTai) return;
    hienTai = cur;
    ds.forEach(function (d) {
      if (d === cur) d.a.setAttribute("aria-current", "true"); else d.a.removeAttribute("aria-current");
    });
    if (cur && dinh) giuChip(cur.a);
  }
  function yeuCau() { if (!dangCho) { dangCho = true; requestAnimationFrame(capNhat); } }

  window.addEventListener("scroll", yeuCau, { passive: true });
  window.addEventListener("resize", function () { capNhatMep(); yeuCau(); });
  if (list) list.addEventListener("scroll", capNhatMep, { passive: true });
  capNhatMep();
  capNhat();
})();
