import * as THREE from "../vendor/three/three.module.min.js";
import { OrbitControls } from "../vendor/three/OrbitControls.js";
import { RoomEnvironment } from "../vendor/three/RoomEnvironment.js";
import { RoundedBoxGeometry } from "../vendor/three/RoundedBoxGeometry.js";
import { INPUT_EVENT_TYPE } from "../vendor/cm-chessboard/src/Chessboard.js";
import { PIECES_3D_SETS } from "./settings.js";

const STAUNTON_BASE = new URL("../vendor/staunton/", import.meta.url).href;
const CHESS3D_BASE = new URL("../vendor/chess3d/", import.meta.url).href;
const CUSTOM_VIEW_KEY = "ctp.board3d.customView";
const EMPTY_FEN = "8/8/8/8/8/8/8/8 w - - 0 1";

function readCustomView() {
  try {
    const raw = JSON.parse(localStorage.getItem(CUSTOM_VIEW_KEY) || "null");
    if (!raw || typeof raw !== "object") return null;
    const radius = Number(raw.radius);
    const phi = Number(raw.phi);
    const relTheta = Number(raw.relTheta);
    if (!Number.isFinite(radius) || !Number.isFinite(phi) || !Number.isFinite(relTheta)) {
      return null;
    }
    return {
      radius: Math.max(7.0, Math.min(26.0, radius)),
      phi: Math.max(0.06, Math.min(Math.PI * 0.47, phi)),
      relTheta,
    };
  } catch {
    return null;
  }
}

function writeCustomView(view) {
  try {
    localStorage.setItem(CUSTOM_VIEW_KEY, JSON.stringify(view));
  } catch {
    /* ignore storage quota/privacy errors */
  }
}

const BOARD_SPAN = 8.0;
const BORDER_WIDTH = 0.88;
const TOTAL_SPAN = BOARD_SPAN + BORDER_WIDTH * 2;
const BOARD_HEIGHT = 0.42;

const FILES = "abcdefgh";
const MARKER_Y = 0.012;
const ARROW_Y = 0.028;

// Cached per piece set / board theme so switching puzzles or flipping 2D/3D is instant.
const cachedSetPromises = new Map();
const cachedBoardTexturesMap = new Map();
let cachedPieceTextures = null;

function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Fast smooth 2D value noise for convincing procedural wood grain.
function makeNoise2D(seed = 1337, size = 128) {
  const rng = mulberry32(seed);
  const grid = new Float32Array(size * size);
  for (let i = 0; i < grid.length; i++) grid[i] = rng();
  const sample = (x, y) => {
    const xi = ((Math.floor(x) % size) + size) % size;
    const yi = ((Math.floor(y) % size) + size) % size;
    const xf = x - Math.floor(x);
    const yf = y - Math.floor(y);
    const u = xf * xf * (3 - 2 * xf);
    const v = yf * yf * (3 - 2 * yf);
    const x1 = (xi + 1) % size;
    const y1 = (yi + 1) % size;
    const a = grid[yi * size + xi];
    const b = grid[yi * size + x1];
    const c = grid[y1 * size + xi];
    const d = grid[y1 * size + x1];
    return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
  };
  return (x, y) =>
    sample(x, y) * 0.56 +
    sample(x * 2.13 + 17.3, y * 2.13 + 9.1) * 0.28 +
    sample(x * 4.71 + 41.7, y * 4.71 + 23.4) * 0.16;
}

function clampByte(v) {
  return v < 0 ? 0 : v > 255 ? 255 : v | 0;
}

function drawKnotCorner(ctx, cx, cy, size, rot, colorMain, colorEdge) {
  // Draw an inlaid Greek-key / interlocking Celtic corner motif like classic tournament boards.
  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate(rot);
  const s = size / 10;

  const strokeLines = (stroke, width) => {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = width;
    ctx.lineCap = "square";
    ctx.lineJoin = "miter";
    ctx.beginPath();
    // Outer L frame
    ctx.moveTo(-4.5 * s, -4.5 * s);
    ctx.lineTo(4.5 * s, -4.5 * s);
    ctx.lineTo(4.5 * s, 4.5 * s);
    // Return arms forming interlocking labyrinth
    ctx.moveTo(-4.5 * s, -4.5 * s);
    ctx.lineTo(-4.5 * s, 1.5 * s);
    ctx.lineTo(1.5 * s, 1.5 * s);
    ctx.lineTo(1.5 * s, -1.5 * s);
    ctx.lineTo(-1.5 * s, -1.5 * s);
    ctx.moveTo(-1.5 * s, 4.5 * s);
    ctx.lineTo(4.5 * s, 4.5 * s);
    ctx.moveTo(-1.5 * s, 4.5 * s);
    ctx.lineTo(-1.5 * s, -0.1 * s);
    // Cross bar interlocking center
    ctx.moveTo(-4.5 * s, -1.5 * s);
    ctx.lineTo(4.5 * s, -1.5 * s);
    ctx.moveTo(1.5 * s, -4.5 * s);
    ctx.lineTo(1.5 * s, 4.5 * s);
    ctx.stroke();

    // Inner bright diamond knot accent
    ctx.beginPath();
    ctx.rect(-3.0 * s, -3.0 * s, 1.5 * s, 1.5 * s);
    ctx.rect(1.5 * s, 1.5 * s, 1.5 * s, 1.5 * s);
    ctx.stroke();
  };

  strokeLines(colorEdge, s * 1.15);
  strokeLines(colorMain, s * 0.56);
  ctx.restore();
}

function createWoodPieceTextures() {
  if (cachedPieceTextures) return cachedPieceTextures;
  const size = 512;
  const n1 = makeNoise2D(4021, 128);
  const n2 = makeNoise2D(8819, 128);

  function buildPieceWood(baseRgb, grainRgb, grainContrast, roughBase, roughVar) {
    const colCanvas = document.createElement("canvas");
    colCanvas.width = colCanvas.height = size;
    const cCtx = colCanvas.getContext("2d");
    const cImg = cCtx.createImageData(size, size);

    const rghCanvas = document.createElement("canvas");
    rghCanvas.width = rghCanvas.height = size;
    const rCtx = rghCanvas.getContext("2d");
    const rImg = rCtx.createImageData(size, size);

    for (let y = 0; y < size; y++) {
      for (let x = 0; x < size; x++) {
        const u = x / size;
        const v = y / size;
        // Very subtle, fine longitudinal hardwood fibers (no zebra stripes!).
        const fiber = n1(u * 28.0, v * 3.5);
        const micro = n2(u * 64.0, v * 8.0);
        const cloud = n1(u * 3.0 + 5.1, v * 3.0 + 2.3);
        const t = Math.min(
          1,
          Math.max(0, (fiber * 0.55 + micro * 0.25 + cloud * 0.20) * grainContrast),
        );

        const idx = (y * size + x) * 4;
        cImg.data[idx] = clampByte(baseRgb[0] + (grainRgb[0] - baseRgb[0]) * t);
        cImg.data[idx + 1] = clampByte(baseRgb[1] + (grainRgb[1] - baseRgb[1]) * t);
        cImg.data[idx + 2] = clampByte(baseRgb[2] + (grainRgb[2] - baseRgb[2]) * t);
        cImg.data[idx + 3] = 255;

        const rv = clampByte((roughBase + (fiber - 0.5) * roughVar) * 255);
        rImg.data[idx] = rImg.data[idx + 1] = rImg.data[idx + 2] = rv;
        rImg.data[idx + 3] = 255;
      }
    }
    cCtx.putImageData(cImg, 0, 0);
    rCtx.putImageData(rImg, 0, 0);

    const map = new THREE.CanvasTexture(colCanvas);
    map.colorSpace = THREE.SRGBColorSpace;
    map.wrapS = map.wrapT = THREE.RepeatWrapping;
    map.anisotropy = 8;

    const roughnessMap = new THREE.CanvasTexture(rghCanvas);
    roughnessMap.wrapS = roughnessMap.wrapT = THREE.RepeatWrapping;
    roughnessMap.anisotropy = 4;

    return { map, roughnessMap };
  }

  cachedPieceTextures = {
    // Classic warm golden-honey boxwood (hand-rubbed matte-satin finish)
    white: buildPieceWood([216, 178, 124], [168, 122, 70], 0.30, 0.62, 0.08),
    // Classic deep espresso-mahogany / oil-rubbed rosewood
    black: buildPieceWood([56, 31, 19], [20, 9, 5], 0.38, 0.56, 0.08),
    // Solid mahogany side grain for board slab
    side: buildPieceWood([84, 42, 20], [34, 15, 7], 0.72, 0.64, 0.12),
  };
  return cachedPieceTextures;
}

function createBoardTopTextures(boardTheme = "wood") {
  const theme = boardTheme === "green" ? "green" : "wood";
  if (cachedBoardTexturesMap.has(theme)) return cachedBoardTexturesMap.get(theme);
  const size = 2048;
  const colCanvas = document.createElement("canvas");
  colCanvas.width = colCanvas.height = size;
  const cCtx = colCanvas.getContext("2d");

  const rghCanvas = document.createElement("canvas");
  rghCanvas.width = rghCanvas.height = size;
  const rCtx = rghCanvas.getContext("2d");

  const bmpCanvas = document.createElement("canvas");
  bmpCanvas.width = bmpCanvas.height = size;
  const bCtx = bmpCanvas.getContext("2d");

  const cImg = cCtx.createImageData(size, size);
  const rImg = rCtx.createImageData(size, size);
  const bImg = bCtx.createImageData(size, size);

  const nA = makeNoise2D(1973, 128);
  const nB = makeNoise2D(6151, 128);
  const nC = makeNoise2D(3571, 128);
  const rng = mulberry32(991);

  // Fast deterministic hash for fine scattered mineral flecks & open wood pores
  function hash2(ix, iy) {
    let h = Math.imul(ix, 374761393) ^ Math.imul(iy, 668265263);
    h = Math.imul(h ^ (h >>> 13), 1274126177);
    return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
  }

  // Per-square organic veneer seeds: subtle mottled clouds, pores & occasional tiny knot.
  const sqSeeds = [];
  for (let r = 0; r < 8; r++) {
    sqSeeds[r] = [];
    for (let f = 0; f < 8; f++) {
      const hasKnot = rng() < 0.22;
      sqSeeds[r][f] = {
        ox: rng() * 53,
        oy: rng() * 53,
        // Gentle slight angle variation around horizontal/vertical (like real book-matched veneer)
        rot: (rng() - 0.5) * 0.14,
        tintR: (rng() - 0.5) * 14,
        tintG: (rng() - 0.5) * 11,
        tintB: (rng() - 0.5) * 8,
        gradX: (rng() - 0.5) * 0.22,
        gradY: (rng() - 0.5) * 0.22,
        knotX: hasKnot ? 0.18 + rng() * 0.64 : -10,
        knotY: hasKnot ? 0.18 + rng() * 0.64 : -10,
        knotR: hasKnot ? 0.045 + rng() * 0.055 : 0.01,
      };
    }
  }

  const borderPx = (BORDER_WIDTH / TOTAL_SPAN) * size;
  const fieldPx = size - borderPx * 2;
  const sqPx = fieldPx / 8;

  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const idx = (y * size + x) * 4;
      const inField =
        x >= borderPx && x < size - borderPx && y >= borderPx && y < size - borderPx;

      let r = 0, g = 0, b = 0, rough = 0.36, bump = 128;

      if (inField) {
        const fx = x - borderPx;
        const fy = y - borderPx;
        const file = Math.min(7, Math.floor(fx / sqPx));
        const rankFromTop = Math.min(7, Math.floor(fy / sqPx));
        const isLight = (file + rankFromTop) % 2 === 0;
        const sd = sqSeeds[rankFromTop][file];

        const lx = (fx - file * sqPx) / sqPx;
        const ly = (fy - rankFromTop * sqPx) / sqPx;
        const rx = Math.cos(sd.rot) * (lx - 0.5) - Math.sin(sd.rot) * (ly - 0.5) + 0.5;
        const ry = Math.sin(sd.rot) * (lx - 0.5) + Math.cos(sd.rot) * (ly - 0.5) + 0.5;

        // Organic mottled/clouded veneer (multi-scale noise — NO repeating sine stripes!)
        const cloudLarge = nA(rx * 2.1 + sd.ox, ry * 2.1 + sd.oy);
        const cloudMed = nB(rx * 5.2 + sd.oy, ry * 3.8 + sd.ox);
        // Very soft anisotropic horizontal grain fibers stretched wide
        const streak = nC(rx * 3.4 + sd.ox, ry * 19.0 + sd.oy);
        const microStreak = nB(rx * 8.5 + sd.oy, ry * 42.0 + sd.ox);

        // Scattered tiny mineral specks & fine horizontal wood pores
        const poreNoise = hash2((x >> 1) + file * 97, y + rankFromTop * 193);
        const pore = poreNoise > 0.91 ? (poreNoise - 0.91) * 6.5 : 0;
        const fineGrain = hash2(x, y) - 0.5;

        // Subtle natural wood knot on ~22% of squares
        let knot = 0;
        if (sd.knotX > 0) {
          const kd = Math.hypot((lx - sd.knotX) * 0.9, (ly - sd.knotY) * 1.35);
          if (kd < sd.knotR * 1.6) {
            const kNorm = 1 - kd / (sd.knotR * 1.6);
            knot = kNorm * kNorm * (0.48 + nB(rx * 18 + sd.ox, ry * 18 + sd.oy) * 0.32);
          }
        }

        // Gentle warm tonal shading across each square
        const grad = (lx - 0.5) * sd.gradX + (ly - 0.5) * sd.gradY;

        // Combine scattered mottled blotches + faint streaks + pores + knots
        const mottle =
          cloudLarge * 0.42 +
          cloudMed * 0.28 +
          streak * 0.18 +
          microStreak * 0.12 +
          grad;
        const t = Math.min(1, Math.max(0, mottle * 0.88 + pore * 0.30 + knot * 0.58));

        // Soft worn square seam (subtle darkened hairline, never harsh)
        const edgeDist = Math.min(lx, 1 - lx, ly, 1 - ly);
        const seam = edgeDist < 0.016 ? (1 - edgeDist / 0.016) * 0.18 : 0;
        // Faint organic lacquer wear across the whole board for realistic glints
        const patina = nA(x / size * 4.5 + 3.1, y / size * 4.5 + 7.4);

        if (theme === "green") {
          if (isLight) {
            // Classic tournament sage-cream with soft subtle organic mottling
            r = 224 - t * 28 + sd.tintR * 0.55 + fineGrain * 6 - seam * 26;
            g = 226 - t * 28 + sd.tintG * 0.55 + fineGrain * 6 - seam * 26;
            b = 202 - t * 26 + sd.tintB * 0.45 + fineGrain * 5 - seam * 22;
            rough = 0.62 + t * 0.12 + patina * 0.08 + seam * 0.12;
          } else {
            // Rich deep forest-emerald tournament green
            r = 98 - t * 30 + sd.tintR * 0.45 + fineGrain * 6 - seam * 18;
            g = 132 - t * 34 + sd.tintG * 0.50 + fineGrain * 6 - seam * 20;
            b = 96 - t * 28 + sd.tintB * 0.45 + fineGrain * 5 - seam * 16;
            rough = 0.60 + t * 0.12 + patina * 0.08 + seam * 0.12;
          }
        } else if (isLight) {
          // Warm muted golden-tan maple / satinwood veneer (no washed-out glare)
          r = 216 - t * 48 + sd.tintR + fineGrain * 9 - seam * 34;
          g = 178 - t * 50 + sd.tintG + fineGrain * 8 - seam * 30;
          b = 114 - t * 42 + sd.tintB + fineGrain * 6 - seam * 22;
          rough = 0.60 + t * 0.14 + patina * 0.08 + pore * 0.14 + seam * 0.14;
        } else {
          // Rich deeper chocolate-walnut veneer
          r = 120 - t * 54 + sd.tintR + fineGrain * 8 - seam * 20;
          g = 68 - t * 36 + sd.tintG + fineGrain * 6 - seam * 15;
          b = 38 - t * 24 + sd.tintB + fineGrain * 5 - seam * 10;
          rough = 0.58 + t * 0.14 + patina * 0.08 + pore * 0.14 + seam * 0.14;
        }
        bump =
          128 +
          (streak - 0.5) * 16 +
          (cloudMed - 0.5) * 12 +
          fineGrain * 18 -
          pore * 26 -
          seam * 46;
      } else {
        // Deeper figured outer frame (dark walnut for wood, deep forest-slate for green)
        const u = x / size;
        const v = y / size;
        const warpX = nA(u * 4.6 + 1.3, v * 4.6 + 2.7) * 0.18;
        const warpY = nB(u * 4.6 + 6.1, v * 4.6 + 4.3) * 0.18;
        const cloud1 = nA((u + warpX) * 6.8, (v + warpY) * 6.8);
        const cloud2 = nC((u - warpY * 0.6) * 14.5 + 3.7, (v + warpX * 0.6) * 14.5 + 1.9);
        const micro = nB(u * 38, v * 38);
        const poreNoise = hash2(x >> 1, y >> 1);
        const pore = poreNoise > 0.90 ? (poreNoise - 0.90) * 5.2 : 0;
        const grain = hash2(x, y) - 0.5;
        const mottle = Math.min(1, Math.max(0, cloud1 * 0.50 + cloud2 * 0.30 + micro * 0.20 + pore * 0.25));

        const edgeX = Math.min(x, size - 1 - x) / borderPx;
        const edgeY = Math.min(y, size - 1 - y) / borderPx;
        const bevel = Math.min(1, Math.min(edgeX, edgeY) * 8.5);
        const shade = 0.72 + bevel * 0.28;

        if (theme === "green") {
          r = (66 - mottle * 26 + grain * 6) * shade;
          g = (84 - mottle * 32 + grain * 7) * shade;
          b = (68 - mottle * 26 + grain * 6) * shade;
        } else {
          r = (114 - mottle * 56 + grain * 9) * shade;
          g = (62 - mottle * 36 + grain * 7) * shade;
          b = (33 - mottle * 22 + grain * 5) * shade;
        }
        rough = 0.56 + mottle * 0.16 + pore * 0.14;
        bump = 128 + (cloud2 - 0.5) * 20 + (micro - 0.5) * 16 + grain * 18 - pore * 24;
      }

      cImg.data[idx] = clampByte(r);
      cImg.data[idx + 1] = clampByte(g);
      cImg.data[idx + 2] = clampByte(b);
      cImg.data[idx + 3] = 255;

      const rv = clampByte(rough * 255);
      rImg.data[idx] = rImg.data[idx + 1] = rImg.data[idx + 2] = rv;
      rImg.data[idx + 3] = 255;

      const bv = clampByte(bump);
      bImg.data[idx] = bImg.data[idx + 1] = bImg.data[idx + 2] = bv;
      bImg.data[idx + 3] = 255;
    }
  }

  cCtx.putImageData(cImg, 0, 0);
  rCtx.putImageData(rImg, 0, 0);
  bCtx.putImageData(bImg, 0, 0);

  // Crisp inlaid boxwood + ebony pinstripe border around the 8x8 playing field
  const drawFrame = (pad, width, color) => {
    cCtx.strokeStyle = color;
    cCtx.lineWidth = width;
    cCtx.strokeRect(
      borderPx - pad,
      borderPx - pad,
      fieldPx + pad * 2,
      fieldPx + pad * 2,
    );
  };
  drawFrame(3, 5, "#f0ddb0");
  drawFrame(9, 4, "#24130a");
  drawFrame(15, 3, "#e4c482");

  // Outer refined inlay frame connecting the 4 decorative corner knots
  const outerPad = borderPx * 0.78;
  const drawOuter = (pad, width, color) => {
    cCtx.strokeStyle = color;
    cCtx.lineWidth = width;
    cCtx.strokeRect(
      borderPx - pad,
      borderPx - pad,
      fieldPx + pad * 2,
      fieldPx + pad * 2,
    );
  };
  drawOuter(outerPad - 4, 3, "#26140b");
  drawOuter(outerPad, 4, "#e6cb95");
  drawOuter(outerPad + 5, 3, "#26140b");

  // 4 Greek-key corner inlays echoing classic tournament boards
  const knotSize = borderPx * 0.68;
  const knotOffset = borderPx * 0.46;
  const corners = [
    [knotOffset, knotOffset, 0],
    [size - knotOffset, knotOffset, Math.PI * 0.5],
    [size - knotOffset, size - knotOffset, Math.PI],
    [knotOffset, size - knotOffset, -Math.PI * 0.5],
  ];
  for (const [cx, cy, rot] of corners) {
    drawKnotCorner(cCtx, cx, cy, knotSize, rot, "#e8d2a2", "#26140a");
  }

  const mapNoCoords = new THREE.CanvasTexture(colCanvas);
  mapNoCoords.colorSpace = THREE.SRGBColorSpace;
  mapNoCoords.anisotropy = 16;

  // Build variants with crisp inlaid coordinates for White and Black orientations.
  function makeCoordVariant(flip) {
    const cv = document.createElement("canvas");
    cv.width = cv.height = size;
    const ctx = cv.getContext("2d");
    ctx.drawImage(colCanvas, 0, 0);
    ctx.save();
    ctx.fillStyle = "rgba(244, 224, 178, 0.88)";
    ctx.shadowColor = "rgba(28, 13, 6, 0.85)";
    ctx.shadowBlur = 4;
    ctx.font = `700 ${Math.round(borderPx * 0.27)}px Georgia, "Times New Roman", serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";

    for (let i = 0; i < 8; i++) {
      // Board mesh stays fixed in world space (a1 at -X,+Z / canvas bottom-left),
      // so labels always follow FILES[i] left-to-right and 8-i top-to-bottom.
      // Flip only rotates glyph orientation so text reads upright from Black's side.
      const fileLabel = FILES[i];
      const rankLabel = String(8 - i);
      const xPos = borderPx + (i + 0.5) * sqPx;
      const yPos = borderPx + (i + 0.5) * sqPx;
      const drawGlyph = (text, x, y) => {
        if (flip) {
          ctx.save();
          ctx.translate(x, y);
          ctx.rotate(Math.PI);
          ctx.fillText(text, 0, 0);
          ctx.restore();
        } else {
          ctx.fillText(text, x, y);
        }
      };
      drawGlyph(fileLabel, xPos, size - borderPx * 0.56);
      drawGlyph(fileLabel, xPos, borderPx * 0.56);
      drawGlyph(rankLabel, borderPx * 0.56, yPos);
      drawGlyph(rankLabel, size - borderPx * 0.56, yPos);
    }
    ctx.restore();
    const tex = new THREE.CanvasTexture(cv);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 16;
    return tex;
  }

  const roughnessMap = new THREE.CanvasTexture(rghCanvas);
  roughnessMap.anisotropy = 8;

  const bumpMap = new THREE.CanvasTexture(bmpCanvas);
  bumpMap.anisotropy = 8;

  const result = {
    mapNoCoords,
    mapWhite: makeCoordVariant(false),
    mapBlack: makeCoordVariant(true),
    roughnessMap,
    bumpMap,
  };
  cachedBoardTexturesMap.set(theme, result);
  return result;
}

function createBackdropTexture(boardTheme = "wood") {
  const c = document.createElement("canvas");
  c.width = 512;
  c.height = 512;
  const ctx = c.getContext("2d");
  const grad = ctx.createRadialGradient(256, 232, 30, 256, 256, 360);
  if (boardTheme === "green") {
    grad.addColorStop(0, "#4e6457");
    grad.addColorStop(0.52, "#35473d");
    grad.addColorStop(1, "#1e2a24");
  } else {
    grad.addColorStop(0, "#8f5a6d");
    grad.addColorStop(0.52, "#6c4050");
    grad.addColorStop(1, "#3d222c");
  }
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 512, 512);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function createContactShadowTexture() {
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const ctx = c.getContext("2d");
  const grad = ctx.createRadialGradient(64, 64, 10, 64, 64, 62);
  grad.addColorStop(0, "rgba(18, 8, 4, 0.58)");
  grad.addColorStop(0.55, "rgba(18, 8, 4, 0.30)");
  grad.addColorStop(0.82, "rgba(18, 8, 4, 0.08)");
  grad.addColorStop(1, "rgba(18, 8, 4, 0)");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
}

function loadPieceSet(setId = "walnut") {
  const validIds = Object.keys(PIECES_3D_SETS);
  const id = validIds.includes(setId) ? setId : "walnut";
  if (cachedSetPromises.has(id)) return cachedSetPromises.get(id);

  const buildUvGeo = (buf, info) => {
    const posQ = new Uint16Array(buf, info.pos[0], info.pos[1] / 2);
    const nrmQ = new Int8Array(buf, info.nrm[0], info.nrm[1]);
    const uvQ = new Uint16Array(buf, info.uv[0], info.uv[1] / 2);
    const idx = info.u32
      ? new Uint32Array(buf, info.idx[0], info.idx[1] / 4)
      : new Uint16Array(buf, info.idx[0], info.idx[1] / 2);
    const verts = info.verts;
    const positions = new Float32Array(verts * 3);
    const normals = new Float32Array(verts * 3);
    const uvs = new Float32Array(verts * 2);
    const [minX, minY, minZ] = info.min;
    const [maxX, maxY, maxZ] = info.max;
    const [uMin, vMin] = info.uvMin;
    const [uMax, vMax] = info.uvMax;
    const rx = maxX - minX, ry = maxY - minY, rz = maxZ - minZ;
    const ru = uMax - uMin, rv = vMax - vMin;

    for (let i = 0; i < verts; i++) {
      positions[i * 3] = minX + (posQ[i * 3] / 65535) * rx;
      positions[i * 3 + 1] = minY + (posQ[i * 3 + 1] / 65535) * ry;
      positions[i * 3 + 2] = minZ + (posQ[i * 3 + 2] / 65535) * rz;
      const nx = nrmQ[i * 3] / 127, ny = nrmQ[i * 3 + 1] / 127, nz = nrmQ[i * 3 + 2] / 127;
      const nl = Math.hypot(nx, ny, nz) || 1;
      normals[i * 3] = nx / nl;
      normals[i * 3 + 1] = ny / nl;
      normals[i * 3 + 2] = nz / nl;
      uvs[i * 2] = uMin + (uvQ[i * 2] / 65535) * ru;
      uvs[i * 2 + 1] = vMin + (uvQ[i * 2 + 1] / 65535) * rv;
    }

    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    geo.setAttribute("normal", new THREE.BufferAttribute(normals, 3));
    geo.setAttribute("uv", new THREE.BufferAttribute(uvs, 2));
    geo.setIndex(new THREE.BufferAttribute(idx, 1));
    geo.computeBoundingSphere();
    return geo;
  };

  const promise = (async () => {
    if (id === "staunton") {
      const [metaRes, binRes] = await Promise.all([
        fetch(STAUNTON_BASE + "staunton.json"),
        fetch(STAUNTON_BASE + "staunton.bin"),
      ]);
      if (!metaRes.ok || !binRes.ok) throw new Error("Could not load 3D Staunton assets.");
      const meta = await metaRes.json();
      const buf = await binRes.arrayBuffer();
      const geos = {};
      for (const [key, info] of Object.entries(meta.pieces)) {
        const posQ = new Uint16Array(buf, info.pos[0], info.pos[1] / 2);
        const nrmQ = new Int8Array(buf, info.nrm[0], info.nrm[1]);
        const idx = info.u32
          ? new Uint32Array(buf, info.idx[0], info.idx[1] / 4)
          : new Uint16Array(buf, info.idx[0], info.idx[1] / 2);
        const verts = info.verts;
        const positions = new Float32Array(verts * 3);
        const normals = new Float32Array(verts * 3);
        const uvs = new Float32Array(verts * 2);
        const [minX, minY, minZ] = info.min;
        const [maxX, maxY, maxZ] = info.max;
        const rx = maxX - minX, ry = maxY - minY, rz = maxZ - minZ;
        for (let i = 0; i < verts; i++) {
          const px = minX + (posQ[i * 3] / 65535) * rx;
          const py = minY + (posQ[i * 3 + 1] / 65535) * ry;
          const pz = minZ + (posQ[i * 3 + 2] / 65535) * rz;
          positions[i * 3] = px;
          positions[i * 3 + 1] = py;
          positions[i * 3 + 2] = pz;
          const nx = nrmQ[i * 3] / 127, ny = nrmQ[i * 3 + 1] / 127, nz = nrmQ[i * 3 + 2] / 127;
          const nl = Math.hypot(nx, ny, nz) || 1;
          normals[i * 3] = nx / nl;
          normals[i * 3 + 1] = ny / nl;
          normals[i * 3 + 2] = nz / nl;
          uvs[i * 2] = (px * 0.65 + pz * 0.76) * 0.92 + 0.5;
          uvs[i * 2 + 1] = py * 0.42 + (px - pz) * 0.08;
        }
        const geo = new THREE.BufferGeometry();
        geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
        geo.setAttribute("normal", new THREE.BufferAttribute(normals, 3));
        geo.setAttribute("uv", new THREE.BufferAttribute(uvs, 2));
        geo.setIndex(new THREE.BufferAttribute(idx, 1));
        geo.computeBoundingSphere();
        geos[key] = geo;
      }
      return { id, geos, sideGeos: null, materials: null, knightRotW: 0 };
    }

    // External packed CC0 set (walnut, deco) with per-piece PBR textures
    const base = CHESS3D_BASE + id + "/";
    const [metaRes, binRes] = await Promise.all([
      fetch(base + "set.json"),
      fetch(base + "set.bin"),
    ]);
    if (!metaRes.ok || !binRes.ok) throw new Error(`Could not load 3D set: ${id}`);
    const meta = await metaRes.json();
    const buf = await binRes.arrayBuffer();
    const loader = new THREE.TextureLoader();
    const geos = {};
    const sideGeos = meta.separateMeshes ? {} : null;
    const materials = {};

    const loadTex = (url, isColor) =>
      new Promise((resolve, reject) => {
        loader.load(
          url,
          (tex) => {
            if (isColor) tex.colorSpace = THREE.SRGBColorSpace;
            tex.flipY = false;
            tex.anisotropy = 4;
            resolve(tex);
          },
          undefined,
          reject,
        );
      });

    for (const [key, info] of Object.entries(meta.pieces)) {
      if (meta.separateMeshes) {
        sideGeos[key] = {
          w: buildUvGeo(buf, info.meshes.w),
          b: buildUvGeo(buf, info.meshes.b),
        };
      } else {
        geos[key] = buildUvGeo(buf, info);
      }
      materials[key] = {};
      for (const side of ["w", "b"]) {
        const [map, mrMap] = await Promise.all([
          loadTex(base + info.tex[side].c, true),
          loadTex(base + info.tex[side].m, false),
        ]);
        materials[key][side] = new THREE.MeshStandardMaterial({
          map,
          roughnessMap: mrMap,
          metalnessMap: mrMap,
          roughness: 1.0,
          // Soften specular glare on walnut pawns so bishops stay clearly distinct from above.
          metalness: id === "walnut" && key === "p" ? 0.15 : 0.9,
          envMapIntensity: id === "walnut" && key === "p" ? 0.24 : 0.54,
        });
      }
    }
    return { id, geos, sideGeos, materials, knightRotW: Number(meta.knightRotW) || 0 };
  })().catch((err) => {
    cachedSetPromises.delete(id);
    throw err;
  });

  cachedSetPromises.set(id, promise);
  return promise;
}

function squareToWorld(sq) {
  const f = sq.charCodeAt(0) - 97;
  const r = Number(sq[1]) - 1;
  return { x: f - 3.5, z: 3.5 - r };
}

function worldToSquare(x, z) {
  const f = Math.floor(x + 4);
  const r = 7 - Math.floor(z + 4);
  if (f < 0 || f > 7 || r < 0 || r > 7) return null;
  return FILES[f] + (r + 1);
}

function parseFenBoard(fen) {
  const map = new Map();
  const raw = (fen || EMPTY_FEN).split(" ")[0];
  if (!raw) return map;
  const rows = raw.split("/");
  for (let r = 0; r < 8 && r < rows.length; r++) {
    let f = 0;
    for (const ch of rows[r]) {
      if (ch >= "1" && ch <= "8") {
        f += Number(ch);
      } else if ("pnbrqkPNBRQK".includes(ch)) {
        const sq = FILES[f] + (8 - r);
        const color = ch === ch.toUpperCase() ? "w" : "b";
        map.set(sq, { color, type: ch.toLowerCase(), code: ch });
        f += 1;
      }
    }
  }
  return map;
}

function markerStyle(kind) {
  const k = String(kind?.class || kind || "").toLowerCase();
  if (k.includes("circle")) {
    let color = 0x168a38; // success / deep green
    if (k.includes("danger") || k.includes("red")) color = 0xc4231d;
    else if (k.includes("info") || k.includes("blue")) color = 0x1d5ec4;
    else if (k.includes("warning") || k.includes("orange")) color = 0xc97308;
    return { circle: true, border: color, opacity: 0.94 };
  }
  if (k.includes("bevel") || k.includes("capture")) {
    return { capture: true, border: 0x1f6fd4, opacity: 0.88 };
  }
  if (k.includes("red") || k.includes("danger")) {
    return { fill: 0xc4231d, border: 0xe03d35, opacity: 0.36 };
  }
  if (k.includes("dot")) {
    return { dot: true, fill: 0x1d5ec4, opacity: 0.72 };
  }
  if (k.includes("square")) {
    return { fill: 0x2c7be5, border: 0x5da0ff, opacity: 0.30 };
  }
  if (k.includes("frame")) {
    return { fill: 0xc99c00, border: 0xe8bc20, opacity: 0.36 };
  }
  return { fill: 0xc99c00, border: 0xe8bc20, opacity: 0.32 };
}

function arrowColor(kind) {
  const k = String(kind?.class || kind || "").toLowerCase();
  if (k.includes("danger") || k.includes("red")) return 0xc4231d;
  if (k.includes("info") || k.includes("blue")) return 0x1d5ec4;
  if (k.includes("warning") || k.includes("orange")) return 0xc97308;
  if (k.includes("success") || k.includes("green")) return 0x168a38;
  return 0xc99c00;
}

function annotationKindFromEvent(event) {
  const shift = Boolean(event.shiftKey);
  const alt = Boolean(event.altKey || event.metaKey);
  if (shift && alt) return "warning"; // Orange
  if (shift) return "danger";         // Red
  if (alt) return "info";             // Blue
  return "success";                   // Green
}

function createArrowMesh(from, to, colorHex) {
  const a = squareToWorld(from);
  const b = squareToWorld(to);
  const dx = b.x - a.x;
  const dz = b.z - a.z;
  const len = Math.hypot(dx, dz);
  if (len < 0.1) return null;

  const startPad = 0.20;
  const shaftLen = Math.max(0.16, len - startPad - 0.36);
  const shaftW = 0.135;
  const headW = 0.31;

  const shape = new THREE.Shape();
  shape.moveTo(startPad, -shaftW);
  shape.lineTo(startPad + shaftLen, -shaftW);
  shape.lineTo(startPad + shaftLen, -headW);
  shape.lineTo(len - 0.04, 0);
  shape.lineTo(startPad + shaftLen, headW);
  shape.lineTo(startPad + shaftLen, shaftW);
  shape.lineTo(startPad, shaftW);
  shape.closePath();

  const geo = new THREE.ExtrudeGeometry(shape, {
    depth: 0.026,
    bevelEnabled: true,
    bevelThickness: 0.008,
    bevelSize: 0.008,
    bevelSegments: 2,
  });
  geo.rotateX(Math.PI / 2);

  const mat = new THREE.MeshStandardMaterial({
    color: colorHex,
    emissive: colorHex,
    emissiveIntensity: 0.06,
    roughness: 0.45,
    metalness: 0.04,
    transparent: true,
    opacity: 0.96,
  });
  const mesh = new THREE.Mesh(geo, mat);
  mesh.position.set(a.x, ARROW_Y + 0.026, a.z);
  mesh.rotation.y = -Math.atan2(dz, dx);
  mesh.renderOrder = 3;
  return mesh;
}

function easeOutCubic(t) {
  return 1 - Math.pow(1 - t, 3);
}

function disposeObject3D(obj) {
  if (!obj) return;
  obj.geometry?.dispose?.();
  if (Array.isArray(obj.material)) obj.material.forEach((m) => m?.dispose?.());
  else obj.material?.dispose?.();
}

function disposeGroup(group) {
  if (!group) return;
  while (group.children.length) {
    disposeObject3D(group.children.pop());
  }
}

export class Chessboard3D {
  constructor(host, options = {}) {
    this.host = host;
    this.options = options;
    this.settings = options.settings || {};
    this.orientation = options.orientation === "b" ? "b" : "w";
    this.currentFen = options.position || EMPTY_FEN;
    this.disposed = false;
    this.needsRender = true;
    this.rafId = null;

    this.selectHandler = null;
    this.selectDrag = null;
    this.hoverHandler = null;
    this.moveInputHandler = null;
    this.moveInputColor = null;
    this.selectedSource = null;
    this.dragging = null;
    this.annotDrag = null;
    this.previewArrowMesh = null;
    this.markers = [];
    this.legalDots = [];
    this.arrows = [];
    this.pieceNodes = new Map(); // sq -> { group, type, color, code, shadow }
    this.activeAnimations = [];
    this.hoveredSquare = null;
    this.pointerDownPos = null;
    this.raycaster = new THREE.Raycaster();
    this.pointerNdc = new THREE.Vector2();
    this.dragPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -0.35);
    this.dragHit = new THREE.Vector3();
    this.boardTheme = this.settings.board3dTheme === "green" ? "green" : "wood";
    this.pieceSetId = this.settings.pieces3d || "walnut";
    this.pieceSet = null;
    this.geos = null;

    this._initDOM();
    this._initScene();
    this._bindEvents();
    this._applyOrientation(true);
    this._setCameraPreset("default", true);
    this._loadPiecesAndRender();
    this._scheduleFrame();
  }

  _initDOM() {
    this.host.innerHTML = "";
    this.host.classList.add("board3d-host");

    this.stage = document.createElement("div");
    this.stage.className = "board3d-stage";
    this.host.appendChild(this.stage);

    this.loadingEl = document.createElement("div");
    this.loadingEl.className = "board3d-loading";
    this.loadingEl.textContent = "Loading 3D board…";
    this.stage.appendChild(this.loadingEl);

    // Compact floating camera controls with My View dropdown (Load / Save)
    this.hud = document.createElement("div");
    this.hud.className = "board3d-hud";
    this.hud.innerHTML = `
      <button type="button" data-cam="default" title="Classic 3D perspective">3D</button>
      <button type="button" data-cam="top" title="Top-down view">Top</button>
      <button type="button" data-cam="low" title="Low dramatic angle">Low</button>
      <span class="board3d-hud-sep" aria-hidden="true"></span>
      <div class="board3d-menu-wrap">
        <button type="button" data-action="myview-toggle" aria-expanded="false" title="Load or save custom view">My View ▾</button>
        <div class="board3d-menu" hidden>
          <button type="button" data-cam="custom">Load saved</button>
          <button type="button" data-action="save-cam">Save current</button>
        </div>
      </div>
    `;
    this.stage.appendChild(this.hud);

    this.hintEl = document.createElement("div");
    this.hintEl.className = "board3d-hint";
    this.hintEl.textContent = "Right-click arrows (+Shift/Alt) · Drag empty area to orbit";
    this.stage.appendChild(this.hintEl);

    this._syncCustomViewButton();

    const menuEl = this.hud.querySelector(".board3d-menu");
    const toggleBtn = this.hud.querySelector("[data-action='myview-toggle']");
    const closeMenu = () => {
      if (!menuEl) return;
      menuEl.hidden = true;
      toggleBtn?.setAttribute("aria-expanded", "false");
    };
    this._onDocClick = (e) => {
      if (!this.hud.contains(e.target)) closeMenu();
    };
    document.addEventListener("click", this._onDocClick);

    this.hud.addEventListener("click", (e) => {
      e.stopPropagation();
      if (e.target.closest("[data-action='myview-toggle']")) {
        const opening = menuEl.hidden;
        this._syncCustomViewButton();
        menuEl.hidden = !opening;
        toggleBtn?.setAttribute("aria-expanded", String(opening));
        return;
      }
      const saveBtn = e.target.closest("[data-action='save-cam']");
      if (saveBtn) {
        this.saveCustomView();
        saveBtn.textContent = "Saved!";
        saveBtn.classList.add("is-saved");
        clearTimeout(this._saveFlashTimer);
        this._saveFlashTimer = setTimeout(() => {
          saveBtn.textContent = "Save current";
          saveBtn.classList.remove("is-saved");
          closeMenu();
        }, 700);
        return;
      }
      const btn = e.target.closest("[data-cam]");
      if (!btn || btn.disabled) return;
      this._setCameraPreset(btn.dataset.cam, false);
      closeMenu();
    });
  }

  _initScene() {
    const width = Math.max(200, this.host.clientWidth || 560);
    const height = Math.max(200, this.host.clientHeight || 560);

    this.renderer = new THREE.WebGLRenderer({
      antialias: true,
      powerPreference: "high-performance",
      alpha: false,
    });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(width, height, false);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 0.90;
    this.renderer.domElement.className = "board3d-canvas";
    this.stage.appendChild(this.renderer.domElement);

    this.scene = new THREE.Scene();
    this.backdropTex = createBackdropTexture(this.boardTheme);
    this.scene.background = this.backdropTex;

    const pmrem = new THREE.PMREMGenerator(this.renderer);
    const roomEnv = new RoomEnvironment();
    this.envRT = pmrem.fromScene(roomEnv, 0.04);
    this.scene.environment = this.envRT.texture;
    roomEnv.dispose();
    pmrem.dispose();

    this.camera = new THREE.PerspectiveCamera(36, width / height, 0.5, 80);
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.09;
    this.controls.enablePan = false;
    this.controls.mouseButtons = {
      LEFT: THREE.MOUSE.ROTATE,
      MIDDLE: THREE.MOUSE.DOLLY,
      RIGHT: null,
    };
    this.controls.touches = {
      ONE: THREE.TOUCH.ROTATE,
      TWO: THREE.TOUCH.DOLLY_ROTATE,
    };
    this.controls.minDistance = 7.0;
    this.controls.maxDistance = 26.0;
    this.controls.minPolarAngle = 0.06;
    this.controls.maxPolarAngle = Math.PI * 0.47;
    this.controls.target.set(0, 0.2, 0);
    this.controls.addEventListener("change", () => {
      this.needsRender = true;
      this._scheduleFrame();
    });

    // Soft balanced studio lighting — high warm key avoids harsh glare from Black's POV
    const hemi = new THREE.HemisphereLight(0xfff1d6, 0x3a242b, 0.72);
    this.scene.add(hemi);

    const key = new THREE.DirectionalLight(0xffe8c2, 1.32);
    key.position.set(5.5, 16.0, 4.0);
    key.castShadow = true;
    key.shadow.mapSize.set(2048, 2048);
    key.shadow.camera.near = 2;
    key.shadow.camera.far = 34;
    const s = 6.4;
    key.shadow.camera.left = -s;
    key.shadow.camera.right = s;
    key.shadow.camera.top = s;
    key.shadow.camera.bottom = -s;
    key.shadow.bias = -0.00035;
    key.shadow.normalBias = 0.025;
    key.shadow.radius = 2.8;
    this.scene.add(key);

    // Subtle cool rim light so dark pieces stay legible without glossy glare
    const rim = new THREE.DirectionalLight(0xdce8ff, 0.42);
    rim.position.set(-8.5, 9.0, -7.0);
    this.scene.add(rim);

    // Gentle soft front fill to balance both White and Black viewing angles equally
    const fill = new THREE.DirectionalLight(0xffe6c8, 0.34);
    fill.position.set(-5, 7.5, 6);
    this.scene.add(fill);

    // Build board slab
    const bTex = createBoardTopTextures(this.boardTheme);
    const pTex = createWoodPieceTextures();
    this.boardTex = bTex;

    const showCoords = this.settings.coords !== false;
    const topMat = new THREE.MeshPhysicalMaterial({
      map: showCoords
        ? this.orientation === "b"
          ? bTex.mapBlack
          : bTex.mapWhite
        : bTex.mapNoCoords,
      roughnessMap: bTex.roughnessMap,
      bumpMap: bTex.bumpMap,
      bumpScale: 0.014,
      roughness: 0.94,
      metalness: 0.0,
      clearcoat: 0.08,
      clearcoatRoughness: 0.62,
      envMapIntensity: 0.28,
    });
    this.boardTopMat = topMat;

    const sideMat = new THREE.MeshPhysicalMaterial({
      map: pTex.side.map,
      roughnessMap: pTex.side.roughnessMap,
      roughness: 0.95,
      metalness: 0.0,
      clearcoat: 0.06,
      clearcoatRoughness: 0.65,
      envMapIntensity: 0.24,
    });

    // Main beveled mahogany frame base
    const baseGeo = new RoundedBoxGeometry(TOTAL_SPAN, BOARD_HEIGHT, TOTAL_SPAN, 4, 0.065);
    const baseMesh = new THREE.Mesh(baseGeo, sideMat);
    baseMesh.position.y = -BOARD_HEIGHT * 0.5 - 0.002;
    baseMesh.receiveShadow = true;
    baseMesh.castShadow = true;
    this.scene.add(baseMesh);

    // Top inlaid playing surface plane (crisp UV alignment)
    const topGeo = new THREE.PlaneGeometry(TOTAL_SPAN - 0.08, TOTAL_SPAN - 0.08);
    topGeo.rotateX(-Math.PI / 2);
    this.topMesh = new THREE.Mesh(topGeo, topMat);
    this.topMesh.position.y = 0.0;
    this.topMesh.receiveShadow = true;
    this.scene.add(this.topMesh);

    // Invisible square raycast plane matching exact 8x8 playing grid
    const pickGeo = new THREE.PlaneGeometry(BOARD_SPAN, BOARD_SPAN);
    pickGeo.rotateX(-Math.PI / 2);
    this.pickPlane = new THREE.Mesh(
      pickGeo,
      new THREE.MeshBasicMaterial({ visible: false }),
    );
    this.pickPlane.position.y = 0.01;
    this.scene.add(this.pickPlane);

    // Soft grounded drop shadow plane beneath board
    const shadowTex = createContactShadowTexture();
    const boardDrop = new THREE.Mesh(
      new THREE.PlaneGeometry(TOTAL_SPAN * 1.28, TOTAL_SPAN * 1.28),
      new THREE.MeshBasicMaterial({
        map: shadowTex,
        transparent: true,
        opacity: 0.72,
        depthWrite: false,
      }),
    );
    boardDrop.rotation.x = -Math.PI / 2;
    boardDrop.position.y = -BOARD_HEIGHT - 0.02;
    this.scene.add(boardDrop);

    // Piece materials — ~10% polish back from matte (rich warm life, no harsh glare!)
    // Note: Three.js multiplies roughness × roughnessMap (0.62 white / 0.56 black).
    this.whiteMat = new THREE.MeshPhysicalMaterial({
      map: pTex.white.map,
      roughnessMap: pTex.white.roughnessMap,
      roughness: 0.92,
      metalness: 0.0,
      clearcoat: 0.095,
      clearcoatRoughness: 0.58,
      envMapIntensity: 0.35,
    });
    this.blackMat = new THREE.MeshPhysicalMaterial({
      map: pTex.black.map,
      roughnessMap: pTex.black.roughnessMap,
      roughness: 0.88,
      metalness: 0.0,
      clearcoat: 0.175,
      clearcoatRoughness: 0.49,
      envMapIntensity: 0.43,
    });
    this.contactShadowTex = shadowTex;

    // Layer groups
    this.piecesGroup = new THREE.Group();
    this.markersGroup = new THREE.Group();
    this.arrowsGroup = new THREE.Group();
    this.scene.add(this.markersGroup, this.arrowsGroup, this.piecesGroup);

    // Hover highlight frame
    const hoverGeo = new THREE.RingGeometry(0.41, 0.485, 4);
    hoverGeo.rotateZ(Math.PI / 4);
    hoverGeo.rotateX(-Math.PI / 2);
    this.hoverMesh = new THREE.Mesh(
      hoverGeo,
      new THREE.MeshBasicMaterial({
        color: 0xffea94,
        transparent: true,
        opacity: 0.65,
        depthWrite: false,
      }),
    );
    this.hoverMesh.scale.set(1.414, 1, 1.414);
    this.hoverMesh.position.y = MARKER_Y + 0.004;
    this.hoverMesh.visible = false;
    this.scene.add(this.hoverMesh);
  }

  _updateBoardTopTexture() {
    if (!this.boardTopMat || !this.boardTex) return;
    const showCoords = this.settings.coords !== false;
    this.boardTopMat.map = showCoords
      ? this.orientation === "b"
        ? this.boardTex.mapBlack
        : this.boardTex.mapWhite
      : this.boardTex.mapNoCoords;
    this.boardTopMat.needsUpdate = true;
  }

  _applyOrientation(immediate = false) {
    this._updateBoardTopTexture();
    // Preserve current zoom, tilt, and relative horizontal angle when flipping the board!
    if (immediate) {
      this._setCameraPreset(readCustomView() ? "custom" : "default", true);
    } else {
      const cur = new THREE.Spherical().setFromVector3(
        this.camera.position.clone().sub(this.controls.target),
      );
      const targetSph = new THREE.Spherical(cur.radius, cur.phi, cur.theta + Math.PI);
      this.cameraAnim = {
        start: performance.now(),
        duration: 420,
        fromSpherical: cur,
        toSpherical: targetSph,
      };
    }
    this.needsRender = true;
    this._scheduleFrame();
  }

  _syncCustomViewButton() {
    const loadBtn = this.hud?.querySelector("[data-cam='custom']");
    if (!loadBtn) return;
    const hasSaved = Boolean(readCustomView());
    loadBtn.disabled = !hasSaved;
    loadBtn.title = hasSaved
      ? "Load your saved camera angle"
      : "Orbit the board and pick Save current first";
  }

  saveCustomView() {
    const sph = new THREE.Spherical().setFromVector3(
      this.camera.position.clone().sub(this.controls.target),
    );
    const sideAz = this.orientation === "b" ? Math.PI : 0;
    let relTheta = sph.theta - sideAz;
    while (relTheta > Math.PI) relTheta -= Math.PI * 2;
    while (relTheta < -Math.PI) relTheta += Math.PI * 2;
    const view = {
      radius: Number(sph.radius.toFixed(3)),
      phi: Number(sph.phi.toFixed(4)),
      relTheta: Number(relTheta.toFixed(4)),
    };
    writeCustomView(view);
    this._syncCustomViewButton();
    const buttons = this.hud?.querySelectorAll("[data-cam]") || [];
    for (const b of buttons) b.classList.toggle("active", b.dataset.cam === "custom");
    this.hud?.querySelector("[data-action='myview-toggle']")?.classList.add("active");
    return view;
  }

  _setCameraPreset(preset = "default", immediate = false) {
    const sideAz = this.orientation === "b" ? Math.PI : 0;
    let az = sideAz;
    // Scale camera distance gracefully for both wide desktop and square mobile viewports
    // so all four inlaid wooden borders and corner knots stay cleanly visible.
    const aspectFit = Math.max(1, 1.16 / Math.max(0.75, this.camera.aspect));
    let dist = 15.6 * aspectFit;
    let polar = 0.72; // ~49° elevation above board plane
    if (preset === "top") {
      dist = 18.2 * aspectFit;
      polar = 0.07;
    } else if (preset === "low") {
      dist = 15.2 * aspectFit;
      polar = 1.04;
    } else if (preset === "custom") {
      const saved = readCustomView();
      if (!saved) return;
      dist = saved.radius;
      polar = saved.phi;
      az = sideAz + saved.relTheta;
    }

    const buttons = this.hud?.querySelectorAll("[data-cam]") || [];
    for (const b of buttons) b.classList.toggle("active", b.dataset.cam === preset);
    const toggleBtn = this.hud?.querySelector("[data-action='myview-toggle']");
    if (toggleBtn) toggleBtn.classList.toggle("active", preset === "custom");

    const endPos = new THREE.Vector3()
      .setFromSphericalCoords(dist, polar, az)
      .add(this.controls.target);

    if (immediate) {
      this.cameraAnim = null;
      this.camera.position.copy(endPos);
      this.controls.update();
    } else {
      this.cameraAnim = {
        start: performance.now(),
        duration: 420,
        fromSpherical: new THREE.Spherical().setFromVector3(
          this.camera.position.clone().sub(this.controls.target),
        ),
        toSpherical: new THREE.Spherical(dist, polar, az),
      };
    }
    this.needsRender = true;
    this._scheduleFrame();
  }

  async _loadPiecesAndRender() {
    try {
      this.pieceSet = await loadPieceSet(this.pieceSetId);
      if (this.disposed) return;
      this.geos = this.pieceSet.geos;
      this.loadingEl.classList.add("hidden");
      this._syncPieces(this.currentFen, false);
      this.needsRender = true;
      this._scheduleFrame();
    } catch (err) {
      if (this.disposed) return;
      this.loadingEl.textContent = "3D assets failed to load.";
      this.loadingEl.classList.add("is-error");
      console.error(err);
    }
  }

  _makePieceNode(sq, piece) {
    const group = new THREE.Group();
    const geo = this.pieceSet?.sideGeos?.[piece.type]?.[piece.color] || this.geos[piece.type];
    const customMat = this.pieceSet?.materials?.[piece.type]?.[piece.color];
    const mesh = new THREE.Mesh(
      geo,
      customMat || (piece.color === "w" ? this.whiteMat : this.blackMat),
    );
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    if (piece.type === "n") {
      // Face knights toward the opponent's camp using each set's base forward angle.
      const baseW = this.pieceSet?.knightRotW ?? 0;
      mesh.rotation.y = piece.color === "w" ? baseW : baseW + Math.PI;
    }
    // Improve bishop-vs-pawn readability strictly in the walnut set (raw bishop is narrower than pawn).
    const isWalnut = this.pieceSet?.id === "walnut";
    if (isWalnut && piece.type === "b") {
      mesh.scale.set(1.13, 1.13, 1.13);
    } else if (isWalnut && piece.type === "p") {
      mesh.scale.set(0.87, 0.88, 0.87);
    }
    group.add(mesh);

    // Subtle soft contact shadow right under base for grounded realism.
    const r = piece.type === "p" ? (isWalnut ? 0.31 : 0.36) : 0.43;
    const contact = new THREE.Mesh(
      new THREE.PlaneGeometry(r * 2.35, r * 2.35),
      new THREE.MeshBasicMaterial({
        map: this.contactShadowTex,
        transparent: true,
        opacity: 0.72,
        depthWrite: false,
      }),
    );
    contact.rotation.x = -Math.PI / 2;
    contact.position.y = 0.005;
    contact.renderOrder = 1;
    group.add(contact);

    const w = squareToWorld(sq);
    group.position.set(w.x, 0, w.z);
    return { group, mesh, contact, ...piece };
  }

  _syncPieces(fen, animated = false) {
    if (!this.geos) return;
    const target = parseFenBoard(fen);
    const dur = animated ? Math.max(120, Math.min(480, Number(this.settings.animation) || 220)) : 0;
    const now = performance.now();

    // Cancel prior in-flight animations by snapping & removing ghosts
    for (const anim of this.activeAnimations) {
      if (anim.dispose && anim.node?.group) {
        this.piecesGroup.remove(anim.node.group);
      }
    }
    this.activeAnimations = [];

    if (!dur) {
      for (const node of this.pieceNodes.values()) this.piecesGroup.remove(node.group);
      this.pieceNodes.clear();
      for (const [sq, p] of target) {
        const node = this._makePieceNode(sq, p);
        this.piecesGroup.add(node.group);
        this.pieceNodes.set(sq, node);
      }
      this.needsRender = true;
      this._scheduleFrame();
      return;
    }

    // Match unchanged pieces first, then pair same-code moved pieces by nearest distance.
    const nextMap = new Map();
    const removed = [];
    const added = [];

    for (const [sq, node] of this.pieceNodes) {
      const tp = target.get(sq);
      if (tp && tp.code === node.code) {
        node.group.position.set(squareToWorld(sq).x, 0, squareToWorld(sq).z);
        node.group.scale.set(1, 1, 1);
        nextMap.set(sq, node);
      } else {
        removed.push({ sq, node });
      }
    }
    for (const [sq, p] of target) {
      if (!nextMap.has(sq)) added.push({ sq, p });
    }

    const usedRemoved = new Set();
    const unmatchedAdded = [];
    for (const add of added) {
      let bestIdx = -1;
      let bestDist = Infinity;
      const tw = squareToWorld(add.sq);
      for (let i = 0; i < removed.length; i++) {
        if (usedRemoved.has(i)) continue;
        const r = removed[i];
        if (r.node.code !== add.p.code) continue;
        const rw = squareToWorld(r.sq);
        const d = Math.hypot(tw.x - rw.x, tw.z - rw.z);
        if (d < bestDist) {
          bestDist = d;
          bestIdx = i;
        }
      }
      if (bestIdx >= 0) {
        usedRemoved.add(bestIdx);
        const { node, sq: fromSq } = removed[bestIdx];
        const fw = squareToWorld(fromSq);
        nextMap.set(add.sq, node);
        const lift = add.p.type === "n" ? 0.58 : 0.24;
        this.activeAnimations.push({
          node,
          start: now,
          duration: dur,
          from: new THREE.Vector3(fw.x, 0, fw.z),
          to: new THREE.Vector3(tw.x, 0, tw.z),
          lift,
          kind: "move",
        });
      } else {
        unmatchedAdded.push(add);
      }
    }

    for (let i = 0; i < removed.length; i++) {
      if (usedRemoved.has(i)) continue;
      const { node } = removed[i];
      this.activeAnimations.push({
        node,
        start: now,
        duration: dur * 0.7,
        kind: "remove",
        dispose: true,
      });
    }

    for (const add of unmatchedAdded) {
      const node = this._makePieceNode(add.sq, add.p);
      node.group.scale.set(0.01, 0.01, 0.01);
      this.piecesGroup.add(node.group);
      nextMap.set(add.sq, node);
      this.activeAnimations.push({
        node,
        start: now,
        duration: dur * 0.75,
        kind: "spawn",
      });
    }

    this.pieceNodes = nextMap;
    this.needsRender = true;
    this._scheduleFrame();
  }

  _rebuildMarkers() {
    disposeGroup(this.markersGroup);
    const allItems = this.markers.concat(this.legalDots);
    for (const item of allItems) {
      const style = markerStyle(item.type);
      const { x, z } = squareToWorld(item.square);
      if (style.capture) {
        // Bold outer capture ring around the enemy piece base (matches 2D bevel marker!)
        const ringGeo = new THREE.RingGeometry(0.36, 0.485, 48);
        ringGeo.rotateX(-Math.PI / 2);
        const mesh = new THREE.Mesh(
          ringGeo,
          new THREE.MeshBasicMaterial({
            color: style.border,
            transparent: true,
            opacity: style.opacity,
            depthWrite: false,
          }),
        );
        mesh.position.set(x, MARKER_Y + 0.006, z);
        mesh.renderOrder = 2;
        this.markersGroup.add(mesh);
      } else if (style.circle) {
        const ringGeo = new THREE.RingGeometry(0.39, 0.465, 48);
        ringGeo.rotateX(-Math.PI / 2);
        const mesh = new THREE.Mesh(
          ringGeo,
          new THREE.MeshBasicMaterial({
            color: style.border,
            transparent: true,
            opacity: style.opacity,
            depthWrite: false,
          }),
        );
        mesh.position.set(x, MARKER_Y + 0.006, z);
        mesh.renderOrder = 2;
        this.markersGroup.add(mesh);
      } else if (style.dot) {
        const geo = new THREE.CircleGeometry(0.16, 24);
        geo.rotateX(-Math.PI / 2);
        const mesh = new THREE.Mesh(
          geo,
          new THREE.MeshBasicMaterial({
            color: style.fill,
            transparent: true,
            opacity: style.opacity,
            depthWrite: false,
          }),
        );
        mesh.position.set(x, MARKER_Y + 0.004, z);
        mesh.renderOrder = 2;
        this.markersGroup.add(mesh);
      } else {
        const padGeo = new THREE.PlaneGeometry(0.96, 0.96);
        padGeo.rotateX(-Math.PI / 2);
        const pad = new THREE.Mesh(
          padGeo,
          new THREE.MeshBasicMaterial({
            color: style.fill,
            transparent: true,
            opacity: style.opacity * 0.55,
            depthWrite: false,
          }),
        );
        pad.position.set(x, MARKER_Y, z);
        pad.renderOrder = 2;
        this.markersGroup.add(pad);

        // Crisp glowing frame border
        const shape = new THREE.Shape();
        const o = 0.49;
        const inner = 0.42;
        shape.moveTo(-o, -o);
        shape.lineTo(o, -o);
        shape.lineTo(o, o);
        shape.lineTo(-o, o);
        shape.closePath();
        const hole = new THREE.Path();
        hole.moveTo(-inner, -inner);
        hole.lineTo(-inner, inner);
        hole.lineTo(inner, inner);
        hole.lineTo(inner, -inner);
        hole.closePath();
        shape.holes.push(hole);
        const frameGeo = new THREE.ShapeGeometry(shape);
        frameGeo.rotateX(-Math.PI / 2);
        const frame = new THREE.Mesh(
          frameGeo,
          new THREE.MeshBasicMaterial({
            color: style.border,
            transparent: true,
            opacity: 0.92,
            depthWrite: false,
          }),
        );
        frame.position.set(x, MARKER_Y + 0.003, z);
        frame.renderOrder = 2;
        this.markersGroup.add(frame);
      }
    }
    this.needsRender = true;
    this._scheduleFrame();
  }

  _rebuildArrows() {
    disposeGroup(this.arrowsGroup);
    this.previewArrowMesh = null;
    for (const a of this.arrows) {
      const mesh = createArrowMesh(a.from, a.to, arrowColor(a.type));
      if (mesh) this.arrowsGroup.add(mesh);
    }
    this.needsRender = true;
    this._scheduleFrame();
  }

  _pickSquareFromEvent(event) {
    const rect = this.renderer.domElement.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    this.pointerNdc.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
    this.pointerNdc.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
    this.raycaster.setFromCamera(this.pointerNdc, this.camera);
    const hits = this.raycaster.intersectObject(this.pickPlane, false);
    if (!hits.length) return null;
    return worldToSquare(hits[0].point.x, hits[0].point.z);
  }

  _isMovablePiece(sq) {
    const node = this.pieceNodes.get(sq);
    if (!node) return false;
    if (!this.moveInputColor) return true;
    return node.color === this.moveInputColor;
  }

  _clearSelectedMove() {
    this.selectedSource = null;
    this.legalDots = [];
    this._rebuildMarkers();
  }

  _resetDraggedPiece(square, node) {
    const w = squareToWorld(square);
    node.group.position.set(w.x, 0, w.z);
    if (node.contact) {
      node.contact.position.y = 0.005;
      node.contact.material.opacity = 0.72;
    }
  }

  _pointerDist(e) {
    return Math.hypot(
      e.clientX - this.pointerDownPos.x,
      e.clientY - this.pointerDownPos.y,
    );
  }

  _cancelDrag(fireEvent = true) {
    if (!this.dragging) return;
    const { square, node } = this.dragging;
    this._resetDraggedPiece(square, node);
    this.dragging = null;
    this.needsRender = true;
    this._scheduleFrame();
    if (fireEvent && this.moveInputHandler) {
      this.moveInputHandler({ type: INPUT_EVENT_TYPE.moveInputCanceled, squareFrom: square });
    }
  }

  _attemptMove(from, to) {
    const handler = this.moveInputHandler;
    if (!handler || !from || !to || from === to) return false;
    const ok = handler({
      type: INPUT_EVENT_TYPE.validateMoveInput,
      squareFrom: from,
      squareTo: to,
      piece: this.pieceNodes.get(from)?.code || null,
    });
    handler({
      type: INPUT_EVENT_TYPE.moveInputFinished,
      squareFrom: from,
      squareTo: to,
      legalMove: Boolean(ok),
    });
    return Boolean(ok);
  }

  _setPreviewArrow(from, to, kind) {
    if (this.previewArrowMesh) {
      this.arrowsGroup.remove(this.previewArrowMesh);
      disposeObject3D(this.previewArrowMesh);
      this.previewArrowMesh = null;
    }
    if (from && to && from !== to) {
      const mesh = createArrowMesh(from, to, arrowColor(kind));
      if (mesh) {
        mesh.material.opacity = 0.62;
        this.previewArrowMesh = mesh;
        this.arrowsGroup.add(mesh);
      }
    }
    this.needsRender = true;
    this._scheduleFrame();
  }

  _toggleUserArrow(from, to, kind) {
    const colorClass = `arrow-${kind}`;
    const existing = this.arrows.findIndex((a) => a.from === from && a.to === to);
    if (existing >= 0) {
      const sameColor = String(this.arrows[existing].type?.class || this.arrows[existing].type) === colorClass;
      this.arrows.splice(existing, 1);
      if (!sameColor) this.arrows.push({ type: { class: colorClass }, from, to });
    } else {
      this.arrows.push({ type: { class: colorClass }, from, to });
    }
    this._rebuildArrows();
  }

  _toggleUserMarker(square, kind) {
    const markerClass = `marker-circle-${kind}`;
    const existing = this.markers.findIndex(
      (m) => m.square === square && String(m.type?.class || "").includes("marker-circle-"),
    );
    if (existing >= 0) {
      const sameColor = String(this.markers[existing].type?.class || "") === markerClass;
      this.markers.splice(existing, 1);
      if (!sameColor) this.markers.push({ type: { class: markerClass }, square });
    } else {
      this.markers.push({ type: { class: markerClass }, square });
    }
    this._rebuildMarkers();
  }

  _bindEvents() {
    const el = this.renderer.domElement;
    this._onContextMenu = (e) => e.preventDefault();
    this._onPointerDown = (e) => {
      // Right-click draws 3D arrows / circle markers (Shift=Red, Alt=Blue, Shift+Alt=Orange, plain=Green)
      if (e.button === 2) {
        const sq = this._pickSquareFromEvent(e);
        if (sq) {
          this.annotDrag = {
            from: sq,
            to: sq,
            kind: annotationKindFromEvent(e),
          };
        }
        return;
      }
      if (e.button !== 0) return;
      this.pointerDownPos = { x: e.clientX, y: e.clientY };
      const sq = this._pickSquareFromEvent(e);
      const hasAnyPiece = Boolean(sq && this.pieceNodes.has(sq));

      // Visualize square-select mode: dragging on board squares makes a move (even on empty/blind squares),
      // while dragging outside the board orbits the camera.
      if (this.selectHandler && sq) {
        this.controls.enabled = false;
        this.selectDrag = { from: sq, to: sq, active: false };
      } else if (hasAnyPiece && !this.selectHandler) {
        this.controls.enabled = false;
        if (this.moveInputHandler && this._isMovablePiece(sq)) {
          const started = this.moveInputHandler({
            type: INPUT_EVENT_TYPE.moveInputStarted,
            squareFrom: sq,
            piece: this.pieceNodes.get(sq)?.code || null,
          });
          if (started) {
            const node = this.pieceNodes.get(sq);
            this.dragging = { square: sq, node, active: false };
          }
        }
      } else if (this.moveInputHandler && sq && this.selectedSource) {
        // Clicking a target square (e.g. empty capture/move square) while a piece is selected
        this.controls.enabled = false;
      } else {
        // Clicking an empty square or off-board area orbits the camera!
        this.controls.enabled = true;
      }
    };
    this._onPointerUp = (e) => {
      if (e.button === 2 && this.annotDrag) {
        const endSq = this._pickSquareFromEvent(e) || this.annotDrag.to;
        const { from, kind } = this.annotDrag;
        this.annotDrag = null;
        this._setPreviewArrow(null, null, null);
        if (endSq === from) this._toggleUserMarker(from, kind);
        else this._toggleUserArrow(from, endSq, kind);
        return;
      }
      if (e.button !== 0 || !this.pointerDownPos) return;
      const dist = this._pointerDist(e);
      this.pointerDownPos = null;
      this.controls.enabled = true;
      const square = this._pickSquareFromEvent(e);

      // Handle move input (both drag-and-drop AND click-to-move!)
      if (this.moveInputHandler) {
        if (this.dragging?.active) {
          const from = this.dragging.square;
          const node = this.dragging.node;
          this.dragging = null;
          this._resetDraggedPiece(from, node);
          if (square && square !== from) {
            this._clearSelectedMove();
            this._attemptMove(from, square);
          } else {
            this.moveInputHandler({ type: INPUT_EVENT_TYPE.moveInputCanceled, squareFrom: from });
          }
          this.needsRender = true;
          this._scheduleFrame();
          return;
        }
        if (this.dragging) {
          const clickedSq = this.dragging.square;
          this.dragging = null;
          if (this.selectedSource && clickedSq !== this.selectedSource) {
            const from = this.selectedSource;
            this._clearSelectedMove();
            this._attemptMove(from, clickedSq);
          } else if (this.selectedSource === clickedSq) {
            this._clearSelectedMove();
            this.moveInputHandler({ type: INPUT_EVENT_TYPE.moveInputCanceled, squareFrom: clickedSq });
          } else {
            this.selectedSource = clickedSq;
          }
          return;
        }
        if (dist <= 6 && square && this.selectedSource) {
          const from = this.selectedSource;
          this._clearSelectedMove();
          if (square !== from) this._attemptMove(from, square);
          return;
        }
        if (dist <= 6 && this.selectedSource) {
          this._clearSelectedMove();
        }
        return;
      }

      if (this.selectDrag) {
        const drag = this.selectDrag;
        this.selectDrag = null;
        this._setPreviewArrow(null, null, null);
        if (this.selectHandler) {
          if (drag.active && square && square !== drag.from) {
            this.selectHandler({ square: drag.from, type: "click" });
            this.selectHandler({ square, type: "click" });
          } else if (dist <= 6 && square) {
            this.selectHandler({ square, type: "click" });
          }
        }
        return;
      }

      if (dist > 6 || !this.selectHandler) return;
      if (square) this.selectHandler({ square, type: "click" });
    };
    this._onPointerMove = (e) => {
      if (this.annotDrag) {
        const sq = this._pickSquareFromEvent(e);
        if (sq && sq !== this.annotDrag.to) {
          this.annotDrag.to = sq;
          const kind = annotationKindFromEvent(e);
          this.annotDrag.kind = kind;
          this._setPreviewArrow(this.annotDrag.from, sq, kind);
        }
        return;
      }
      if (this.selectDrag && this.pointerDownPos) {
        const dist = Math.hypot(
          e.clientX - this.pointerDownPos.x,
          e.clientY - this.pointerDownPos.y,
        );
        const sq = this._pickSquareFromEvent(e);
        if (dist > 6) this.selectDrag.active = true;
        if (this.selectDrag.active && sq && sq !== this.selectDrag.to) {
          this.selectDrag.to = sq;
          this._setPreviewArrow(this.selectDrag.from, sq, "yellow");
        } else if (this.selectDrag.active && !sq) {
          this.selectDrag.to = null;
          this._setPreviewArrow(null, null, null);
        }
        el.style.cursor = this.selectDrag.active ? "crosshair" : "pointer";
        return;
      }
      if (this.dragging && this.pointerDownPos) {
        const dist = Math.hypot(
          e.clientX - this.pointerDownPos.x,
          e.clientY - this.pointerDownPos.y,
        );
        if (dist > 6) this.dragging.active = true;
        if (this.dragging.active) {
          const rect = el.getBoundingClientRect();
          this.pointerNdc.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
          this.pointerNdc.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
          this.raycaster.setFromCamera(this.pointerNdc, this.camera);
          if (this.raycaster.ray.intersectPlane(this.dragPlane, this.dragHit)) {
            this.dragging.node.group.position.set(this.dragHit.x, 0.35, this.dragHit.z);
            if (this.dragging.node.contact) {
              this.dragging.node.contact.position.y = -0.345;
              this.dragging.node.contact.material.opacity = 0.42;
            }
          }
          el.style.cursor = "grabbing";
          this.needsRender = true;
          this._scheduleFrame();
          return;
        }
      }
      const sq = this._pickSquareFromEvent(e);
      if (sq !== this.hoveredSquare) {
        this.hoveredSquare = sq;
        if (sq) {
          const { x, z } = squareToWorld(sq);
          this.hoverMesh.position.x = x;
          this.hoverMesh.position.z = z;
          this.hoverMesh.visible = true;
          el.style.cursor =
            this.selectHandler || (this.moveInputHandler && this._isMovablePiece(sq))
              ? "pointer"
              : "grab";
        } else {
          this.hoverMesh.visible = false;
          el.style.cursor = "grab";
        }
        this.needsRender = true;
        this._scheduleFrame();
        this.hoverHandler?.(sq);
      }
    };
    this._onPointerLeave = () => {
      if (this.selectDrag) {
        this.selectDrag = null;
        this._setPreviewArrow(null, null, null);
      }
      if (this.annotDrag) {
        this.annotDrag = null;
        this._setPreviewArrow(null, null, null);
      }
      if (this.dragging?.active) this._cancelDrag(true);
      this.controls.enabled = true;
      this.hoveredSquare = null;
      this.hoverMesh.visible = false;
      this.hoverHandler?.(null);
      this.needsRender = true;
      this._scheduleFrame();
    };

    el.addEventListener("contextmenu", this._onContextMenu);
    el.addEventListener("pointerdown", this._onPointerDown, { capture: true });
    el.addEventListener("pointerup", this._onPointerUp);
    el.addEventListener("pointermove", this._onPointerMove);
    el.addEventListener("pointerleave", this._onPointerLeave);

    this._resizeObserver = new ResizeObserver(() => {
      if (this.disposed) return;
      const w = Math.max(200, this.host.clientWidth || 560);
      const h = Math.max(200, this.host.clientHeight || 560);
      this.camera.aspect = w / h;
      this.camera.updateProjectionMatrix();
      this.renderer.setSize(w, h, false);
      this.needsRender = true;
      this._scheduleFrame();
    });
    this._resizeObserver.observe(this.host);
  }

  _scheduleFrame() {
    if (this.disposed || this.rafId !== null) return;
    this.rafId = requestAnimationFrame((now) => {
      this.rafId = null;
      if (this.disposed) return;
      let keepGoing = false;

      if (this.cameraAnim) {
        const t = Math.min(1, (now - this.cameraAnim.start) / this.cameraAnim.duration);
        const e = easeOutCubic(t);
        const a = this.cameraAnim.fromSpherical;
        const b = this.cameraAnim.toSpherical;
        // Shortest angular wrap around Y axis
        let dTheta = b.theta - a.theta;
        while (dTheta > Math.PI) dTheta -= Math.PI * 2;
        while (dTheta < -Math.PI) dTheta += Math.PI * 2;
        const s = new THREE.Spherical(
          a.radius + (b.radius - a.radius) * e,
          a.phi + (b.phi - a.phi) * e,
          a.theta + dTheta * e,
        );
        this.camera.position.setFromSpherical(s).add(this.controls.target);
        this.controls.update();
        this.needsRender = true;
        if (t >= 1) this.cameraAnim = null;
        else keepGoing = true;
      }

      if (this.activeAnimations.length) {
        const remaining = [];
        for (const anim of this.activeAnimations) {
          const t = Math.min(1, (now - anim.start) / anim.duration);
          const e = easeOutCubic(t);
          if (anim.kind === "move") {
            anim.node.group.position.lerpVectors(anim.from, anim.to, e);
            anim.node.group.position.y = Math.sin(t * Math.PI) * anim.lift;
            if (anim.node.contact) {
              anim.node.contact.position.y = 0.005 - anim.node.group.position.y;
              anim.node.contact.material.opacity = 0.72 * (1 - Math.sin(t * Math.PI) * 0.55);
            }
            if (t >= 1) {
              anim.node.group.position.y = 0;
              if (anim.node.contact) {
                anim.node.contact.position.y = 0.005;
                anim.node.contact.material.opacity = 0.72;
              }
            }
          } else if (anim.kind === "remove") {
            const sc = Math.max(0.01, 1 - e);
            anim.node.group.scale.set(sc, sc, sc);
            if (t >= 1 && anim.dispose) this.piecesGroup.remove(anim.node.group);
          } else if (anim.kind === "spawn") {
            const sc = Math.max(0.01, e);
            anim.node.group.scale.set(sc, sc, sc);
          }
          if (t < 1) remaining.push(anim);
        }
        this.activeAnimations = remaining;
        this.needsRender = true;
        if (remaining.length) keepGoing = true;
      }

      const dampingChanged = this.controls.update();
      if (dampingChanged) keepGoing = true;

      if (this.needsRender || dampingChanged) {
        this.renderer.render(this.scene, this.camera);
        this.needsRender = false;
      }
      if (keepGoing) this._scheduleFrame();
    });
  }

  // ---- Public API matching cm-chessboard adapter surface ----

  setPosition(fen, animated = false) {
    this.currentFen = fen || EMPTY_FEN;
    this._cancelDrag(false);
    this._syncPieces(this.currentFen, Boolean(animated));
    const dur = animated ? Math.max(120, Math.min(480, Number(this.settings.animation) || 220)) : 0;
    return dur ? new Promise((r) => setTimeout(r, dur)) : Promise.resolve();
  }

  addLegalMovesMarkers(moves = []) {
    const seen = new Set();
    const markers = [];
    for (const m of moves || []) {
      if (typeof m === "object" && m?.promotion && m.promotion !== "q") continue;
      const to = typeof m === "string" ? m : m?.to;
      if (!to || seen.has(to)) continue;
      seen.add(to);
      const isCapture =
        this.pieceNodes.has(to) ||
        Boolean(typeof m === "object" && (m?.captured || /[ce]/.test(m?.flags || "")));
      markers.push({
        type: { class: isCapture ? "marker-bevel" : "marker-dot" },
        square: to,
      });
    }
    this.legalDots = markers;
    this._rebuildMarkers();
  }

  removeLegalMovesMarkers() {
    if (!this.legalDots.length) return;
    this.legalDots = [];
    this._rebuildMarkers();
  }

  enableMoveInput(handler, color = null) {
    this.moveInputHandler = handler;
    this.moveInputColor = color === "w" || color === "b" ? color : null;
    this.selectedSource = null;
  }

  disableMoveInput() {
    this._cancelDrag(false);
    this.moveInputHandler = null;
    this.moveInputColor = null;
    this._clearSelectedMove();
  }

  setOrientation(side) {
    const next = side === "b" ? "b" : "w";
    if (next === this.orientation) return;
    this.orientation = next;
    this._applyOrientation(false);
  }

  getOrientation() {
    return this.orientation;
  }

  addMarker(type, square) {
    if (!square) return;
    this.markers.push({ type, square });
    this._rebuildMarkers();
  }

  removeMarkers(type) {
    if (!type) this.markers = [];
    else this.markers = this.markers.filter((m) => m.type !== type);
    this._rebuildMarkers();
  }

  addArrow(type, from, to) {
    if (!from || !to) return;
    this.arrows.push({ type, from, to });
    this._rebuildArrows();
  }

  removeArrows(type) {
    if (!type) this.arrows = [];
    else this.arrows = this.arrows.filter((a) => a.type !== type);
    this._rebuildArrows();
  }

  setAnnotations({ arrows = [], markers = [] } = {}) {
    this.arrows = arrows.map((a) => ({ type: a.type, from: a.from, to: a.to }));
    this.markers = markers.map((m) => ({ type: m.type, square: m.square }));
    this._rebuildMarkers();
    this._rebuildArrows();
  }

  setPreviewArrow(from, to, kind = "yellow") {
    this._setPreviewArrow(from, to, kind);
  }

  setHoverHandler(handler) {
    this.hoverHandler = handler || null;
  }

  enableSquareSelect(_event, handler) {
    this.selectHandler = handler;
    if (this.hintEl) {
      this.hintEl.textContent = "Click or drag square → square · Drag outside board to orbit";
    }
  }

  disableSquareSelect() {
    this.selectHandler = null;
    this.selectDrag = null;
    this._setPreviewArrow(null, null, null);
    if (this.hintEl) {
      this.hintEl.textContent = "Right-click arrows (+Shift/Alt) · Drag empty area to orbit";
    }
  }

  destroy() {
    this.disposed = true;
    clearTimeout(this._saveFlashTimer);
    document.removeEventListener("click", this._onDocClick);
    if (this.rafId !== null) {
      cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
    this._resizeObserver?.disconnect();
    const el = this.renderer?.domElement;
    if (el) {
      el.removeEventListener("contextmenu", this._onContextMenu);
      el.removeEventListener("pointerdown", this._onPointerDown, { capture: true });
      el.removeEventListener("pointerup", this._onPointerUp);
      el.removeEventListener("pointermove", this._onPointerMove);
      el.removeEventListener("pointerleave", this._onPointerLeave);
    }
    disposeGroup(this.markersGroup);
    disposeGroup(this.arrowsGroup);
    this.previewArrowMesh = null;
    disposeObject3D(this.hoverMesh);
    this.controls?.dispose();
    this.envRT?.dispose();
    this.backdropTex?.dispose();
    this.contactShadowTex?.dispose();
    this.boardTopMat?.dispose();
    this.whiteMat?.dispose();
    this.blackMat?.dispose();
    this.renderer?.dispose();
    this.host.classList.remove("board3d-host");
    this.host.innerHTML = "";
  }
}

export function createBoard3D(host, options = {}) {
  return new Chessboard3D(host, options);
}
