// The buttons above the reference list. One run at a time, one reference at a time: the sources
// and the web search are rate limited, and the local LLM handles one conversation at once.
// "Stop" ends the run: the request in flight is abandoned and no further reference is started.
(function () {
  "use strict";

  var list = document.querySelector("ol.references");
  var checkButton = document.getElementById("check-references");
  var llmButton = document.getElementById("check-references-llm");
  var stopButton = document.getElementById("stop-checks");
  var progress = document.querySelector(".check-progress");
  var api = window.referenceCheck;
  if (!list || !checkButton || !llmButton || !stopButton || !api) {
    return;
  }

  var controller = null;

  function setRunning(running) {
    checkButton.disabled = running;
    llmButton.disabled = running;
    stopButton.disabled = !running;
  }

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

  // Sources first; the backend says when they settled too little and the LLM should search too.
  async function checkWithFallback(item, signal) {
    var result = await api.verify(item, signal);
    if (result && result.needs_llm_check && !signal.aborted) {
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
