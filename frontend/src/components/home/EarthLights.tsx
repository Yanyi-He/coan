"use client";

import { useEffect, useRef } from "react";

import { EARTH_LIGHTS, EARTH_STEP, EARTH_TOP } from "@/content/earth-lights";

/**
 * The home page's signature graphic: the world at night, laid flat. Land is a fine dot
 * matrix, populated places glow (brighter where more people live), and a web of routes
 * converges on Canada with light travelling along it. The map is centred on the Pacific,
 * so the routes from Asia meet North America in the middle of the page.
 *
 * - The pointer lights up the land beneath it, and routes near it brighten and fire.
 * - Clicking a city sends light along all of its routes; clicking anywhere else draws new
 *   routes from that spot to Canadian cities.
 *
 * Canvas 2D, no dependencies. Land, lights and the route web are drawn once per size into
 * an offscreen layer; each frame only adds what moves. Stops off screen; with
 * prefers-reduced-motion it shows the still layer and ignores the pointer.
 */

const CENTRE = -165; // longitude in the middle of the map
const SOUTH = -56;
const GRID = 5; // px between land dots
const ASPECT = 2.45; // map width / height

type LatLon = [number, number];

// Canadian cities (lat, lon) and places newcomers often come from
const CANADA: LatLon[] = [
  [43.65, -79.38], // Toronto
  [49.28, -123.12], // Vancouver
  [45.5, -73.57], // Montréal
  [51.05, -114.07], // Calgary
  [45.42, -75.7], // Ottawa
  [53.55, -113.49], // Edmonton
  [49.9, -97.14], // Winnipeg
  [44.65, -63.57], // Halifax
];
const WORLD: [number, number, number[]][] = [
  // lat, lon, Canadian cities it links to (indexes into CANADA)
  [39.9, 116.4, [0, 1]], // Beijing
  [31.23, 121.47, [0, 1, 2]], // Shanghai
  [23.13, 113.26, [1, 0]], // Guangzhou
  [22.54, 114.06, [1]], // Shenzhen
  [22.32, 114.17, [1, 0]], // Hong Kong
  [25.03, 121.56, [1]], // Taipei
  [30.57, 104.07, [0, 3]], // Chengdu
  [30.59, 114.31, [0]], // Wuhan
  [37.57, 126.98, [1, 0]], // Seoul
  [35.68, 139.69, [1]], // Tokyo
  [14.6, 120.98, [1, 6, 3]], // Manila
  [10.82, 106.63, [0, 2]], // Ho Chi Minh City
  [1.35, 103.82, [1]], // Singapore
  [19.08, 72.88, [0, 3]], // Mumbai
  [28.61, 77.21, [0, 1, 5]], // Delhi
  [23.81, 90.41, [0, 2]], // Dhaka
  [24.86, 67.01, [0]], // Karachi
  [25.2, 55.27, [0]], // Dubai
  [35.69, 51.39, [0, 1]], // Tehran
  [30.04, 31.24, [2]], // Cairo
  [19.43, -99.13, [0, 2]], // Mexico City
  [4.71, -74.07, [0, 2]], // Bogotá
  [-12.05, -77.04, [0]], // Lima
  [-23.55, -46.63, [0, 2]], // São Paulo
  [51.51, -0.13, [0, 2, 7]], // London
  [48.86, 2.35, [2]], // Paris
  [6.52, 3.38, [0, 4]], // Lagos
  [-33.87, 151.21, [1]], // Sydney
];
// Routes inside Canada
const DOMESTIC: [number, number][] = [
  [0, 1], [0, 2], [0, 3], [0, 4], [1, 3], [3, 5], [0, 6], [2, 7], [6, 3],
];
// Routes between other places (indexes into WORLD), so the web reads as worldwide
const ABROAD: [number, number][] = [
  [0, 8], [1, 9], [1, 4], [4, 10], [10, 12], [11, 12], [12, 27], [13, 17], [14, 17], [14, 15],
  [16, 17], [17, 18], [18, 19], [5, 9], [2, 11], [6, 14], [20, 21], [21, 23], [22, 23], [20, 22],
  [24, 26], [25, 24], [26, 23],
];

interface Earth {
  sample: (lat: number, lon: number) => number; // -1 sea, 0 dark land, 1..15 lit
}

async function loadEarth(): Promise<Earth | null> {
  if (typeof DecompressionStream === "undefined") return null;
  const bin = Uint8Array.from(atob(EARTH_LIGHTS), (c) => c.charCodeAt(0));
  const stream = new Blob([bin]).stream().pipeThrough(new DecompressionStream("deflate"));
  const raw = new Uint8Array(await new Response(stream).arrayBuffer());
  const view = new DataView(raw.buffer);
  const rows = view.getUint16(0, true);
  const counts = Array.from({ length: rows }, (_, r) => view.getUint16(2 + r * 2, true));
  const starts: number[] = [];
  let total = 0;
  for (const n of counts) {
    starts.push(total);
    total += n;
  }
  const maskAt = 2 + rows * 2;
  const levelAt = maskAt + Math.ceil(total / 8);
  // Index of each land dot among land dots, so its light level can be read
  const landIndex = new Int32Array(total).fill(-1);
  let k = 0;
  for (let i = 0; i < total; i++) if ((raw[maskAt + (i >> 3)]! >> (i & 7)) & 1) landIndex[i] = k++;

  return {
    sample(lat, lon) {
      const r = Math.round((EARTH_TOP - lat) / EARTH_STEP);
      if (r < 0 || r >= rows) return -1;
      const n = counts[r]!;
      const c = Math.floor(((((lon + 180) % 360) + 360) % 360) / (360 / n)) % n;
      const li = landIndex[starts[r]! + c]!;
      if (li < 0) return -1;
      return (raw[levelAt + (li >> 1)]! >> (4 * (li & 1))) & 15;
    },
  };
}

function sprite(rgb: string, size = 48): HTMLCanvasElement {
  const c = document.createElement("canvas");
  c.width = c.height = size;
  const g = c.getContext("2d")!;
  const grad = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  grad.addColorStop(0, `rgba(${rgb},1)`);
  grad.addColorStop(0.22, `rgba(${rgb},0.5)`);
  grad.addColorStop(1, `rgba(${rgb},0)`);
  g.fillStyle = grad;
  g.fillRect(0, 0, size, size);
  return c;
}

interface Route {
  a: number; // node indexes (CANADA first, then WORLD); -1 for a clicked spot
  b: number;
  pts: Float32Array; // sampled screen points along the curve
  temp?: boolean;
}
interface Pulse {
  route: Route;
  t: number;
  forward: boolean;
  speed: number;
}

const SAMPLES = 40;

export function EarthLights({ className }: { className?: string }) {
  const wrap = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const box = wrap.current;
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!box || !canvas || !ctx) return;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const warm = sprite("255,190,105");
    const white = sprite("255,240,210");
    const layer = document.createElement("canvas");
    const lctx = layer.getContext("2d")!;

    let earth: Earth | null = null;
    let disposed = false;
    let w = 0;
    let h = 0;
    let dpr = 1;
    let mapW = 0;
    let mapH = 0;
    let ox = 0;
    let oy = 0;
    let cols = 0;
    // Land dots: x, y, level; and a grid lookup for the pointer
    let dots = new Float32Array(0);
    let dotAt = new Int32Array(0);
    let heat = new Float32Array(0);
    let sparkle: number[] = [];
    let nodes: [number, number][] = [];
    let nodeGlow: number[] = [];
    let routes: Route[] = [];
    let pulses: Pulse[] = [];
    let ripples: { x: number; y: number; age: number }[] = [];
    let pointer: { x: number; y: number } | null = null;
    let raf = 0;
    let visible = true;
    let last = performance.now();
    let nextPulse = 0;

    const project = (lat: number, lon: number): [number, number] => [
      ox + ((((lon - CENTRE + 540) % 360) + 360) % 360) / 360 * mapW,
      oy + ((EARTH_TOP - lat) / (EARTH_TOP - SOUTH)) * mapH,
    ];

    const curve = (a: [number, number], b: [number, number]) => {
      const pts = new Float32Array((SAMPLES + 1) * 2);
      const dist = Math.hypot(b[0] - a[0], b[1] - a[1]);
      const cx = (a[0] + b[0]) / 2;
      const cy = (a[1] + b[1]) / 2 - dist * 0.32;
      for (let s = 0; s <= SAMPLES; s++) {
        const t = s / SAMPLES;
        pts[s * 2] = (1 - t) * (1 - t) * a[0] + 2 * (1 - t) * t * cx + t * t * b[0];
        pts[s * 2 + 1] = (1 - t) * (1 - t) * a[1] + 2 * (1 - t) * t * cy + t * t * b[1];
      }
      return pts;
    };

    const buildRoutes = () => {
      nodes = [...CANADA, ...WORLD.map(([lat, lon]) => [lat, lon] as LatLon)].map(([lat, lon]) => project(lat, lon));
      nodeGlow = nodes.map(() => 0);
      routes = [];
      WORLD.forEach(([, , links], i) => {
        for (const c of links) routes.push({ a: CANADA.length + i, b: c, pts: curve(nodes[CANADA.length + i]!, nodes[c]!) });
      });
      for (const [a, b] of DOMESTIC) routes.push({ a, b, pts: curve(nodes[a]!, nodes[b]!) });
      const W0 = CANADA.length;
      for (const [a, b] of ABROAD) routes.push({ a: W0 + a, b: W0 + b, pts: curve(nodes[W0 + a]!, nodes[W0 + b]!) });
      pulses = [];
    };

    const strokeRoute = (g: CanvasRenderingContext2D, pts: Float32Array, from = 0, to = SAMPLES) => {
      g.beginPath();
      g.moveTo(pts[from * 2]!, pts[from * 2 + 1]!);
      for (let s = from + 1; s <= to; s++) g.lineTo(pts[s * 2]!, pts[s * 2 + 1]!);
      g.stroke();
    };

    // The still layer: land, lights and the faint route web
    const paintLayer = () => {
      layer.width = Math.round(w * dpr);
      layer.height = Math.round(h * dpr);
      lctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      lctx.clearRect(0, 0, w, h);
      if (!earth) return;
      const list: number[] = [];
      cols = Math.ceil(w / GRID);
      const rows = Math.ceil(h / GRID);
      dotAt = new Int32Array(cols * rows).fill(-1);
      for (let gy = 0; gy < rows; gy++) {
        const y = gy * GRID + GRID / 2;
        if (y < oy || y > oy + mapH) continue;
        const lat = EARTH_TOP - ((y - oy) / mapH) * (EARTH_TOP - SOUTH);
        for (let gx = 0; gx < cols; gx++) {
          const x = gx * GRID + GRID / 2;
          const lon = CENTRE - 180 + ((x - ox) / mapW) * 360;
          const level = earth.sample(lat, lon);
          if (level < 0) continue;
          dotAt[gy * cols + gx] = list.length / 3;
          list.push(x, y, level);
        }
      }
      dots = new Float32Array(list);
      heat = new Float32Array(dots.length / 3);

      lctx.fillStyle = "rgba(128,170,186,0.2)";
      for (let i = 0; i < dots.length; i += 3) lctx.fillRect(dots[i]! - 0.7, dots[i + 1]! - 0.7, 1.4, 1.4);

      lctx.globalCompositeOperation = "lighter";
      sparkle = [];
      for (let i = 0; i < dots.length; i += 3) {
        const level = dots[i + 2]!;
        if (!level) continue;
        // A lit dot becomes a small cluster of lights, more of them in big cities
        const count = 1 + Math.floor(level / 4);
        for (let k = 0; k < count; k++) {
          const x = dots[i]! + (Math.random() - 0.5) * GRID;
          const y = dots[i + 1]! + (Math.random() - 0.5) * GRID;
          const b = 0.18 + (level / 15) * 0.82;
          const size = 2 + b * 6;
          lctx.globalAlpha = Math.min(1, 0.35 + b * 0.6);
          lctx.drawImage(b > 0.85 ? white : warm, x - size / 2, y - size / 2, size, size);
          if (Math.random() < 0.12) sparkle.push(x, y, b, Math.random() * 6.28);
        }
      }
      lctx.globalAlpha = 1;

      // The route web, very faint until light runs along it
      lctx.lineWidth = 0.9;
      for (const r of routes) {
        lctx.strokeStyle = r.b < CANADA.length ? "rgba(255,200,120,0.16)" : "rgba(170,210,225,0.1)";
        strokeRoute(lctx, r.pts);
      }
      lctx.globalCompositeOperation = "source-over";
    };

    const resize = () => {
      const r = box.getBoundingClientRect();
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = r.width;
      h = r.height;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      // Fill the width; on narrow screens keep the height and crop the sides
      mapW = Math.max(w, h * ASPECT);
      mapH = mapW / ASPECT;
      ox = (w - mapW) / 2;
      oy = (h - mapH) / 2;
      buildRoutes();
      paintLayer();
    };

    const warmAround = (x: number, y: number, radius: number, strength: number) => {
      const reach = Math.ceil(radius / GRID);
      const gx0 = Math.floor(x / GRID);
      const gy0 = Math.floor(y / GRID);
      for (let gy = gy0 - reach; gy <= gy0 + reach; gy++) {
        for (let gx = gx0 - reach; gx <= gx0 + reach; gx++) {
          if (gx < 0 || gx >= cols || gy < 0) continue;
          const i = dotAt[gy * cols + gx];
          if (i === undefined || i < 0) continue;
          const d = Math.hypot(dots[i * 3]! - x, dots[i * 3 + 1]! - y);
          if (d < radius) heat[i] = Math.max(heat[i]!, strength * (1 - d / radius) ** 1.2);
        }
      }
    };

    const fire = (route: Route, forward: boolean) => {
      if (pulses.length < 64) pulses.push({ route, t: 0, forward, speed: 0.28 + Math.random() * 0.16 });
    };

    const nearRoute = (r: Route, x: number, y: number, within: number) => {
      for (let s = 0; s <= SAMPLES; s += 2) if (Math.hypot(r.pts[s * 2]! - x, r.pts[s * 2 + 1]! - y) < within) return true;
      return false;
    };

    const frame = (time: number) => {
      const dt = Math.min(0.05, (time - last) / 1000);
      last = time;
      ctx.clearRect(0, 0, w, h);
      ctx.drawImage(layer, 0, 0, w, h);
      if (!earth || still) return;

      // Background traffic, mostly towards Canada
      if (time > nextPulse) {
        nextPulse = time + 90 + Math.random() * 160;
        const r = routes[Math.floor(Math.random() * routes.length)]!;
        fire(r, r.a >= CANADA.length ? Math.random() < 0.85 : Math.random() < 0.5);
      }
      for (let i = 0; i < heat.length; i++) heat[i] = heat[i]! > 0.01 ? heat[i]! * 0.965 : 0;
      if (pointer) warmAround(pointer.x, pointer.y, 90, 1);

      ctx.globalCompositeOperation = "lighter";

      // A soft light where the pointer is, so the sea responds too
      if (pointer) {
        const spot = ctx.createRadialGradient(pointer.x, pointer.y, 0, pointer.x, pointer.y, 140);
        spot.addColorStop(0, "rgba(255,190,110,0.12)");
        spot.addColorStop(1, "rgba(255,190,110,0)");
        ctx.fillStyle = spot;
        ctx.fillRect(pointer.x - 140, pointer.y - 140, 280, 280);
      }

      // Lights twinkle
      for (let i = 0; i < sparkle.length; i += 4) {
        const a = 0.5 + 0.5 * Math.sin(time * 0.0025 + sparkle[i + 3]!);
        const size = 3 + sparkle[i + 2]! * 6;
        ctx.globalAlpha = a * 0.5 * sparkle[i + 2]!;
        ctx.drawImage(warm, sparkle[i]! - size / 2, sparkle[i + 1]! - size / 2, size, size);
      }

      // Land lit by the pointer and by arriving routes
      for (let i = 0; i < heat.length; i++) {
        const hot = heat[i]!;
        if (hot < 0.04) continue;
        const x = dots[i * 3]!;
        const y = dots[i * 3 + 1]!;
        ctx.globalAlpha = Math.min(1, hot * 1.1);
        ctx.fillStyle = "rgb(255,214,150)";
        ctx.fillRect(x - 1, y - 1, 2, 2);
        if (hot > 0.25) {
          const size = 4 + hot * 9;
          ctx.globalAlpha = hot * 0.7;
          ctx.drawImage(warm, x - size / 2, y - size / 2, size, size);
        }
      }
      ctx.globalAlpha = 1;

      // Routes near the pointer brighten, and now and then fire
      if (pointer) {
        ctx.lineWidth = 1.1;
        for (const r of routes) {
          if (!nearRoute(r, pointer.x, pointer.y, 46)) continue;
          ctx.strokeStyle = "rgba(255,206,130,0.45)";
          strokeRoute(ctx, r.pts);
          if (Math.random() < 0.02) fire(r, Math.random() < 0.5);
        }
      }

      // Light travelling along routes: a bright head and a fading tail
      const next: Pulse[] = [];
      for (const p of pulses) {
        p.t += p.speed * dt;
        const r = p.route;
        if (p.t >= 1) {
          const end = p.forward ? r.b : r.a;
          if (end >= 0) nodeGlow[end] = 1;
          const at = p.forward ? SAMPLES : 0;
          warmAround(r.pts[at * 2]!, r.pts[at * 2 + 1]!, 34, 0.9);
          ripples.push({ x: r.pts[at * 2]!, y: r.pts[at * 2 + 1]!, age: 0 });
          continue;
        }
        next.push(p);
        const head = Math.round(p.t * SAMPLES);
        const tail = Math.max(0, head - 16);
        for (let s = tail; s < head; s++) {
          const i0 = p.forward ? s : SAMPLES - s;
          const i1 = p.forward ? s + 1 : SAMPLES - s - 1;
          ctx.strokeStyle = `rgba(255,205,125,${((s - tail + 1) / (head - tail + 1)) * 0.95})`;
          ctx.lineWidth = 1.8;
          ctx.beginPath();
          ctx.moveTo(r.pts[i0 * 2]!, r.pts[i0 * 2 + 1]!);
          ctx.lineTo(r.pts[i1 * 2]!, r.pts[i1 * 2 + 1]!);
          ctx.stroke();
        }
        const hi = p.forward ? head : SAMPLES - head;
        ctx.drawImage(white, r.pts[hi * 2]! - 7, r.pts[hi * 2 + 1]! - 7, 14, 14);
      }
      pulses = next;
      routes = routes.filter((r) => !r.temp || pulses.some((p) => p.route === r));

      // Cities: a soft glow that flares when light arrives; Toronto breathes
      nodes.forEach((n, i) => {
        nodeGlow[i] = (nodeGlow[i] ?? 0) * 0.95;
        const breathe = i === 0 ? 0.35 + 0.25 * Math.sin(time * 0.003) : 0;
        const g = Math.min(1, 0.25 + nodeGlow[i]! + breathe);
        const size = 10 + g * 22;
        ctx.globalAlpha = g;
        ctx.drawImage(warm, n[0] - size / 2, n[1] - size / 2, size, size);
        ctx.globalAlpha = Math.min(1, 0.6 + g * 0.4);
        ctx.drawImage(white, n[0] - 4, n[1] - 4, 8, 8);
      });
      ctx.globalAlpha = 1;
      ripples = ripples.filter((r) => (r.age += dt * 1.1) < 1);
      for (const r of ripples) {
        ctx.strokeStyle = `rgba(255,214,150,${(1 - r.age) * 0.7})`;
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        ctx.arc(r.x, r.y, 4 + r.age * 26, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.globalCompositeOperation = "source-over";
    };

    const loop = (time: number) => {
      raf = 0;
      if (!visible || disposed) return;
      frame(time);
      raf = requestAnimationFrame(loop);
    };
    const start = () => {
      if (still || raf || !visible || disposed) return;
      last = performance.now();
      raf = requestAnimationFrame(loop);
    };

    const local = (e: PointerEvent) => {
      const r = canvas.getBoundingClientRect();
      return { x: e.clientX - r.left, y: e.clientY - r.top };
    };
    const onMove = (e: PointerEvent) => {
      pointer = local(e);
    };
    const onLeave = () => {
      pointer = null;
    };
    const onClick = (e: PointerEvent) => {
      if (still || !earth) return;
      const p = local(e);
      let nearest = -1;
      let best = 44;
      nodes.forEach((n, i) => {
        const d = Math.hypot(n[0] - p.x, n[1] - p.y);
        if (d < best) [best, nearest] = [d, i];
      });
      warmAround(p.x, p.y, 70, 1);
      ripples.push({ x: p.x, y: p.y, age: 0 });
      if (nearest >= 0) {
        nodeGlow[nearest] = 1;
        for (const r of routes) {
          if (r.a === nearest) fire(r, true);
          else if (r.b === nearest) fire(r, false);
        }
        return;
      }
      // A new place: draw temporary routes from it to three Canadian cities
      for (const c of [0, 1, 2]) {
        const route: Route = { a: -1, b: c, pts: curve([p.x, p.y], nodes[c]!), temp: true };
        routes.push(route);
        fire(route, true);
      }
    };

    resize();
    frame(performance.now());
    const ro = new ResizeObserver(() => {
      resize();
      frame(performance.now());
    });
    ro.observe(box);
    const io = new IntersectionObserver(([entry]) => {
      visible = Boolean(entry?.isIntersecting);
      if (visible) start();
    });
    io.observe(box);
    box.addEventListener("pointermove", onMove);
    box.addEventListener("pointerleave", onLeave);
    box.addEventListener("pointerdown", onClick);

    loadEarth()
      .then((loaded) => {
        if (disposed || !loaded) return;
        earth = loaded;
        paintLayer();
        frame(performance.now());
        start();
      })
      .catch(() => undefined);

    return () => {
      disposed = true;
      cancelAnimationFrame(raf);
      ro.disconnect();
      io.disconnect();
      box.removeEventListener("pointermove", onMove);
      box.removeEventListener("pointerleave", onLeave);
      box.removeEventListener("pointerdown", onClick);
    };
  }, []);

  return (
    <div ref={wrap} className={className ? `earth-lights ${className}` : "earth-lights"} aria-hidden="true">
      <canvas ref={canvasRef} />
    </div>
  );
}
