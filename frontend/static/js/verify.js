(function () {
  "use strict";

  var list = document.querySelector("ol.references[data-verify-url]");
  if (!list) {
    return;
  }
  var verifyUrl = list.dataset.verifyUrl;
  var AUTHORS_PREVIEW_LIMIT = 1000;

  function selectedSourcesUrl() {
    var params = new URLSearchParams();
    document.querySelectorAll("input[name=source]:checked").forEach(function (box) {
      params.append("source", box.value);
    });
    return verifyUrl + "?" + params.toString();
  }

  var STATUS_TEXT = {
    found: function (source) { return "Found in " + source; },
    not_found: function (source) { return "Not found in " + source; },
    insufficient_data: function (source) { return "Not enough data to search " + source; },
    error: function (source) { return "Could not check " + source; }
  };

  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text) {
      node.textContent = text;
    }
    return node;
  }

  function renderQuery(query) {
    var details = element("details", "debug");
    details.appendChild(element("summary", "", "Debug: request and response (HTTP " + query.status_code + ")"));
    var readableUrl = query.url;
    try {
      readableUrl = decodeURIComponent(query.url.replace(/\+/g, " "));
    } catch (error) {
    }
    details.appendChild(element("pre", "", "GET " + readableUrl + "\n\n" + query.response_body));
    return details;
  }

  function cutAtAuthorBoundary(text) {
    var cut = text.lastIndexOf(", ", AUTHORS_PREVIEW_LIMIT);
    return text.slice(0, cut > 0 ? cut : AUTHORS_PREVIEW_LIMIT);
  }

  function renderAuthors(authors) {
    var node = element("span", "authors");
    var full = authors.join(", ");
    if (full.length <= AUTHORS_PREVIEW_LIMIT) {
      node.textContent = full;
      return node;
    }

    var text = document.createTextNode("");
    var toggle = element("button", "expand-toggle");
    toggle.type = "button";
    node.appendChild(text);
    node.appendChild(toggle);

    function show(expanded) {
      text.textContent = expanded ? full + " " : cutAtAuthorBoundary(full) + " ";
      toggle.textContent = expanded ? "show less" : "…";
      toggle.setAttribute("aria-expanded", String(expanded));
      toggle.title = expanded ? "Show fewer authors" : "Show all " + authors.length + " authors";
    }

    toggle.addEventListener("click", function () {
      show(toggle.getAttribute("aria-expanded") !== "true");
    });
    show(false);
    return node;
  }

  function renderOrcidIds(ids) {
    var node = element("span", "check-details");
    var valid = ids.filter(function (id) { return /^\d{4}-\d{4}-\d{4}-\d{3}[\dX]$/.test(id); });
    if (!valid.length) {
      return document.createDocumentFragment();
    }
    node.appendChild(document.createTextNode("ORCID: "));
    valid.forEach(function (id, index) {
      if (index) {
        node.appendChild(document.createTextNode(", "));
      }
      var link = element("a", "", id);
      link.href = "https://orcid.org/" + id;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      node.appendChild(link);
    });
    return node;
  }

  function renderCheck(check) {
    var describe = STATUS_TEXT[check.status] || function (source) { return source + ": " + check.status; };
    var box = element("div", "check check-" + check.status);
    box.appendChild(element("strong", "", describe(check.source)));

    if (check.status === "error" && check.message) {
      box.appendChild(element("span", "check-details", check.message));
    }

    (check.warnings || []).forEach(function (warning) {
      box.appendChild(element("span", "check-warning", "⚠ " + warning));
    });

    (check.queries || []).forEach(function (query) {
      box.appendChild(renderQuery(query));
    });

    var record = check.record;
    if (record) {
      var details = element("span", "check-details");
      if (/^https?:\/\//.test(record.url)) {
        var link = element("a", "", record.title);
        link.href = record.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        details.appendChild(link);
      } else {
        details.appendChild(document.createTextNode(record.title));
      }
      var parts = [];
      if (record.published) {
        parts.push(record.published.slice(0, 10));
      }
      if (record.journal_ref) {
        parts.push(record.journal_ref);
      }
      var publication = [record.container, record.volume ? "vol. " + record.volume : "", record.page ? "p. " + record.page : ""]
        .filter(Boolean)
        .join(", ");
      if (publication) {
        parts.push(publication);
      }
      if (record.doi) {
        parts.push("DOI " + record.doi);
      }
      var hasAuthors = record.authors.length > 0;
      if (hasAuthors || parts.length) {
        details.appendChild(document.createElement("br"));
      }
      if (hasAuthors) {
        details.appendChild(renderAuthors(record.authors));
      }
      if (hasAuthors && parts.length) {
        details.appendChild(document.createTextNode(" · "));
      }
      if (parts.length) {
        details.appendChild(document.createTextNode(parts.join(" · ")));
      }
      box.appendChild(details);
      box.appendChild(renderOrcidIds(record.author_orcids || []));
    }
    return box;
  }

  function showFailure(container, message) {
    container.replaceChildren(element("div", "check check-error", message));
  }

  async function verify(item, signal) {
    var container = item.querySelector(".verification");
    container.replaceChildren(element("div", "check", "Checking sources…"));

    try {
      var response = await fetch(selectedSourcesUrl(), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: item.dataset.reference,
        signal: signal
      });
      var data = await response.json();
      if (!response.ok) {
        showFailure(container, data.error || "The check failed.");
        return null;
      }
      container.replaceChildren.apply(container, data.checks.map(renderCheck));
      return data;
    } catch (error) {
      showFailure(container, signal.aborted ? "Stopped." : "The check failed.");
      return null;
    }
  }

  window.referenceCheck = window.referenceCheck || {};
  window.referenceCheck.verify = verify;
})();
