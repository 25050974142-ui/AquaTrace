(() => {
  function setIndicator(root, state) {
    const indicator = root.querySelector("[data-live-indicator]");
    if (!indicator) return;
    indicator.dataset.liveState = state;
    indicator.classList.toggle("is-live", state === "live");
    const label = indicator.querySelector("[data-live-label]");
    if (label) {
      label.textContent = state === "live"
        ? "Live"
        : state === "polling"
          ? "Polling"
          : "Menyambung ulang";
    }
  }

  function publish(root, payload) {
    document.dispatchEvent(new CustomEvent("aquatrace:live-update", {
      detail: {
        kind: root.dataset.liveKind,
        data: payload
      }
    }));
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("[data-live-stream-url][data-live-fallback-url]").forEach((root) => {
      const interval = Math.max(1000, Number(root.dataset.livePollMs) || 15000);
      let fallbackTimer = null;
      let fallbackPending = false;
      let eventSource = null;
      const poll = async () => {
        if (fallbackPending) return;
        fallbackPending = true;
        try {
          const response = await fetch(root.dataset.liveFallbackUrl, {
            headers: { Accept: "application/json" },
            credentials: "same-origin",
            cache: "no-store"
          });
          if (!response.ok) throw new Error(`HTTP ${response.status}`);
          const payload = await response.json();
          publish(root, payload.data || payload);
          setIndicator(root, "polling");
        } catch (_error) {
          setIndicator(root, "connecting");
        } finally {
          fallbackPending = false;
        }
      };
      const startFallback = () => {
        if (fallbackTimer !== null) return;
        setIndicator(root, "polling");
        poll();
        fallbackTimer = window.setInterval(poll, interval);
      };

      if ("EventSource" in window) {
        eventSource = new EventSource(root.dataset.liveStreamUrl);
        eventSource.addEventListener("open", () => {
          if (fallbackTimer !== null) {
            window.clearInterval(fallbackTimer);
            fallbackTimer = null;
          }
          setIndicator(root, "live");
        });
        eventSource.addEventListener("update", (event) => {
          try {
            publish(root, JSON.parse(event.data));
            setIndicator(root, "live");
          } catch (_error) {
            setIndicator(root, "connecting");
          }
        });
        eventSource.addEventListener("error", startFallback);
      } else {
        startFallback();
      }

      window.addEventListener("pagehide", () => {
        if (eventSource) eventSource.close();
        if (fallbackTimer !== null) window.clearInterval(fallbackTimer);
      }, { once: true });
    });
  });
})();
