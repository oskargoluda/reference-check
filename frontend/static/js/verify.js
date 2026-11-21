// Source check (Crossref, OpenAlex, arXiv, ORCID) of one reference and how its result is shown.
// checks.js decides when it runs: one reference at a time, because the sources are rate limited.
(function () {
  "use strict";

  var list = document.querySelector("ol.references[data-verify-url]");
  if (!list) {
    return;
  }
  var verifyUrl = list.dataset.verifyUrl;

  // The sources ticked in the checklist above the list; Crossref is always among them.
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
      // Keep the raw URL when it is not valid percent-encoding.
    }
    details.appendChild(element("pre", "", "GET " + readableUrl + "\n\n" + query.response_body));
    return details;
  }

  // Links to ORCID profiles. The link is built from the iD, never taken from the source, and an
  // iD that does not look like one is skipped.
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

    // The work was found, but e.g. its authors differ from the cited ones.
    (check.warnings || []).forEach(function (warning) {
      box.appendChild(element("span", "check-warning", "⚠ " + warning));
    });

    // Temporary debugging aid: what was asked of the source and what it answered.
    (check.queries || []).forEach(function (query) {
      box.appendChild(renderQuery(query));
    });

    var record = check.record;
    if (record) {
      var details = element("span", "check-details");
      // Only http(s) links are made clickable, whatever the source returned.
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
      if (record.authors.length) {
        parts.push(record.authors.join(", "));
      }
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
      if (parts.length) {
        details.appendChild(document.createElement("br"));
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

  // Returns the backend's result, or null when the check failed or was stopped.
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
