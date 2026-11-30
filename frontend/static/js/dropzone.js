(function () {
  "use strict";

  var zone = document.getElementById("dropzone");
  var input = zone?.querySelector("input[type=file]");
  var form = zone?.closest("form");
  if (!zone || !input || !form) {
    return;
  }
  var fileLabel = zone.querySelector(".dropzone-file");
  var errorLabel = zone.querySelector(".dropzone-error");

  function isPdf(file) {
    return file.type === "application/pdf" || /\.pdf$/i.test(file.name);
  }

  function formatSize(bytes) {
    if (bytes >= 1024 * 1024) {
      return (bytes / (1024 * 1024)).toFixed(1) + " MB";
    }
    return Math.max(1, Math.round(bytes / 1024)) + " KB";
  }

  function showError(message) {
    errorLabel.textContent = message;
    fileLabel.textContent = "";
  }

  function upload(file) {
    errorLabel.textContent = "";
    zone.classList.add("dropzone-uploading");
    var spinner = document.createElement("span");
    spinner.className = "spinner";
    spinner.setAttribute("aria-hidden", "true");
    fileLabel.replaceChildren(spinner, document.createTextNode(
      "Uploading " + file.name + " (" + formatSize(file.size) + ")…"
    ));
    form.requestSubmit();
  }

  function isUploading() {
    return zone.classList.contains("dropzone-uploading");
  }

  function refresh() {
    var file = input.files[0];
    if (!file) {
      showError("");
    } else if (isPdf(file)) {
      upload(file);
    } else {
      input.value = "";
      showError("Only PDF files are accepted.");
    }
  }

  function setActive(active) {
    zone.classList.toggle("dropzone-active", active);
  }

  function hasFiles(event) {
    return Array.prototype.indexOf.call(event.dataTransfer.types, "Files") !== -1;
  }

  ["dragenter", "dragover"].forEach(function (name) {
    zone.addEventListener(name, function (event) {
      event.preventDefault();
      setActive(true);
    });
  });

  zone.addEventListener("dragleave", function (event) {
    if (!zone.contains(event.relatedTarget)) {
      setActive(false);
    }
  });

  zone.addEventListener("drop", function (event) {
    event.preventDefault();
    setActive(false);
    var file = event.dataTransfer.files[0];
    if (!file || isUploading()) {
      return;
    }
    if (!isPdf(file)) {
      input.value = "";
      showError("Only PDF files are accepted.");
      return;
    }
    input.files = event.dataTransfer.files;
    upload(file);
  });

  input.addEventListener("change", refresh);

  window.addEventListener("pageshow", function () {
    zone.classList.remove("dropzone-uploading");
    fileLabel.textContent = "";
    input.value = "";
  });

  ["dragover", "drop"].forEach(function (name) {
    window.addEventListener(name, function (event) {
      if (hasFiles(event)) {
        event.preventDefault();
      }
    });
  });
})();
