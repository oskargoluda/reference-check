(function () {
  "use strict";

  var toggle = document.getElementById("debug-toggle");
  var brand = document.querySelector(".topbar .brand");
  var uploadForm = document.getElementById("upload-form");
  if (!toggle || !brand || !uploadForm) {
    return;
  }
  var root = document.documentElement;
  var indexUrl = toggle.dataset.indexUrl;
  var debugUrl = toggle.dataset.debugUrl;

  function apply(debug) {
    var label = debug ? "Leave debug mode" : "Debug mode";
    root.classList.toggle("debug", debug);
    toggle.classList.toggle("active", debug);
    toggle.href = debug ? indexUrl : debugUrl;
    toggle.setAttribute("aria-label", label);
    toggle.dataset.tooltip = label;
    brand.href = debug ? debugUrl : indexUrl;
  }

  toggle.addEventListener("click", function (event) {
    event.preventDefault();
    var debug = !root.classList.contains("debug");
    apply(debug);
    history.pushState(null, "", debug ? debugUrl : indexUrl);
  });

  window.addEventListener("popstate", function () {
    apply(location.pathname === debugUrl);
  });
})();
