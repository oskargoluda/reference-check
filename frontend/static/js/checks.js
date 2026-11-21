(function () {
  "use strict";

  var list = document.querySelector("ol.references");
  var checkButton = document.getElementById("check-references");
  var llmButton = document.getElementById("check-references-llm");
  var stopButton = document.getElementById("stop-checks");
  var progress = document.querySelector(".check-progress");
  var llmCheckbox = document.getElementById("use-llm");
  var options = document.querySelectorAll("#check-options input");
  var api = window.referenceCheck;
  if (!list || !checkButton || !llmButton || !stopButton || !llmCheckbox || !api) {
    return;
  }

  var controller = null;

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

  async function run(label, checkOne) {
    controller = new AbortController();
    var signal = controller.signal;
    var items = list.querySelectorAll("li[data-reference]");
    setRunning(true);
    try {
      for (var i = 0; i < items.length && !signal.aborted; i += 1) {
        progress.textContent = label + ": reference " + (i + 1) + " of " + items.length + "…";
        await checkOne(items[i], signal);
      }
      progress.textContent = label + (signal.aborted ? ": stopped." : ": done.");
    } finally {
      controller = null;
      setRunning(false);
    }
  }

  async function checkWithFallback(item, signal) {
    var result = await api.verify(item, signal);
    if (result && result.needs_llm_check && llmCheckbox.checked && !signal.aborted) {
      await api.llmCheck(item, signal);
    }
  }

  checkButton.addEventListener("click", function () {
    run("Check references", checkWithFallback);
  });
  llmButton.addEventListener("click", function () {
    run("Check references LLM", api.llmCheck);
  });
  stopButton.addEventListener("click", function () {
    if (controller) {
      controller.abort();
    }
  });
})();
