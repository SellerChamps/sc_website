/* Multi-channel listing landing v2 */
(function () {
  "use strict";

  /* Sticky nav after util bar scrolls away */
  (function () {
    var utilBar = document.querySelector(".util-bar");
    var nav = document.querySelector("nav:not(.site-nav):not(.blog-section-nav)");
    if (!utilBar || !nav) return;
    var spacer = document.querySelector(".sc-nav-spacer");
    if (!spacer) {
      spacer = document.createElement("div");
      spacer.className = "sc-nav-spacer";
      nav.parentNode.insertBefore(spacer, nav.nextSibling);
    }
    function tick() {
      var threshold = utilBar.offsetHeight;
      if (window.scrollY >= threshold) {
        nav.classList.add("sc-nav-fixed");
        spacer.classList.add("active");
      } else {
        nav.classList.remove("sc-nav-fixed");
        spacer.classList.remove("active");
      }
    }
    window.addEventListener("scroll", tick, { passive: true });
    tick();
  })();

  /* Testimonial carousel */
  (function () {
    var track = document.getElementById("ttrack");
    var dotsEl = document.getElementById("tdots");
    if (!track || !dotsEl) return;

    var cards = track.querySelectorAll(".tcard");
    var perPage = 3;
    var pages = Math.ceil(cards.length / perPage);
    var current = 0;

    dotsEl.innerHTML = "";
    for (var i = 0; i < pages; i++) {
      var dot = document.createElement("button");
      dot.className = "tdot" + (i === 0 ? " active" : "");
      dot.type = "button";
      (function (page) {
        dot.onclick = function () {
          goTo(page);
        };
      })(i);
      dotsEl.appendChild(dot);
    }

    function goTo(p) {
      current = ((p % pages) + pages) % pages;
      var cardW = cards[0].offsetWidth + 20;
      track.style.transform = "translateX(-" + current * perPage * cardW + "px)";
      var dots = dotsEl.querySelectorAll(".tdot");
      for (var j = 0; j < dots.length; j++) {
        dots[j].classList.toggle("active", j === current);
      }
    }

    var prev = document.getElementById("tprev");
    var next = document.getElementById("tnext");
    if (prev) prev.onclick = function () { goTo(current - 1); };
    if (next) next.onclick = function () { goTo(current + 1); };
  })();

  /* Click-to-play video frames */
  (function () {
    function playVideoFrame(frame) {
      if (frame.classList.contains("is-playing")) return;

      var embed = frame.querySelector(".embed");
      var poster = frame.querySelector(".video-frame__poster");
      if (!embed || !poster) return;

      var ytId = frame.getAttribute("data-youtube-id");
      if (!ytId) return;

      var iframe = document.createElement("iframe");
      iframe.src = "https://www.youtube.com/embed/" + ytId + "?autoplay=1&rel=0";
      iframe.title = "SellerChamp overview";
      iframe.allow =
        "accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share";
      iframe.allowFullscreen = true;
      embed.appendChild(iframe);

      poster.classList.add("is-hidden");
      frame.classList.add("is-playing");
    }

    document.querySelectorAll(".video-frame--click").forEach(function (frame) {
      frame.addEventListener("click", function (e) {
        if (e.target.closest("iframe")) return;
        playVideoFrame(frame);
      });
    });
  })();

  /* Platform pricing: monthly / annual toggle */
  (function () {
    var root = document.querySelector("[data-landing-platform-pricing]");
    if (!root) return;

    var buttons = root.querySelectorAll(".pricing-pill-btn[data-mc-billing]");
    var amounts = root.querySelectorAll("[data-mc-price-monthly][data-mc-price-yearly]");
    if (!buttons.length || !amounts.length) return;

    var mode = "monthly";

    function render() {
      for (var i = 0; i < amounts.length; i++) {
        var node = amounts[i];
        var val =
          mode === "yearly"
            ? node.getAttribute("data-mc-price-yearly")
            : node.getAttribute("data-mc-price-monthly");
        if (val) node.textContent = "$" + val;
      }
      for (var j = 0; j < buttons.length; j++) {
        var btn = buttons[j];
        var on = btn.getAttribute("data-mc-billing") === mode;
        btn.classList.toggle("active", on);
        btn.setAttribute("aria-pressed", on ? "true" : "false");
      }
    }

    for (var k = 0; k < buttons.length; k++) {
      buttons[k].addEventListener("click", function () {
        mode = this.getAttribute("data-mc-billing") === "yearly" ? "yearly" : "monthly";
        render();
      });
    }
    render();
  })();
})();
