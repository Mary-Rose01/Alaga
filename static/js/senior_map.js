/**
 * ALAGA Interactive Senior Citizen Map (Leaflet + MarkerCluster)
 * Fetches minimal JSON from senior_map_data and renders accessible, XSS-safe pins.
 */
(function () {
  'use strict';

  var ALERT_META = {
    critical: { label: 'Critical', symbol: '!', pinClass: 'alaga-pin-critical', badgeClass: 'alaga-badge-critical' },
    warning:  { label: 'Warning',  symbol: '\u25B2', pinClass: 'alaga-pin-warning',  badgeClass: 'alaga-badge-warning' },
    normal:   { label: 'Normal',   symbol: '\u2713', pinClass: 'alaga-pin-normal',   badgeClass: 'alaga-badge-normal' },
    none:     { label: 'No visit yet', symbol: '\u2013', pinClass: 'alaga-pin-none', badgeClass: 'alaga-badge-none' },
  };

  function getAlertMeta(level) {
    return ALERT_META[level] || ALERT_META.none;
  }

  function buildPinIcon(alertLevel, seniorName) {
    var meta = getAlertMeta(alertLevel);
    var wrap = document.createElement('div');
    wrap.className = 'alaga-pin ' + meta.pinClass;
    wrap.setAttribute('aria-label', seniorName + ' (' + meta.label + ')');
    var sym = document.createElement('span');
    sym.textContent = meta.symbol;
    wrap.appendChild(sym);

    return window.L.divIcon({
      className: 'alaga-pin-wrap',
      html: wrap,
      iconSize: [28, 28],
      iconAnchor: [14, 14],
      popupAnchor: [0, -14],
    });
  }

  function buildPopupContent(senior) {
    var meta = getAlertMeta(senior.alert_level);

    var container = document.createElement('div');
    container.className = 'alaga-popup';

    var nameEl = document.createElement('div');
    nameEl.className = 'alaga-popup-name';
    nameEl.textContent = senior.name || 'Unnamed Senior';
    container.appendChild(nameEl);

    var badgeEl = document.createElement('div');
    badgeEl.className = 'alaga-popup-badge ' + meta.badgeClass;
    badgeEl.textContent = meta.symbol + ' ' + meta.label;
    container.appendChild(badgeEl);

    var metaWrap = document.createElement('div');
    metaWrap.className = 'alaga-popup-meta';

    var brgyRow = document.createElement('div');
    brgyRow.textContent = 'Barangay: ' + (senior.barangay || 'Not specified');
    metaWrap.appendChild(brgyRow);

    var visitRow = document.createElement('div');
    visitRow.textContent = 'Last visit: ' + (senior.last_visit || 'No visit recorded');
    metaWrap.appendChild(visitRow);

    container.appendChild(metaWrap);

    if (senior.url) {
      var link = document.createElement('a');
      link.className = 'alaga-popup-link';
      link.setAttribute('href', senior.url);
      link.textContent = 'View profile';
      container.appendChild(link);
    }

    return container;
  }

  function initSeniorMap() {
    var root = document.getElementById('seniorMapApp');
    if (!root || typeof window.L === 'undefined') return;

    var endpoint = root.dataset.endpoint;
    var defaultLat = parseFloat(root.dataset.defaultLat) || 10.3157;
    var defaultLng = parseFloat(root.dataset.defaultLng) || 123.8854;
    var defaultZoom = parseInt(root.dataset.defaultZoom, 10) || 13;

    var summaryEl = document.getElementById('mapSummary');
    var missingBtn = document.getElementById('missingLocBtn');
    var missingBtnCount = document.getElementById('missingLocBtnCount');
    var truncatedNotice = document.getElementById('mapTruncatedNotice');
    var errorNotice = document.getElementById('mapErrorNotice');
    var errorText = document.getElementById('mapErrorText');
    var retryBtn = document.getElementById('mapRetryBtn');
    var loadingEl = document.getElementById('mapLoading');
    var emptyEl = document.getElementById('mapEmptyState');
    var emptyText = document.getElementById('mapEmptyText');
    var emptyResetBtn = document.getElementById('emptyResetBtn');

    var filterPanel = document.getElementById('mapFilterPanel');
    var filterToggleBtn = document.getElementById('filterToggleBtn');
    var filterForm = document.getElementById('mapFilterForm');
    var searchInput = document.getElementById('filterSearch');
    var resetBtn = document.getElementById('resetFiltersBtn');

    var missingDialog = document.getElementById('missingLocDialog');
    var missingList = document.getElementById('missingLocList');
    var missingCapNote = document.getElementById('missingLocCapNote');
    var closeMissingBtn = document.getElementById('closeMissingDialogBtn');
    var doneMissingBtn = document.getElementById('doneMissingDialogBtn');

    // Initialize Leaflet map
    var map = window.L.map('seniorMap', {
      center: [defaultLat, defaultLng],
      zoom: defaultZoom,
    });

    window.L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      referrerPolicy: 'strict-origin-when-cross-origin',
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);

    var clusterGroup = typeof window.L.markerClusterGroup === 'function'
      ? window.L.markerClusterGroup({
          spiderfyOnMaxZoom: true,
          showCoverageOnHover: false,
          zoomToBoundsOnClick: true,
        })
      : window.L.layerGroup();

    map.addLayer(clusterGroup);

    var activeController = null;
    var debounceTimer = null;
    var latestMissingSeniors = [];
    var latestMissingCount = 0;

    function buildQueryString() {
      var params = new URLSearchParams();
      if (!filterForm) return '';

      var qVal = searchInput ? searchInput.value.trim() : '';
      if (qVal) params.set('q', qVal);

      var alertChecks = filterForm.querySelectorAll('input[name="alert_level"]:checked');
      alertChecks.forEach(function (cb) {
        params.append('alert_level', cb.value);
      });

      var barangayEl = document.getElementById('filterBarangay');
      if (barangayEl && barangayEl.value) params.set('barangay', barangayEl.value);

      var condEl = document.getElementById('filterCondition');
      if (condEl && condEl.value) params.set('condition', condEl.value);

      var workerEl = document.getElementById('filterWorker');
      if (workerEl && workerEl.value) params.set('assigned_worker', workerEl.value);

      var inactiveEl = document.getElementById('filterIncludeInactive');
      if (inactiveEl && inactiveEl.checked) params.set('include_inactive', '1');

      return params.toString();
    }

    function renderMissingModal() {
      if (!missingList) return;
      missingList.textContent = '';

      if (!latestMissingSeniors.length) {
        var emptyItem = document.createElement('li');
        emptyItem.className = 'missing-loc-item';
        emptyItem.textContent = 'All matching seniors have coordinates recorded.';
        missingList.appendChild(emptyItem);
      } else {
        latestMissingSeniors.forEach(function (item) {
          var li = document.createElement('li');
          li.className = 'missing-loc-item';

          var nameSpan = document.createElement('span');
          nameSpan.className = 'missing-loc-name';
          nameSpan.textContent = item.name;
          li.appendChild(nameSpan);

          var editLink = document.createElement('a');
          editLink.className = 'btn secondary btn-sm';
          editLink.setAttribute('href', item.edit_url);
          editLink.textContent = 'Set location';
          li.appendChild(editLink);

          missingList.appendChild(li);
        });
      }

      if (missingCapNote) {
        if (latestMissingCount > latestMissingSeniors.length) {
          missingCapNote.textContent =
            'Showing the first ' + latestMissingSeniors.length + ' of ' + latestMissingCount + ' seniors without coordinates.';
          missingCapNote.hidden = false;
        } else {
          missingCapNote.hidden = true;
        }
      }
    }

    function renderPins(data) {
      clusterGroup.clearLayers();

      var seniors = Array.isArray(data.seniors) ? data.seniors : [];
      var count = typeof data.count === 'number' ? data.count : seniors.length;
      var missingCount = typeof data.missing_location_count === 'number' ? data.missing_location_count : 0;

      latestMissingCount = missingCount;
      latestMissingSeniors = Array.isArray(data.missing_location_seniors) ? data.missing_location_seniors : [];

      if (summaryEl) {
        var seniorWord = count === 1 ? 'senior' : 'seniors';
        summaryEl.textContent =
          'Showing ' + count + ' ' + seniorWord + ' on map. ' +
          missingCount + ' have no location recorded.';
      }

      if (missingBtn && missingBtnCount) {
        missingBtnCount.textContent = String(missingCount);
        missingBtn.hidden = missingCount === 0;
      }

      if (truncatedNotice) {
        truncatedNotice.hidden = !data.truncated;
      }

      var bounds = [];
      seniors.forEach(function (senior) {
        if (typeof senior.lat !== 'number' || typeof senior.lng !== 'number') return;
        var marker = window.L.marker([senior.lat, senior.lng], {
          icon: buildPinIcon(senior.alert_level, senior.name || 'Senior'),
          title: senior.name || 'Senior',
        });
        marker.bindPopup(buildPopupContent(senior), { maxWidth: 260 });
        clusterGroup.addLayer(marker);
        bounds.push([senior.lat, senior.lng]);
      });

      if (bounds.length > 0) {
        if (emptyEl) emptyEl.hidden = true;
        map.fitBounds(bounds, { padding: [36, 36], maxZoom: 16 });
      } else {
        map.setView([defaultLat, defaultLng], defaultZoom);
        if (emptyEl) {
          if (emptyText) {
            emptyText.textContent = missingCount > 0
              ? missingCount + ' matching seniors have no location recorded yet.'
              : 'No seniors match the current filters.';
          }
          emptyEl.hidden = false;
        }
      }
    }

    function fetchMapData() {
      if (activeController) {
        activeController.abort();
      }
      activeController = typeof window.AbortController !== 'undefined' ? new window.AbortController() : null;

      if (loadingEl) loadingEl.hidden = false;
      if (errorNotice) errorNotice.hidden = true;

      var qs = buildQueryString();
      var url = qs ? endpoint + '?' + qs : endpoint;

      var fetchOpts = {
        method: 'GET',
        credentials: 'same-origin',
        headers: { 'Accept': 'application/json' },
      };
      if (activeController) fetchOpts.signal = activeController.signal;

      window.fetch(url, fetchOpts)
        .then(function (res) {
          if (!res.ok) {
            throw new Error('Request failed with status ' + res.status);
          }
          return res.json();
        })
        .then(function (data) {
          if (loadingEl) loadingEl.hidden = true;
          renderPins(data);
        })
        .catch(function (err) {
          if (err && err.name === 'AbortError') return;
          if (loadingEl) loadingEl.hidden = true;
          if (errorText) {
            errorText.textContent = 'Unable to load senior locations. Please check your connection and try again.';
          }
          if (errorNotice) errorNotice.hidden = false;
        });
    }

    function resetFilters() {
      if (filterForm) filterForm.reset();
      fetchMapData();
    }

    // Filter listeners
    if (filterForm) {
      filterForm.addEventListener('change', function (e) {
        if (e.target === searchInput) return;
        fetchMapData();
      });
    }

    if (searchInput) {
      searchInput.addEventListener('input', function () {
        if (debounceTimer) window.clearTimeout(debounceTimer);
        debounceTimer = window.setTimeout(fetchMapData, 300);
      });
    }

    if (resetBtn) resetBtn.addEventListener('click', resetFilters);
    if (emptyResetBtn) emptyResetBtn.addEventListener('click', resetFilters);
    if (retryBtn) retryBtn.addEventListener('click', fetchMapData);

    // Mobile filter drawer toggle
    if (filterToggleBtn && filterPanel) {
      filterToggleBtn.addEventListener('click', function () {
        var isOpen = filterPanel.classList.toggle('is-open');
        filterToggleBtn.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
        window.setTimeout(function () { map.invalidateSize(); }, 100);
      });
    }

    // Missing location modal
    if (missingBtn && missingDialog) {
      missingBtn.addEventListener('click', function () {
        renderMissingModal();
        if (typeof missingDialog.showModal === 'function') {
          missingDialog.showModal();
        } else {
          missingDialog.setAttribute('open', 'open');
        }
      });

      function closeModal() {
        if (typeof missingDialog.close === 'function') {
          missingDialog.close();
        } else {
          missingDialog.removeAttribute('open');
        }
      }

      if (closeMissingBtn) closeMissingBtn.addEventListener('click', closeModal);
      if (doneMissingBtn) doneMissingBtn.addEventListener('click', closeModal);
      missingDialog.addEventListener('click', function (e) {
        if (e.target === missingDialog) closeModal();
      });
    }

    // Initial load
    fetchMapData();
  }

  document.addEventListener('DOMContentLoaded', initSeniorMap);
})();
