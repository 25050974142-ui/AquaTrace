(() => {
  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("[data-source-advanced-toggle]").forEach((toggle) => {
      const panelId = toggle.getAttribute("aria-controls");
      const panel = panelId ? document.getElementById(panelId) : null;
      if (!panel) return;
      toggle.addEventListener("click", () => {
        const opening = toggle.getAttribute("aria-expanded") !== "true";
        toggle.setAttribute("aria-expanded", String(opening));
        panel.hidden = !opening;
      });
    });

    const topbar = document.querySelector(".topbar");
    if (topbar) {
      let scrollUpdateScheduled = false;
      const updateTopbar = () => {
        topbar.classList.toggle("is-scrolled", window.scrollY > 8);
        scrollUpdateScheduled = false;
      };
      const scheduleTopbarUpdate = () => {
        if (scrollUpdateScheduled) return;
        scrollUpdateScheduled = true;
        window.requestAnimationFrame(updateTopbar);
      };
      updateTopbar();
      window.addEventListener("scroll", scheduleTopbarUpdate, { passive: true });
    }

    document.querySelectorAll("[data-status-progress]").forEach((card) => {
      const progress = Number(card.dataset.statusProgress);
      const fill = card.querySelector("[data-status-progress-fill]");
      if (!fill || !Number.isFinite(progress)) return;
      fill.style.width = `${Math.max(0, Math.min(100, progress))}%`;
    });
    document.querySelectorAll("[data-admin-table-filter]").forEach((toolbar) => {
      const container = toolbar.closest(".admin-management-page, .admin-table-section");
      const rows = [...(container?.querySelectorAll("[data-admin-filter-row]") || [])];
      const search = toolbar.querySelector("[data-admin-search]");
      const filters = [...toolbar.querySelectorAll("[data-admin-filter-key]")];
      const count = toolbar.querySelector("[data-admin-filter-count]");
      if (!rows.length) {
        if (count) count.textContent = "0 data";
        return;
      }
      const applyFilters = () => {
        const query = search?.value.trim().toLocaleLowerCase("id") || "";
        let visibleCount = 0;
        rows.forEach((row) => {
          const text = `${row.dataset.filterText || ""} ${row.textContent}`
            .toLocaleLowerCase("id");
          const matchesQuery = !query || text.includes(query);
          const matchesFilters = filters.every((filter) => {
            const key = filter.dataset.adminFilterKey;
            const expected = filter.value;
            return !expected || row.dataset[`filter${key[0].toUpperCase()}${key.slice(1)}`] === expected;
          });
          const visible = matchesQuery && matchesFilters;
          row.hidden = !visible;
          if (visible) visibleCount += 1;
        });
        if (count) count.textContent = `${visibleCount} dari ${rows.length} data`;
      };
      search?.addEventListener("input", applyFilters);
      filters.forEach((filter) => filter.addEventListener("change", applyFilters));
      applyFilters();
    });
    document.querySelectorAll("[data-water-telemetry]").forEach((telemetry) => {
      const tabs = Array.from(telemetry.querySelectorAll("[data-telemetry-tab]"));
      const tabList = telemetry.querySelector(".telemetry-tabs");
      const panel = telemetry.querySelector("[role='tabpanel']");
      const readout = telemetry.querySelector(".telemetry-readout");
      const title = readout?.querySelector("[data-telemetry-title]");
      const range = readout?.querySelector("[data-telemetry-range]");
      const description = readout?.querySelector("[data-telemetry-description]");
      const scale = readout?.querySelector("[data-telemetry-scale]");
      const gauge = readout?.querySelector("[data-telemetry-gauge]");
      if (!tabs.length || !tabList || !title || !range || !description || !scale || !gauge) return;

      const activateTab = (tab, moveFocus) => {
        tabs.forEach((item) => {
          const active = item === tab;
          item.classList.toggle("is-active", active);
          item.setAttribute("aria-selected", String(active));
          item.tabIndex = active ? 0 : -1;
        });
        const progress = Number(tab.dataset.telemetryFill);
        panel?.setAttribute("aria-labelledby", tab.id);
        title.textContent = tab.dataset.telemetryTitle || tab.textContent.trim();
        range.textContent = tab.dataset.telemetryRange || "Belum tersedia";
        description.textContent = tab.dataset.telemetryDescription || "";
        scale.textContent = tab.dataset.telemetryScale || "";
        gauge.style.setProperty(
          "--telemetry-fill",
          `${Number.isFinite(progress) ? Math.max(0, Math.min(100, progress)) : 0}%`
        );
        tabList.style.setProperty("--telemetry-offset", `${tab.offsetLeft}px`);
        tabList.style.setProperty("--telemetry-width", `${tab.offsetWidth}px`);
        if (moveFocus) tab.focus();
      };

      tabs.forEach((tab, index) => {
        tab.addEventListener("click", () => activateTab(tab, false));
        tab.addEventListener("keydown", (event) => {
          let nextIndex = index;
          if (event.key === "ArrowRight") nextIndex = (index + 1) % tabs.length;
          else if (event.key === "ArrowLeft") nextIndex = (index - 1 + tabs.length) % tabs.length;
          else if (event.key === "Home") nextIndex = 0;
          else if (event.key === "End") nextIndex = tabs.length - 1;
          else return;
          event.preventDefault();
          activateTab(tabs[nextIndex], true);
        });
      });
      const activeTab = tabs.find((tab) => tab.getAttribute("aria-selected") === "true") || tabs[0];
      window.requestAnimationFrame(() => activateTab(activeTab, false));
    });

    const thresholdPreset = document.querySelector("[data-threshold-preset]");
    const thresholdPresetId = document.getElementById("threshold-preset-id");
    if (thresholdPreset && thresholdPresetId) {
      thresholdPreset.addEventListener("change", () => {
        const option = thresholdPreset.selectedOptions[0];
        const presetId = option?.value || "";
        thresholdPresetId.value = presetId;
        if (!presetId) return;
        [
          ["ph-min", "phMin"],
          ["ph-max", "phMax"],
          ["turbidity-max", "turbidityMax"],
          ["tds-max", "tdsMax"],
          ["chlorine-min", "chlorineMin"],
          ["chlorine-max", "chlorineMax"],
        ].forEach(([inputId, dataKey]) => {
          const input = document.getElementById(inputId);
          if (input) input.value = option.dataset[dataKey];
        });
      });
    }

    const iotSimulation = document.querySelector("[data-iot-simulation]");
    if (iotSimulation) {
      const iotForm = iotSimulation.parentElement?.querySelector("[data-iot-form]");
      const inputNames = ["ph", "kekeruhan_ntu", "tds_mgl", "sisa_klorin_mgl"];
      const readoutUnits = { ph: "", kekeruhan_ntu: " NTU", tds_mgl: " mg/L", sisa_klorin_mgl: " mg/L" };
      const updateReadouts = () => {
        inputNames.forEach((name) => {
          const input = iotForm?.elements[name];
          iotSimulation.parentElement?.querySelectorAll(`[data-iot-readout="${name}"]`).forEach((readout) => {
            readout.textContent = input?.value ? `${input.value}${readoutUnits[name]}` : "—";
          });
        });
      };

      iotForm?.querySelectorAll("input").forEach((input) => {
        input.addEventListener("input", updateReadouts);
      });

      iotSimulation.parentElement?.querySelectorAll("[data-iot-scenario]").forEach((button) => {
        button.addEventListener("click", () => {
          const values = button.dataset.values?.split(",") || [];
          inputNames.forEach((name, index) => {
            const input = iotForm?.elements[name];
            if (input) input.value = values[index] || "";
          });
          iotSimulation.parentElement?.querySelectorAll("[data-iot-scenario]").forEach((item) => item.classList.remove("is-selected"));
          button.classList.add("is-selected");
          const result = iotSimulation.querySelector("[data-iot-result]");
          if (result) result.textContent = "MENUNGGU";
          iotSimulation.querySelectorAll("[data-iot-stage]").forEach((stage) => stage.classList.remove("is-complete", "is-processing"));
          iotSimulation.querySelectorAll("[data-iot-step]").forEach((step) => step.classList.remove("is-complete", "is-processing"));
          updateReadouts();
        });
      });

      if (iotSimulation.dataset.verdict) {
        iotSimulation.querySelectorAll("[data-iot-stage]").forEach((stage) => stage.classList.add("is-complete"));
        iotSimulation.querySelectorAll("[data-iot-step]").forEach((step) => step.classList.add("is-complete"));
      }

      let allowSubmit = false;
      iotForm?.addEventListener("submit", (event) => {
        if (allowSubmit) return;
        event.preventDefault();
        iotSimulation.classList.add("is-running");
        const stages = [
          iotSimulation.querySelectorAll('[data-iot-stage="sensor"]'),
          iotSimulation.querySelectorAll('[data-iot-stage="controller"]'),
          iotSimulation.querySelectorAll('[data-iot-stage="server"]'),
          iotSimulation.querySelectorAll('[data-iot-stage="result"]'),
        ];
        const status = iotSimulation.querySelector("[data-iot-status-text]");
        const labels = ["Sensor membaca", "Data dikirim", "Sistem memeriksa", "Menampilkan hasil"];
        stages.forEach((items) => items.forEach((item) => item.classList.remove("is-complete", "is-processing")));
        iotSimulation.querySelectorAll("[data-iot-step]").forEach((step) => step.classList.remove("is-complete", "is-processing"));
        let index = 0;
        const advance = () => {
          if (index >= stages.length) {
            allowSubmit = true;
            HTMLFormElement.prototype.submit.call(iotForm);
            return;
          }
          stages.slice(0, index).forEach((items) => items.forEach((item) => item.classList.add("is-complete")));
          stages[index].forEach((item) => item.classList.add("is-processing"));
          const step = iotSimulation.querySelector(`[data-iot-step="${index + 1}"]`);
          iotSimulation.querySelectorAll("[data-iot-step]").forEach((item) => item.classList.remove("is-processing"));
          step?.classList.add("is-processing");
          if (status) status.textContent = labels[index];
          index += 1;
          window.setTimeout(advance, 520);
        };
        advance();
      });
    }

    const coordinatePickers = [];
    document.querySelectorAll("[data-source-location-map], [data-coordinate-picker]").forEach((mapElement) => {
      const form = mapElement.closest("form");
      const latitudeInput = form?.querySelector('[name="lat"]');
      const longitudeInput = form?.querySelector('[name="lng"]');
      if (!form || !latitudeInput || !longitudeInput) return;
      const status = form.querySelector("[data-geolocation-status], [data-coordinate-status]");
      let map = null;
      let marker = null;

      const updateMarker = (centerMap = false) => {
        if (!map) return;
        const latitude = Number(latitudeInput.value);
        const longitude = Number(longitudeInput.value);
        if (
          !latitudeInput.value
          || !longitudeInput.value
          || !Number.isFinite(latitude)
          || !Number.isFinite(longitude)
          || latitude < -90
          || latitude > 90
          || longitude < -180
          || longitude > 180
        ) {
          if (marker) {
            map.removeLayer(marker);
            marker = null;
          }
          return;
        }
        const coordinates = [latitude, longitude];
        if (!marker) {
          marker = window.L.marker(coordinates, { draggable: true }).addTo(map);
          marker.on("dragend", () => {
            const point = marker.getLatLng();
            latitudeInput.value = point.lat.toFixed(7);
            longitudeInput.value = point.lng.toFixed(7);
            if (status) status.textContent = "Koordinat diperbarui dari posisi pin.";
          });
        } else {
          marker.setLatLng(coordinates);
        }
        if (centerMap) map.setView(coordinates, Math.max(map.getZoom(), 15));
      };

      const initializeMap = () => {
        if (map) {
          window.setTimeout(() => {
            map.invalidateSize();
            updateMarker(true);
          }, 0);
          return;
        }
        if (!window.L) {
          if (status) status.textContent = "Pustaka peta tidak tersedia. Koordinat tetap dapat diisi manual.";
          return;
        }
        const latitude = Number(latitudeInput.value);
        const longitude = Number(longitudeInput.value);
        const hasCoordinates = latitudeInput.value && longitudeInput.value
          && Number.isFinite(latitude) && Number.isFinite(longitude)
          && latitude >= -90 && latitude <= 90
          && longitude >= -180 && longitude <= 180;
        const defaultLatitude = Number(mapElement.dataset.defaultLat);
        const defaultLongitude = Number(mapElement.dataset.defaultLng);
        const defaultZoom = Number(mapElement.dataset.defaultZoom);
        const hasDefaultCenter = Number.isFinite(defaultLatitude)
          && Number.isFinite(defaultLongitude)
          && defaultLatitude >= -90 && defaultLatitude <= 90
          && defaultLongitude >= -180 && defaultLongitude <= 180;
        const initialCenter = hasCoordinates
          ? [latitude, longitude]
          : hasDefaultCenter ? [defaultLatitude, defaultLongitude] : [-2.5, 118];
        const initialZoom = hasCoordinates
          ? 15
          : hasDefaultCenter && Number.isFinite(defaultZoom) ? defaultZoom : 5;
        map = window.L.map(mapElement, { scrollWheelZoom: false })
          .setView(initialCenter, initialZoom);
        window.aquaTraceMapBaseLayer?.(map, (message) => {
          if (status) status.textContent = message;
        });
        map.on("click", (event) => {
          latitudeInput.value = event.latlng.lat.toFixed(7);
          longitudeInput.value = event.latlng.lng.toFixed(7);
          updateMarker();
          if (status) status.textContent = "Koordinat terisi dari titik yang dipilih pada peta.";
        });
        updateMarker();
        [latitudeInput, longitudeInput].forEach((input) => {
          input.addEventListener("input", () => updateMarker());
          input.addEventListener("change", () => updateMarker(true));
        });
        window.setTimeout(() => map.invalidateSize(), 0);
      };

      const containingDetails = mapElement.closest("details");
      if (!containingDetails || containingDetails.open) initializeMap();
      containingDetails?.addEventListener("toggle", () => {
        if (containingDetails.open) initializeMap();
      });
      coordinatePickers.push({
        form,
        latitudeInput,
        longitudeInput,
        status,
        initializeMap,
        updateMarker: () => updateMarker(true)
      });
    });

    const locationButton = document.querySelector("[data-geolocation-button]");
    if (locationButton) {
      const picker = coordinatePickers.find(({ form }) => form.contains(locationButton));
      const geolocation = navigator.geolocation;
      if (!picker || !geolocation) {
        locationButton.disabled = true;
        if (picker?.status) picker.status.textContent = "Browser ini belum mendukung pengambilan lokasi.";
      } else {
        locationButton.addEventListener("click", () => {
          locationButton.disabled = true;
          picker.status.textContent = "Sedang mengambil lokasi perangkat…";
          geolocation.getCurrentPosition(
            (position) => {
              picker.latitudeInput.value = position.coords.latitude.toFixed(7);
              picker.longitudeInput.value = position.coords.longitude.toFixed(7);
              picker.initializeMap();
              picker.updateMarker();
              picker.status.textContent = "Lokasi berhasil diisi dan pin peta dipindahkan. Periksa kembali sebelum menyimpan.";
              locationButton.disabled = false;
            },
            (error) => {
              const messages = {
                1: "Izin lokasi ditolak. Anda tetap dapat mengisi koordinat secara manual.",
                2: "Lokasi belum tersedia. Coba lagi atau isi koordinat secara manual.",
                3: "Pengambilan lokasi terlalu lama. Coba lagi atau isi koordinat secara manual."
              };
              picker.status.textContent = messages[error.code]
                || "Lokasi tidak dapat diambil. Silakan isi koordinat secara manual.";
              locationButton.disabled = false;
            },
            { enableHighAccuracy: true, timeout: 12000, maximumAge: 30000 }
          );
        });
      }
    }

    const photoForm = document.querySelector("[data-photo-compression]");
    const photoInput = photoForm?.querySelector("input[type='file'][name='foto']");
    const photoStatus = photoForm?.querySelector("[data-photo-compression-status]");
    if (photoForm && photoInput && photoStatus) {
      photoForm.addEventListener("submit", async (event) => {
        const photo = photoInput.files?.[0];
        if (!photo) return;
        event.preventDefault();
        const submitButton = photoForm.querySelector("[data-source-submit]");
        if (submitButton) submitButton.disabled = true;
        photoStatus.textContent = "Mengompresi foto di browser…";
        try {
          if (!photo.type.startsWith("image/")) {
            throw new Error("Pilih file gambar JPG, PNG, atau WebP.");
          }
          const bitmap = await createImageBitmap(photo);
          const scale = Math.min(1, 1280 / bitmap.width);
          const canvas = document.createElement("canvas");
          canvas.width = Math.max(1, Math.round(bitmap.width * scale));
          canvas.height = Math.max(1, Math.round(bitmap.height * scale));
          const context = canvas.getContext("2d");
          if (!context) throw new Error("Browser tidak dapat mengompresi foto.");
          context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
          bitmap.close();
          const compressed = await new Promise((resolve) => {
            canvas.toBlob(resolve, "image/jpeg", 0.75);
          });
          if (!compressed) throw new Error("Foto tidak dapat dikompresi.");
          if (compressed.size > 5 * 1024 * 1024) {
            throw new Error("Hasil foto masih lebih dari 5 MB. Pilih foto lain.");
          }
          const baseName = photo.name.replace(/\.[^.]+$/, "") || "foto";
          const compressedFile = new File([compressed], `${baseName}.jpg`, {
            type: "image/jpeg",
            lastModified: Date.now(),
          });
          const transfer = new DataTransfer();
          transfer.items.add(compressedFile);
          photoInput.files = transfer.files;
          photoStatus.textContent = "Foto siap diunggah sebagai JPEG terkompresi.";
          photoForm.submit();
        } catch (error) {
          photoStatus.textContent = error.message || "Foto gagal dikompresi; silakan pilih file lain.";
          if (submitButton) submitButton.disabled = false;
        }
      });
    }

    const sidebar = document.getElementById("staff-navigation");
    const menuButton = document.querySelector(".menu-toggle");
    const scrim = document.querySelector(".sidebar-scrim");
    const closeNavigation = () => {
      if (!sidebar || !menuButton || !scrim) return;
      sidebar.classList.remove("is-open");
      scrim.hidden = true;
      menuButton.setAttribute("aria-expanded", "false");
    };
    if (sidebar && menuButton && scrim) {
      menuButton.addEventListener("click", () => {
        const isOpen = sidebar.classList.toggle("is-open");
        scrim.hidden = !isOpen;
        menuButton.setAttribute("aria-expanded", String(isOpen));
      });
      scrim.addEventListener("click", closeNavigation);
      document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") closeNavigation();
      });
    }

    document.querySelectorAll("[data-password-toggle]").forEach((button) => {
      const inputId = button.getAttribute("aria-controls");
      const input = inputId ? document.getElementById(inputId) : null;
      const icon = button.querySelector(".material-symbols-outlined");
      if (!input || !icon) return;

      button.addEventListener("click", () => {
        const isVisible = input.type === "text";
        input.type = isVisible ? "password" : "text";
        button.setAttribute("aria-pressed", String(!isVisible));
        button.setAttribute(
          "aria-label",
          isVisible ? "Tampilkan kata sandi" : "Sembunyikan kata sandi",
        );
        icon.textContent = isVisible ? "visibility" : "visibility_off";
      });
    });

    const email = document.querySelector(".auth-form input[type='email']");
    const emailIndicator = document.querySelector("[data-email-valid]");
    if (email && emailIndicator) {
      const updateEmailState = () => {
        const hasValue = email.value.trim().length > 0;
        const isValid = hasValue && email.validity.valid;
        emailIndicator.hidden = !isValid;
        email.classList.toggle("email-is-valid", isValid);
        if (hasValue && !isValid) {
          email.setAttribute("aria-invalid", "true");
        } else {
          email.removeAttribute("aria-invalid");
        }
      };
      email.addEventListener("input", updateEmailState);
      email.addEventListener("blur", updateEmailState);
    }

    const password = document.querySelector(".auth-form input[autocomplete='new-password']");
    const strengthMeter = document.querySelector("[data-password-strength]");
    if (password && strengthMeter) {
      const strengthTrack = strengthMeter.querySelector(".strength-track");
      const strengthLabel = strengthMeter.querySelector("[data-strength-label]");
      const strengthNames = ["Sangat lemah", "Lemah", "Cukup kuat", "Kuat", "Sangat kuat"];
      password.addEventListener("input", () => {
        const value = password.value;
        const score = [
          value.length >= 8,
          /[a-z]/.test(value) && /[A-Z]/.test(value),
          /\d/.test(value),
          /[^a-zA-Z0-9]/.test(value),
        ].filter(Boolean).length;
        strengthMeter.hidden = value.length === 0;
        strengthMeter.dataset.strength = String(score);
        if (strengthTrack) {
          strengthTrack.setAttribute("aria-valuenow", String(score));
          strengthTrack.querySelectorAll("span").forEach((bar, index) => {
            bar.classList.toggle("is-filled", index < score);
          });
        }
        if (strengthLabel) strengthLabel.textContent = strengthNames[score];
      });
    }

    document.querySelectorAll(".auth-form").forEach((form) => {
      form.addEventListener("submit", () => {
        const button = form.querySelector("button[type='submit']");
        if (!button) return;
        const label = button.querySelector("[data-submit-label]");
        const arrow = button.querySelector(".submit-arrow");
        const spinner = button.querySelector(".submit-spinner");
        if (label) label.textContent = "Memproses...";
        if (arrow) arrow.hidden = true;
        if (spinner) spinner.hidden = false;
        button.setAttribute("aria-busy", "true");
      });
    });

    document.querySelectorAll(".button, .pill-tab").forEach((button) => {
      button.addEventListener("pointerdown", (event) => {
        const bounds = button.getBoundingClientRect();
        const ripple = document.createElement("span");
        ripple.className = "button-ripple";
        ripple.setAttribute("aria-hidden", "true");
        ripple.style.left = `${event.clientX - bounds.left}px`;
        ripple.style.top = `${event.clientY - bounds.top}px`;
        button.append(ripple);
        window.setTimeout(() => ripple.remove(), 650);
      });
    });

    const sourceFilter = document.querySelector("[data-source-filter]");
    if (sourceFilter) {
      const query = sourceFilter.querySelector("[data-source-query]");
      const status = sourceFilter.querySelector("[data-source-status]");
      const filterToggle = sourceFilter.querySelector("[data-filter-toggle]");
      const advancedFilters = sourceFilter.querySelector("[data-filter-advanced]");
      const quickStatusButtons = Array.from(sourceFilter.querySelectorAll("[data-source-quick-status]"));
      const resetLink = sourceFilter.querySelector("[data-source-reset]");
      const cards = Array.from(document.querySelectorAll("[data-source-card]"));
      const emptyState = document.querySelector("[data-source-empty]");
      const resultCount = document.querySelector("[data-source-result-count]");
      const loadingIndicator = document.querySelector("[data-source-loading]");
      const hideTimers = new WeakMap();
      let loadingTimer = null;
      const showFilterLoading = () => {
        if (!loadingIndicator) return;
        loadingIndicator.hidden = false;
        if (loadingTimer) window.clearTimeout(loadingTimer);
        loadingTimer = window.setTimeout(() => {
          loadingIndicator.hidden = true;
        }, 260);
      };
      if (filterToggle && advancedFilters) {
        filterToggle.addEventListener("click", () => {
          const opening = filterToggle.getAttribute("aria-expanded") !== "true";
          filterToggle.setAttribute("aria-expanded", String(opening));
          if (opening) {
            advancedFilters.hidden = false;
            advancedFilters.classList.add("is-open");
          } else {
            advancedFilters.classList.remove("is-open");
            window.setTimeout(() => {
              if (!advancedFilters.classList.contains("is-open")) advancedFilters.hidden = true;
            }, 280);
          }
        });
      }
      const applySourceFilter = () => {
        showFilterLoading();
        const searchTerm = query ? query.value.trim().toLocaleLowerCase("id") : "";
        const selectedStatus = status ? status.value : "";
        let visibleCount = 0;
        cards.forEach((card) => {
          const matches = card.dataset.sourceName.includes(searchTerm)
            && (!selectedStatus || card.dataset.sourceStatus === selectedStatus);
          const priorTimer = hideTimers.get(card);
          if (priorTimer) window.clearTimeout(priorTimer);
          if (matches) {
            card.hidden = false;
            window.requestAnimationFrame(() => card.classList.remove("is-filtering-out"));
            visibleCount += 1;
          } else {
            card.classList.add("is-filtering-out");
            hideTimers.set(card, window.setTimeout(() => {
              card.hidden = true;
            }, 180));
          }
        });
        if (emptyState) emptyState.hidden = visibleCount > 0;
        if (resultCount) resultCount.textContent = `${visibleCount} sumber ditampilkan`;
        quickStatusButtons.forEach((button) => {
          const selected = button.dataset.sourceQuickStatus === selectedStatus;
          button.classList.toggle("is-active", selected);
          button.setAttribute("aria-pressed", String(selected));
        });
        document.dispatchEvent(new CustomEvent("aquatrace:source-filter", {
          detail: { query: searchTerm, status: selectedStatus }
        }));
      };
      sourceFilter.addEventListener("input", applySourceFilter);
      sourceFilter.addEventListener("change", applySourceFilter);
      sourceFilter.addEventListener("submit", (event) => {
        const serverFilters = Array.from(sourceFilter.querySelectorAll("[name]"))
          .filter((input) => !["q", "status"].includes(input.name))
          .some((input) => input.value);
        if (serverFilters) return;
        event.preventDefault();
        applySourceFilter();
      });
      sourceFilter.addEventListener("reset", () => window.setTimeout(applySourceFilter, 0));
      quickStatusButtons.forEach((button) => {
        button.addEventListener("click", () => {
          if (status) status.value = button.dataset.sourceQuickStatus;
          applySourceFilter();
          const label = button.textContent.trim();
          clientToast(`Filter status: ${label}`, "info");
        });
      });
      if (resetLink) {
        resetLink.addEventListener("click", (event) => {
          if (window.location.search) return;
          event.preventDefault();
          sourceFilter.querySelectorAll("input").forEach((input) => { input.value = ""; });
          sourceFilter.querySelectorAll("select").forEach((select) => { select.value = ""; });
          if (advancedFilters) {
            advancedFilters.classList.remove("is-open");
            advancedFilters.hidden = true;
          }
          if (filterToggle) filterToggle.setAttribute("aria-expanded", "false");
          applySourceFilter();
          clientToast("Filter pencarian telah direset", "success");
        });
      }
      applySourceFilter();
    }

    const liveFilterRoots = Array.from(document.querySelectorAll("[data-live-filter]"));
    liveFilterRoots.forEach((root) => {
      const form = root.querySelector("[data-live-filter-form]");
      const query = root.querySelector("[data-live-search]");
      const statusSelect = root.querySelector("[data-live-status-select]");
      const quickStatusButtons = Array.from(root.querySelectorAll("[data-live-value]"));
      const fromDate = root.querySelector("[data-live-date-from]");
      const toDate = root.querySelector("[data-live-date-to]");
      const items = Array.from(root.querySelectorAll("[data-live-filter-item]"));
      const count = root.querySelector("[data-live-count]");
      const empty = root.querySelector("[data-live-empty]");
      const reset = root.querySelector("[data-live-reset]");
      const hideTimers = new WeakMap();

      const selectedStatus = () => statusSelect
        ? statusSelect.value
        : quickStatusButtons.find((button) => button.getAttribute("aria-pressed") === "true")?.dataset.liveValue || "";

      const applyLiveFilter = () => {
        const searchTerm = query ? query.value.trim().toLocaleLowerCase("id") : "";
        const currentStatus = selectedStatus();
        const startDate = fromDate ? fromDate.value : "";
        const endDate = toDate ? toDate.value : "";
        let visibleCount = 0;
        items.forEach((item) => {
          const itemText = (item.dataset.liveSearchText || item.textContent).toLocaleLowerCase("id");
          const itemDate = item.dataset.liveDate || "";
          const matches = itemText.includes(searchTerm)
            && (!currentStatus || item.dataset.liveStatus === currentStatus)
            && (!startDate || (itemDate && itemDate >= startDate))
            && (!endDate || (itemDate && itemDate <= endDate));
          const previousTimer = hideTimers.get(item);
          if (previousTimer) window.clearTimeout(previousTimer);
          if (matches) {
            item.hidden = false;
            window.requestAnimationFrame(() => item.classList.remove("is-filtering-out"));
            visibleCount += 1;
          } else {
            item.classList.add("is-filtering-out");
            hideTimers.set(item, window.setTimeout(() => { item.hidden = true; }, 160));
          }
        });
        if (count) count.textContent = `${visibleCount} dari ${items.length} ditampilkan`;
        if (empty) empty.hidden = visibleCount > 0;
        quickStatusButtons.forEach((button) => {
          const selected = button.dataset.liveValue === currentStatus;
          button.classList.toggle("is-active", selected);
          button.setAttribute("aria-pressed", String(selected));
        });
      };
      root._applyLiveFilter = applyLiveFilter;
      form?.addEventListener("submit", (event) => {
        event.preventDefault();
        applyLiveFilter();
      });
      query?.addEventListener("input", applyLiveFilter);
      statusSelect?.addEventListener("change", applyLiveFilter);
      fromDate?.addEventListener("input", applyLiveFilter);
      toDate?.addEventListener("input", applyLiveFilter);
      fromDate?.addEventListener("change", applyLiveFilter);
      toDate?.addEventListener("change", applyLiveFilter);
      quickStatusButtons.forEach((button) => {
        button.addEventListener("click", () => {
          if (statusSelect) statusSelect.value = button.dataset.liveValue;
          quickStatusButtons.forEach((item) => {
            const selected = item === button;
            item.classList.toggle("is-active", selected);
            item.setAttribute("aria-pressed", String(selected));
          });
          applyLiveFilter();
        });
      });
      reset?.addEventListener("click", (event) => {
        if (window.location.search) return;
        event.preventDefault();
        form?.querySelectorAll("input").forEach((input) => { input.value = ""; });
        form?.querySelectorAll("select").forEach((select) => { select.value = ""; });
        quickStatusButtons.forEach((button) => {
          const selected = button.dataset.liveValue === "";
          button.classList.toggle("is-active", selected);
          button.setAttribute("aria-pressed", String(selected));
        });
        applyLiveFilter();
      });
      applyLiveFilter();
    });

    document.addEventListener("aquatrace:live-filter-refresh", () => {
      liveFilterRoots.forEach((root) => root._applyLiveFilter?.());
    });

    const comparePanel = document.querySelector("[data-source-compare]");
    if (comparePanel) {
      const compareButtons = Array.from(document.querySelectorAll("[data-compare-source]"));
      const feedback = comparePanel.querySelector("[data-compare-feedback]");
      const tableContainer = comparePanel.querySelector("[data-compare-table-container]");
      const resetCompare = comparePanel.querySelector("[data-compare-reset]");
      const selectedCards = new Set();
      const statusLabels = {
        BERSIH: "Bersih",
        WASPADA: "Waspada",
        TIDAK_LAYAK: "Tidak layak",
        BELUM_DIUJI: "Belum diuji"
      };
      const createCompareTable = () => {
        if (!tableContainer || selectedCards.size !== 2) {
          tableContainer?.replaceChildren();
          return;
        }
        const cards = [...selectedCards];
        const table = document.createElement("table");
        table.className = "source-compare-table";
        const head = document.createElement("thead");
        const headingRow = document.createElement("tr");
        const parameterHeading = document.createElement("th");
        parameterHeading.scope = "col";
        parameterHeading.textContent = "Parameter";
        headingRow.append(parameterHeading);
        cards.forEach((card) => {
          const heading = document.createElement("th");
          heading.scope = "col";
          heading.textContent = card.querySelector("h3")?.textContent.trim() || "Sumber air";
          headingRow.append(heading);
        });
        head.append(headingRow);
        const body = document.createElement("tbody");
        const rows = [
          ["Skor IKA AquaTrace", (card) => card.dataset.compareIka ? `${card.dataset.compareIka} / 100` : "Belum tersedia (turbiditas tidak lengkap)"],
          ["Status kualitas", (card) => statusLabels[card.dataset.sourceStatus] || "Belum diklasifikasikan"],
          ["pH", (card) => card.dataset.comparePh || "Belum tersedia"],
          ["Kekeruhan", (card) => card.dataset.compareTurbidity ? `${card.dataset.compareTurbidity} NTU` : "Belum tersedia"],
          ["TDS", (card) => card.dataset.compareTds ? `${card.dataset.compareTds} mg/L` : "Belum tersedia"]
        ];
        rows.forEach(([label, readValue]) => {
          const row = document.createElement("tr");
          const rowHeading = document.createElement("th");
          rowHeading.scope = "row";
          rowHeading.textContent = label;
          row.append(rowHeading);
          cards.forEach((card) => {
            const cell = document.createElement("td");
            cell.textContent = readValue(card);
            row.append(cell);
          });
          body.append(row);
        });
        table.append(head, body);
        tableContainer.replaceChildren(table);
      };
      const updateCompare = () => {
        const selectedCount = selectedCards.size;
        comparePanel.hidden = selectedCount === 0;
        compareButtons.forEach((button) => {
          const selected = selectedCards.has(button.closest("[data-source-card]"));
          button.setAttribute("aria-pressed", String(selected));
          button.textContent = selected ? "Dipilih" : "Bandingkan";
          button.disabled = selectedCount === 2 && !selected;
        });
        if (feedback) {
          feedback.textContent = selectedCount === 2
            ? "Perbandingan dua sumber siap."
            : `${selectedCount}/2 sumber dipilih. Pilih satu sumber lagi untuk membandingkan.`;
        }
        createCompareTable();
      };
      compareButtons.forEach((button) => {
        button.addEventListener("click", () => {
          const card = button.closest("[data-source-card]");
          if (!card) return;
          if (selectedCards.has(card)) selectedCards.delete(card);
          else if (selectedCards.size < 2) selectedCards.add(card);
          else if (feedback) feedback.textContent = "Maksimal dua sumber dapat dibandingkan sekaligus.";
          updateCompare();
        });
      });
      resetCompare?.addEventListener("click", () => {
        selectedCards.clear();
        updateCompare();
      });
    }

    const clientToast = (message, type) => {
      let region = document.querySelector(".client-toast-region");
      if (!region) {
        region = document.createElement("section");
        region.className = "toast-region client-toast-region";
        region.setAttribute("aria-label", "Notifikasi");
        region.setAttribute("aria-live", "polite");
        document.body.append(region);
      }
      const toast = document.createElement("p");
      toast.className = `toast toast-${type}`;
      toast.setAttribute("role", type === "error" ? "alert" : "status");
      toast.textContent = message;
      region.replaceChildren(toast);
      window.setTimeout(() => toast.remove(), 4200);
    };
    document.querySelectorAll("[data-copy-sample-id]").forEach((button) => {
      button.addEventListener("click", async () => {
        const value = button.dataset.copyText;
        const feedback = button.parentElement?.querySelector("[data-copy-feedback]")
          || document.querySelector("[data-copy-feedback]");
        if (!value) {
          const errorMessage = "Kode sampel tidak tersedia untuk disalin.";
          if (feedback) feedback.textContent = errorMessage;
          clientToast(errorMessage, "error");
          return;
        }
        button.disabled = true;
        try {
          if (navigator.clipboard?.writeText && window.isSecureContext) {
            await navigator.clipboard.writeText(value);
          } else {
            const temporaryInput = document.createElement("textarea");
            temporaryInput.value = value;
            temporaryInput.setAttribute("readonly", "");
            temporaryInput.style.position = "fixed";
            temporaryInput.style.opacity = "0";
            document.body.append(temporaryInput);
            temporaryInput.select();
            const copied = document.execCommand("copy");
            temporaryInput.remove();
            if (!copied) throw new Error("Browser tidak mengizinkan penyalinan otomatis.");
          }
          if (feedback) feedback.textContent = `Kode sampel ${value} berhasil disalin.`;
          clientToast(`Kode sampel ${value} disalin.`, "success");
        } catch (error) {
          const errorMessage = error.message || "Kode sampel gagal disalin.";
          if (feedback) feedback.textContent = errorMessage;
          clientToast(errorMessage, "error");
        } finally {
          button.disabled = false;
        }
      });
    });

    const sampleStepper = document.querySelector("[data-sample-stepper]");
    if (sampleStepper) {
      const stepDetail = document.querySelector("[data-track-step-detail]");
      const currentStep = Number(sampleStepper.dataset.currentStep);
      const summaries = [
        "Pengajuan sampel diterima AquaTrace.",
        "Sampel menunggu giliran pemeriksaan di antrean.",
        "Petugas laboratorium sedang menangani sampel.",
        "Tahap pemeriksaan selesai. Lihat hasil yang tercatat pada kartu hasil."
      ];
      sampleStepper.querySelectorAll("[data-track-step]").forEach((button) => {
        button.addEventListener("click", () => {
          const selectedStep = Number(button.dataset.trackStep);
          sampleStepper.querySelectorAll("[data-track-step]").forEach((item) => {
            const selected = item === button;
            item.classList.toggle("is-selected", selected);
            item.setAttribute("aria-pressed", String(selected));
          });
          if (stepDetail) {
            stepDetail.textContent = selectedStep <= currentStep
              ? summaries[selectedStep]
              : "Tahap ini belum dimulai. Progres akan diperbarui saat status sampel berubah.";
          }
        });
      });
    }

    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const revealTargets = [...document.querySelectorAll(
      ".landing-hero, .landing-section, .landing-cta, .dashboard-intro, .metric-card, .visual-card, .public-status-card, .public-source-card, .form-card, .auth-aside, .workspace-activity .panel"
    )];
    revealTargets.forEach((target, index) => {
      target.classList.add("reveal-on-scroll");
      target.style.setProperty("--reveal-delay", `${Math.min(index % 5, 4) * 65}ms`);
    });

    const animateCounter = (element) => {
      const target = Number(element.dataset.countUp);
      if (!Number.isFinite(target)) return;
      const decimals = Number(element.dataset.countDecimals || 0);
      const suffix = element.dataset.countSuffix || "";
      const startedAt = performance.now();
      const render = (now) => {
        const progress = Math.min((now - startedAt) / 1050, 1);
        const eased = 1 - (1 - progress) ** 3;
        const value = target * eased;
        element.textContent = `${value.toFixed(decimals)}${suffix}`;
        if (progress < 1) window.requestAnimationFrame(render);
      };
      element.textContent = `${(0).toFixed(decimals)}${suffix}`;
      window.requestAnimationFrame(render);
    };

    if (prefersReducedMotion || !("IntersectionObserver" in window)) {
      revealTargets.forEach((target) => target.classList.add("is-revealed"));
    } else {
      const revealObserver = new IntersectionObserver((entries, observer) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          entry.target.classList.add("is-revealed");
          observer.unobserve(entry.target);
        });
      }, { threshold: 0.08, rootMargin: "0px 0px -24px 0px" });
      revealTargets.forEach((target) => revealObserver.observe(target));
      const counterObserver = new IntersectionObserver((entries, observer) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          animateCounter(entry.target);
          observer.unobserve(entry.target);
        });
      }, { threshold: 0.45 });
      document.querySelectorAll("[data-count-up]").forEach((counter) => {
        counterObserver.observe(counter);
      });
    }

    if (
      !window.matchMedia("(prefers-reduced-motion: reduce)").matches &&
      window.matchMedia("(hover: hover) and (pointer: fine)").matches
    ) {
      document.querySelectorAll(".bento-card, .feature-card, .metric-card, .highlight-card, .visual-card, .public-kpi-card, .public-filter, .public-source-card").forEach((card) => {
        card.classList.add("has-tilt");
        card.addEventListener("pointermove", (event) => {
          const bounds = card.getBoundingClientRect();
          const x = (event.clientX - bounds.left) / bounds.width;
          const y = (event.clientY - bounds.top) / bounds.height;
          card.style.setProperty("--mouse-x", `${x * 100}%`);
          card.style.setProperty("--mouse-y", `${y * 100}%`);
          card.style.setProperty("--tilt-x", `${(0.5 - y) * 2.5}deg`);
          card.style.setProperty("--tilt-y", `${(x - 0.5) * 3.5}deg`);
          card.style.setProperty("--glare-x", `${x * 100}%`);
          card.style.setProperty("--glare-y", `${y * 100}%`);
        });
        card.addEventListener("pointerleave", () => {
          card.style.setProperty("--tilt-x", "0deg");
          card.style.setProperty("--tilt-y", "0deg");
          card.style.setProperty("--mouse-x", "50%");
          card.style.setProperty("--mouse-y", "50%");
        });
      });

      if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
        document.querySelectorAll("[data-water-orb]").forEach((visual) => {
          const panel = visual.closest(".auth-aside");
          if (!panel) return;
          panel.addEventListener("pointermove", (event) => {
            if (event.pointerType !== "mouse") return;
            const bounds = panel.getBoundingClientRect();
            const x = (event.clientX - bounds.left) / bounds.width;
            const y = (event.clientY - bounds.top) / bounds.height;
            panel.style.setProperty("--auth-photo-x", `${50 + (x - 0.5) * 3}%`);
            panel.style.setProperty("--auth-photo-y", `${55 + (y - 0.5) * 3}%`);
          });
          panel.addEventListener("pointerleave", () => {
            panel.style.setProperty("--auth-photo-x", "50%");
            panel.style.setProperty("--auth-photo-y", "55%");
          });
        });
      }
    }

    const dialog = document.getElementById("confirm-dialog");
    if (dialog && typeof dialog.showModal === "function") {
      let pendingForm = null;
      document.querySelectorAll("form[data-confirm]").forEach((form) => {
        form.addEventListener("submit", (event) => {
          if (form.dataset.confirmed === "true") {
            form.dataset.confirmed = "false";
            return;
          }
          event.preventDefault();
          pendingForm = form;
          const message = document.getElementById("confirm-message");
          if (message) message.textContent = form.dataset.confirm;
          dialog.showModal();
        });
      });
      dialog.addEventListener("close", () => {
        if (dialog.returnValue === "confirm" && pendingForm) {
          pendingForm.dataset.confirmed = "true";
          pendingForm.requestSubmit();
        }
        pendingForm = null;
      });
    }
  });
})();
