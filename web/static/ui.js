/* Small behaviours of the forms. No inline scripts or handlers: the content security policy
   only allows code from files. */
(function () {
  "use strict";

  function setHidden(id, hidden) {
    var element = document.getElementById(id);
    if (element) { element.hidden = hidden; }
  }

  /* copy the first value of a column of inputs into all the others */
  function fillColumn(name) {
    var inputs = document.getElementsByName(name);
    for (var i = 1; i < inputs.length; i++) { inputs[i].value = inputs[0].value; }
  }

  document.addEventListener("click", function (event) {
    var fill = event.target.closest ? event.target.closest("[data-fill-column]") : null;
    if (fill) { fillColumn(fill.getAttribute("data-fill-column")); return; }
    var remove = event.target.closest ? event.target.closest("[data-remove-row]") : null;
    if (remove) {
      var row = remove.closest("tr");
      if (row) { row.remove(); }
    }
  });

  /* Focus the exact field rejected by server-side validation and show the
     translated message beside it. Mapped errors use a visually-hidden summary
     for assistive technology, avoiding a duplicate visible warning at the top. */
  function focusValidationError() {
    var summary = document.querySelector(".error-summary[data-error-target]");
    if (!summary) { return; }

    var form = document.querySelector("main form");
    if (!form) { summary.focus(); return; }

    var field = form.elements.namedItem(summary.getAttribute("data-error-target"));
    if (field && !field.tagName && typeof field.length === "number") {
      var index = Number(summary.getAttribute("data-error-index") || 0);
      field = field[index] || field[0];
    }
    if (!field || field.disabled || field.type === "hidden") {
      summary.focus();
      return;
    }

    field.setAttribute("aria-invalid", "true");
    field.classList.add("field-invalid");

    var messageId = "field-validation-message";
    var message = document.getElementById(messageId);
    if (!message) {
      message = document.createElement("span");
      message.id = messageId;
      message.className = "field-error";
      message.setAttribute("role", "alert");
      message.textContent = summary.textContent.trim();
      var container = field.parentElement;
      if (container) { container.appendChild(message); }
    }
    field.setAttribute("aria-describedby", messageId);

    if (field.scrollIntoView) {
      field.scrollIntoView({ behavior: "instant", block: "center" });
    }
    try { field.focus({ preventScroll: true }); }
    catch (error) { field.focus(); }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", focusValidationError);
  } else {
    focusValidationError();
  }

  document.addEventListener("change", function (event) {
    var target = event.target;
    if (!target.matches) { return; }
    if (target.matches("[data-toggle-manual-solar]")) {
      setHidden("automatic-solar", target.checked);
      setHidden("manual-solar", !target.checked);
    } else if (target.matches("[data-toggle-manual-equipment]")) {
      setHidden("manual-equipment", target.value !== "manual");
    }
  });
})();