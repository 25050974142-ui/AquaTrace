(() => {
  const reviewLabels = {
    menunggu_telaah: "Menunggu validasi internal",
    tervalidasi_internal: "Tervalidasi internal",
    perlu_pemeriksaan_ulang: "Perlu pemeriksaan ulang",
    tidak_perlu_telaah: "Tidak memerlukan telaah internal"
  };
  const qualityLabels = {
    BERSIH: "Bersih",
    WASPADA: "Waspada",
    TIDAK_LAYAK: "Tidak layak",
    belum_diklasifikasikan: "Belum diklasifikasikan"
  };
  const sampleStatusLabels = {
    menunggu: "Menunggu pemeriksaan",
    diproses: "Sedang diperiksa",
    selesai: "Pemeriksaan selesai"
  };

  function node(tag, className, text) {
    const item = document.createElement(tag);
    if (className) item.className = className;
    if (text !== undefined && text !== null) item.textContent = String(text);
    return item;
  }

  function formatDate(value) {
    if (!value) return "Tidak tersedia";
    const date = new Date(value);
    return Number.isNaN(date.getTime())
      ? String(value)
      : new Intl.DateTimeFormat("id-ID", {
        dateStyle: "medium",
        timeStyle: "short"
      }).format(date);
  }

  function title(value) {
    return String(value || "")
      .replaceAll("_", " ")
      .replace(/\b\w/g, (letter) => letter.toUpperCase());
  }

  function safeCoordinates(source) {
    if (source.lat === null || source.lng === null || source.lat === "" || source.lng === "") {
      return false;
    }
    const lat = Number(source.lat);
    const lng = Number(source.lng);
    return Number.isFinite(lat) && Number.isFinite(lng)
      && lat >= -90 && lat <= 90 && lng >= -180 && lng <= 180;
  }

  function distanceKm(first, second) {
    const radians = (value) => value * Math.PI / 180;
    const latDelta = radians(second.lat - first.lat);
    const lngDelta = radians(second.lng - first.lng);
    const value = Math.sin(latDelta / 2) ** 2
      + Math.cos(radians(first.lat)) * Math.cos(radians(second.lat))
      * Math.sin(lngDelta / 2) ** 2;
    return 6371 * 2 * Math.atan2(Math.sqrt(value), Math.sqrt(1 - value));
  }

  function setupSourceMap() {
    const mapElement = document.querySelector("[data-citizen-source-map]");
    if (!mapElement) return;
    const status = document.querySelector("[data-map-load-status]");
    const sourceDetail = document.querySelector("[data-source-map-detail]");
    const sourceDetailContent = document.querySelector("[data-source-map-detail-content]");
    const mapView = document.querySelector("[data-source-map-map-view]");
    const listView = document.querySelector("[data-source-map-list-view]");
    const locationStatus = document.querySelector("[data-map-location-status]");
    const cards = [...document.querySelectorAll("[data-map-source-card]")];
    let sources = [];
    try {
      sources = JSON.parse(document.querySelector("[data-citizen-source-data]")?.textContent || "[]");
    } catch (_error) {
      status.textContent = "Data sumber tidak dapat dibaca. Muat ulang halaman.";
      mapElement.setAttribute("aria-busy", "false");
      return;
    }

    const coords = sources.filter(safeCoordinates);
    if (!window.L) {
      status.textContent = "Pustaka peta tidak tersedia. Coba muat ulang halaman.";
      mapElement.setAttribute("aria-busy", "false");
      return;
    }

    const map = window.L.map(mapElement, { scrollWheelZoom: false });
    const markers = new Map();
    let userPosition = null;
    let userMarker = null;
    let selectedSource = null;
    const sortCardsByDistance = () => {
      if (!userPosition || !listView) return;
      const sortedCards = cards.map((card, index) => {
        const source = sources.find((item) => item.id === Number(card.dataset.sourceId));
        const distance = source && safeCoordinates(source)
          ? distanceKm(userPosition, { lat: Number(source.lat), lng: Number(source.lng) })
          : Number.POSITIVE_INFINITY;
        return { card, distance, index };
      }).sort((first, second) => first.distance - second.distance || first.index - second.index);
      sortedCards.forEach(({ card }) => listView.append(card));
    };
    const fitMarkers = () => {
      if (coords.length === 1) {
        const source = coords[0];
        map.setView([Number(source.lat), Number(source.lng)], 14);
      } else if (coords.length > 1) {
        map.fitBounds(window.L.latLngBounds(coords.map((source) => [
          Number(source.lat), Number(source.lng)
        ])).pad(0.12));
      } else {
        map.setView([0, 0], 2);
      }
    };

    const infoRow = (container, label, value) => {
      const paragraph = node("p");
      const strong = node("strong", "", `${label}: `);
      paragraph.append(strong, document.createTextNode(value || "Tidak tersedia"));
      container.append(paragraph);
    };

    const selectSource = (source, openPopup) => {
      selectedSource = source;
      sourceDetailContent.replaceChildren();
      sourceDetail.hidden = false;
      sourceDetailContent.append(node("h2", "", source.name));
      infoRow(sourceDetailContent, "Jenis sumber", title(source.type));
      infoRow(sourceDetailContent, "Wilayah", source.region || "Belum tersedia");
      infoRow(sourceDetailContent, "Status verifikasi", title(source.verification_status));
      infoRow(
        sourceDetailContent,
        "Status kualitas air",
        source.has_result
          ? qualityLabels[source.quality_status] || title(source.quality_status)
          : "Belum pernah diperiksa"
      );
      if (source.has_result) {
        infoRow(
          sourceDetailContent,
          "Status hasil",
          reviewLabels[source.review_status] || title(source.review_status)
        );
        infoRow(sourceDetailContent, "Pemeriksaan terakhir", formatDate(source.latest_test_at));
      }
      if (safeCoordinates(source)) {
        infoRow(sourceDetailContent, "Koordinat", `${source.lat}, ${source.lng}`);
        if (userPosition) {
          const km = distanceKm(userPosition, {
            lat: Number(source.lat),
            lng: Number(source.lng)
          });
          infoRow(
            sourceDetailContent,
            "Jarak garis lurus",
            km < 1 ? `${Math.round(km * 1000)} m` : `${km.toFixed(1)} km`
          );
        }
      } else {
        infoRow(sourceDetailContent, "Koordinat", "Belum tersedia");
      }
      const actions = node("div", "actions");
      const sourceLink = node("a", "button button-outline", "Detail sumber");
      sourceLink.href = source.source_url;
      actions.append(sourceLink);
      const sampleLink = node("a", "button button-core", "Ajukan sampel");
      sampleLink.href = source.sample_url;
      actions.append(sampleLink);
      if (source.result_url) {
        const resultLink = node("a", "button button-outline", "Detail hasil");
        resultLink.href = source.result_url;
        actions.append(resultLink);
      }
      if (safeCoordinates(source)) {
        const osm = node("a", "text-link", "Buka peta OpenStreetMap");
        osm.href = `https://www.openstreetmap.org/?mlat=${encodeURIComponent(source.lat)}&mlon=${encodeURIComponent(source.lng)}#map=16/${encodeURIComponent(source.lat)}/${encodeURIComponent(source.lng)}`;
        osm.target = "_blank";
        osm.rel = "noopener noreferrer";
        actions.append(osm);
        if (userPosition) {
          const directions = node("a", "text-link", "Petunjuk arah");
          const route = `${userPosition.lat},${userPosition.lng};${source.lat},${source.lng}`;
          directions.href = `https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route=${encodeURIComponent(route)}`;
          directions.target = "_blank";
          directions.rel = "noopener noreferrer";
          actions.append(directions);
        }
      }
      sourceDetailContent.append(actions);
      if (openPopup && markers.has(source.id)) {
        const marker = markers.get(source.id);
        map.setView(marker.getLatLng(), Math.max(map.getZoom(), 13));
        marker.openPopup();
      }
      cards.forEach((card) => {
        card.classList.toggle("is-selected", Number(card.dataset.sourceId) === source.id);
      });
    };

    coords.forEach((source) => {
      const marker = window.L.marker([Number(source.lat), Number(source.lng)], {
        title: source.name,
        alt: `Sumber air ${source.name}`
      }).addTo(map);
      const popup = node("div", "map-popup");
      popup.append(node("strong", "", source.name));
      popup.append(node("p", "", `${title(source.type)} · ${source.region || "Wilayah belum tersedia"}`));
      popup.append(node("p", "", `Verifikasi: ${title(source.verification_status)}`));
      const qualityLabel = source.has_result
        ? qualityLabels[source.quality_status] || title(source.quality_status)
        : "Belum diuji";
      const qualityClass = source.quality_status === "BERSIH"
        ? "status-clean"
        : source.quality_status === "WASPADA"
          ? "status-warning"
          : source.quality_status === "TIDAK_LAYAK"
            ? "status-critical"
            : "status-neutral";
      popup.append(node("span", `status-badge ${qualityClass}`, qualityLabel));
      popup.append(node("p", "", `Koordinat: ${Number(source.lat).toFixed(5)}, ${Number(source.lng).toFixed(5)}`));
      const selectButton = node("button", "button button-outline", "Lihat detail");
      selectButton.type = "button";
      selectButton.addEventListener("click", () => selectSource(source, false));
      popup.append(selectButton);
      const historyLink = node("a", "button button-secondary btn-sm", "Riwayat sumber");
      historyLink.href = source.source_url;
      popup.append(historyLink);
      if (source.result_url) {
        const resultLink = node("a", "button button-core btn-sm", "Detail hasil");
        resultLink.href = source.result_url;
        popup.append(resultLink);
      }
      marker.bindPopup(popup);
      marker.on("click", () => selectSource(source, false));
      markers.set(source.id, marker);
    });
    fitMarkers();
    status.textContent = coords.length
      ? `${coords.length} sumber ditampilkan pada peta geografis.`
      : "Belum ada koordinat sumber yang tersedia untuk marker.";
    window.aquaTraceMapBaseLayer?.(map, (messageText) => {
      status.textContent = `${coords.length} sumber ditampilkan. ${messageText}`;
    });
    mapElement.setAttribute("aria-busy", "false");

    const toggleView = (view) => {
      const isMap = view === "map";
      mapView.hidden = !isMap;
      listView.hidden = isMap;
      document.querySelectorAll("[data-source-view]").forEach((button) => {
        const active = button.dataset.sourceView === view;
        button.classList.toggle("is-active", active);
        button.setAttribute("aria-pressed", String(active));
      });
      if (isMap) {
        window.setTimeout(() => {
          map.invalidateSize();
          fitMarkers();
        }, 50);
      }
    };
    document.querySelectorAll("[data-source-view]").forEach((button) => {
      button.addEventListener("click", () => toggleView(button.dataset.sourceView));
    });
    cards.forEach((card) => {
      const showButton = card.querySelector("[data-show-source-on-map]");
      if (!showButton) return;
      showButton.addEventListener("click", () => {
        const source = sources.find((item) => item.id === Number(card.dataset.sourceId));
        if (!source) return;
        toggleView("map");
        selectSource(source, true);
      });
    });

    document.querySelector("[data-map-geolocation]")?.addEventListener("click", () => {
      if (!navigator.geolocation) {
        locationStatus.textContent = "Browser ini tidak menyediakan geolokasi.";
        return;
      }
      locationStatus.textContent = "Meminta izin lokasi…";
      navigator.geolocation.getCurrentPosition(
        (position) => {
          userPosition = {
            lat: position.coords.latitude,
            lng: position.coords.longitude
          };
          if (!Number.isFinite(userPosition.lat) || !Number.isFinite(userPosition.lng)) {
            locationStatus.textContent = "Koordinat lokasi tidak valid.";
            return;
          }
          if (userMarker) map.removeLayer(userMarker);
          userMarker = window.L.circleMarker(
            [userPosition.lat, userPosition.lng],
            { radius: 8, color: "#0b3b60", fillColor: "#0e7490", fillOpacity: 0.9 }
          ).addTo(map);
          userMarker.bindTooltip("Lokasi Anda");
          locationStatus.textContent = "Lokasi Anda ditampilkan. Jarak lurus, bukan jarak perjalanan.";
          cards.forEach((card) => {
            const source = sources.find((item) => item.id === Number(card.dataset.sourceId));
            const distanceNode = card.querySelector("[data-source-distance]");
            if (!distanceNode) return;
            if (!source || !safeCoordinates(source)) {
              distanceNode.textContent = "Jarak tidak tersedia · koordinat belum tercatat";
              return;
            }
            const km = distanceKm(userPosition, {
              lat: Number(source.lat),
              lng: Number(source.lng)
            });
            card.dataset.distanceKm = String(km);
            distanceNode.textContent = `Jarak garis lurus: ${km.toFixed(1)} km`;
          });
          sortCardsByDistance();
          locationStatus.textContent = "Sumber pada daftar diurutkan berdasarkan jarak garis lurus.";
          map.setView([userPosition.lat, userPosition.lng], Math.max(map.getZoom(), 11));
          if (selectedSource) selectSource(selectedSource, false);
        },
        (error) => {
          locationStatus.textContent = error.code === error.PERMISSION_DENIED
            ? "Izin lokasi ditolak. Anda masih dapat memakai pencarian dan peta."
            : "Lokasi tidak dapat diperoleh. Periksa izin dan koneksi GPS.";
        },
        { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 }
      );
    });

    const activeSource = sources.find((source) => source.id === Number(new URLSearchParams(location.search).get("source_id")));
    if (activeSource) selectSource(activeSource, true);
  }

  function renderTimeline(root, events, status) {
    const timeline = root.querySelector("[data-sample-timeline]");
    if (!timeline || !Array.isArray(events)) return;
    const items = events.map((event) => {
      const item = node("li", "timeline-item");
      item.append(node("span", "timeline-marker"));
      const body = node("div");
      body.append(node("h3", "", event.label));
      if (event.at) {
        const time = node("time", "", formatDate(event.at));
        time.dateTime = event.at;
        body.append(time);
      }
      if (event.summary) body.append(node("p", "", event.summary));
      item.append(body);
      return item;
    });
    const currentLabel = sampleStatusLabels[status];
    if (currentLabel) {
      const current = node("li", "timeline-item is-current");
      current.append(node("span", "timeline-marker"));
      current.append(node("div", "", ""));
      current.lastElementChild.append(node("h3", "", currentLabel));
      items.push(current);
    }
    timeline.replaceChildren(...items);
  }

  function syncSampleStepper(root, status) {
    const stepper = root.querySelector("[data-sample-stepper]");
    if (!stepper) return;
    const currentStep = { menunggu: 1, diproses: 2, selesai: 3 }[status];
    if (currentStep === undefined) return;
    stepper.dataset.currentStep = String(currentStep);
    const labels = [
      "Pengajuan sampel diterima AquaTrace.",
      "Sampel menunggu giliran pemeriksaan di antrean.",
      "Petugas laboratorium sedang menangani sampel.",
      "Tahap pemeriksaan selesai. Lihat hasil yang tercatat pada kartu hasil."
    ];
    stepper.querySelectorAll("[data-track-step]").forEach((button) => {
      const index = Number(button.dataset.trackStep);
      const item = button.closest(".sample-stepper-item");
      item.classList.toggle("is-complete", index < currentStep);
      item.classList.toggle("is-current", index === currentStep);
      button.classList.toggle("is-selected", index === currentStep);
      button.setAttribute("aria-pressed", String(index === currentStep));
      if (index === currentStep) button.setAttribute("aria-current", "step");
      else button.removeAttribute("aria-current");
      const number = button.querySelector(".sample-step-number");
      if (number) number.textContent = index < currentStep ? "✓" : String(index + 1);
    });
    const detail = root.querySelector("[data-track-step-detail]");
    if (detail) detail.textContent = labels[currentStep];
  }

  function setupSampleTracking() {
    document.querySelectorAll("[data-sample-track][data-sample-status-url]").forEach((root) => {
      let active = true;
      let pending = false;
      const errorNode = root.querySelector("[data-sample-update-error]");
      const refresh = async () => {
        if (!active || pending) return;
        pending = true;
        try {
          const response = await fetch(root.dataset.sampleStatusUrl, {
            headers: { Accept: "application/json" },
            credentials: "same-origin",
            cache: "no-store"
          });
          if (!response.ok) throw new Error(`HTTP ${response.status}`);
          const payload = (await response.json()).data;
          const statusNode = root.querySelector("[data-sample-status]");
          if (statusNode) statusNode.textContent = payload.status_label;
          const filterItem = root.closest("[data-live-filter-item]");
          if (filterItem) {
            filterItem.dataset.liveStatus = payload.status;
            document.dispatchEvent(new CustomEvent("aquatrace:live-filter-refresh"));
          }
          if (root.dataset.sampleStatus !== payload.status) {
            root.dataset.sampleStatus = payload.status;
            syncSampleStepper(root, payload.status);
          }
          const updatedNode = root.querySelector("[data-sample-updated]");
          if (updatedNode) {
            updatedNode.dateTime = payload.updated_at;
            updatedNode.textContent = formatDate(payload.updated_at);
          }
          const queueNode = root.querySelector("[data-sample-queue-position]");
          if (queueNode && payload.queue_position) {
            queueNode.textContent = String(payload.queue_position);
          }
          if (payload.timeline) renderTimeline(root, payload.timeline, payload.status);
          const resultStatus = root.querySelector("[data-sample-result-status]");
          if (resultStatus && payload.result) {
            resultStatus.textContent = payload.result.review_status_label;
          }
          const reviewNote = root.querySelector("[data-sample-review-note]");
          if (reviewNote && payload.result?.review_note) {
            reviewNote.replaceChildren();
            reviewNote.append(node("strong", "", "Catatan petugas: "));
            reviewNote.append(document.createTextNode(payload.result.review_note));
            reviewNote.hidden = false;
          }
          const resultLink = root.querySelector("[data-sample-result-link]");
          if (resultLink && payload.result) {
            resultLink.href = payload.result.url;
            resultLink.hidden = false;
          }
          const resultNotice = root.querySelector("[data-sample-result-notice]");
          if (resultNotice && payload.result) resultNotice.hidden = false;
          if (errorNode) errorNode.textContent = "";
        } catch (_error) {
          if (errorNode) errorNode.textContent = "Pembaruan otomatis gagal. Coba muat ulang halaman.";
        } finally {
          pending = false;
        }
      };
      refresh();
      const timer = window.setInterval(refresh, 20000);
      window.addEventListener("pagehide", () => {
        active = false;
        window.clearInterval(timer);
      }, { once: true });
    });
  }

  function setupTrends() {
    const draw = (canvas) => {
      let rows = [];
      try {
        rows = JSON.parse(canvas.dataset.trendData || "[]")
          .filter((row) => Number.isFinite(Number(row[canvas.dataset.resultTrend])));
      } catch (_error) {
        return;
      }
      if (rows.length < 2) return;
      const width = Math.max(280, Math.floor(canvas.getBoundingClientRect().width));
      const height = 160;
      const ratio = window.devicePixelRatio || 1;
      canvas.width = width * ratio;
      canvas.height = height * ratio;
      const context = canvas.getContext("2d");
      if (!context) return;
      context.scale(ratio, ratio);
      const values = rows.map((row) => Number(row[canvas.dataset.resultTrend]));
      let minimum = Math.min(...values);
      let maximum = Math.max(...values);
      if (minimum === maximum) {
        minimum -= Math.max(Math.abs(minimum) * 0.05, 1);
        maximum += Math.max(Math.abs(maximum) * 0.05, 1);
      }
      const padding = { top: 16, right: 16, bottom: 28, left: 44 };
      const chartWidth = width - padding.left - padding.right;
      const chartHeight = height - padding.top - padding.bottom;
      context.font = "11px sans-serif";
      context.strokeStyle = "#dbe6eb";
      context.fillStyle = "#64748b";
      for (let tick = 0; tick <= 4; tick += 1) {
        const y = padding.top + chartHeight * tick / 4;
        const value = maximum - (maximum - minimum) * tick / 4;
        context.beginPath();
        context.moveTo(padding.left, y);
        context.lineTo(width - padding.right, y);
        context.stroke();
        context.fillText(value.toPrecision(3), 5, y + 4);
      }
      context.strokeStyle = "#0e7490";
      context.lineWidth = 2;
      context.beginPath();
      values.forEach((value, index) => {
        const x = padding.left + chartWidth * index / (values.length - 1);
        const y = padding.top + chartHeight * (maximum - value) / (maximum - minimum);
        if (index === 0) context.moveTo(x, y);
        else context.lineTo(x, y);
      });
      context.stroke();
      values.forEach((value, index) => {
        const x = padding.left + chartWidth * index / (values.length - 1);
        const y = padding.top + chartHeight * (maximum - value) / (maximum - minimum);
        context.fillStyle = "#0e7490";
        context.beginPath();
        context.arc(x, y, 3, 0, Math.PI * 2);
        context.fill();
      });
      context.fillStyle = "#64748b";
      context.textAlign = "left";
      context.fillText(formatDate(rows[0].date), padding.left, height - 7);
      context.textAlign = "right";
      context.fillText(formatDate(rows[rows.length - 1].date), width - padding.right, height - 7);
    };
    document.querySelectorAll("[data-result-trend]").forEach(draw);
    window.addEventListener("resize", () => {
      document.querySelectorAll("[data-result-trend]").forEach(draw);
    });
  }

  function setupPrint() {
    document.querySelector("[data-print-report]")?.addEventListener("click", () => window.print());
  }

  document.addEventListener("DOMContentLoaded", () => {
    setupSourceMap();
    setupSampleTracking();
    setupTrends();
    setupPrint();
  });
})();
