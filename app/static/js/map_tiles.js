(() => {
  if (!window.L) return;

  const attribution = '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap contributors</a> &copy; <a href="https://carto.com/attributions" target="_blank" rel="noopener noreferrer">CARTO</a>';

  const createGridLayer = (map) => window.L.GridLayer.extend({
    createTile(coords) {
      const tile = document.createElement("canvas");
      const size = this.getTileSize();
      tile.width = size.x;
      tile.height = size.y;
      const context = tile.getContext("2d");
      if (!context) return tile;

      context.fillStyle = "#edf6f6";
      context.fillRect(0, 0, size.x, size.y);
      context.strokeStyle = "rgba(2, 132, 199, 0.13)";
      context.lineWidth = 1;
      for (let offset = 0; offset <= size.x; offset += 32) {
        context.beginPath();
        context.moveTo(offset, 0);
        context.lineTo(offset, size.y);
        context.stroke();
        context.beginPath();
        context.moveTo(0, offset);
        context.lineTo(size.x, offset);
        context.stroke();
      }

      const center = map.unproject(
        [coords.x * size.x + size.x / 2, coords.y * size.y + size.y / 2],
        coords.z
      );
      context.fillStyle = "rgba(11, 79, 108, 0.66)";
      context.font = "11px sans-serif";
      context.fillText(
        `${center.lat.toFixed(3)}, ${center.lng.toFixed(3)}`,
        10,
        size.y - 12
      );
      return tile;
    }
  });

  window.aquaTraceMapBaseLayer = (map, onStatus = () => {}) => {
    const tileLayer = window.L.tileLayer(
      "https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png",
      {
        attribution,
        subdomains: "abcd",
        maxZoom: 19,
        crossOrigin: true
      }
    );
    const gridLayer = new (createGridLayer(map))({
      tileSize: 256,
      attribution: "Latar koordinat lokal AquaTrace"
    });
    let usingFallback = false;
    let tileErrors = 0;
    let tileLoads = 0;

    const useGrid = () => {
      if (usingFallback) return;
      usingFallback = true;
      map.removeLayer(tileLayer);
      gridLayer.addTo(map);
      onStatus("Peta dasar tidak tersedia. Grid koordinat lokal sedang digunakan.");
    };
    const restoreTiles = () => {
      if (!usingFallback) return;
      usingFallback = false;
      map.removeLayer(gridLayer);
      tileErrors = 0;
      tileLoads = 0;
      tileLayer.addTo(map);
      onStatus("Mencoba memuat kembali peta geografis…");
    };

    tileLayer.on("tileload", () => {
      tileLoads += 1;
      if (!usingFallback) {
        onStatus("Peta geografis Carto · OpenStreetMap.");
      }
    });
    tileLayer.on("tileerror", () => {
      tileErrors += 1;
      if (tileErrors >= 3 && tileLoads === 0) useGrid();
    });

    if (navigator.onLine === false) {
      useGrid();
    } else {
      tileLayer.addTo(map);
    }
    window.addEventListener("online", restoreTiles);
    window.addEventListener("offline", useGrid);

    return {
      tileLayer,
      gridLayer,
      useGrid,
      restoreTiles
    };
  };
})();
