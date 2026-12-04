/* ============================================================
   Xem ảnh phóng to (lightbox): áp dụng cho ảnh đại diện bài viết,
   ảnh trong nội dung bài viết (rich-content), và ảnh thuốc ở trang
   chi tiết công khai.
   - Bấm vào ảnh/nút kính lúp -> hiện to kèm lớp overlay tối.
   - Phóng to thêm: lăn chuột (hoặc Ctrl + lăn), bấm vào ảnh (tới 2,5 lần),
     nút + / − / "Vừa khung", phím + − 0, hai ngón tay (pinch) trên điện thoại.
   - Khi đã phóng to: kéo (chuột/ngón tay) để di chuyển ảnh.
   - Đóng: bấm ra vùng tối / nút X / phím Esc.
   ============================================================ */
(function () {
  "use strict";

  var CAC_SELECTOR_ANH = [
    ".bv-detail-anh",       // ảnh đại diện bài viết (trang chi tiết)
    ".rich-content img",    // ảnh chèn trong nội dung bài viết
    ".drug-detail-media img", // ảnh thuốc (trang chi tiết công khai, bản cũ)
    ".drug-hero-media img",   // ảnh thuốc (trang chi tiết công khai)
  ];
  // Nút bấm bao quanh ảnh (có <img> bên trong): ảnh thuốc ở trang chi tiết kiểu chuyên khảo
  var CAC_SELECTOR_NUT = [".thx-pic__btn"];

  var ZOOM_MAX = 6;        // tối đa 600%
  var ZOOM_BAM = 2.5;      // bấm vào ảnh: nhảy tới 250%
  var ZOOM_BUOC = 1.4;     // mỗi lần bấm nút + / −

  var overlay, khung, anhLon, nutDong, nutTang, nutGiam, nutVua, nhanTiLe;
  var nguoiMo = null;      // phần tử đang giữ focus trước khi mở (trả focus khi đóng)
  var s = 1, tx = 0, ty = 0;
  var cacNgon = {};        // pointerId -> {x, y}
  var thao = null;         // trạng thái một lần chạm/kéo
  var kep = null;          // trạng thái pinch (2 ngón)

  function kep_giua(v, a, b) { return Math.max(a, Math.min(b, v)); }

  function taoOverlay() {
    if (overlay) return;
    overlay = document.createElement("div");
    overlay.className = "lightbox-overlay";
    overlay.setAttribute("role", "dialog");
    overlay.setAttribute("aria-modal", "true");
    overlay.setAttribute("aria-label", "Xem ảnh phóng to");
    overlay.innerHTML =
      '<button type="button" class="lightbox-close" aria-label="Đóng">&times;</button>' +
      '<div class="lightbox-khung"><img class="lightbox-anh" alt="" draggable="false"></div>' +
      '<div class="lightbox-tools" role="group" aria-label="Phóng to, thu nhỏ">' +
        '<button type="button" data-lb="giam" aria-label="Thu nhỏ (phím −)">&minus;</button>' +
        '<button type="button" data-lb="vua" class="lightbox-ti-le" aria-label="Vừa khung (phím 0)" title="Vừa khung">100%</button>' +
        '<button type="button" data-lb="tang" aria-label="Phóng to (phím +)">+</button>' +
      "</div>";
    document.body.appendChild(overlay);

    khung = overlay.querySelector(".lightbox-khung");
    anhLon = overlay.querySelector(".lightbox-anh");
    nutDong = overlay.querySelector(".lightbox-close");
    nutGiam = overlay.querySelector('[data-lb="giam"]');
    nutVua = overlay.querySelector('[data-lb="vua"]');
    nutTang = overlay.querySelector('[data-lb="tang"]');
    nhanTiLe = nutVua;

    nutDong.addEventListener("click", dong);
    nutTang.addEventListener("click", function () { zoomTai(s * ZOOM_BUOC); });
    nutGiam.addEventListener("click", function () { zoomTai(s / ZOOM_BUOC); });
    nutVua.addEventListener("click", datLai);

    // Chạm / kéo / pinch (Pointer Events: dùng chung chuột, bút, cảm ứng)
    overlay.addEventListener("pointerdown", khiNhan);
    document.addEventListener("pointermove", khiDiChuyen);
    document.addEventListener("pointerup", khiNha);
    document.addEventListener("pointercancel", khiNha);

    // Lăn chuột để phóng to / thu nhỏ quanh con trỏ (không cho trang phía sau cuộn)
    overlay.addEventListener("wheel", function (e) {
      if (!dangMo()) return;
      e.preventDefault();
      var he_so = Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0018));
      zoomTai(s * he_so, e.clientX, e.clientY);
    }, { passive: false });

    document.addEventListener("keydown", function (e) {
      if (!dangMo()) return;
      if (e.key === "Escape") { dong(); return; }
      if (e.key === "+" || e.key === "=") { e.preventDefault(); zoomTai(s * ZOOM_BUOC); }
      else if (e.key === "-" || e.key === "_") { e.preventDefault(); zoomTai(s / ZOOM_BUOC); }
      else if (e.key === "0") { e.preventDefault(); datLai(); }
      else if (e.key === "Tab") { giuFocus(e); }
    });
  }

  function dangMo() { return !!overlay && overlay.classList.contains("is-open"); }

  // Giữ focus bàn phím trong hộp thoại khi đang mở
  function giuFocus(e) {
    var ds = [].slice.call(overlay.querySelectorAll("button:not(:disabled)"));
    if (!ds.length) return;
    var dau = ds[0], cuoi = ds[ds.length - 1];
    if (e.shiftKey && document.activeElement === dau) { e.preventDefault(); cuoi.focus(); }
    else if (!e.shiftKey && document.activeElement === cuoi) { e.preventDefault(); dau.focus(); }
    else if (ds.indexOf(document.activeElement) === -1) { e.preventDefault(); dau.focus(); }
  }

  // Giới hạn kéo: ảnh phóng to không được trôi mất khỏi khung nhìn; ảnh còn nhỏ hơn khung thì đứng giữa
  function gioiHan() {
    if (s <= 1.001) { s = 1; tx = 0; ty = 0; return; }
    var w = anhLon.offsetWidth * s, h = anhLon.offsetHeight * s;
    var mx = Math.max(0, (w - window.innerWidth) / 2);
    var my = Math.max(0, (h - window.innerHeight) / 2);
    tx = kep_giua(tx, -mx, mx);
    ty = kep_giua(ty, -my, my);
  }

  function ap() {
    khung.style.transform = "translate(" + tx + "px," + ty + "px) scale(" + s + ")";
    nhanTiLe.textContent = Math.round(s * 100) + "%";
    overlay.classList.toggle("is-zoom", s > 1.001);
    nutGiam.disabled = s <= 1.001;
    nutTang.disabled = s >= ZOOM_MAX - 0.001;
  }

  // Phóng to / thu nhỏ tới mức sMoi, giữ nguyên điểm dưới con trỏ (px, py); bỏ trống = giữa màn hình
  function zoomTai(sMoi, px, py) {
    sMoi = kep_giua(sMoi, 1, ZOOM_MAX);
    var cx = window.innerWidth / 2, cy = window.innerHeight / 2;
    if (px == null) px = cx;
    if (py == null) py = cy;
    var k = sMoi / s;
    tx = (px - cx) - k * (px - cx - tx);
    ty = (py - cy) - k * (py - cy - ty);
    s = sMoi;
    gioiHan();
    ap();
  }

  function datLai() { s = 1; tx = 0; ty = 0; ap(); }

  function khoangCach(a, b) { return Math.sqrt(Math.pow(a.x - b.x, 2) + Math.pow(a.y - b.y, 2)); }

  function khiNhan(e) {
    if (!dangMo()) return;
    if (e.target.closest(".lightbox-close, .lightbox-tools")) return;   // các nút tự xử lý click
    if (e.pointerType === "mouse" && e.button !== 0) return;
    cacNgon[e.pointerId] = { x: e.clientX, y: e.clientY };
    var ids = Object.keys(cacNgon);
    if (ids.length === 1) {
      thao = { x: e.clientX, y: e.clientY, tx: tx, ty: ty, target: e.target, daDi: false };
    } else if (ids.length === 2) {
      var a = cacNgon[ids[0]], b = cacNgon[ids[1]];
      kep = { d0: khoangCach(a, b) || 1, s0: s };
      if (thao) thao.daDi = true;   // đã chuyển sang pinch → không tính là một cú bấm
    }
    overlay.classList.add("is-dragging");
  }

  function khiDiChuyen(e) {
    if (!dangMo() || !cacNgon[e.pointerId]) return;
    cacNgon[e.pointerId] = { x: e.clientX, y: e.clientY };
    var ids = Object.keys(cacNgon);
    if (ids.length >= 2 && kep) {
      var a = cacNgon[ids[0]], b = cacNgon[ids[1]];
      zoomTai(kep.s0 * khoangCach(a, b) / kep.d0, (a.x + b.x) / 2, (a.y + b.y) / 2);
      if (thao) thao.daDi = true;
      return;
    }
    if (!thao) return;
    var dx = e.clientX - thao.x, dy = e.clientY - thao.y;
    if (!thao.daDi && Math.abs(dx) + Math.abs(dy) > 6) thao.daDi = true;
    if (thao.daDi && s > 1.001) {
      tx = thao.tx + dx;
      ty = thao.ty + dy;
      gioiHan();
      ap();
    }
  }

  function khiNha(e) {
    if (!cacNgon[e.pointerId]) return;
    delete cacNgon[e.pointerId];
    var con = Object.keys(cacNgon).length;
    if (con === 1) {
      // vừa nhả bớt 1 ngón sau pinch: ngón còn lại tiếp tục kéo từ vị trí hiện tại
      var id = Object.keys(cacNgon)[0];
      thao = { x: cacNgon[id].x, y: cacNgon[id].y, tx: tx, ty: ty, target: null, daDi: true };
      kep = null;
      return;
    }
    if (con > 0) return;
    kep = null;
    overlay.classList.remove("is-dragging");
    var t = thao; thao = null;
    if (!t || t.daDi || e.type === "pointercancel") return;
    // Một cú bấm (không kéo): bấm vào ảnh = phóng to/thu về; bấm vào vùng tối = đóng
    if (t.target === anhLon || (t.target && khung.contains(t.target))) {
      if (s > 1.001) datLai(); else zoomTai(ZOOM_BAM, t.x, t.y);
    } else if (t.target === overlay) {
      dong();
    }
  }

  function mo(src, alt) {
    taoOverlay();
    nguoiMo = document.activeElement;
    anhLon.src = src;
    anhLon.alt = alt || "";
    s = 1; tx = 0; ty = 0; cacNgon = {}; thao = null; kep = null;
    ap();
    overlay.classList.add("is-open");
    document.documentElement.style.overflow = "hidden";
    nutDong.focus({ preventScroll: true });
  }

  function dong() {
    if (!overlay || !dangMo()) return;
    overlay.classList.remove("is-open", "is-dragging");
    document.documentElement.style.overflow = "";
    if (nguoiMo && typeof nguoiMo.focus === "function" && document.contains(nguoiMo)) nguoiMo.focus({ preventScroll: true });
    nguoiMo = null;
  }

  function ganSuKien() {
    document.querySelectorAll(CAC_SELECTOR_ANH.join(",")).forEach(function (img) {
      if (img.dataset.lightboxDaGan === "1") return;
      img.dataset.lightboxDaGan = "1";
      img.classList.add("lightbox-trigger");
      img.addEventListener("click", function () {
        mo(img.currentSrc || img.src, img.alt);
      });
    });
    document.querySelectorAll(CAC_SELECTOR_NUT.join(",")).forEach(function (nut) {
      if (nut.dataset.lightboxDaGan === "1") return;
      var img = nut.querySelector("img");
      if (!img) return;
      nut.dataset.lightboxDaGan = "1";
      nut.addEventListener("click", function () {
        mo(img.currentSrc || img.src, img.alt);
      });
    });
  }

  // Rời trang (bấm link, nút Back) khi khung xem ảnh còn mở: đóng lại để trang khôi phục từ bộ nhớ đệm không bị khoá cuộn
  window.addEventListener("pagehide", function () { dong(); });
  window.addEventListener("pageshow", function (e) {
    if (!e.persisted) return;
    dong();
    var sheet = document.getElementById("tkSheet");            // menu điện thoại đang mở thì giữ nguyên khoá cuộn
    if (!dangMo() && (!sheet || sheet.hidden)) document.documentElement.style.overflow = "";
  });

  document.addEventListener("DOMContentLoaded", ganSuKien);
})();
