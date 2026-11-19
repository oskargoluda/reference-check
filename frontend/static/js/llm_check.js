// LLM check of one reference (the local LLM searches the web) and how its result is shown.
// checks.js decides when it runs: one reference at a time, the LLM handles one conversation.
(function () {
  "use strict";

  var list = document.querySelector("ol.references[data-llm-check-url]");
  if (!list) {
    return;
  }
  var checkUrl = list.dataset.llmCheckUrl;

  var STATUS_TEXT = {
    found: "LLM: found on the web",
    not_found: "LLM: not found on the web",
    unknown: "LLM: could not decide",
    error: "LLM: check failed"
  };

  var STEP_LABEL = {
    reasoning: "Thinking",
    message: "LLM",
    search: "Search",
    answer: "Answer",
    error: "Problem"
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

  function link(url, text) {
    // Only http(s) links are made clickable, whatever the search engine returned.
    if (!/^https?:\/\//.test(url)) {
      return document.createTextNode(text);
    }
    var anchor = element("a", "", text);
    anchor.href = url;
    anchor.target = "_blank";
    anchor.rel = "noopener noreferrer";
    return anchor;
  }

  function renderStep(step) {
    var item = element("li", "llm-step llm-step-" + step.kind);
    item.appendChild(element("strong", "", (STEP_LABEL[step.kind] || step.kind) + ": "));
    if (step.kind === "reasoning" || step.kind === "answer") {
      item.appendChild(element("pre", "", step.text));
    } else {
      item.appendChild(document.createTextNode(step.text));
    }
    if (step.hits && step.hits.length) {
      var hits = element("ol", "llm-hits");
      step.hits.forEach(function (hit) {
        var hitItem = element("li");
        hitItem.appendChild(link(hit.url, hit.title || hit.url));
        if (hit.snippet) {
          hitItem.appendChild(element("span", "check-details", hit.snippet));
        }
        hits.appendChild(hitItem);
      });
      item.appendChild(hits);
    }
    return item;
  }

  function renderResult(result) {
    var box = element("div", "check check-" + result.status);
    box.appendChild(element("strong", "", STATUS_TEXT[result.status] || "LLM: " + result.status));
    if (result.url) {
      var found = element("span", "check-details");
      found.appendChild(link(result.url, result.title || result.url));
      box.appendChild(found);
    }
    if (result.explanation) {
      box.appendChild(element("span", "check-details", result.explanation));
    }
    var log = element("details", "debug llm-log");
    log.appendChild(element("summary", "", "LLM log (" + result.steps.length + " steps)"));
    var steps = element("ol", "llm-steps");
    result.steps.forEach(function (step) {
      steps.appendChild(renderStep(step));
    });
    log.appendChild(steps);
    box.appendChild(log);
    return box;
  }

  function showFailure(container, message) {
    container.replaceChildren(element("div", "check check-error", message));
  }

  async function check(item, signal) {
    var container = item.querySelector(".llm-check");
    container.replaceChildren(element("div", "check", "LLM is searching the web…"));
    try {
      var response = await fetch(checkUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: item.dataset.reference,
        signal: signal
      });
      var data = await response.json();
      if (!response.ok) {
        showFailure(container, data.error || "The LLM check failed.");
        return;
      }
      container.replaceChildren(renderResult(data));
    } catch (error) {
      showFailure(container, signal.aborted ? "Stopped." : "The LLM check failed.");
    }
  }

  window.referenceCheck = window.referenceCheck || {};
  window.referenceCheck.llmCheck = check;
})();
