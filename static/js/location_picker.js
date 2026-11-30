/**
 * Reusable Leaflet location picker for senior registration & edit forms.
 * Binds to an element with [data-location-picker] containing lat/lng input IDs.
 */
(function () {
  'use strict';

  var DEFAULT_LAT = 10.3157;
  var DEFAULT_LNG = 123.8854;
  var DEFAULT_ZOOM = 13;

  var PH_BOUNDS = { latMin: 4.5, latMax: 21.5, lngMin: 116.0, lngMax: 127.0 };

  function isOutsidePhilippines(lat, lng) {
    return (
      lat < PH_BOUNDS.latMin ||
      lat > PH_BOUNDS.latMax ||
      lng < PH_BOUNDS.lngMin ||
      lng > PH_BOUNDS.lngMax
    );
  }

  function initPicker(container) {
    if (typeof window.L === 'undefined') return;

    var latInput = document.getElementById(container.dataset.latInput);
    var lngInput = document.getElementById(container.dataset.lngInput);
    var mapEl = container.querySelector('[data-picker-map]');
    var locateBtn = container.querySelector('[data-picker-locate]');
    var clearBtn = container.querySelector('[data-picker-clear]');
    var warnEl = container.querySelector('[data-picker-warning]');
    var statusEl = container.querySelector('[data-picker-status]');

    if (!latInput || !lngInput || !mapEl) return;

    var initLat = parseFloat(latInput.value);
    var initLng = parseFloat(lngInput.value);
    var hasInitial = !isNaN(initLat) && !isNaN(initLng);

    var map = window.L.map(mapEl, {
      center: hasInitial ? [initLat, initLng] : [DEFAULT_LAT, DEFAULT_LNG],
      zoom: hasInitial ? 16 : DEFAULT_ZOOM,
    });

    window.L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      referrerPolicy: 'strict-origin-when-cross-origin',
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);

    var marker = null;

    function updateWarning(lat, lng) {
      if (!warnEl) return;
      if (lat !== null && lng !== null && isOutsidePhilippines(lat, lng)) {
        warnEl.textContent = 'Note: These coordinates appear to be outside the Philippines (lat 4.5–21.5, lng 116–127).';
        warnEl.hidden = false;
      } else {
        warnEl.textContent = '';
        warnEl.hidden = true;
      }
    }

    function setCoords(lat, lng, panToPin) {
      var fixedLat = Number(lat).toFixed(6);
      var fixedLng = Number(lng).toFixed(6);
      latInput.value = fixedLat;
      lngInput.value = fixedLng;

      if (!marker) {
        marker = window.L.marker([lat, lng], { draggable: true }).addTo(map);
        marker.on('dragend', function () {
          var pos = marker.getLatLng();
          setCoords(pos.lat, pos.lng, false);
        });
      } else {
        marker.setLatLng([lat, lng]);
      }

      if (panToPin) {
        map.setView([lat, lng], Math.max(map.getZoom(), 16));
      }
      if (clearBtn) clearBtn.hidden = false;
      updateWarning(Number(fixedLat), Number(fixedLng));
      if (statusEl) {
        statusEl.textContent = 'Pinned at ' + fixedLat + ', ' + fixedLng;
      }
    }

    function clearCoords() {
      latInput.value = '';
      lngInput.value = '';
      if (marker) {
        map.removeLayer(marker);
        marker = null;
      }
      if (clearBtn) clearBtn.hidden = true;
      updateWarning(null, null);
      if (statusEl) {
        statusEl.textContent = 'Click anywhere on the map to set the home location (optional).';
      }
    }

    if (hasInitial) {
      setCoords(initLat, initLng, false);
    }

    map.on('click', function (e) {
      setCoords(e.latlng.lat, e.latlng.lng, false);
    });

    function syncFromInputs() {
      var lat = parseFloat(latInput.value);
      var lng = parseFloat(lngInput.value);
      if (!isNaN(lat) && !isNaN(lng) && lat >= -90 && lat <= 90 && lng >= -180 && lng <= 180) {
        setCoords(lat, lng, true);
      } else if (latInput.value.trim() === '' && lngInput.value.trim() === '') {
        clearCoords();
      }
    }

    latInput.addEventListener('change', syncFromInputs);
    lngInput.addEventListener('change', syncFromInputs);

    if (clearBtn) {
      clearBtn.addEventListener('click', clearCoords);
    }

    if (locateBtn) {
      if (!navigator.geolocation) {
        locateBtn.disabled = true;
        locateBtn.title = 'Geolocation is not supported by this browser.';
      } else {
        locateBtn.addEventListener('click', function () {
          locateBtn.disabled = true;
          if (statusEl) statusEl.textContent = 'Detecting your current location…';
          navigator.geolocation.getCurrentPosition(
            function (pos) {
              locateBtn.disabled = false;
              setCoords(pos.coords.latitude, pos.coords.longitude, true);
            },
            function (err) {
              locateBtn.disabled = false;
              var msg = 'Unable to get your current location.';
              if (err && err.code === 1) {
                msg = 'Location permission was denied. You can click the map to place a pin instead.';
              }
              if (statusEl) statusEl.textContent = msg;
            },
            { enableHighAccuracy: true, timeout: 10000 }
          );
        });
      }
    }

    // Handle maps initialized inside hidden wizard steps (e.g. senior_register Step 2).
    if (typeof window.ResizeObserver !== 'undefined') {
      var ro = new window.ResizeObserver(function () {
        if (mapEl.offsetWidth > 0 && mapEl.offsetHeight > 0) {
          map.invalidateSize();
        }
      });
      ro.observe(mapEl);
    }
  }

  document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('[data-location-picker]').forEach(initPicker);
  });
})();
