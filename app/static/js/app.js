(() => {
  document.addEventListener("DOMContentLoaded", () => {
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
        const labels = ["Sensor membaca", "ESP8266 mengirim", "Server memvalidasi", "Menampilkan diagnosis"];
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

    const locationButton = document.querySelector("[data-geolocation-button]");
    const locationStatus = document.querySelector("[data-geolocation-status]");
    const latitudeInput = document.getElementById("lat");
    const longitudeInput = document.getElementById("lng");
    const sourceLocationMap = document.querySelector("[data-source-location-map]");
    let locationMap = null;
    let locationMarker = null;
    const updateLocationMarker = (centerMap = false) => {
      if (!locationMap || !latitudeInput || !longitudeInput) return;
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
        if (locationMarker) {
          locationMap.removeLayer(locationMarker);
          locationMarker = null;
        }
        return;
      }
      const coordinates = [latitude, longitude];
      if (!locationMarker) {
        locationMarker = window.L.marker(coordinates, { draggable: true }).addTo(locationMap);
        locationMarker.on("dragend", () => {
          const point = locationMarker.getLatLng();
          latitudeInput.value = point.lat.toFixed(7);
          longitudeInput.value = point.lng.toFixed(7);
        });
      } else {
        locationMarker.setLatLng(coordinates);
      }
      if (centerMap) locationMap.setView(coordinates, 16);
    };
    if (sourceLocationMap && window.L) {
      locationMap = window.L.map(sourceLocationMap).setView([-2.5, 118], 5);
      window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution: "&copy; OpenStreetMap contributors",
      }).addTo(locationMap);
      locationMap.on("click", (event) => {
        latitudeInput.value = event.latlng.lat.toFixed(7);
        longitudeInput.value = event.latlng.lng.toFixed(7);
        updateLocationMarker();
      });
      updateLocationMarker(true);
      [latitudeInput, longitudeInput].forEach((input) => {
        input.addEventListener("input", () => updateLocationMarker());
      });
      window.setTimeout(() => locationMap.invalidateSize(), 0);
    }
    if (locationButton && locationStatus && latitudeInput && longitudeInput) {
      const geolocation = navigator.geolocation;
      if (!geolocation) {
        locationButton.disabled = true;
        locationStatus.textContent = "Browser ini belum mendukung pengambilan lokasi.";
      } else {
        locationButton.addEventListener("click", () => {
          locationButton.disabled = true;
          locationStatus.textContent = "Sedang mengambil lokasi perangkat…";
          geolocation.getCurrentPosition(
            (position) => {
              latitudeInput.value = position.coords.latitude.toFixed(7);
              longitudeInput.value = position.coords.longitude.toFixed(7);
              updateLocationMarker(true);
              locationStatus.textContent = "Lokasi berhasil diisi dan pin peta dipindahkan. Periksa kembali sebelum menyimpan.";
              locationButton.disabled = false;
            },
            (error) => {
              const messages = {
                1: "Izin lokasi ditolak. Anda tetap dapat mengisi koordinat secara manual.",
                2: "Lokasi belum tersedia. Coba lagi atau isi koordinat secara manual.",
                3: "Pengambilan lokasi terlalu lama. Coba lagi atau isi koordinat secara manual.",
              };
              locationStatus.textContent = messages[error.code]
                || "Lokasi tidak dapat diambil. Silakan isi koordinat secara manual.";
              locationButton.disabled = false;
            },
            { enableHighAccuracy: true, timeout: 12000, maximumAge: 30000 },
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
      const cards = Array.from(document.querySelectorAll("[data-source-card]"));
      const emptyState = document.querySelector("[data-source-empty]");
      const resultCount = document.querySelector("[data-source-result-count]");
      const hideTimers = new WeakMap();
      if (filterToggle && advancedFilters) {
        filterToggle.addEventListener("click", () => {
          const opening = filterToggle.getAttribute("aria-expanded") !== "true";
          filterToggle.setAttribute("aria-expanded", String(opening));
          if (opening) {
            advancedFilters.hidden = false;
            advancedFilters.classList.add("is-open");
            if (window.gsap && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
              window.gsap.fromTo(advancedFilters, { height: 0, autoAlpha: 0 }, {
                height: "auto",
                autoAlpha: 1,
                duration: .32,
                ease: "power3.out",
                clearProps: "height,opacity,visibility"
              });
            }
          } else {
            advancedFilters.classList.remove("is-open");
            const finishClose = () => { advancedFilters.hidden = true; };
            if (window.gsap && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
              window.gsap.to(advancedFilters, {
                height: 0,
                autoAlpha: 0,
                duration: .24,
                ease: "power2.in",
                onComplete: finishClose
              });
            } else {
              window.setTimeout(finishClose, 280);
            }
          }
        });
      }
      const applySourceFilter = () => {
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
        if (resultCount) resultCount.textContent = `${visibleCount} sumber`;
        document.dispatchEvent(new CustomEvent("aquatrace:source-filter", {
          detail: { query: searchTerm, status: selectedStatus }
        }));
      };
      sourceFilter.addEventListener("input", applySourceFilter);
      sourceFilter.addEventListener("change", applySourceFilter);
      sourceFilter.addEventListener("reset", () => window.setTimeout(applySourceFilter, 0));
    }

    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const gsap = window.gsap;
    if (gsap) document.documentElement.classList.add("gsap-ready");
    if (gsap && !prefersReducedMotion) {
      if (window.ScrollTrigger) gsap.registerPlugin(window.ScrollTrigger);

      const pageIntros = gsap.utils.toArray(
        ".staff-main .dashboard-intro, .citizen-content .dashboard-intro, .auth-aside, .auth-card, .workspace-metrics .metric-card, .citizen-metrics .metric-card"
      );
      if (pageIntros.length) {
        gsap.fromTo(pageIntros, { autoAlpha: 0, y: 22 }, {
          autoAlpha: 1,
          y: 0,
          duration: .6,
          stagger: .08,
          ease: "power3.out",
          clearProps: "opacity,visibility,transform"
        });
      }

      const publicHero = document.querySelector(".public-hero");
      const statusCards = gsap.utils.toArray("[data-public-status-card]");
      if (publicHero) {
        const intro = gsap.timeline({ defaults: { duration: .6, ease: "power3.out" } });
        intro
          .from(".public-hero-copy .public-hero-topline", { autoAlpha: 0, y: 18 })
          .from(".public-hero h1", { autoAlpha: 0, y: 28, scale: .97 }, "-=.36")
          .from(".public-hero .lead", { autoAlpha: 0, y: 22 }, "-=.36")
          .from(".public-hero-action", { autoAlpha: 0, y: 16, scale: .96 }, "-=.32")
          .from(statusCards, { autoAlpha: 0, y: 30, scale: .94, stagger: .11 }, "-=.12");
      }

      gsap.utils.toArray("[data-count-up]").forEach((element) => {
        const target = Number(element.dataset.countUp);
        if (!Number.isFinite(target)) return;
        const decimals = Number(element.dataset.countDecimals || 0);
        const suffix = element.dataset.countSuffix || "";
        const counter = { value: 0 };
        gsap.to(counter, {
          value: target,
          duration: 1.15,
          delay: publicHero ? .75 : .1,
          ease: "power3.out",
          onUpdate: () => { element.textContent = `${counter.value.toFixed(decimals)}${suffix}`; }
        });
      });

      if (window.ScrollTrigger) {
        gsap.utils.toArray(".visual-card, .public-source-card, .workspace-activity .panel").forEach((element) => {
          gsap.from(element, {
            autoAlpha: 0,
            y: 26,
            duration: .6,
            ease: "power3.out",
            immediateRender: false,
            scrollTrigger: { trigger: element, start: "top bottom", once: true }
          });
        });
      }

      gsap.utils.toArray(".public-bubbles span").forEach((bubble) => {
        const duration = gsap.utils.random(8, 15);
        gsap.fromTo(bubble, {
          y: "14vh",
          x: gsap.utils.random(-14, 14),
          autoAlpha: 0
        }, {
          y: "-115vh",
          x: `+=${gsap.utils.random(-20, 20)}`,
          autoAlpha: gsap.utils.random(.35, .8),
          duration,
          delay: gsap.utils.random(0, duration),
          repeat: -1,
          ease: "none"
        });
      });
    } else if (!prefersReducedMotion && "IntersectionObserver" in window) {
      const revealObserver = new IntersectionObserver((entries, observer) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          entry.target.classList.add("is-revealed");
          observer.unobserve(entry.target);
        });
      }, { threshold: 0.08, rootMargin: "0px 0px -24px 0px" });
      document.querySelectorAll(".dashboard-intro, .metric-card, .visual-card, .public-status-card, .public-source-card, .form-card, .auth-aside").forEach((target) => {
        target.classList.add("fallback-reveal");
        revealObserver.observe(target);
      });
    }

    if (!gsap && !prefersReducedMotion) {
      document.querySelectorAll("[data-count-up]").forEach((element) => {
        const target = Number(element.dataset.countUp);
        if (!Number.isFinite(target)) return;
        const suffix = element.dataset.countSuffix || "";
        const decimals = Number(element.dataset.countDecimals || 0);
        const startedAt = performance.now();
        const animate = (now) => {
          const progress = Math.min((now - startedAt) / 850, 1);
          const eased = 1 - (1 - progress) ** 3;
          const current = Math.round(target * eased * (10 ** decimals)) / (10 ** decimals);
          element.textContent = `${current.toFixed(decimals)}${suffix}`;
          if (progress < 1) window.requestAnimationFrame(animate);
        };
        element.textContent = `${(0).toFixed(decimals)}${suffix}`;
        window.requestAnimationFrame(animate);
      });
    }

    if (
      !window.matchMedia("(prefers-reduced-motion: reduce)").matches &&
      window.matchMedia("(hover: hover) and (pointer: fine)").matches
    ) {
      document.querySelectorAll(".metric-card, .highlight-card, .visual-card, .public-kpi-card, .public-filter, .public-source-card").forEach((card) => {
        card.classList.add("has-tilt");
        card.addEventListener("pointermove", (event) => {
          const bounds = card.getBoundingClientRect();
          const x = (event.clientX - bounds.left) / bounds.width;
          const y = (event.clientY - bounds.top) / bounds.height;
          card.style.setProperty("--tilt-x", `${(0.5 - y) * 7}deg`);
          card.style.setProperty("--tilt-y", `${(x - 0.5) * 9}deg`);
          card.style.setProperty("--glare-x", `${x * 100}%`);
          card.style.setProperty("--glare-y", `${y * 100}%`);
        });
        card.addEventListener("pointerleave", () => {
          card.style.setProperty("--tilt-x", "0deg");
          card.style.setProperty("--tilt-y", "0deg");
        });
      });

      document.querySelectorAll("[data-water-orb]").forEach((orb) => {
        const visual = orb.closest(".auth-visual");
        if (!visual) return;
        visual.addEventListener("pointermove", (event) => {
          const bounds = visual.getBoundingClientRect();
          const x = (event.clientX - bounds.left) / bounds.width;
          const y = (event.clientY - bounds.top) / bounds.height;
          orb.style.setProperty("--orb-tilt-x", `${(0.5 - y) * 12}deg`);
          orb.style.setProperty("--orb-tilt-y", `${(x - 0.5) * 14}deg`);
        });
        visual.addEventListener("pointerleave", () => {
          orb.style.setProperty("--orb-tilt-x", "0deg");
          orb.style.setProperty("--orb-tilt-y", "0deg");
        });
      });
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
