(() => {
  const SVG_NS = "http://www.w3.org/2000/svg";
  const statusStyles = {
    BERSIH: ["Bersih", "check_circle", "status-clean"],
    WASPADA: ["Waspada", "warning", "status-warning"],
    TIDAK_LAYAK: ["Tidak layak", "cancel", "status-critical"],
    belum_diuji: ["Belum diuji", "pending", "status-neutral"],
    belum_ada: ["Belum ada data", "sensors_off", "status-neutral"],
    belum_diklasifikasikan: ["Belum diklasifikasikan", "info", "status-neutral"],
    menunggu: ["Menunggu", "schedule", "status-neutral"],
    antri: ["Antrean", "schedule", "status-neutral"],
    diproses: ["Diproses", "progress_activity", "status-info"],
    selesai: ["Selesai", "task_alt", "status-clean"],
    online: ["Online", "sensors", "status-clean"],
    offline: ["Offline", "sensors_off", "status-neutral"],
    aktif: ["Aktif", "check_circle", "status-clean"],
    nonaktif: ["Nonaktif", "pause_circle", "status-neutral"]
  };
  const fieldLabels = {
    ph: "pH",
    kekeruhan_ntu: "Kekeruhan",
    tds_mgl: "TDS",
    sisa_klorin_mgl: "Sisa klorin"
  };

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function icon(name, className) {
    const node = element("span", `material-symbols-outlined${className ? ` ${className}` : ""}`, name);
    node.setAttribute("aria-hidden", "true");
    return node;
  }

  function statusBadge(value) {
    const normalized = value || "belum_ada";
    const [label, symbol, className] = statusStyles[normalized] || [
      normalized.replaceAll("_", " "),
      "info",
      "status-neutral"
    ];
    const badge = element("span", `status-badge ${className}`);
    badge.setAttribute("aria-label", `Status: ${label}`);
    badge.append(icon(symbol), document.createTextNode(label));
    return badge;
  }

  function message(className, text, role = "status") {
    const node = element("div", className, text);
    node.setAttribute("role", role);
    return node;
  }

  function showError(root, retry) {
    const content = root.querySelector(".visual-content");
    content.replaceChildren();
    const error = message(
      "visual-error",
      "Informasi belum dapat ditampilkan. Coba lagi atau muat ulang halaman.",
      "alert"
    );
    error.prepend(icon("error"));
    const button = element("button", "button button-secondary", "Coba lagi");
    button.type = "button";
    button.addEventListener("click", retry);
    error.append(document.createTextNode(" "), button);
    content.append(error);
  }

  function renderQueue(root, data) {
    const content = root.querySelector(".visual-content");
    const priority = data.priority || [];
    const regular = data.regular || [];
    if (!priority.length && !regular.length) {
      content.replaceChildren(message("visual-empty", "Belum ada sampel yang menunggu pemeriksaan. Sampel baru akan tampil setelah laporan masuk."));
      return;
    }
    const lanes = element("div", "queue-lanes");
    [
      ["Prioritas", priority],
      ["Reguler", regular]
    ].forEach(([title, items]) => {
      const lane = element("section", "queue-lane");
      lane.setAttribute("aria-label", `${title}, ${items.length} sampel`);
      const heading = element("h3", "", title);
      heading.append(element("span", "tag", items.length));
      lane.append(heading);
      if (!items.length) {
        lane.append(message("visual-empty", "Belum ada sampel."));
      } else {
        const list = element("div", "queue-items");
        items.forEach((item, index) => {
          const card = element("article", `queue-item${data.front && data.front.id === item.id ? " is-front" : ""}`);
          const name = element("strong", "", `Sampel #${item.id} · ${item.source_name || "Sumber"}`);
          card.append(name);
          if (data.front && data.front.id === item.id) {
            const front = element("span", "visual-top-chip", "BERIKUTNYA");
            front.setAttribute("aria-label", "Sampel berikutnya");
            card.append(front);
          }
          if (item.status) card.append(statusBadge(item.status));
          if (item.position) card.append(element("p", "muted", `Posisi #${item.position}`));
          if (data.rear && data.rear.id === item.id && (!data.front || data.rear.id !== data.front.id)) {
            card.append(element("span", "structure-marker", "TERAKHIR"));
          }
          list.append(card);
        });
        lane.append(list);
      }
      lanes.append(lane);
    });
    content.replaceChildren(lanes);
  }

  function renderStack(root, data) {
    const content = root.querySelector(".visual-content");
    const items = data.items || [];
    if (!items.length) {
      content.replaceChildren(message("visual-empty", "Belum ada data untuk ditampilkan. Selesaikan langkah pemeriksaan agar catatan muncul di sini."));
      return;
    }
    const list = element("div", "stack-list");
    items.forEach((item, index) => {
      const card = element("article", `stack-item${index === 0 ? " is-top" : ""}`);
      if (index === 0) card.append(element("span", "structure-marker stack-top-label", "TERBARU"));
      if (item.field) {
        card.append(element("strong", "", fieldLabels[item.field] || item.field));
        card.append(document.createTextNode(`: ${item.value}`));
      } else {
        card.append(element("strong", "", item.action || "Aksi"));
        if (item.created_at) card.append(element("p", "muted", item.created_at));
      }
      list.append(card);
    });
    content.replaceChildren(list);
  }

  function renderLinkedList(root, data) {
    const content = root.querySelector(".visual-content");
    const entries = data.entries || [];
    if (!entries.length) {
      content.replaceChildren(message("visual-empty", "Belum ada hasil pengujian pada sumber ini. Hasil akan tampil setelah pemeriksaan pertama selesai."));
      return;
    }
    const list = element("div", "linked-list");
    entries.forEach((entry, index) => {
      const wrap = element("div", "list-node-wrap");
      const card = element("article", "list-node");
      const endpoints = element("div", "actions");
      if (index === 0) endpoints.append(element("span", "list-end", "AWAL"));
      if (index === entries.length - 1) endpoints.append(element("span", "list-end", "TERAKHIR"));
      if (endpoints.childNodes.length) card.append(endpoints);
      card.append(element("strong", "", `#${entry.id}`));
      const metrics = element("p", "mono", `pH ${entry.ph ?? "—"} · ${entry.kekeruhan_ntu ?? "—"} NTU · ${entry.tds_mgl ?? "—"} mg/L · Sisa klorin ${entry.sisa_klorin_mgl ?? "—"} mg/L`);
      const provenance = element(
        "span",
        `tag provenance-badge ${entry.is_simulated ? "provenance-simulated" : "provenance-real"}`,
        entry.is_simulated ? "Simulasi" : `Data nyata (sumber: ${entry.source_data})`
      );
      card.append(
        metrics,
        provenance,
        statusBadge(entry.status || "belum_diklasifikasikan")
      );
      if (entry.review_status_label) {
        card.append(element("p", "muted", `Status hasil: ${entry.review_status_label}`));
      }
      if (entry.reference) card.append(element("p", "muted", `Referensi: ${entry.reference}`));
      if (entry.created_at) card.append(element("p", "muted", entry.created_at));
      wrap.append(card);
      if (index < entries.length - 1) wrap.append(icon("arrow_forward", "list-arrow"));
      list.append(wrap);
    });
    content.replaceChildren(list);
  }

  function renderDecisionTree(root, data) {
    const content = root.querySelector(".visual-content");
    const rootNode = data.root;
    if (!rootNode) {
      content.replaceChildren(message("visual-empty", "Alur penilaian belum tersedia. Periksa kembali nilai yang dimasukkan."));
      return;
    }
    const tree = element("div", "tree-list");
    const trace = (data.evaluation && data.evaluation.trace) || [];
    const comparisons = trace.filter((line) => line.includes(" terpenuhi)") || line.includes(" tidak terpenuhi)"));
    let comparisonIndex = 0;
    const markEvaluation = (node) => {
      if (!node || node.type === "verdict") return;
      const line = comparisons[comparisonIndex++];
      if (line) {
        node.highlighted = line.includes("(terpenuhi)") ? "true" : "false";
        markEvaluation(node.highlighted === "true" ? node.true : node.false);
      }
    };
    if (data.evaluation) markEvaluation(rootNode);
    if (data.evaluation) {
      let evaluatedLeaf = rootNode;
      while (evaluatedLeaf && evaluatedLeaf.type !== "verdict") {
        evaluatedLeaf = evaluatedLeaf[evaluatedLeaf.highlighted || "false"];
      }
      if (evaluatedLeaf) evaluatedLeaf.highlighted = true;
    }
    const build = (node) => {
      if (!node) return element("div", "tree-node", "Langkah penilaian tidak tersedia");
      const container = element("div", "tree-node");
      if (node.type === "verdict") {
        const verdict = element(`div`, `tree-verdict${node.highlighted ? " is-highlighted" : ""}`);
        verdict.append(statusBadge(node.verdict), document.createTextNode(node.message || ""));
        container.append(verdict);
        return container;
      }
      const title = `${fieldLabels[node.feature] || node.feature} ${node.operator} ${node.threshold}`;
      container.append(element("div", "tree-condition", title));
      const branches = element("div", "tree-branches");
      [["Jika ya", node.true, "true"], ["Jika tidak", node.false, "false"]].forEach(([label, child, outcome]) => {
        const branch = element("section", `tree-branch${node.highlighted === outcome ? " is-highlighted" : ""}`);
        branch.append(element("span", "tree-branch-label", label), build(child));
        branches.append(branch);
      });
      container.append(branches);
      return container;
    };
    tree.append(build(rootNode));
    if (data.thresholds && data.thresholds.is_example) {
      tree.append(message("tree-caveat", "Ambang diagnosis adalah nilai screening, bukan baku mutu resmi."));
    }
    if (data.evaluation) {
      const result = element("section", "panel");
      result.append(element("h3", "", "Hasil evaluasi"));
      result.append(statusBadge(data.evaluation.verdict));
      (data.evaluation.trace || []).forEach((line) => result.append(element("p", "muted", line)));
      tree.append(result);
    }
    content.replaceChildren(tree);
  }

  function renderRegionTree(root, data) {
    const content = root.querySelector(".visual-content");
    const treeRoot = data.root;
    if (!treeRoot) {
      content.replaceChildren(message("visual-empty", "Belum ada data wilayah untuk ditampilkan."));
      return;
    }
    const build = (node) => {
      const type = node.type || "region";
      const title = node.nama || node.name || (type === "root" ? "Wilayah" : `Node ${type}`);
      const card = element("div", "tree-node");
      const heading = element("strong", "", title);
      card.append(heading);
      if (node.level) card.append(element("span", "tag", node.level));
      if (type === "source" && node.sumber_data) {
        card.append(element(
          "span",
          `tag provenance-badge ${node.is_simulated ? "provenance-simulated" : "provenance-real"}`,
          node.is_simulated ? "Simulasi" : `Data nyata (sumber: ${node.sumber_data})`
        ));
        if (!node.region_known) {
          card.append(element("span", "tag", "Wilayah belum diverifikasi"));
        }
      }
      if (node.jumlah_tercemar !== undefined && type !== "source") card.append(element("p", "muted", `${node.jumlah_tercemar} sumber tercemar`));
      if (node.status) card.append(statusBadge(node.status));
      const children = node.children || [];
      if (children.length) {
        const branches = element("div", "tree-branches");
        children.forEach((child) => branches.append(build(child)));
        card.append(branches);
      }
      return card;
    };
    const tree = element("div", "tree-list");
    tree.append(element("div", "metric-card", `${data.contaminated_sources ?? 0} sumber tercemar menurut hasil lab`));
    tree.append(build(treeRoot));
    content.replaceChildren(tree);
  }

  function svgElement(tag, attributes = {}) {
    const node = document.createElementNS(SVG_NS, tag);
    Object.entries(attributes).forEach(([key, value]) => node.setAttribute(key, value));
    return node;
  }

  function wrapGraphLabel(value, maxLength = 28, maxLines = 3) {
    const words = String(value || "Sumber tanpa nama").trim().split(/\s+/);
    const lines = [];
    let line = "";
    words.forEach((word) => {
      const chunks = word.length > maxLength
        ? word.match(new RegExp(`.{1,${maxLength}}`, "g")) || [word]
        : [word];
      chunks.forEach((chunk) => {
        const next = line ? `${line} ${chunk}` : chunk;
        if (next.length > maxLength && line) {
          lines.push(line);
          line = chunk;
        } else {
          line = next;
        }
      });
    });
    if (line) lines.push(line);
    if (lines.length > maxLines) {
      lines.length = maxLines;
      const lastLine = lines[maxLines - 1];
      lines[maxLines - 1] = `${lastLine.slice(0, maxLength - 1).trimEnd()}…`;
    }
    return lines;
  }

  function roundedPolylinePath(points, radius = 22) {
    const vertices = points.filter((point, index) => (
      index === 0
      || Math.hypot(point.x - points[index - 1].x, point.y - points[index - 1].y) > .1
    ));
    if (vertices.length < 2) return "";
    let path = `M ${vertices[0].x} ${vertices[0].y}`;
    for (let index = 1; index < vertices.length - 1; index += 1) {
      const previous = vertices[index - 1];
      const corner = vertices[index];
      const next = vertices[index + 1];
      const previousLength = Math.hypot(corner.x - previous.x, corner.y - previous.y);
      const nextLength = Math.hypot(next.x - corner.x, next.y - corner.y);
      const rounding = Math.min(radius, previousLength / 2, nextLength / 2);
      const before = {
        x: corner.x + (previous.x - corner.x) * rounding / previousLength,
        y: corner.y + (previous.y - corner.y) * rounding / previousLength
      };
      const after = {
        x: corner.x + (next.x - corner.x) * rounding / nextLength,
        y: corner.y + (next.y - corner.y) * rounding / nextLength
      };
      path += ` L ${before.x} ${before.y} Q ${corner.x} ${corner.y} ${after.x} ${after.y}`;
    }
    const last = vertices[vertices.length - 1];
    return `${path} L ${last.x} ${last.y}`;
  }

  function buildLayeredPositions(nodes, edges) {
    const nodeOrder = new Map(nodes.map((node, index) => [node.id, index]));
    const validIds = new Set(nodeOrder.keys());
    const outgoing = new Map(nodes.map((node) => [node.id, []]));
    const incoming = new Map(nodes.map((node) => [node.id, []]));
    const neighbors = new Map(nodes.map((node) => [node.id, new Set()]));
    edges.forEach((edge) => {
      if (!validIds.has(edge.from) || !validIds.has(edge.to)) return;
      outgoing.get(edge.from).push(edge.to);
      incoming.get(edge.to).push(edge.from);
      neighbors.get(edge.from).add(edge.to);
      neighbors.get(edge.to).add(edge.from);
    });

    const components = [];
    const visited = new Set();
    nodes.forEach((node) => {
      if (visited.has(node.id)) return;
      const component = [];
      const pending = [node.id];
      visited.add(node.id);
      while (pending.length) {
        const current = pending.pop();
        component.push(current);
        neighbors.get(current).forEach((neighbor) => {
          if (visited.has(neighbor)) return;
          visited.add(neighbor);
          pending.push(neighbor);
        });
      }
      component.sort((left, right) => nodeOrder.get(left) - nodeOrder.get(right));
      components.push(component);
    });

    const positions = new Map();
    const layerGap = 300;
    const nodeGap = 140;
    let verticalOffset = 0;
    let deepestLayer = 0;
    components.forEach((component) => {
      const componentIds = new Set(component);
      const indegree = new Map(component.map((id) => [
        id,
        incoming.get(id).filter((parent) => componentIds.has(parent)).length
      ]));
      const layers = new Map(component.map((id) => [id, 0]));
      const queue = component.filter((id) => indegree.get(id) === 0);
      const processed = new Set();
      while (queue.length) {
        const current = queue.shift();
        processed.add(current);
        outgoing.get(current).forEach((child) => {
          if (!componentIds.has(child)) return;
          layers.set(child, Math.max(layers.get(child), layers.get(current) + 1));
          indegree.set(child, indegree.get(child) - 1);
          if (indegree.get(child) === 0) queue.push(child);
        });
      }
      const maxLayer = [...layers.values()].reduce((max, layer) => Math.max(max, layer), 0);
      component.forEach((id) => {
        if (!processed.has(id)) layers.set(id, maxLayer + 1);
      });

      const layerNodes = new Map();
      layers.forEach((layer, id) => {
        if (!layerNodes.has(layer)) layerNodes.set(layer, []);
        layerNodes.get(layer).push(id);
      });
      const layerOrder = new Map();
      [...layerNodes.keys()].sort((left, right) => left - right).forEach((layer) => {
        const ids = layerNodes.get(layer);
        const averageParentOrder = (id) => {
          const parents = incoming.get(id).filter((parent) => (
            componentIds.has(parent) && layers.get(parent) < layer
          ));
          if (!parents.length) return nodeOrder.get(id);
          return parents.reduce(
            (sum, parent) => sum + (layerOrder.get(parent) ?? nodeOrder.get(parent)),
            0
          ) / parents.length;
        };
        ids.sort((left, right) => averageParentOrder(left) - averageParentOrder(right)
          || nodeOrder.get(left) - nodeOrder.get(right));
        ids.forEach((id, index) => layerOrder.set(id, index));
      });

      const largestLayer = [...layerNodes.values()].reduce(
        (largest, ids) => Math.max(largest, ids.length),
        1
      );
      layerNodes.forEach((ids, layer) => {
        ids.forEach((id, index) => positions.set(id, {
          x: 110 + layer * layerGap,
          y: verticalOffset + 50 + index * nodeGap + (largestLayer - ids.length) * nodeGap / 2,
          layer
        }));
      });
      deepestLayer = Math.max(deepestLayer, ...layerNodes.keys());
      verticalOffset += Math.max(220, largestLayer * nodeGap + 100) + 70;
    });
    return {
      positions,
      width: Math.max(900, 110 + deepestLayer * layerGap + 180),
      height: Math.max(250, verticalOffset - 70)
    };
  }

  function renderGraph(root, data) {
    const content = root.querySelector(".visual-content");
    const nodes = data.nodes || [];
    const edges = data.edges || [];
    if (!nodes.length) {
      content.replaceChildren(message("visual-empty", "Belum ada sumber untuk ditampilkan. Verifikasi sumber air agar dapat ditelusuri di sini."));
      return;
    }
    const { positions, width, height } = buildLayeredPositions(nodes, edges);
    const highlightedNodes = new Set(data.highlight_nodes || []);
    const highlightedEdges = new Set((data.highlight_edges || []).map((edge) => `${edge.from}:${edge.to}`));
    const scroll = element("div", "graph-scroll");
    scroll.tabIndex = 0;
    scroll.setAttribute("role", "region");
    scroll.setAttribute("aria-label", "Diagram jaringan sumber air. Geser untuk melihat seluruh diagram.");
    const toolbar = element("div", "graph-toolbar");
    const graphStatusFilters = element("div", "graph-status-filters");
    graphStatusFilters.setAttribute("role", "group");
    graphStatusFilters.setAttribute("aria-label", "Filter status jaringan");
    const graphStatusIndicator = element("span", "graph-status-indicator");
    graphStatusIndicator.setAttribute("aria-hidden", "true");
    graphStatusFilters.append(graphStatusIndicator);
    const graphStatusButtons = new Map();
    [
      ["", "Semua"],
      ["BERSIH", "Bersih"],
      ["WASPADA", "Waspada"],
      ["TIDAK_LAYAK", "Tidak layak"]
    ].forEach(([status, label]) => {
      const button = element("button", "graph-status-filter", label);
      button.type = "button";
      button.setAttribute("aria-pressed", String(!status));
      button.dataset.graphStatus = status;
      graphStatusFilters.append(button);
      graphStatusButtons.set(status, button);
    });
    const viewSwitch = element("div", "graph-view-switch");
    viewSwitch.setAttribute("role", "tablist");
    viewSwitch.setAttribute("aria-label", "Tampilan jaringan");
    const tabIndicator = element("span", "graph-tab-indicator");
    const diagramTab = element("button", "graph-view-tab is-active", "Diagram Jaringan");
    const mapTab = element("button", "graph-view-tab", "Peta Lokasi");
    const diagramId = `${root.dataset.visualId || "graph"}-diagram`;
    const mapId = `${root.dataset.visualId || "graph"}-map`;
    diagramTab.id = `${diagramId}-tab`;
    mapTab.id = `${mapId}-tab`;
    diagramTab.setAttribute("aria-controls", diagramId);
    mapTab.setAttribute("aria-controls", mapId);
    [diagramTab, mapTab].forEach((tab) => {
      tab.type = "button";
      tab.setAttribute("role", "tab");
      tab.setAttribute("aria-selected", String(tab === diagramTab));
    });
    const diagramPane = element("div", "graph-pane is-active");
    diagramPane.id = diagramId;
    diagramPane.setAttribute("role", "tabpanel");
    diagramPane.setAttribute("aria-labelledby", diagramTab.id);
    const mapPane = element("div", "graph-pane graph-map-pane");
    mapPane.id = mapId;
    mapPane.setAttribute("role", "tabpanel");
    mapPane.setAttribute("aria-labelledby", mapTab.id);
    mapPane.hidden = true;
    viewSwitch.append(tabIndicator, diagramTab, mapTab);
    const viewSwitchHost = root.querySelector("[data-graph-view-switch-host]");
    if (viewSwitchHost) viewSwitchHost.replaceChildren(viewSwitch);
    const detailBackdrop = element("button", "graph-detail-backdrop");
    detailBackdrop.type = "button";
    detailBackdrop.setAttribute("aria-label", "Tutup detail titik pantau");
    detailBackdrop.hidden = true;
    const detailPanel = element("aside", "graph-detail graph-detail-drawer");
    detailPanel.setAttribute("role", "dialog");
    detailPanel.setAttribute("aria-modal", "true");
    detailPanel.setAttribute("aria-label", "Detail titik pantau");
    detailPanel.tabIndex = -1;
    detailPanel.hidden = true;
    const detailClose = element("button", "icon-button graph-detail-close");
    detailClose.type = "button";
    detailClose.setAttribute("aria-label", "Tutup detail");
    detailClose.append(icon("close"));
    const detailBody = element("div", "graph-detail-content");
    detailBody.setAttribute("aria-live", "polite");
    detailPanel.append(detailClose, detailBody);
    const tooltip = element("div", "graph-tooltip");
    tooltip.setAttribute("role", "tooltip");
    tooltip.hidden = true;
    const svg = svgElement("svg", {
      class: "graph-svg",
      viewBox: `0 0 ${width} ${height}`,
      width,
      height,
      role: "group",
      "aria-label": `Jaringan sumber air: ${nodes.length} sumber dan ${edges.length} hubungan`
    });
    svg.style.width = `${width}px`;
    svg.style.height = `${height}px`;
    const defs = svgElement("defs");
    const marker = svgElement("marker", {
      id: `arrow-${root.dataset.visualId || "graph"}`,
      markerWidth: "8",
      markerHeight: "8",
      refX: "7",
      refY: "4",
      orient: "auto",
      markerUnits: "strokeWidth"
    });
    marker.append(svgElement("path", { d: "M0,0 L8,4 L0,8 z", fill: "#9aa8b5" }));
    defs.append(marker);
    svg.append(defs);
    const viewport = svgElement("g");
    const arrowId = `arrow-${root.dataset.visualId || "graph"}`;
    const edgeElements = [];
    const edgeLabels = [];
    const nodeGroups = new Map();
    edges.forEach((edge, edgeIndex) => {
      const from = positions.get(edge.from);
      const to = positions.get(edge.to);
      if (!from || !to) return;
      const deltaX = to.x - from.x;
      let pathData;
      let labelX;
      let labelY;
      if (deltaX > 80) {
        const startX = from.x + 25;
        const endX = to.x - 30;
        const controlX = startX + (endX - startX) * .48;
        pathData = `M ${startX} ${from.y} C ${controlX} ${from.y}, ${controlX} ${to.y}, ${endX} ${to.y}`;
        labelX = (startX + endX) / 2;
        labelY = (from.y + to.y) / 2 - 9;
      } else {
        const startX = from.x + 25;
        const endX = to.x + 30;
        const railX = Math.max(from.x, to.x) + 60 + edgeIndex % 4 * 18;
        const laneY = Math.min(from.y, to.y) - 48 - edgeIndex % 3 * 18;
        pathData = roundedPolylinePath([
          { x: startX, y: from.y },
          { x: railX, y: from.y },
          { x: railX, y: laneY },
          { x: endX + 30, y: laneY },
          { x: endX, y: to.y }
        ]);
        labelX = (railX + endX) / 2;
        labelY = laneY;
      }
      const path = svgElement("path", {
        d: pathData,
        class: `graph-edge${highlightedEdges.has(`${edge.from}:${edge.to}`) ? " is-highlighted" : ""}`,
        "data-from": edge.from,
        "data-to": edge.to,
        "marker-end": `url(#${arrowId})`
      });
      const title = svgElement("title");
      title.textContent = `${edge.distance_km} km · ${edge.distance_source || "sumber jarak tidak tersedia"} · ${edge.verified ? "terverifikasi" : "belum diverifikasi"}`;
      path.append(title);
      viewport.append(path);
      const flow = svgElement("path", {
        d: pathData,
        class: "graph-flow",
        "data-from": edge.from,
        "data-to": edge.to
      });
      viewport.append(flow);
      edgeElements.push(path, flow);
      const edgeSource = edge.distance_source === "geometri_osm"
        ? "OSM"
        : edge.distance_source || "?";
      const edgeLabel = `${edge.distance_km} km · ${edgeSource}`;
      const labelWidth = Math.max(78, edgeLabel.length * 7.2 + 18);
      const labelGroup = svgElement("g", {
        class: "graph-edge-label-group",
        "data-from": edge.from,
        "data-to": edge.to
      });
      labelGroup.append(svgElement("rect", {
        x: labelX - labelWidth / 2,
        y: labelY - 12,
        width: labelWidth,
        height: 24,
        rx: 12,
        class: "graph-edge-label-bg"
      }));
      const label = svgElement("text", {
        x: labelX,
        y: labelY + 1,
        class: "graph-edge-label",
        "text-anchor": "middle"
      });
      label.textContent = edgeLabel;
      labelGroup.append(label);
      [path, labelGroup].forEach((edgeTarget) => {
        edgeTarget.addEventListener("pointerenter", () => focusGraphPath(edge.from));
        edgeTarget.addEventListener("pointerleave", () => focusGraphPath(selectedNodeId));
        edgeTarget.addEventListener("focus", () => focusGraphPath(edge.from));
        edgeTarget.addEventListener("blur", () => focusGraphPath(selectedNodeId));
        edgeTarget.addEventListener("click", () => {
          const sourceNode = nodes.find((node) => String(node.id) === String(edge.from));
          if (sourceNode) setNodeDetail(sourceNode, edgeTarget);
        });
      });
      viewport.append(labelGroup);
      edgeLabels.push(labelGroup);
    });
    nodes.forEach((node) => {
      const position = positions.get(node.id);
      const status = node.status;
      const readableStatus = statusStyles[status]?.[0] || node.status_label || "Belum ada data";
      const statusClass = status === "BERSIH" ? "is-clean" : status === "WASPADA" ? "is-warning" : status === "TIDAK_LAYAK" ? "is-critical" : "is-neutral";
      const nodeGroup = svgElement("g", {
        class: `graph-node-group ${statusClass}`,
        tabindex: "0",
        role: "button",
        "aria-label": `${node.name || "Sumber tanpa nama"} · ${readableStatus} · pilih untuk detail`,
        "aria-pressed": "false"
      });
      if (status === "WASPADA" || status === "TIDAK_LAYAK") {
        nodeGroup.append(svgElement("circle", {
          cx: position.x,
          cy: position.y,
          r: "29",
          class: "graph-node-pulse"
        }));
      }
      nodeGroup.append(svgElement("circle", {
        cx: position.x,
        cy: position.y,
        r: "30",
        class: "graph-node-ripple"
      }));
      if (highlightedNodes.has(node.id)) {
        nodeGroup.append(svgElement("circle", {
          cx: position.x,
          cy: position.y,
          r: "29",
          class: "graph-node-selection"
        }));
      }
      const circle = svgElement("circle", {
        cx: position.x,
        cy: position.y,
        r: "23",
        class: `graph-node ${statusClass}${highlightedNodes.has(node.id) ? " is-highlighted" : ""}`
      });
      const title = svgElement("title");
      const provenance = node.is_simulated
        ? "Simulasi"
        : `Data nyata · ${node.source_data || "sumber tidak diketahui"}`;
      title.textContent = `${node.name || "Sumber tanpa nama"} — ${readableStatus} — ${provenance}`;
      circle.append(title);
      nodeGroup.append(circle);
      const label = svgElement("text", {
        x: position.x,
        y: position.y + 48,
        class: "graph-node-label",
        "text-anchor": "middle",
        "aria-label": node.name || "Sumber tanpa nama"
      });
      const labelTitle = svgElement("title");
      labelTitle.textContent = node.name || "Sumber tanpa nama";
      label.append(labelTitle);
      wrapGraphLabel(node.name).forEach((line, lineIndex) => {
        const lineNode = svgElement("tspan", {
          x: position.x,
          dy: lineIndex === 0 ? 0 : 14
        });
        lineNode.textContent = line;
        label.append(lineNode);
      });
      nodeGroup.append(label);
      const provenanceLabel = svgElement("text", {
        x: position.x,
        y: position.y + 91,
        class: "graph-node-meta",
        "text-anchor": "middle"
      });
      provenanceLabel.textContent = provenance;
      nodeGroup.append(provenanceLabel);
      const statusLabel = svgElement("text", {
        x: position.x,
        y: position.y + 106,
        class: "graph-node-meta",
        "text-anchor": "middle"
      });
      statusLabel.textContent = readableStatus;
      nodeGroup.append(statusLabel);
      viewport.append(nodeGroup);
      nodeGroups.set(node.id, nodeGroup);
    });
    svg.append(viewport);
    scroll.append(svg);
    diagramPane.append(toolbar, scroll);
    const mapCanvas = element("div", "leaflet-map");
    mapCanvas.setAttribute("role", "application");
    mapCanvas.setAttribute("aria-label",     "Peta koordinat sumber air");
    const locatedNodes = nodes.filter((node) => (
      node.lat !== null && node.lat !== undefined
      && node.lng !== null && node.lng !== undefined
      && Number.isFinite(Number(node.lat)) && Number.isFinite(Number(node.lng))
    ));
    const mapNodeById = new Map(locatedNodes.map((node) => [node.id, node]));
    const mapMarkers = new Map();
    const mapEdgeLayers = [];
    let leafletMap = null;
    let graphFilter = { query: "", status: "", quickStatus: "" };
    let graphVisibleIds = new Set(nodes.map((node) => String(node.id)));
    let selectedNodeId = null;
    let showRiverPaths = true;
    const mapNote = element(
      "p",
      "map-note",
      `${locatedNodes.length} titik berkoordinat ditampilkan pada peta.`
    );
    const mapControls = element("div", "map-floating-controls");
    const mapLocationStatus = element("p", "map-location-status");
    mapLocationStatus.setAttribute("role", "status");
    mapLocationStatus.setAttribute("aria-live", "polite");
    const locateButton = element("button", "button button-secondary map-control-button", "Gunakan Lokasi Saya");
    locateButton.type = "button";
    let userLocationMarker = null;
    const distanceBetween = (first, second) => {
      const radians = (value) => value * Math.PI / 180;
      const latDelta = radians(second.lat - first.lat);
      const lngDelta = radians(second.lng - first.lng);
      const value = Math.sin(latDelta / 2) ** 2
        + Math.cos(radians(first.lat)) * Math.cos(radians(second.lat))
        * Math.sin(lngDelta / 2) ** 2;
      return 6371 * 2 * Math.atan2(Math.sqrt(value), Math.sqrt(1 - value));
    };
    const sortPublicSourceCards = (position) => {
      const grid = document.querySelector(".public-source-list .card-grid");
      if (!grid) return;
      const cards = [...grid.querySelectorAll("[data-source-card]")];
      const ranked = cards.map((card, index) => {
        const lat = Number(card.dataset.sourceLat);
        const lng = Number(card.dataset.sourceLng);
        const hasCoordinates = card.dataset.sourceLat !== ""
          && card.dataset.sourceLng !== ""
          && Number.isFinite(lat)
          && Number.isFinite(lng);
        const distance = hasCoordinates
          ? distanceBetween(position, { lat, lng })
          : Number.POSITIVE_INFINITY;
        const distanceText = card.querySelector("[data-source-distance]");
        if (distanceText) {
          distanceText.textContent = hasCoordinates
            ? `Jarak garis lurus: ${distance.toFixed(1)} km`
            : "Jarak tidak tersedia · koordinat belum tercatat";
        }
        return { card, distance, index };
      }).sort((first, second) => first.distance - second.distance || first.index - second.index);
      ranked.forEach(({ card }) => grid.append(card));
    };
    locateButton.addEventListener("click", () => {
      if (!navigator.geolocation) {
        mapLocationStatus.textContent = "Browser ini tidak menyediakan geolokasi. Anda tetap dapat memakai filter dan peta.";
        return;
      }
      locateButton.disabled = true;
      mapLocationStatus.textContent = "Meminta izin lokasi…";
      navigator.geolocation.getCurrentPosition(
        (position) => {
          const userPosition = {
            lat: position.coords.latitude,
            lng: position.coords.longitude
          };
          if (
            !Number.isFinite(userPosition.lat)
            || !Number.isFinite(userPosition.lng)
            || userPosition.lat < -90
            || userPosition.lat > 90
            || userPosition.lng < -180
            || userPosition.lng > 180
          ) {
            mapLocationStatus.textContent = "Koordinat lokasi tidak valid.";
            locateButton.disabled = false;
            return;
          }
          if (userLocationMarker) leafletMap.removeLayer(userLocationMarker);
          userLocationMarker = window.L.circleMarker(
            [userPosition.lat, userPosition.lng],
            { radius: 8, color: "#0284c7", fillColor: "#06b6d4", fillOpacity: .95 }
          ).addTo(leafletMap);
          userLocationMarker.bindTooltip("Lokasi Anda");
          sortPublicSourceCards(userPosition);
          mapLocationStatus.textContent = "Lokasi ditampilkan; kartu sumber diurutkan menurut jarak garis lurus.";
          leafletMap.flyTo(
            [userPosition.lat, userPosition.lng],
            Math.max(leafletMap.getZoom(), 11),
            { duration: .55 }
          );
          locateButton.disabled = false;
        },
        (error) => {
          mapLocationStatus.textContent = error.code === error.PERMISSION_DENIED
            ? "Izin lokasi ditolak. Anda tetap dapat memakai filter dan peta."
            : "Lokasi tidak dapat diperoleh. Periksa izin dan pengaturan lokasi perangkat.";
          locateButton.disabled = false;
        },
        { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 }
      );
    });
    const resetMapButton = element("button", "button button-secondary map-control-button", "Reset tampilan");
    resetMapButton.type = "button";
    resetMapButton.addEventListener("click", () => {
      if (!leafletMap || !locatedNodes.length) return;
      leafletMap.fitBounds(
        locatedNodes.map((node) => [Number(node.lat), Number(node.lng)]),
        { padding: [28, 28], maxZoom: 13 }
      );
    });
    const riverToggle = element("button", "button button-secondary map-control-button", "Jalur sungai");
    riverToggle.type = "button";
    riverToggle.setAttribute("aria-pressed", "true");
    riverToggle.addEventListener("click", () => {
      showRiverPaths = !showRiverPaths;
      riverToggle.setAttribute("aria-pressed", String(showRiverPaths));
      mapEdgeLayers.forEach(({ edge, line, arrow }) => {
        const visible = showRiverPaths
          && graphVisibleIds.has(String(edge.from))
          && graphVisibleIds.has(String(edge.to));
        line.setStyle({ opacity: visible ? (edge.potential_impact ? .9 : .78) : 0 });
        if (arrow) arrow.setOpacity(visible ? 1 : 0);
      });
      focusGraphPath(selectedNodeId);
    });
    mapControls.append(resetMapButton, riverToggle, locateButton);
    const legend = element("div", "graph-legend");
    ["BERSIH", "WASPADA", "TIDAK_LAYAK", "belum_diuji"].forEach((status) => {
      legend.append(statusBadge(status));
    });
    const riskLegend = element("span", "map-legend-risk");
    riskLegend.append(element("span", "map-legend-risk-line"), document.createTextNode("Jalur berisiko"));
    legend.append(riskLegend);
    mapPane.append(mapCanvas, mapControls, mapLocationStatus, legend, mapNote);
    const formatReading = (value, unit = "") => (
      value === null || value === undefined ? "Belum tersedia" : `${value}${unit}`
    );
    const nodeStatusLabel = (node) => (
      statusStyles[node.status]?.[0] || node.status_label || "Belum ada data"
    );
    let detailTrigger = null;
    let detailCloseTimer = null;
    const closeDetail = (restoreFocus = true) => {
      if (detailPanel.hidden) return;
      if (detailCloseTimer) window.clearTimeout(detailCloseTimer);
      detailBackdrop.classList.remove("is-visible");
      detailPanel.classList.remove("is-open");
      const finishClose = () => {
        detailBackdrop.hidden = true;
        detailPanel.hidden = true;
        if (restoreFocus && detailTrigger && document.contains(detailTrigger)) detailTrigger.focus();
        detailTrigger = null;
        detailCloseTimer = null;
      };
      const duration = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 390;
      detailCloseTimer = window.setTimeout(finishClose, duration);
    };
    const incomingNodes = new Map(nodes.map((node) => [node.id, []]));
    const outgoingNodes = new Map(nodes.map((node) => [node.id, []]));
    edges.forEach((edge) => {
      if (!incomingNodes.has(edge.to) || !outgoingNodes.has(edge.from)) return;
      incomingNodes.get(edge.to).push(edge.from);
      outgoingNodes.get(edge.from).push(edge.to);
    });
    const nodeIdByValue = new Map(nodes.map((node) => [String(node.id), node.id]));
    const relatedNodeIds = (nodeId, adjacency) => {
      const visited = new Set([String(nodeId)]);
      const pending = [nodeId];
      while (pending.length) {
        const current = pending.pop();
        (adjacency.get(current) || []).forEach((neighbor) => {
          const normalized = String(neighbor);
          if (visited.has(normalized)) return;
          visited.add(normalized);
          pending.push(nodeIdByValue.get(normalized));
        });
      }
      return visited;
    };
    const focusGraphPath = (nodeId) => {
      const connected = nodeId === null
        ? new Set()
        : new Set([
          ...relatedNodeIds(nodeId, incomingNodes),
          ...relatedNodeIds(nodeId, outgoingNodes)
        ]);
      nodeGroups.forEach((group, id) => {
        const selected = nodeId !== null && connected.has(String(id));
        group.classList.toggle("is-focused", selected && String(id) === String(nodeId));
        group.classList.toggle("is-dimmed", nodeId !== null && !selected);
      });
      edgeElements.forEach((edge) => {
        const connectedEdge = nodeId !== null
          && connected.has(edge.dataset.from)
          && connected.has(edge.dataset.to);
        edge.classList.toggle("is-connected", connectedEdge);
        edge.classList.toggle("is-dimmed", nodeId !== null && !connectedEdge);
      });
      edgeLabels.forEach((label) => {
        const connectedEdge = nodeId !== null
          && connected.has(label.dataset.from)
          && connected.has(label.dataset.to);
        label.classList.toggle("is-connected", connectedEdge);
      });
      mapMarkers.forEach((marker, id) => {
        const markerElement = marker.getElement();
        const selected = nodeId !== null && connected.has(String(id));
        const visible = graphVisibleIds.has(String(id));
        marker.setOpacity(visible ? (nodeId !== null && !selected ? .2 : 1) : 0);
        if (markerElement) markerElement.classList.toggle("is-focused", selected && String(id) === String(nodeId));
      });
      mapEdgeLayers.forEach(({ edge, line, arrow }) => {
        const visible = showRiverPaths
          && graphVisibleIds.has(String(edge.from))
          && graphVisibleIds.has(String(edge.to));
        const connectedEdge = nodeId !== null
          && connected.has(String(edge.from))
          && connected.has(String(edge.to));
        const opacity = visible
          ? (nodeId !== null && !connectedEdge ? .12 : (edge.potential_impact ? .9 : .78))
          : 0;
        line.setStyle({ opacity, weight: connectedEdge ? 5 : (edge.warning_status ? 4 : 3) });
        if (arrow) arrow.setOpacity(visible && (nodeId === null || connectedEdge) ? 1 : .12);
      });
    };
    detailClose.addEventListener("click", () => closeDetail());
    detailBackdrop.addEventListener("click", () => closeDetail());
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !detailPanel.hidden) closeDetail();
    });
    const setNodeDetail = (node, trigger) => {
      selectedNodeId = node.id;
      focusGraphPath(node.id);
      const opening = detailPanel.hidden;
      if (detailCloseTimer) {
        window.clearTimeout(detailCloseTimer);
        detailCloseTimer = null;
      }
      if (opening) {
        detailTrigger = trigger || document.activeElement;
        detailPanel.hidden = false;
        detailBackdrop.hidden = false;
      }
      requestAnimationFrame(() => {
        detailBackdrop.classList.add("is-visible");
        detailPanel.classList.add("is-open");
        if (opening) detailClose.focus();
      });
      const detailItems = [
        element("p", "eyebrow", "DETAIL TITIK PANTAU"),
        element("h3", "", node.name || "Sumber tanpa nama"),
        element("span", `status-badge ${node.status === "BERSIH" ? "status-clean" : node.status === "WASPADA" ? "status-warning" : node.status === "TIDAK_LAYAK" ? "status-critical" : "status-neutral"}`, nodeStatusLabel(node)),
        element("p", "muted", `Wilayah: ${node.region_name || "Belum diketahui"}`),
        element("p", "graph-detail-readings", `pH ${formatReading(node.ph)} · Kekeruhan ${formatReading(node.kekeruhan_ntu, " NTU")} · TDS ${formatReading(node.tds_mgl, " mg/L")} · Sisa klorin ${formatReading(node.sisa_klorin_mgl, " mg/L")}`),
        element("p", "muted", node.measured_at ? `Pembaruan ${node.measured_at}` : "Belum ada waktu pengukuran terbaru.")
      ];
      if (node.review_status_label) {
        detailItems.push(element("p", "muted", `Status hasil: ${node.review_status_label}`));
      }
      if (mapNodeById.has(node.id)) {
        const mapAction = element("button", "button button-primary btn-sm", "Lihat di Peta");
        mapAction.type = "button";
        mapAction.addEventListener("click", () => {
          closeDetail(false);
          const closeDelay = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 410;
          window.setTimeout(() => {
            mapTab.click();
            window.setTimeout(() => {
              const marker = mapMarkers.get(node.id);
              if (!leafletMap || !marker) {
                mapLocationStatus.textContent = "Titik ini belum dapat ditampilkan pada peta.";
                return;
              }
              leafletMap.flyTo(
                marker.getLatLng(),
                Math.max(leafletMap.getZoom(), 13),
                { duration: .55 }
              );
              marker.openPopup();
            }, 80);
          }, closeDelay);
        });
        const mapActionGroup = element("div", "graph-detail-actions");
        mapActionGroup.append(mapAction);
        detailItems.push(mapActionGroup);
      }
      const relationList = (label, adjacency) => {
        const section = element("section", "graph-detail-relations");
        section.append(element("h4", "", label));
        const related = [...relatedNodeIds(node.id, adjacency)]
          .filter((id) => String(id) !== String(node.id))
          .map((id) => nodes.find((candidate) => String(candidate.id) === id))
          .filter(Boolean);
        if (!related.length) {
          section.append(element("p", "muted", "Tidak ada titik terhubung."));
          return section;
        }
        const list = element("ul");
        related.forEach((item) => list.append(element("li", "", item.name || "Sumber tanpa nama")));
        section.append(list);
        return section;
      };
      detailItems.push(
        relationList("Menerima aliran dari (Hulu)", incomingNodes),
        relationList("Mengalir ke (Hilir)", outgoingNodes)
      );
      if (node.photo_url) {
        const photo = element("img", "source-photo-image");
        photo.src = node.photo_url;
        photo.alt = `Foto kondisi sumber air ${node.name || ""}`;
        detailItems.splice(2, 0, photo);
      }
      detailBody.replaceChildren(...detailItems);
      nodeGroups.forEach((group, id) => group.setAttribute("aria-pressed", String(id === node.id)));
      mapMarkers.forEach((marker, id) => {
        const markerElement = marker.getElement();
        if (markerElement) markerElement.setAttribute("aria-pressed", String(id === node.id));
      });
      document.querySelectorAll("[data-source-card].is-selected").forEach((card) => card.classList.remove("is-selected"));
      const sourceCard = document.querySelector(`[data-source-card][data-source-id="${CSS.escape(String(node.id))}"]`);
      if (sourceCard) {
        sourceCard.classList.add("is-selected");
        if (!sourceCard.hidden) sourceCard.scrollIntoView({
          behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth",
          block: "nearest"
        });
      }
    };
    const mapStatusClass = (node) => {
      const status = node.status || node.filter_status;
      if (status === "BERSIH") return "is-clean";
      if (status === "WASPADA") return "is-warning";
      if (status === "TIDAK_LAYAK") return "is-critical";
      return "is-neutral";
    };
    const mapPopup = (node) => {
      const popup = element("div", "map-popup");
      if (node.photo_url) {
        const photo = element("img", "source-photo-image");
        photo.src = node.photo_url;
        photo.alt = `Foto kondisi sumber air ${node.name || ""}`;
        popup.append(photo);
      }
      popup.append(
        element("strong", "", node.name || "Sumber tanpa nama"),
        element("p", "", `Jenis: ${node.type || "Belum tersedia"}`),
        element("p", "", `Wilayah: ${node.region_name || "Belum diketahui"}`),
        statusBadge(
          node.has_test_result
            ? node.status || node.filter_status || "belum_diklasifikasikan"
            : "belum_diuji"
        ),
        element(
          "p",
          "",
          `Koordinat: ${Number(node.lat).toFixed(5)}, ${Number(node.lng).toFixed(5)}`
        ),
        element(
          "p",
          "graph-detail-readings",
          `pH ${formatReading(node.ph)} · Kekeruhan ${formatReading(node.kekeruhan_ntu, " NTU")} · TDS ${formatReading(node.tds_mgl, " mg/L")} · Sisa klorin ${formatReading(node.sisa_klorin_mgl, " mg/L")}`
        )
      );
      const actions = element("div", "actions map-popup-actions");
      if (node.source_url) {
        const sourceLink = element("a", "button button-outline btn-sm", "Riwayat sumber");
        sourceLink.href = node.source_url;
        actions.append(sourceLink);
      }
      if (node.result_url) {
        const resultLink = element("a", "button button-primary btn-sm", "Detail hasil");
        resultLink.href = node.result_url;
        actions.append(resultLink);
      }
      if (actions.childElementCount) popup.append(actions);
      if (node.potential_impacts && node.potential_impacts.length) {
        popup.append(element("strong", "map-popup-warning", "Potensi terdampak dari hulu"));
        const list = element("ul", "map-popup-impacts");
        node.potential_impacts.forEach((impact) => {
          list.append(element(
            "li",
            "",
            `${impact.upstream_source_name} · ${impact.status} · ${Number(impact.distance_km).toFixed(2)} km`
          ));
        });
        popup.append(list);
        popup.append(element(
          "small",
          "muted",
          "Indikasi jaringan, bukan konfirmasi pencemaran."
        ));
      }
      return popup;
    };
    const initializeLeafletMap = () => {
      if (!window.L) {
        mapCanvas.replaceChildren(message(
          "visual-error",
          "Peta lokasi belum tersedia. Diagram jaringan tetap dapat digunakan."
        ));
        return;
      }
      if (leafletMap) {
        leafletMap.invalidateSize();
        return;
      }
      leafletMap = window.L.map(mapCanvas, { scrollWheelZoom: true });
      window.aquaTraceMapBaseLayer?.(
        leafletMap,
        (messageText) => { mapLocationStatus.textContent = messageText; }
      );
      const edgeColors = {
        BERSIH: "#0f766e",
        WASPADA: "#d97706",
        TIDAK_LAYAK: "#e11d48"
      };
      edges.forEach((edge) => {
        const from = mapNodeById.get(edge.from);
        const to = mapNodeById.get(edge.to);
        if (!from || !to) return;
        const points = Array.isArray(edge.geometry) && edge.geometry.length >= 2
          ? edge.geometry.map(([lat, lng]) => [Number(lat), Number(lng)])
          : [
            [Number(from.lat), Number(from.lng)],
            [Number(to.lat), Number(to.lng)]
          ];
        const warningStatus = edge.warning_status;
        const line = window.L.polyline(points, {
          color: warningStatus ? edgeColors[warningStatus] : "#0f766e",
          opacity: .78,
          weight: warningStatus ? 4 : 3,
          dashArray: warningStatus ? "7 5" : null
        }).addTo(leafletMap);
        line.on("click", () => {
          const sourceNode = nodes.find((node) => String(node.id) === String(edge.from));
          if (sourceNode) setNodeDetail(sourceNode, line);
        });
        mapEdgeLayers.push({ edge, line, arrow: null });
      });

      const bounds = locatedNodes.map((node) => [
        Number(node.lat),
        Number(node.lng)
      ]);
      if (bounds.length) {
        leafletMap.fitBounds(bounds, { padding: [28, 28], maxZoom: 13 });
      } else {
        leafletMap.setView([-7.25, 112.75], 7);
        mapNote.textContent = "Koordinat sumber air belum tersedia untuk ditampilkan.";
      }

      mapEdgeLayers.forEach((layer) => {
        const { edge, line } = layer;
        const from = mapNodeById.get(edge.from);
        const to = mapNodeById.get(edge.to);
        if (!from || !to) return;
        const linePoints = line.getLatLngs();
        const arrowSegment = Math.floor((linePoints.length - 1) / 2);
        const start = leafletMap.latLngToLayerPoint(linePoints[arrowSegment]);
        const end = leafletMap.latLngToLayerPoint(linePoints[arrowSegment + 1]);
        const midpoint = leafletMap.layerPointToLatLng(start.add(end).divideBy(2));
        const angle = Math.atan2(end.y - start.y, end.x - start.x) * 180 / Math.PI;
        const arrow = window.L.marker(midpoint, {
          interactive: false,
          keyboard: false,
          icon: window.L.divIcon({
            className: "river-arrow-icon",
            html: `<span class="river-direction-arrow" style="transform:rotate(${angle}deg)">➤</span>`,
            iconSize: [20, 20],
            iconAnchor: [10, 10]
          })
        }).addTo(leafletMap);
        layer.arrow = arrow;
      });

      locatedNodes.forEach((node) => {
        const impacts = node.potential_impacts || [];
        const iconClass = `map-marker ${mapStatusClass(node)}${impacts.length ? " is-impacted" : ""}`;
        const marker = window.L.marker([Number(node.lat), Number(node.lng)], {
          title: node.name || "Sumber air",
          alt: `${node.name || "Sumber air"} · ${nodeStatusLabel(node)}`,
          icon: window.L.divIcon({
            className: "leaflet-source-marker",
            html: `<span class="${iconClass}"><span class="map-marker-pulse"></span><span class="map-marker-dot"></span></span>`,
            iconSize: [30, 30],
            iconAnchor: [15, 15]
          })
        }).addTo(leafletMap);
        marker.bindPopup(mapPopup(node), { maxWidth: 300 });
        marker.on("click", () => {
          leafletMap.flyTo(
            [Number(node.lat), Number(node.lng)],
            Math.max(leafletMap.getZoom(), 12),
            { duration: .55 }
          );
          setNodeDetail(node, marker.getElement());
        });
        mapMarkers.set(node.id, marker);
      });
      applyGraphFilter(graphFilter);
    };
    const showNodeTooltip = (node, event, pane) => {
      tooltip.textContent = `${node.name || "Sumber"} · pH ${formatReading(node.ph)} · TDS ${formatReading(node.tds_mgl, " mg/L")} · Sisa klorin ${formatReading(node.sisa_klorin_mgl, " mg/L")} · ${nodeStatusLabel(node)}`;
      const bounds = pane.getBoundingClientRect();
      const x = event && Number.isFinite(event.clientX) ? event.clientX - bounds.left : bounds.width / 2;
      const y = event && Number.isFinite(event.clientY) ? event.clientY - bounds.top : 24;
      tooltip.style.left = `${Math.max(12, Math.min(bounds.width - 300, x + 14))}px`;
      tooltip.style.top = `${Math.max(12, y - 16)}px`;
      tooltip.hidden = false;
    };
    nodes.forEach((node) => {
      const group = nodeGroups.get(node.id);
      if (group) {
        group.addEventListener("pointerenter", (event) => {
          focusGraphPath(node.id);
          showNodeTooltip(node, event, diagramPane);
        });
        group.addEventListener("pointermove", (event) => showNodeTooltip(node, event, diagramPane));
        group.addEventListener("pointerleave", () => {
          focusGraphPath(selectedNodeId);
          tooltip.hidden = true;
        });
        group.addEventListener("focus", () => {
          focusGraphPath(node.id);
          showNodeTooltip(node, null, diagramPane);
        });
        group.addEventListener("blur", () => {
          focusGraphPath(selectedNodeId);
          tooltip.hidden = true;
        });
        group.addEventListener("click", () => setNodeDetail(node, group));
        group.addEventListener("keydown", (event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            setNodeDetail(node, group);
          }
        });
      }
    });
    const applyGraphFilter = (filters = {}) => {
      graphFilter = {
        query: filters.query || "",
        status: filters.status || "",
        quickStatus: filters.quickStatus ?? graphFilter.quickStatus ?? ""
      };
      const selectedStatus = graphFilter.quickStatus || graphFilter.status;
      const visibleIds = new Set();
      nodes.forEach((node) => {
        const matches = String(node.name || "").toLocaleLowerCase("id").includes(graphFilter.query)
          && (!selectedStatus || (node.filter_status || node.status) === selectedStatus);
        const group = nodeGroups.get(node.id);
        if (group) group.toggleAttribute("hidden", !matches);
        const mapMarker = mapMarkers.get(node.id);
        if (mapMarker) {
          mapMarker.setOpacity(matches ? 1 : 0);
          const markerElement = mapMarker.getElement();
          if (markerElement) markerElement.style.pointerEvents = matches ? "" : "none";
        }
        if (matches) visibleIds.add(String(node.id));
      });
      graphVisibleIds = visibleIds;
      edgeElements.forEach((edge) => {
        edge.toggleAttribute("hidden", !visibleIds.has(edge.dataset.from) || !visibleIds.has(edge.dataset.to));
      });
      edgeLabels.forEach((label) => {
        label.toggleAttribute("hidden", !visibleIds.has(label.dataset.from) || !visibleIds.has(label.dataset.to));
      });
      mapEdgeLayers.forEach(({ edge, line, arrow }) => {
        const visible = showRiverPaths
          && visibleIds.has(String(edge.from))
          && visibleIds.has(String(edge.to));
        line.setStyle({ opacity: visible ? (edge.potential_impact ? .9 : .78) : 0 });
        if (arrow) arrow.setOpacity(visible ? 1 : 0);
      });
      focusGraphPath(selectedNodeId);
    };
    graphStatusButtons.forEach((button, status) => {
      button.addEventListener("click", () => {
        applyGraphFilterWithButtons({ ...graphFilter, quickStatus: status });
      });
    });
    const updateGraphStatusButtons = () => {
      const selectedStatus = graphFilter.quickStatus || graphFilter.status;
      const activeButton = graphStatusButtons.get(selectedStatus) || graphStatusButtons.get("");
      graphStatusButtons.forEach((button, status) => {
        const selected = status === selectedStatus;
        button.classList.toggle("is-active", selected);
        button.setAttribute("aria-pressed", String(selected));
      });
      if (activeButton && graphStatusFilters.isConnected) {
        graphStatusFilters.style.setProperty("--filter-indicator-x", `${activeButton.offsetLeft}px`);
        graphStatusFilters.style.setProperty("--filter-indicator-width", `${activeButton.offsetWidth}px`);
      }
    };
    const applyGraphFilterWithButtons = (filters = {}) => {
      applyGraphFilter(filters);
      updateGraphStatusButtons();
    };
    if (root._sourceFilterHandler) {
      document.removeEventListener("aquatrace:source-filter", root._sourceFilterHandler);
    }
    root._sourceFilterHandler = (event) => applyGraphFilterWithButtons(event.detail);
    document.addEventListener("aquatrace:source-filter", root._sourceFilterHandler);
    const activeFilter = document.querySelector("[data-source-filter]");
    if (activeFilter) {
      applyGraphFilterWithButtons({
        query: activeFilter.querySelector("[data-source-query]")?.value.trim().toLocaleLowerCase("id") || "",
        status: activeFilter.querySelector("[data-source-status]")?.value || ""
      });
    } else {
      updateGraphStatusButtons();
    }
    let zoom = 1;
    let dx = 0;
    let dy = 0;
    const clampOffset = (value, dimension, scale) => (
      scale >= 1
        ? Math.max(dimension * (1 - scale), Math.min(0, value))
        : dimension * (1 - scale) / 2
    );
    const updateTransform = () => {
      dx = clampOffset(dx, width, zoom);
      dy = clampOffset(dy, height, zoom);
      viewport.setAttribute("transform", `translate(${dx} ${dy}) scale(${zoom})`);
      zoomReadout.textContent = `${Math.round(zoom * 100)}%`;
    };
    const zoomAt = (factor, point) => {
      const nextZoom = Math.min(3.5, Math.max(.65, zoom * factor));
      if (nextZoom === zoom) return;
      dx = point.x - (point.x - dx) * nextZoom / zoom;
      dy = point.y - (point.y - dy) * nextZoom / zoom;
      zoom = nextZoom;
      updateTransform();
    };
    const makeGraphControl = (symbol, label, action) => {
      const button = element("button", "icon-button");
      button.type = "button";
      button.setAttribute("aria-label", label);
      button.title = label;
      button.append(icon(symbol));
      button.addEventListener("click", action);
      return button;
    };
    const zoomReadout = element("button", "graph-zoom-readout", "100%");
    zoomReadout.type = "button";
    zoomReadout.setAttribute("aria-label", "Atur zoom ke 100 persen");
    const resetDiagram = () => { zoom = 1; dx = 0; dy = 0; updateTransform(); };
    zoomReadout.addEventListener("click", resetDiagram);
    toolbar.append(
      makeGraphControl("zoom_out", "Perkecil", () => zoomAt(1 / 1.2, { x: width / 2, y: height / 2 })),
      zoomReadout,
      makeGraphControl("zoom_in", "Perbesar", () => zoomAt(1.2, { x: width / 2, y: height / 2 })),
      makeGraphControl("restart_alt", "Atur ulang tampilan", resetDiagram)
    );
    const flowToggle = element("button", "icon-button graph-flow-toggle");
    flowToggle.type = "button";
    flowToggle.setAttribute("aria-label", "Matikan animasi aliran");
    flowToggle.setAttribute("aria-pressed", "true");
    flowToggle.title = "Matikan animasi aliran";
    flowToggle.append(icon("water"));
    flowToggle.append(document.createTextNode("Aliran"));
    flowToggle.addEventListener("click", () => {
      const paused = svg.classList.toggle("is-flow-paused");
      flowToggle.setAttribute("aria-pressed", String(!paused));
      flowToggle.setAttribute("aria-label", paused ? "Aktifkan animasi aliran" : "Matikan animasi aliran");
      flowToggle.title = paused ? "Aktifkan animasi aliran" : "Matikan animasi aliran";
    });
    toolbar.append(flowToggle);
    const setActiveView = (showMap) => {
      root.dataset.activeGraphView = showMap ? "map" : "diagram";
      viewSwitch.classList.toggle("is-map-active", showMap);
      diagramTab.classList.toggle("is-active", !showMap);
      mapTab.classList.toggle("is-active", showMap);
      diagramTab.setAttribute("aria-selected", String(!showMap));
      mapTab.setAttribute("aria-selected", String(showMap));
      diagramPane.hidden = showMap;
      mapPane.hidden = !showMap;
      if (showMap) {
        requestAnimationFrame(() => {
          initializeLeafletMap();
          if (leafletMap) {
            leafletMap.invalidateSize();
            if (locatedNodes.length) {
              leafletMap.fitBounds(
                locatedNodes.map((node) => [Number(node.lat), Number(node.lng)]),
                { padding: [28, 28], maxZoom: 13 }
              );
            }
          }
        });
      }
      tooltip.hidden = true;
    };
    diagramTab.addEventListener("click", () => setActiveView(false));
    mapTab.addEventListener("click", () => setActiveView(true));
    viewSwitch.addEventListener("keydown", (event) => {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      event.preventDefault();
      const showMap = event.key === "ArrowRight";
      setActiveView(showMap);
      (showMap ? mapTab : diagramTab).focus();
    });
    if (root.dataset.activeGraphView === "map") setActiveView(true);
    let drag = null;
    svg.addEventListener("pointerdown", (event) => {
      if (event.button !== 0 || event.target.closest(".graph-node-group")) return;
      drag = { x: event.clientX, y: event.clientY, dx, dy };
      svg.classList.add("is-dragging");
      event.preventDefault();
      svg.setPointerCapture(event.pointerId);
    });
    svg.addEventListener("pointermove", (event) => {
      if (!drag) return;
      const bounds = svg.getBoundingClientRect();
      dx = drag.dx + (event.clientX - drag.x) * width / bounds.width / zoom;
      dy = drag.dy + (event.clientY - drag.y) * height / bounds.height / zoom;
      updateTransform();
    });
    const endDrag = () => { drag = null; svg.classList.remove("is-dragging"); };
    svg.addEventListener("pointerup", endDrag);
    svg.addEventListener("pointercancel", endDrag);
    scroll.addEventListener("wheel", (event) => {
      if (!event.ctrlKey) return;
      event.preventDefault();
      const bounds = svg.getBoundingClientRect();
      zoomAt(event.deltaY < 0 ? 1.12 : 1 / 1.12, {
        x: (event.clientX - bounds.left) * width / bounds.width,
        y: (event.clientY - bounds.top) * height / bounds.height
      });
    }, { passive: false });
    const resultPanel = element("div", "graph-result");
    const result = data.result;
    if (result && Array.isArray(result.impacted)) {
      resultPanel.append(element("h3", "", "Sumber hilir terjangkau"));
      if (!result.impacted.length) resultPanel.append(message("visual-empty", "Belum ada sumber yang terhubung di hilir. Lengkapi hubungan aliran untuk melihat dampaknya."));
      result.impacted.forEach((item) => {
        const row = element("p", "muted", `${item.name} · ${item.distance_km} km · rute ${item.route.join(" → ")}`);
        resultPanel.append(row);
      });
    } else if (result) {
      resultPanel.append(element("h3", "", `Sumber bersih terdekat: ${result.name}`));
      resultPanel.append(element("p", "muted", `${result.distance_km} km · rute ${result.route.join(" → ")}`));
    }
    content.replaceChildren(graphStatusFilters, diagramPane, mapPane, tooltip);
    requestAnimationFrame(updateGraphStatusButtons);
    if (!viewSwitchHost) content.prepend(viewSwitch);
    document.body.append(detailBackdrop, detailPanel);
    if (result && (result.impacted || result.name)) content.append(resultPanel);
  }

  function renderIkaAnalytics(root, data) {
    const content = root.querySelector(".visual-content");
    const trend = data.trend || [];
    const regions = data.regions || [];
    const panels = element("div", "ika-charts");
    const trendPanel = element("section", "sparkline-panel");
    trendPanel.append(element("h3", "", "Tren skor rata-rata"));
    if (!trend.length) {
      trendPanel.append(message("visual-empty", "Belum ada hasil uji pada rentang ini. Pilih rentang waktu lain atau periksa kembali setelah hasil tersimpan."));
    } else {
      const svg = svgElement("svg", {
        class: "ika-chart",
        viewBox: "0 0 760 250",
        role: "img",
        "aria-label": "Grafik tren skor IKA rata-rata",
      });
      [0, 25, 50, 75, 100].forEach((score) => {
        const y = 210 - score * 1.8;
        svg.append(svgElement("line", {
          x1: "58", y1: String(y), x2: "744", y2: String(y), class: "sparkline-gridline",
        }));
        const label = svgElement("text", {
          x: "48", y: String(y + 4), "text-anchor": "end", class: "ika-axis-label",
        });
        label.textContent = String(score);
        svg.append(label);
      });
      const points = trend.map((item, index) => {
        const x = trend.length === 1 ? 400 : 70 + index * 660 / (trend.length - 1);
        const score = Math.max(0, Math.min(100, Number(item.average_score)));
        const y = 210 - score * 1.8;
        const point = svgElement("circle", {
          cx: String(x), cy: String(y), r: "4", class: "ika-chart-point",
        });
        point.append(svgElement("title"));
        point.firstChild.textContent = `${item.period_start}: ${score}`;
        svg.append(point);
        if (index === 0) return `${x},${y}`;
        return `${x},${y}`;
      });
      svg.append(svgElement("polyline", {
        points: points.join(" "), class: "sparkline-line",
      }));
      trend.forEach((item, index) => {
        if (index !== 0 && index !== trend.length - 1 && trend.length > 6) return;
        const x = trend.length === 1 ? 400 : 70 + index * 660 / (trend.length - 1);
        const label = svgElement("text", {
          x: String(x), y: "238", "text-anchor": "middle", class: "ika-axis-label",
        });
        label.textContent = item.period_start;
        svg.append(label);
      });
      trendPanel.append(svg);
      trendPanel.append(element(
        "p",
        "sparkline-foot",
        `${data.result_count} hasil · rata-rata ${data.average_score ?? "—"}/100 · ${data.category || "Belum tersedia"}`,
      ));
    }

    const regionPanel = element("section", "sparkline-panel");
    regionPanel.append(element("h3", "", "Perbandingan skor per wilayah"));
    if (!regions.length) {
      regionPanel.append(message("visual-empty", "Belum ada skor wilayah pada rentang ini."));
    } else {
      const visibleRegions = regions.slice(0, 12);
      const height = Math.max(120, visibleRegions.length * 30 + 24);
      const svg = svgElement("svg", {
        class: "ika-chart ika-region-chart",
        viewBox: `0 0 760 ${height}`,
        role: "img",
        "aria-label": "Grafik perbandingan skor IKA rata-rata per wilayah",
      });
      visibleRegions.forEach((item, index) => {
        const y = index * 30 + 20;
        const score = Math.max(0, Math.min(100, Number(item.average_score)));
        const label = svgElement("text", {
          x: "8", y: String(y + 12), class: "ika-axis-label",
        });
        label.textContent = item.region_name;
        svg.append(label);
        svg.append(svgElement("rect", {
          x: "220", y: String(y), width: String(score * 4.7), height: "16", rx: "7",
          class: "ika-region-bar",
        }));
        const value = svgElement("text", {
          x: String(230 + score * 4.7), y: String(y + 12), class: "ika-axis-label",
        });
        value.textContent = `${score} · ${item.result_count}`;
        svg.append(value);
      });
      regionPanel.append(svg);
      if (regions.length > visibleRegions.length) {
        regionPanel.append(element("p", "sparkline-foot", `Menampilkan ${visibleRegions.length} dari ${regions.length} wilayah.`));
      }
    }
    panels.append(trendPanel, regionPanel);
    content.replaceChildren(panels);
  }

  const renderers = {
    queue: renderQueue,
    stack: renderStack,
    "linked-list": renderLinkedList,
    "decision-tree": renderDecisionTree,
    "region-tree": renderRegionTree,
    graph: renderGraph,
    "ika-analytics": renderIkaAnalytics
  };

  async function loadVisual(root) {
    const renderer = renderers[root.dataset.visual];
    if (!renderer) return;
    const content = root.querySelector(".visual-content");
    content.replaceChildren(message("visual-loading", "Memuat data visualisasi…"));
    const retry = () => loadVisual(root);
    try {
      const requestUrl = new URL(root.dataset.apiUrl, window.location.origin);
      const filterForm = root.querySelector("[data-analytics-filters]");
      if (filterForm) {
        new FormData(filterForm).forEach((value, key) => {
          if (String(value).trim()) requestUrl.searchParams.set(key, String(value));
          else requestUrl.searchParams.delete(key);
        });
      }
      const response = await fetch(requestUrl, {
        headers: { Accept: "application/json" },
        credentials: "same-origin"
      });
      if (!response.headers.get("content-type")?.includes("application/json")) {
        throw new Error(`Server mengembalikan respons non-JSON (HTTP ${response.status}).`);
      }
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || `HTTP ${response.status}`);
      if (!payload || !payload.data) throw new Error("Format data API tidak sesuai.");
      renderer(root, payload.data);
    } catch (error) {
      const detail = error.message || "Kesalahan tidak diketahui";
      showError(root, retry);
      root.dataset.error = detail;
    } finally {
      root.querySelector(".visual-content").setAttribute("aria-busy", "false");
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("[data-visual][data-api-url]").forEach(loadVisual);
    document.querySelectorAll("[data-analytics-filters]").forEach((form) => {
      form.addEventListener("submit", (event) => {
        event.preventDefault();
        const root = form.closest('[data-visual="ika-analytics"]');
        if (root) loadVisual(root);
      });
    });
    document.addEventListener("aquatrace:live-update", (event) => {
      const { kind, data } = event.detail || {};
      if (kind !== "lab-queue" || !data) return;
      const queue = document.querySelector('[data-visual="queue"]');
      if (queue) renderQueue(queue, data);
    });
  });
})();
