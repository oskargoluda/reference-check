(function () {
  "use strict";

  var list = document.querySelector("ol.references[data-verify-url]");
  if (!list) {
    return;
  }
  var verifyUrl = list.dataset.verifyUrl;
  var AUTHORS_PREVIEW_LIMIT = 1000;
  var ORCID_PREVIEW_COUNT = 5;

  var STATUS_ICON = {
    found: "✓",
    not_found: "✕",
    insufficient_data: "–",
    error: "!",
    unknown: "?"
  };

  var STATUS_HEADING = {
    found: function (source) { return "Found in " + source; },
    not_found: function (source) { return "Not found in " + source; },
    insufficient_data: function (source) { return "Not enough data to search " + source; },
    error: function (source) { return "Could not check " + source; }
  };

  var STATUS_RESULT = {
    not_found: "not found",
    insufficient_data: "not enough data to search",
    error: "could not check",
    unknown: "could not decide"
  };

  function selectedSources() {
    return Array.prototype.map.call(
      document.querySelectorAll("input[name=source]:checked"),
      function (box) { return box.value; }
    );
  }

  function selectedSourcesUrl() {
    var params = new URLSearchParams();
    selectedSources().forEach(function (name) {
      params.append("source", name);
    });
    return verifyUrl + "?" + params.toString();
  }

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

  function externalLink(url, text) {
    if (!/^https?:\/\//.test(url)) {
      return document.createTextNode(text);
    }
    var anchor = element("a", "", text);
    anchor.href = url;
    anchor.target = "_blank";
    anchor.rel = "noopener noreferrer";
    return anchor;
  }

  function sourceRow(name, status, result, hint) {
    var row = element("div", "check source-row check-" + status);
    row.appendChild(element("span", "source-name", name));
    var icon = element("span", "source-icon", STATUS_ICON[status] || "?");
    icon.setAttribute("aria-hidden", "true");
    row.appendChild(icon);
    var resultNode = element("span", "source-result");
    resultNode.appendChild(result || document.createTextNode(STATUS_RESULT[status] || status));
    row.appendChild(resultNode);
    if (hint) {
      row.title = hint;
    }
    return row;
  }

  function pendingRow(name, text) {
    var row = element("div", "check source-row pending");
    row.appendChild(element("span", "source-name", name));
    var spinner = element("span", "spinner");
    spinner.setAttribute("aria-hidden", "true");
    row.appendChild(spinner);
    row.appendChild(element("span", "source-result", text));
    return row;
  }

  function debugBox(status, heading, children) {
    var box = element("div", "check-box debug-only check-" + status);
    box.appendChild(element("strong", "", heading));
    children.filter(Boolean).forEach(function (child) {
      box.appendChild(child);
    });
    return box;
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

  function expandable(node, renderShort, renderFull, count, noun) {
    var content = element("span");
    var toggle = element("button", "expand-toggle");
    toggle.type = "button";
    node.appendChild(content);
    node.appendChild(toggle);

    function show(expanded) {
      content.replaceChildren(expanded ? renderFull() : renderShort(), document.createTextNode(" "));
      toggle.textContent = expanded ? "show less" : "…";
      toggle.setAttribute("aria-expanded", String(expanded));
      toggle.title = expanded ? "Show fewer " + noun : "Show all " + count + " " + noun;
    }

    toggle.addEventListener("click", function () {
      show(toggle.getAttribute("aria-expanded") !== "true");
    });
    show(false);
    return node;
  }

  function renderAuthors(authors) {
    var node = element("span", "authors");
    var full = authors.join(", ");
    if (full.length <= AUTHORS_PREVIEW_LIMIT) {
      node.textContent = full;
      return node;
    }
    return expandable(
      node,
      function () { return document.createTextNode(cutAtAuthorBoundary(full)); },
      function () { return document.createTextNode(full); },
      authors.length,
      "authors"
    );
  }

  function orcidLinks(ids) {
    var fragment = document.createDocumentFragment();
    ids.forEach(function (id, index) {
      if (index) {
        fragment.appendChild(document.createTextNode(", "));
      }
      var link = externalLink("https://orcid.org/" + id, id);
      link.className = "orcid-id";
      fragment.appendChild(link);
    });
    return fragment;
  }

  function renderOrcidIds(ids) {
    var valid = ids.filter(function (id) { return /^\d{4}-\d{4}-\d{4}-\d{3}[\dX]$/.test(id); });
    if (!valid.length) {
      return null;
    }
    var node = element("span", "check-details");
    node.appendChild(document.createTextNode("ORCID: "));
    if (valid.length <= ORCID_PREVIEW_COUNT) {
      node.appendChild(orcidLinks(valid));
      return node;
    }
    var list = element("span");
    node.appendChild(list);
    expandable(
      list,
      function () { return orcidLinks(valid.slice(0, ORCID_PREVIEW_COUNT)); },
      function () { return orcidLinks(valid); },
      valid.length,
      "ORCID iDs"
    );
    return node;
  }

  function renderRecordDetails(record) {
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
    var details = element("span", "check-details");
    details.appendChild(externalLink(record.url, record.title));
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
    return details;
  }

  function renderCheck(check) {
    var record = check.record;
    var result = record ? externalLink(record.url, record.title) : null;
    var row = sourceRow(check.source, check.status, result, check.message);
    row.classList.add("normal-only");

    var describe = STATUS_HEADING[check.status] || function (source) { return source + ": " + check.status; };
    var debug = [];
    if (check.status === "error" && check.message) {
      debug.push(element("span", "check-details", check.message));
    }
    (check.warnings || []).forEach(function (warning) {
      debug.push(element("span", "check-warning", "⚠ " + warning));
    });
    (check.queries || []).forEach(function (query) {
      debug.push(renderQuery(query));
    });
    if (record) {
      debug.push(renderRecordDetails(record), renderOrcidIds(record.author_orcids || []));
    }

    var fragment = document.createDocumentFragment();
    fragment.appendChild(row);
    fragment.appendChild(debugBox(check.status, describe(check.source), debug));
    return fragment;
  }

  function showFailure(container, message) {
    container.replaceChildren(sourceRow("Sources", "error", document.createTextNode(message)));
  }

  async function verify(item, signal) {
    var container = item.querySelector(".verification");
    container.replaceChildren(...selectedSources().map(function (name) {
      return pendingRow(name, "checking…");
    }));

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
      container.replaceChildren(...data.checks.map(renderCheck));
      return data;
    } catch (error) {
      showFailure(container, signal.aborted ? "Stopped." : "The check failed.");
      return null;
    }
  }

  window.referenceCheck = window.referenceCheck || {};
  window.referenceCheck.verify = verify;
  window.referenceCheck.ui = {
    element: element,
    externalLink: externalLink,
    sourceRow: sourceRow,
    pendingRow: pendingRow,
    debugBox: debugBox
  };
})();
