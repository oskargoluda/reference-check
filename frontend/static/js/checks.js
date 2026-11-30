(function () {
  "use strict";

  var list = document.querySelector("ol.references");
  var report = document.getElementById("report");
  var checkButton = document.getElementById("check-references");
  var llmButton = document.getElementById("check-references-llm");
  var stopButton = document.getElementById("stop-checks");
  var llmCheckbox = document.getElementById("use-llm");
  var options = document.querySelectorAll("#check-options input");
  var api = window.referenceCheck;
  if (!list || !report || !checkButton || !llmButton || !stopButton || !llmCheckbox || !api?.ui) {
    return;
  }

  var OUTCOMES = ["found", "not-found", "uncertain"];
  var OUTCOME_MARK = { found: "✓", "not-found": "✕", uncertain: "?" };
  var TIMER_INTERVAL_MS = 1000;

  var timeLabel = report.querySelector(".report-time");
  var controller = null;
  var tally = null;
  var total = 0;

  function refreshButtons(running) {
    checkButton.disabled = running;
    llmButton.disabled = running || !llmCheckbox.checked;
    stopButton.disabled = !running;
  }

  function setRunning(running) {
    refreshButtons(running);
    options.forEach(function (box) {
      if (!box.hasAttribute("data-locked")) {
        box.disabled = running;
      }
    });
  }

  options.forEach(function (box) {
    if (box.disabled) {
      box.setAttribute("data-locked", "");
    }
  });
  llmCheckbox.addEventListener("change", function () {
    refreshButtons(false);
  });
  refreshButtons(false);

  function formatDuration(milliseconds) {
    var seconds = Math.floor(milliseconds / 1000);
    return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
  }

  function renderReport() {
    report.querySelector('[data-count="checked"]').textContent = tally.checked;
    OUTCOMES.forEach(function (outcome) {
      report.querySelector('[data-count="' + outcome + '"]').textContent = tally[outcome];
      var share = total ? (tally[outcome] / total) * 100 : 0;
      report.querySelector(".bar-" + outcome).style.width = share + "%";
    });
  }

  function resetReport(itemCount) {
    total = itemCount;
    tally = { checked: 0, found: 0, "not-found": 0, uncertain: 0 };
    renderReport();
  }

  function setItemState(item, state) {
    var marker = item.querySelector(".ref-status");
    if (!state) {
      delete item.dataset.state;
      marker.textContent = marker.dataset.label;
      return;
    }
    item.dataset.state = state;
    if (state === "checking") {
      marker.replaceChildren(api.ui.element("span", "spinner"));
    } else {
      marker.textContent = OUTCOME_MARK[state];
    }
  }

  function resetItem(item) {
    setItemState(item, null);
    item.querySelector(".verification").replaceChildren();
    item.querySelector(".llm-check").replaceChildren();
  }

  function classify(outcome) {
    var statuses = [];
    if (outcome.verification) {
      outcome.verification.checks.forEach(function (check) {
        statuses.push(check.status);
      });
    }
    if (outcome.llm) {
      statuses.push(outcome.llm.status);
    }
    if (statuses.includes("found")) {
      return "found";
    }
    if (statuses.includes("not_found")) {
      return "not-found";
    }
    return "uncertain";
  }

  async function run(checkOne) {
    controller = new AbortController();
    var signal = controller.signal;
    var items = list.querySelectorAll("li[data-reference]");
    var startedAt = Date.now();

    function showElapsed() {
      timeLabel.textContent = formatDuration(Date.now() - startedAt);
    }

    items.forEach(resetItem);
    resetReport(items.length);
    report.dataset.state = "running";
    showElapsed();
    var timer = setInterval(showElapsed, TIMER_INTERVAL_MS);
    setRunning(true);
    try {
      for (var i = 0; i < items.length && !signal.aborted; i += 1) {
        setItemState(items[i], "checking");
        var outcome = await checkOne(items[i], signal);
        if (signal.aborted) {
          resetItem(items[i]);
          break;
        }
        var state = classify(outcome);
        setItemState(items[i], state);
        tally.checked += 1;
        tally[state] += 1;
        renderReport();
      }
      var elapsed = formatDuration(Date.now() - startedAt);
      timeLabel.textContent = (signal.aborted ? "Stopped after " : "Done in ") + elapsed;
    } finally {
      clearInterval(timer);
      report.dataset.state = signal.aborted ? "stopped" : "done";
      controller = null;
      setRunning(false);
    }
  }

  async function checkWithFallback(item, signal) {
    var verification = await api.verify(item, signal);
    var llm = null;
    if (verification?.needs_llm_check && llmCheckbox.checked && !signal.aborted) {
      llm = await api.llmCheck(item, signal);
    }
    return { verification: verification, llm: llm };
  }

  async function checkWithLlmOnly(item, signal) {
    return { verification: null, llm: await api.llmCheck(item, signal) };
  }

  checkButton.addEventListener("click", function () {
    run(checkWithFallback);
  });
  llmButton.addEventListener("click", function () {
    run(checkWithLlmOnly);
  });
  stopButton.addEventListener("click", function () {
    if (controller) {
      controller.abort();
    }
  });
})();
