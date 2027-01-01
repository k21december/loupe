"use strict";
// Draws a board map as a ladder schematic (one vertical rail per net, one row per part) or over a photo,
// and runs the loupe lens. Only connections present in the map are drawn.
const Schematic = (() => {
  const NS = "http://www.w3.org/2000/svg";
  const GROUND = /^(0|gnd|ground|\/gnd)$/i;

  function el(tag, attrs, parent) {
    const node = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, v);
    if (parent) parent.append(node);
    return node;
  }
  // pathLength lets the line draw itself (style.css); a low-confidence line is dashed, so it fades in instead.
  const wire = (g, d) => el("path", { d, class: "wire", ...(g.closest(".draw:not(.unsure)") ? { pathLength: 1 } : {}) }, g);
  function text(g, x, y, value, attrs) {
    el("text", { x, y, "text-anchor": "middle", ...attrs }, g).textContent = value;
  }

  const drawn = (part, state) => state.draw === "all" || (state.draw && state.draw.has(`map ${part.ref}`));
  // The part being talked about gets a pool of light, the picked one gets corner marks.
  function focus(g, part, state, x, y, w, h) {
    if (part.ref === state.highlight) el("circle", { cx: x + w / 2, cy: y + h / 2, r: Math.max(w, h) / 2 + 4, class: "halo" }, g);
    if (part.ref === state.picked) el("path", { class: "corners", d: `M${x} ${y + 12}v-12h12M${x + w - 12} ${y}h12v12M${x + w} ${y + h - 12}v12h-12M${x + 12} ${y + h}h-12v-12` }, g);
  }

  function group(svg, part, state, onPick) {
    const unsure = part.confidence !== null && part.confidence < 0.8;
    const g = el("g", {
      class: ["part", part.ref === state.highlight && "hot", part.ref === state.picked && "picked",
        unsure && "unsure", drawn(part, state) && "draw"].filter(Boolean).join(" "),
      style: `--i:${svg.querySelectorAll(".part").length + 1}`,
      tabindex: 0, role: "button", "aria-label": `${part.ref} ${part.value}`,
    }, svg);
    g.addEventListener("click", () => onPick(part.ref));
    g.addEventListener("keydown", (e) => { if (e.key === "Enter") onPick(part.ref); });
    return g;
  }

  // Symbols are drawn from x-30 to x+30, pointing from pin a (left) to pin b.
  function symbol(g, type, x, y) {
    if (/^R/i.test(type)) wire(g, `M${x - 30} ${y}h6l4 -8 8 16 8 -16 8 16 8 -16 8 16 4 -8h6`);
    else if (/^V/i.test(type)) {
      wire(g, `M${x - 16} ${y}a16 16 0 1 1 32 0a16 16 0 1 1 -32 0`);
      wire(g, `M${x - 30} ${y}h14M${x + 16} ${y}h14M${x - 12} ${y}h8M${x - 8} ${y - 4}v8M${x + 5} ${y}h8`);
    } else if (/^(D|LED)/i.test(type)) wire(g, `M${x - 30} ${y}h20v-10l20 10-20 10v-10M${x + 10} ${y - 10}v20M${x + 10} ${y}h20`);
    else if (/^C/i.test(type)) wire(g, `M${x - 30} ${y}h26M${x - 4} ${y - 12}v24M${x + 4} ${y - 12}v24M${x + 4} ${y}h26`);
    else wire(g, `M${x - 30} ${y}h8v-10h44v20h-44v-10M${x + 22} ${y}h8`);
  }

  function ladder(map, state, onPick) {
    const nets = [...new Set(map.components.flatMap((p) => p.pins.map((q) => q.net)))]
      .sort((a, b) => GROUND.test(a) - GROUND.test(b));
    const multi = map.components.filter((p) => p.pins.length > 2);
    const col = 150, row = 70, left = multi.length ? 190 : 60;
    const xOf = (net) => left + nets.indexOf(net) * col;
    const taps = {};
    const tap = (net, y) => (taps[net] ||= []).push(y);
    const svg = el("svg", {});
    const rails = el("g", state.draw === "all" ? { class: "draw" } : {}, svg);
    let y = 80;
    for (const part of map.components) {
      const g = group(svg, part, state, onPick);
      if (part.pins.length > 2) {
        const top = y - 24, height = part.pins.length * 30 + 18;
        el("rect", { x: 20, y: top, width: 100, height, class: "hit" }, g);
        focus(g, part, state, 10, top - 10, 120, height + 20);
        wire(g, `M20 ${top}h100v${height}h-100z`);
        text(g, 70, top - 8, part.ref);
        text(g, 70, top + height + 16, part.value, { class: "dim" });
        for (const pin of part.pins) {
          wire(g, `M120 ${y}H${xOf(pin.net)}`);
          text(g, 108, y + 4, pin.pin, { class: "dim" });
          tap(pin.net, y);
          y += 30;
        }
        y += row - 10;
        continue;
      }
      let [a, b] = part.pins;
      if (!a) { text(g, left, y, `${part.ref}: connections not mapped`, { "text-anchor": "start" }); y += row; continue; }
      const flip = b && xOf(b.net) < xOf(a.net);
      const lo = flip ? b : a, hi = flip ? a : b;
      const mid = xOf(lo.net) + col / 2;
      el("rect", { x: mid - 44, y: y - 32, width: 88, height: 58, class: "hit" }, g);
      focus(g, part, state, mid - 44, y - 36, 88, 72);
      const drawn = el("g", flip ? { transform: `rotate(180 ${mid} ${y})` } : {}, g);
      symbol(drawn, part.type, mid, y);
      wire(g, `M${xOf(lo.net)} ${y}H${mid - 30}`);
      tap(lo.net, y);
      if (hi) { wire(g, `M${mid + 30} ${y}H${xOf(hi.net)}`); tap(hi.net, y); }
      text(g, mid, y - 20, part.ref);
      text(g, mid, y + 28, part.value, { class: "dim" });
      y += row;
    }
    for (const net of nets) {
      const ys = taps[net] || [];
      if (!ys.length) continue;
      const x = xOf(net), top = Math.min(...ys), bottom = Math.max(...ys);
      if (GROUND.test(net)) {
        wire(rails, `M${x} ${top}V${y - 20}M${x - 14} ${y - 20}h28M${x - 9} ${y - 14}h18M${x - 4} ${y - 8}h8`);
      } else {
        wire(rails, `M${x} 36V${bottom}`);
        wire(rails, `M${x - 3} 36a3 3 0 1 1 6 0a3 3 0 1 1 -6 0`);
        text(rails, x, 24, net);
      }
      // A dot wherever three or more wire ends meet; a plain crossing is not a connection.
      for (const at of ys) {
        const arms = ys.filter((v) => v === at).length + (at > top || !GROUND.test(net)) + (at < bottom || GROUND.test(net));
        if (arms > 2) el("circle", { cx: x, cy: at, r: 3.5, class: "node" }, rails);
      }
    }
    const width = Math.max(left + (nets.length - 1) * col + 70, 480);
    svg.setAttribute("viewBox", `0 0 ${width} ${Math.max(y + 10, 240)}`);
    if (map.components.length > 6) svg.setAttribute("class", "large"); // full width and scroll, not shrink to fit
    return svg;
  }

  function photo(map, src, path, width, height, state, onPick) {
    const svg = el("svg", { viewBox: `0 0 ${width} ${height}` });
    el("image", { href: src, width, height }, svg);
    const unit = Math.max(width, height) / 800;
    for (const part of map.components) {
      if (part.photo !== path || !part.box) continue;
      const [bx, by, bw, bh] = part.box.map((v, i) => v * (i % 2 ? height : width));
      const g = group(svg, part, state, onPick);
      el("rect", { x: bx, y: by, width: bw, height: bh, class: "box" }, g);
      const tag = `${part.ref} ${part.value}`;
      const size = 14 * unit;
      el("rect", { x: bx, y: by - size * 1.5, width: tag.length * size * 0.62 + 8, height: size * 1.4, class: "tag" }, g);
      text(g, bx + 4, by - size * 0.5, tag, { "text-anchor": "start", style: `font-size:${size}px` });
      part.pins.forEach((pin, i) => text(g, bx, by + bh + size * 0.6 * (i + 1), `${pin.pin} → ${pin.net}`,
        { "text-anchor": "start", class: "lens-only", style: `font-size:${size * 0.55}px;paint-order:stroke;stroke:#000;stroke-width:${unit * 2}px` }));
    }
    return svg;
  }

  // The loupe: a circular copy of the drawing, zoomed around the pointer, easing after it.
  function lens(stage, svg) {
    const ring = document.createElement("div");
    ring.className = "lens";
    const copy = svg.cloneNode(true);
    copy.querySelectorAll("[tabindex]").forEach((n) => n.removeAttribute("tabindex"));
    copy.setAttribute("aria-hidden", "true");
    const reticle = el("svg", { viewBox: "0 0 200 200", class: "reticle", "aria-hidden": "true" });
    el("circle", { cx: 100, cy: 100, r: 99 }, reticle);
    el("path", { d: "M100 0v14M100 186v14M0 100h14M186 100h14M100 92v16M92 100h16" }, reticle);
    for (let a = 30; a < 360; a += 30) if (a % 90) el("path", { d: "M100 1v7", transform: `rotate(${a} 100 100)` }, reticle);
    ring.append(copy, reticle);
    stage.append(ring);
    stage.classList.add("has-lens");
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let goal = null, at = null, frame = 0;
    function draw() {
      frame = 0;
      const k = still ? 1 : 0.3;
      at = at ? { x: at.x + (goal.x - at.x) * k, y: at.y + (goal.y - at.y) * k } : { ...goal };
      const box = stage.getBoundingClientRect(), size = ring.offsetWidth;
      ring.style.left = `${at.x - box.left - size / 2}px`;
      ring.style.top = `${at.y - box.top - size / 2}px`;
      const matrix = svg.getScreenCTM().inverse();
      const point = new DOMPoint(at.x, at.y).matrixTransform(matrix);
      const span = (size / 2.4) * matrix.a; // 2.4 times magnification
      copy.setAttribute("viewBox", `${point.x - span / 2} ${point.y - span / 2} ${span} ${span}`);
      if (Math.hypot(goal.x - at.x, goal.y - at.y) > 0.5) frame = requestAnimationFrame(draw);
    }
    function move(event) {
      goal = { x: event.clientX, y: event.clientY };
      ring.classList.add("on");
      if (!frame) frame = requestAnimationFrame(draw);
    }
    stage.addEventListener("pointermove", move);
    stage.addEventListener("pointerdown", move);
    stage.addEventListener("pointerleave", () => { ring.classList.remove("on"); at = null; });
  }

  return { ladder, photo, lens, el };
})();
