/* Place search and map picker for the location fields. Text is always set with textContent. */
(function () {
  "use strict";

  var latInput = document.querySelector('input[name="latitude"]');
  var lonInput = document.querySelector('input[name="longitude"]');
  var mapBox = document.getElementById("place-map");
  var picker = document.querySelector(".place-picker");
  var status = document.getElementById("place-status");
  if (!latInput || !lonInput || !mapBox || !picker) { return; }

  var map = null;
  var marker = null;

  function say(message) { if (status) { status.textContent = message || ""; } }

  function toNumber(text) {
    var value = parseFloat(String(text).replace(",", "."));
    return isFinite(value) ? value : null;
  }

  function validPoint(lat, lon) {
    return lat !== null && lon !== null && Math.abs(lat) <= 90 && Math.abs(lon) <= 180;
  }

  function setFields(lat, lon) {
    latInput.value = lat.toFixed(5);
    lonInput.value = lon.toFixed(5);
  }

  function showPoint(lat, lon, zoom) {
    if (!map) { return; }
    var point = L.latLng(lat, lon);
    if (marker) { marker.setLatLng(point); } else { marker = L.marker(point).addTo(map); }
    map.setView(point, zoom);
  }

  function initMap() {
    if (typeof L === "undefined") {
      mapBox.classList.add("place-map-off");
      say(picker.getAttribute("data-map-unavailable"));
      return;
    }
    map = L.map(mapBox, { worldCopyJump: true }).setView([20, 0], 2);
    var layer = L.tileLayer(mapBox.getAttribute("data-tile-url"), {
      maxZoom: 19,
      attribution: mapBox.getAttribute("data-attribution"),
      referrerPolicy: "strict-origin-when-cross-origin"
    }).addTo(map);
    var failed = false;
    layer.on("tileerror", function () {
      if (!failed) { failed = true; say(picker.getAttribute("data-map-unavailable")); }
    });
    map.on("click", function (event) {
      var point = event.latlng.wrap();
      setFields(point.lat, point.lng);
      showPoint(point.lat, point.lng, Math.max(map.getZoom(), 6));
    });
    var lat = toNumber(latInput.value);
    var lon = toNumber(lonInput.value);
    if (validPoint(lat, lon)) { showPoint(lat, lon, 9); }
  }

  function followInputs() {
    var lat = toNumber(latInput.value);
    var lon = toNumber(lonInput.value);
    if (validPoint(lat, lon)) { showPoint(lat, lon, Math.max(map ? map.getZoom() : 2, 9)); }
  }
  latInput.addEventListener("change", followInputs);
  lonInput.addEventListener("change", followInputs);

  /* a result of the place search was chosen (the list is replaced by the search itself) */
  document.addEventListener("click", function (event) {
    var option = event.target.closest ? event.target.closest(".place-option") : null;
    if (!option) { return; }
    var lat = toNumber(option.getAttribute("data-lat"));
    var lon = toNumber(option.getAttribute("data-lon"));
    if (!validPoint(lat, lon)) { return; }
    setFields(lat, lon);
    showPoint(lat, lon, 11);
    say("");
  });

  /* Enter in the search field searches for the place and does not submit the sizing form */
  var queryInput = document.getElementById("place-query");
  if (queryInput) {
    queryInput.addEventListener("keydown", function (event) {
      if (event.key === "Enter") {
        event.preventDefault();
        var button = document.getElementById("place-search-button");
        if (button) { button.click(); }
      }
    });
  }

  var locate = document.getElementById("place-locate");
  if (locate) {
    locate.addEventListener("click", function () {
      if (!navigator.geolocation) { say(picker.getAttribute("data-locate-failed")); return; }
      navigator.geolocation.getCurrentPosition(function (position) {
        setFields(position.coords.latitude, position.coords.longitude);
        showPoint(position.coords.latitude, position.coords.longitude, 11);
        say("");
      }, function () { say(picker.getAttribute("data-locate-failed")); });
    });
  }

  initMap();
})();