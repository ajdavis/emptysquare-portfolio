// Horizontal photo gallery: preload-ahead + vertical-wheel -> horizontal scroll.
(function () {
  "use strict";

  var container = document.querySelector(".photos");
  if (!container) return;

  // 1. Preload-ahead. Images 1-2 already have a real src (eager); the rest
  //    carry data-src and start fetching ~3 viewport-widths before they enter
  //    the scroll viewport, so the next couple of images are always in flight.
  var lazies = document.querySelectorAll("img.lazy");

  function load(img) {
    if (img.dataset.src) {
      img.src = img.dataset.src;
      img.removeAttribute("data-src");
    }
  }

  if (!("IntersectionObserver" in window)) {
    Array.prototype.forEach.call(lazies, load);
  } else {
    var io = new IntersectionObserver(function (entries) {
      for (var i = 0; i < entries.length; i++) {
        var e = entries[i];
        if (e.isIntersecting) {
          load(e.target);
          io.unobserve(e.target);
        }
      }
    }, { root: container, rootMargin: "0px 300% 0px 300%" });
    Array.prototype.forEach.call(lazies, function (img) { io.observe(img); });
  }

  // 2. Vertical wheel -> horizontal scroll. Trackpad horizontal swipe and
  //    touch already scroll the strip natively; this maps a plain mouse wheel.
  container.addEventListener("wheel", function (e) {
    if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) {
      container.scrollLeft += e.deltaY;
      e.preventDefault();
    }
  }, { passive: false });
})();
