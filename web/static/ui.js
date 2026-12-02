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