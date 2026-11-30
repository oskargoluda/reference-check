(function () {
  "use strict";

  var list = document.querySelector("ol.references[data-llm-check-url]");
  var ui = window.referenceCheck?.ui;
  if (!list || !ui) {
    return;
  }
  var checkUrl = list.dataset.llmCheckUrl;
  var element = ui.element;
  var ROW_NAME = "Web search (LLM)";

  var STATUS_HEADING = {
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

  function renderStep(step) {
    var item = element("li", "llm-step llm-step-" + step.kind);
    item.appendChild(element("strong", "", (STEP_LABEL[step.kind] || step.kind) + ": "));
    if (step.kind === "reasoning" || step.kind === "answer") {
      item.appendChild(element("pre", "", step.text));
    } else {
      item.appendChild(document.createTextNode(step.text));
    }
    if (step.hits?.length) {
      var hits = element("ol", "llm-hits");
      step.hits.forEach(function (hit) {
        var hitItem = element("li");
        hitItem.appendChild(ui.externalLink(hit.url, hit.title || hit.url));
        if (hit.snippet) {
          hitItem.appendChild(element("span", "check-details", hit.snippet));
        }
        hits.appendChild(hitItem);
      });
      item.appendChild(hits);
    }
    return item;
  }

  function renderLog(steps) {
    var log = element("details", "debug llm-log");
    log.appendChild(element("summary", "", "LLM log (" + steps.length + " steps)"));
    var stepList = element("ol", "llm-steps");
    steps.forEach(function (step) {
      stepList.appendChild(renderStep(step));
    });
    log.appendChild(stepList);
    return log;
  }

  function renderResult(result) {
    var found = result.status === "found" && result.url
      ? ui.externalLink(result.url, result.title || result.url)
      : null;
    var row = ui.sourceRow(ROW_NAME, result.status, found, result.explanation);
    row.classList.add("normal-only");

    var debug = [];
    if (result.url) {
      var link = element("span", "check-details");
      link.appendChild(ui.externalLink(result.url, result.title || result.url));
      debug.push(link);
    }
    if (result.explanation) {
      debug.push(element("span", "check-details", result.explanation));
    }
    debug.push(renderLog(result.steps));

    var fragment = document.createDocumentFragment();
    fragment.appendChild(row);
    fragment.appendChild(ui.debugBox(result.status, STATUS_HEADING[result.status] || "LLM: " + result.status, debug));
    return fragment;
  }

  function showFailure(container, message) {
    container.replaceChildren(ui.sourceRow(ROW_NAME, "error", document.createTextNode(message)));
  }

  async function check(item, signal) {
    var container = item.querySelector(".llm-check");
    container.replaceChildren(ui.pendingRow(ROW_NAME, "searching the web…"));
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
        return null;
      }
      container.replaceChildren(renderResult(data));
      return data;
    } catch (error) {
      showFailure(container, signal.aborted ? "Stopped." : "The LLM check failed.");
      return null;
    }
  }

  window.referenceCheck.llmCheck = check;
})();
