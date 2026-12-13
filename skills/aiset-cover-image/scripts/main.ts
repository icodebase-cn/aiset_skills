#!/usr/bin/env node
/**
 * aiset-cover-image 可执行入口。
 *
 * 子命令：
 *   photo    摄影封面一站式流水线：选底图 → 扩图 → 确定性中文排版 → 精确 1080×460
 *   typeset  只对已有底图做确定性中文排版
 *   help     打印帮助
 *
 * 设计要点：
 * - 文字用打包的 Noto Sans SC（assets/fonts）取字形轮廓转 SVG 路径，再由 sharp 光栅化，
 *   因此标题不会出现模型错字/糊字，且输出尺寸精确可控。
 * - 扩图优先走图生图（ARK /images/generations 带 image 参考），失败时回退到本地
 *   「镜像模糊延展 + 浅色渐变」，保证任何情况下都能产出成品。
 *
 * 依赖：sharp、opentype.js（见技能根目录 package.json，服务端首次执行会自动 npm install）
 */

import { createRequire } from "node:module";
import { readFile, writeFile, mkdir } from "node:fs/promises";
import { existsSync, readFileSync } from "node:fs";
import * as path from "node:path";
import * as os from "node:os";
import { fileURLToPath } from "node:url";

const require_ = createRequire(import.meta.url);
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SKILL_ROOT = path.resolve(__dirname, "..");
const FONT_DIR = path.join(SKILL_ROOT, "assets", "fonts");
const RESULT_MARKER = "__COVER_RESULT__";

const DEFAULT_WIDTH = 1080;
const DEFAULT_HEIGHT = 460;
const PAD_X = 54;
const TITLE_SIZE = 54;
const TITLE_LINE_HEIGHT = 72;
const TITLE_MIN_SIZE = 36;
const ACCOUNT_SIZE = 22;
const LETTER_SPACING = 1.5;
const MAX_TITLE_WIDTH_RATIO = 0.46;
const MAX_TITLE_LINES = 3;
const MAX_LINE_CHARS = 15;
// 亮色标题（如金色 #D4AF37）不能配浅色遮罩（越遮越糊）：改用深色遮罩，默认强度 0.55
const LIGHT_TEXT_LUMINANCE = 0.55;
const LIGHT_TEXT_DARK_VEIL = 0.55;

type Flag = string | boolean | string[];
type Args = Record<string, Flag>;

interface SharpLike {
  (input?: unknown, options?: unknown): any;
  metadata?: unknown;
}

interface PhotoCredit {
  id?: string | number;
  author?: string;
  page?: string;
  url?: string;
  provider?: string;
  query?: string;
}

interface TypesetConfig {
  width: number;
  height: number;
  account: string;
  lines: string[];
  accent: string;
  veil: number;
  textColor?: string;
}

// ---------------------------------------------------------------------------
// 通用工具
// ---------------------------------------------------------------------------

function log(message: string) {
  process.stdout.write(message + "\n");
}

// 技术细节（原始 HTTP 响应体、堆栈等）只走 stderr：stdout 是用户可见的进度通道，
// Go 侧 progressCb 会逐行原样转发到客户端 SSE，混入原始错误会把 400 JSON 直接
// 展示给用户（生产实测：扩图 400 响应体含 Request id 被贴进小程序气泡）。
// stderr 留在服务器日志，超时时也会被 Go 的 [Stderr] 尾巴收回。
function logErr(message: string) {
  process.stderr.write(message + "\n");
}

function parseArgs(argv: string[]): { positionals: string[]; flags: Args } {
  const flags: Args = {};
  const positionals: string[] = [];
  for (let i = 0; i < argv.length; i++) {
    const token = argv[i];
    if (!token.startsWith("--")) {
      positionals.push(token);
      continue;
    }
    const eq = token.indexOf("=");
    if (eq > 0) {
      flags[token.slice(2, eq)] = token.slice(eq + 1);
      continue;
    }
    const key = token.slice(2);
    const next = argv[i + 1];
    let value: Flag;
    if (next === undefined || next.startsWith("--")) {
      value = true;
    } else {
      value = next;
      i++;
    }
    // 同一个参数重复出现时累积为数组（例如多行标题用 --line 传递）
    const existing = flags[key];
    if (existing === undefined) {
      flags[key] = value;
    } else if (Array.isArray(existing)) {
      existing.push(String(value));
    } else {
      flags[key] = [String(existing), String(value)];
    }
  }
  return { positionals, flags };
}

function str(flags: Args, key: string): string {
  const v = flags[key];
  if (Array.isArray(v)) return v[v.length - 1] || "";
  return typeof v === "string" ? v : "";
}

function list(flags: Args, key: string): string[] {
  const v = flags[key];
  if (Array.isArray(v)) return v.filter(Boolean);
  if (typeof v === "string" && v) return [v];
  return [];
}

/** 主标题：--line 可重复，--title 用 | 或换行分隔，二者可混用 */
function collectTitle(flags: Args): string[] {
  const fromLines = list(flags, "line").map((line) => line.trim()).filter(Boolean);
  const fromTitle = splitTitle(str(flags, "title") || str(flags, "topic"));
  return fromLines.length > 0 ? [...fromLines, ...fromTitle] : fromTitle;
}

function num(flags: Args, key: string, fallback: number): number {
  const raw = str(flags, key);
  if (!raw) return fallback;
  const parsed = Number(raw);
  return Number.isFinite(parsed) ? parsed : fallback;
}

function bool(flags: Args, key: string): boolean {
  const v = flags[key];
  if (typeof v === "boolean") return v;
  const s = (v || "").toLowerCase();
  return s === "1" || s === "true" || s === "yes";
}

/** 校验并规范化 #RRGGBB 颜色；不合法返回空串，由调用方回退默认色 */
function normalizeHexColor(raw: string): string {
  const value = raw.trim();
  if (!/^#[0-9a-fA-F]{6}$/.test(value)) return "";
  return value.toUpperCase();
}

/** 颜色相对亮度（0-1），用于判断标题是否需要更实的暗底衬托 */
function colorLuminance(hex: string): number {
  const value = hex.replace("#", "");
  const r = parseInt(value.slice(0, 2), 16);
  const g = parseInt(value.slice(2, 4), 16);
  const b = parseInt(value.slice(4, 6), 16);
  return (0.299 * r + 0.587 * g + 0.114 * b) / 255;
}

/** 读取 KEY=VALUE 形式的 .env（不覆盖已存在的环境变量） */
async function loadEnvFile(file: string) {
  if (!existsSync(file)) return;
  let text = "";
  try {
    text = await readFile(file, "utf8");
  } catch {
    return;
  }
  for (const rawLine of text.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    const eq = line.indexOf("=");
    if (eq <= 0) continue;
    const key = line.slice(0, eq).trim();
    let value = line.slice(eq + 1).trim();
    if (
      (value.startsWith('"') && value.endsWith('"')) ||
      (value.startsWith("'") && value.endsWith("'"))
    ) {
      value = value.slice(1, -1);
    }
    if (!process.env[key]) process.env[key] = value;
  }
}

async function resolveEnv() {
  await loadEnvFile(path.join(os.homedir(), ".aiset_skills", ".env"));
  await loadEnvFile(path.join(SKILL_ROOT, ".env"));
  await loadEnvFile(path.join(process.cwd(), ".aiset_skills", ".env"));
}

// 记录每个依赖实际命中的入口文件，供版本号诊断（依赖可能来自 COVER_NODE_MODULES，
// 而非本技能目录，此时 requires 解析名会失败）
const MODULE_ENTRY_PATHS: Record<string, string> = {};

function loadModule(name: string): any {
  const extraDirs = [process.env.COVER_NODE_MODULES, process.env.WECHAT_COVER_NODE_MODULES]
    .filter((dir): dir is string => Boolean(dir && dir.trim()));
  const candidates = [
    name,
    path.join(SKILL_ROOT, "node_modules", name),
    ...extraDirs.map((dir) => path.join(dir, name)),
  ];
  let lastError: unknown = null;
  for (const candidate of candidates) {
    try {
      const mod = require_(candidate);
      try {
        MODULE_ENTRY_PATHS[name] = require_.resolve(candidate);
      } catch {
        // resolve 失败不影响加载
      }
      return mod;
    } catch (err) {
      lastError = err;
    }
  }
  throw new Error(
    `加载依赖 ${name} 失败：${(lastError as Error)?.message || "unknown"}。` +
      `请在该技能目录执行 npm install（需要 sharp 与 opentype.js）。`,
  );
}

function loadSharp(): SharpLike {
  return loadModule("sharp");
}

function loadOpentype(): any {
  return loadModule("opentype.js");
}

function resolveFontPath(): string {
  const custom = process.env.COVER_FONT_PATH || "";
  if (custom && existsSync(custom)) return custom;
  const preferred = path.join(FONT_DIR, "NotoSansSC-Bold.otf");
  if (existsSync(preferred)) return preferred;
  throw new Error(
    `未找到中文字体，期望路径：${preferred}。可通过环境变量 COVER_FONT_PATH 指定 OTF/TTF 文件。`,
  );
}

function opentypeVersion(_opentype?: any): string {
  try {
    // 2.x 的 exports 不放行 package.json 子路径，先拿到实际入口再读同层包的清单
    const entry = MODULE_ENTRY_PATHS["opentype.js"] || require_.resolve("opentype.js");
    const pkg = JSON.parse(readFileSync(path.join(path.dirname(entry), "..", "package.json"), "utf8"));
    return String(pkg.version || "unknown");
  } catch {
    return "unknown";
  }
}

// 读取字体并解析为 opentype Font。
// opentype.js 2.x 移除了 loadSync/load（调用即抛 DEPRECATED 并返回 undefined，现象是
// "Cannot read properties of undefined (reading 'unitsPerEm')"）；而 1.x 与 2.x 的
// opentype.parse 都接受 ArrayBuffer，因此统一读文件后用 parse，避免依赖具体版本。
async function loadFontFile(opentype: any, fontPath: string): Promise<any> {
  const version = opentypeVersion(opentype);
  if (typeof opentype?.parse === "function") {
    try {
      const buffer = await readFile(fontPath);
      // 精确切片出 ArrayBuffer：sharp/字体文件经过 Buffer 池化时 byteOffset 不为 0
      const arrayBuffer = buffer.buffer.slice(
        buffer.byteOffset,
        buffer.byteOffset + buffer.byteLength,
      );
      const font = opentype.parse(arrayBuffer);
      if (font && font.unitsPerEm) return font;
    } catch (err) {
      logErr(`⚠️ opentype.parse 失败（v${version}）：${(err as Error)?.message || err}`);
    }
  }
  // 极旧版本仅提供 loadSync 时的回退
  if (typeof opentype?.loadSync === "function") {
    const font = opentype.loadSync(fontPath);
    if (font && font.unitsPerEm) return font;
  }
  throw new Error(
    `字体解析失败：${fontPath}（opentype.js v${version}）。` +
      `请确认该文件是可用的 OTF/TTF，或设置 COVER_FONT_PATH 指向其他字体。`,
  );
}

function splitTitle(raw: string): string[] {
  return raw
    .split(/\s*\|\s*|\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
}

function normalizeLines(lines: string[]): string[] {
  const result: string[] = [];
  for (const line of lines) {
    if (line.length <= MAX_LINE_CHARS) {
      result.push(line);
      continue;
    }
    // 过长时按语义标点优先切分，其次等分
    const parts = splitLongLine(line);
    for (const part of parts) result.push(part);
  }
  return result.slice(0, MAX_TITLE_LINES);
}

function splitLongLine(line: string): string[] {
  const punctuation = /[，。、；：！？,.;:!?]/;
  const chunks: string[] = [];
  let current = "";
  for (const ch of line) {
    current += ch;
    if (punctuation.test(ch) && current.length >= 5) {
      chunks.push(current.replace(punctuation, ""));
      current = "";
    }
  }
  if (current) chunks.push(current);
  const merged = chunks.filter(Boolean);
  if (merged.length <= 1) {
    const size = Math.ceil(line.length / Math.ceil(line.length / 8));
    const out: string[] = [];
    for (let i = 0; i < line.length; i += size) out.push(line.slice(i, i + size));
    return out;
  }
  return merged;
}

// ---------------------------------------------------------------------------
// 颜色
// ---------------------------------------------------------------------------

function rgbToHsl(r: number, g: number, b: number): [number, number, number] {
  const rn = r / 255;
  const gn = g / 255;
  const bn = b / 255;
  const max = Math.max(rn, gn, bn);
  const min = Math.min(rn, gn, bn);
  const l = (max + min) / 2;
  if (max === min) return [0, 0, l];
  const d = max - min;
  const s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
  let h = 0;
  if (max === rn) h = ((gn - bn) / d + (gn < bn ? 6 : 0)) / 6;
  else if (max === gn) h = ((bn - rn) / d + 2) / 6;
  else h = ((rn - gn) / d + 4) / 6;
  return [h, s, l];
}

function hslToHex(h: number, s: number, l: number): string {
  const hue2rgb = (p: number, q: number, t: number) => {
    let tt = t;
    if (tt < 0) tt += 1;
    if (tt > 1) tt -= 1;
    if (tt < 1 / 6) return p + (q - p) * 6 * tt;
    if (tt < 1 / 2) return q;
    if (tt < 2 / 3) return p + (q - p) * (2 / 3 - tt) * 6;
    return p;
  };
  const q = l < 0.5 ? l * (1 + s) : l + s - l * s;
  const p = 2 * l - q;
  const r = Math.round(hue2rgb(p, q, h + 1 / 3) * 255);
  const g = Math.round(hue2rgb(p, q, h) * 255);
  const b = Math.round(hue2rgb(p, q, h - 1 / 3) * 255);
  const hex = (v: number) => v.toString(16).padStart(2, "0");
  return `#${hex(r)}${hex(g)}${hex(b)}`;
}

/** 从底图主色推导低饱和强调色（保持与照片同色系，不抢标题） */
async function deriveAccent(sharp: SharpLike, buffer: Buffer, fallback: string): Promise<string> {
  try {
    const stats: any = await sharp(buffer).stats();
    const dominant = stats?.dominant;
    if (!dominant || typeof dominant.r !== "number") return fallback;
    const [h, s, l] = rgbToHsl(dominant.r, dominant.g, dominant.b);
    const accentS = Math.min(Math.max(s, 0.18), 0.42);
    const accentL = Math.min(Math.max(l * 0.55, 0.22), 0.38);
    return hslToHex(h, accentS, accentL);
  } catch {
    return fallback;
  }
}

// ---------------------------------------------------------------------------
// Pexels 选图
// ---------------------------------------------------------------------------

interface PexelsPhoto {
  id: number | string;
  width: number;
  height: number;
  url?: string;
  photographer?: string;
  alt?: string;
  src?: Record<string, string>;
}

function scorePhoto(photo: PexelsPhoto): number {
  const ratio = photo.width && photo.height ? photo.width / photo.height : 0;
  let score = 0;
  // 横图优先，1.4–1.8 最理想
  if (ratio >= 1.35 && ratio <= 1.85) score += 40;
  else if (ratio >= 1.2 && ratio <= 2.0) score += 20;
  else score -= 20;
  if (photo.width >= 2400) score += 15;
  else if (photo.width >= 1600) score += 8;
  // 摄影封面文字区需要干净背景：尽量避开人物特写
  const alt = (photo.alt || "").toLowerCase();
  if (/\b(person|people|man|woman|girl|boy|face|portrait|hands?)\b/.test(alt)) score -= 30;
  if (/\b(landscape|view|sky|street|desk|workspace|coffee|book|leaf|forest|mountain)\b/.test(alt)) {
    score += 10;
  }
  return score;
}

async function searchPexels(
  query: string,
  apiKey: string,
  count: number,
): Promise<PexelsPhoto[]> {
  const url = new URL("https://api.pexels.com/v1/search");
  url.searchParams.set("query", query);
  url.searchParams.set("orientation", "landscape");
  url.searchParams.set("size", "large");
  url.searchParams.set("per_page", String(Math.max(count * 3, 12)));
  const resp = await fetch(url, {
    headers: { Authorization: apiKey },
    signal: AbortSignal.timeout(30000),
  });
  if (!resp.ok) {
    throw new Error(`Pexels 搜索失败：HTTP ${resp.status} ${resp.statusText}`);
  }
  const data: any = await resp.json();
  const photos: PexelsPhoto[] = Array.isArray(data?.photos) ? data.photos : [];
  return photos.sort((a, b) => scorePhoto(b) - scorePhoto(a)).slice(0, count);
}

function pickPhotoUrl(photo: PexelsPhoto): string {
  const src = photo.src || {};
  const base = src.original || src.large2x || src.large || src.medium || "";
  if (!base) return "";
  // Pexels 图床支持 CDN 尺寸参数：original 常见 45MP+，直接下载解码会让
  // sharp 的原生像素缓冲在小内存服务器上打爆内存（整机卡死的根因），
  // 封面成品仅 1080×460，限宽 2400 视觉无差但下载/解码峰值降一个数量级。
  const sep = base.includes("?") ? "&" : "?";
  return `${base}${sep}auto=compress&cs=tinysrgb&w=2400`;
}

/** 底图入手后立即压到安全解码尺寸：只缩不放大。
 *  45MP 原图经 sharp 解码单次峰值即数百 MB，deriveAccent/预缩/合成多次解码叠加
 *  足以让小内存 ECS 进入 OOM thrash；2400 边长远低于扩图输入上限 4096。 */
async function capPhotoBuffer(sharp: SharpLike, buffer: Buffer, maxEdge = 2400): Promise<Buffer> {
  const meta: any = await sharp(buffer).metadata();
  const w = Number(meta?.width) || 0;
  const h = Number(meta?.height) || 0;
  if (!w || !h || (w <= maxEdge && h <= maxEdge)) return buffer;
  log(`📉 底图 ${w}x${h} 过大，预压到边长 ${maxEdge} 以内以避免内存峰值`);
  return sharp(buffer)
    .resize({ width: maxEdge, height: maxEdge, fit: "inside", withoutEnlargement: true })
    .jpeg({ quality: 90 })
    .toBuffer();
}

async function downloadPhoto(photo: PexelsPhoto, dir: string): Promise<{ file: string; credit: PhotoCredit }> {
  const url = pickPhotoUrl(photo);
  if (!url) throw new Error("Pexels 返回的照片缺少下载地址");
  const resp = await fetch(url, { signal: AbortSignal.timeout(60000) });
  if (!resp.ok) throw new Error(`下载照片失败：HTTP ${resp.status}`);
  const buffer = Buffer.from(await resp.arrayBuffer());
  await mkdir(dir, { recursive: true });
  const file = path.join(dir, `photo-${photo.id}.jpg`);
  await writeFile(file, buffer);
  return {
    file,
    credit: {
      id: photo.id,
      author: photo.photographer,
      page: photo.url,
      url,
      provider: "pexels",
    },
  };
}

async function acquirePhoto(options: {
  query: string;
  dir: string;
  explicit?: string;
  pexelsKey: string;
}): Promise<{ buffer: Buffer; credit: PhotoCredit; engine: string }> {
  if (options.explicit) {
    const buffer = await readFile(options.explicit);
    return { buffer, credit: { provider: "local" }, engine: "local-photo" };
  }
  if (!options.pexelsKey) {
    throw new Error("未配置 PEXELS_API_KEY，无法联网选图");
  }
  const photos = await searchPexels(options.query, options.pexelsKey, 5);
  if (photos.length === 0) {
    throw new Error(`Pexels 未搜索到「${options.query}」的横图`);
  }
  const { file, credit } = await downloadPhoto(photos[0], options.dir);
  log(`🖼️ 已选定底图：${credit.author || "Pexels"}（${options.query}）`);
  return { buffer: await readFile(file), credit, engine: "pexels" };
}

// ---------------------------------------------------------------------------
// 扩图
// ---------------------------------------------------------------------------

function targetOutpaintSize(width: number, height: number): string {
  // ARK（豆包 seedream）要求像素数约 ≥ 3.7M 且边长 1280–4096，
  // 按目标画幅比例放大到够大的尺寸，最终再由 sharp 落到精确尺寸
  const ratio = width / height;
  const clamp = (v: number) => Math.min(4096, Math.max(1280, v));
  const round16 = (v: number) => Math.round(v / 16) * 16;
  const minPixels = 4_200_000;
  const outHeight = clamp(round16(Math.max(1344, Math.ceil(Math.sqrt(minPixels / ratio) / 16) * 16)));
  const outWidth = clamp(round16((outHeight * ratio)));
  return `${outWidth}x${outHeight}`;
}

function buildOutpaintPrompt(): string {
  return [
    "在保持右侧原始摄影画面（主体、人物、色彩、光线、景深、构图）完全不变的前提下，",
    "把画面向左侧自然延长，左侧延长区域是同一场景的自然延续：",
    "背景干净、整体浅色通透、有大面积柔和留白，",
    "不要出现任何文字、水印、logo、边框或拼贴痕迹，",
    "整体保持同一张照片的摄影风格与影调，画幅为宽幅横版。",
  ].join("");
}

/** 图生图参考图预处理：ARK seedream 对输入图有总像素上限（36MP，超限报
 *  HTTP 400 InvalidParameter "expected the pixel to be at most 36000000px"），
 *  边长上限与输出一致为 4096。Pexels 原图常见 8000x5500 级别（45MP+），
 *  直传必被拒；这里只缩不放大，缩完转 jpeg 与控制 mime 声明一致并减小 base64 体积。 */
async function prepareOutpaintInput(sharp: SharpLike, photo: Buffer): Promise<Buffer> {
  const meta: any = await sharp(photo).metadata();
  const w = Number(meta?.width) || 0;
  const h = Number(meta?.height) || 0;
  if (!w || !h) return photo;
  const maxPixels = 36_000_000 * 0.8; // 留 20% 余量，避免贴线被拒
  const maxEdge = 4096;
  const scale = Math.min(1, maxEdge / Math.max(w, h), Math.sqrt(maxPixels / (w * h)));
  if (scale >= 1) return photo;
  const targetW = Math.max(1, Math.round(w * scale));
  const targetH = Math.max(1, Math.round(h * scale));
  log(`📐 底图 ${w}x${h} 超出图生图输入上限，预缩至 ${targetW}x${targetH}`);
  return sharp(photo)
    .resize(targetW, targetH, { fit: "inside", kernel: "lanczos3" })
    .jpeg({ quality: 92 })
    .toBuffer();
}

async function callArkImageGen(options: {
  prompt: string;
  imageBuffer: Buffer;
  size: string;
  mimeType?: string;
}): Promise<Buffer> {
  const apiKey =
    process.env.aiset_API_KEY || process.env.ARK_API_KEY || process.env.OPENAI_API_KEY || "";
  if (!apiKey) throw new Error("未配置 ARK_API_KEY / aiset_API_KEY，无法调用扩图模型");
  const baseUrl = (
    process.env.aiset_BASE_URL ||
    process.env.DOUBAO_BASE_URL ||
    process.env.ARK_BASE_URL ||
    "https://ark.cn-beijing.volces.com/api/v3"
  ).replace(/\/+$/, "");
  const model =
    process.env.COVER_OUTPAINT_MODEL ||
    process.env.AISET_IMAGE_MODEL ||
    // 2026-11-26 实测：5-0-260128/4-5-251128/4-0-250828 已被火山退役（ClosedEndpoint），
    // 5-5-261028/5-0-flash 账号未开通（ModelNotOpen）；5-0-pro 为账号当前可用最高质量档
    "doubao-seedream-5-0-pro-260628";
  const mime = options.mimeType || "image/jpeg";
  const body: Record<string, unknown> = {
    model,
    prompt: options.prompt,
    size: options.size,
    response_format: "url",
    watermark: false,
  };
  // 有参考图时走图生图；无参考图即纯文生图（用于生成 AI 底图）
  if (options.imageBuffer && options.imageBuffer.length > 0) {
    body.image = `data:${mime};base64,${options.imageBuffer.toString("base64")}`;
  }
  const resp = await fetch(`${baseUrl}/images/generations`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${apiKey}`,
    },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(180000),
  });
  const text = await resp.text();
  if (!resp.ok) {
    throw new Error(`扩图模型调用失败：HTTP ${resp.status} ${text.slice(0, 300)}`);
  }
  let payload: any;
  try {
    payload = JSON.parse(text);
  } catch {
    throw new Error(`扩图模型返回非 JSON：${text.slice(0, 200)}`);
  }
  const item = payload?.data?.[0];
  if (!item) throw new Error(`扩图模型未返回图片：${text.slice(0, 300)}`);
  if (item.b64_json) return Buffer.from(item.b64_json, "base64");
  if (item.url) {
    const imgResp = await fetch(item.url, { signal: AbortSignal.timeout(120000) });
    if (!imgResp.ok) throw new Error(`下载扩图结果失败：HTTP ${imgResp.status}`);
    return Buffer.from(await imgResp.arrayBuffer());
  }
  throw new Error("扩图模型返回结果缺少 url / b64_json");
}

function veilSvg(width: number, height: number, veil: number, tone: "white" | "black" = "white"): Buffer {
  // 深色标题 → 浅色遮罩压淡照片；亮色标题（金色/白色）→ 深色遮罩压暗照片，否则亮字会糊在亮底上
  const color = tone === "black" ? "#0b0b0b" : "#ffffff";
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}">
  <defs>
    <linearGradient id="veil" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="${color}" stop-opacity="${veil}"/>
      <stop offset="0.34" stop-color="${color}" stop-opacity="${(veil * 0.55).toFixed(3)}"/>
      <stop offset="0.62" stop-color="${color}" stop-opacity="0"/>
    </linearGradient>
  </defs>
  <rect width="${width}" height="${height}" fill="url(#veil)"/>
</svg>`;
  return Buffer.from(svg);
}

/** 本地扩图：右侧保留原片，左侧用镜像条带向里延续（接缝处像素连续），再压一层渐变遮罩保证文字可读 */
async function localExtend(
  sharp: SharpLike,
  photo: Buffer,
  width: number,
  height: number,
  veil: number,
  veilTone: "white" | "black" = "white",
): Promise<Buffer> {
  const meta: any = await sharp(photo).metadata();
  const naturalWidth = meta?.width || width;
  const naturalHeight = meta?.height || height;
  const scaledWidth = Math.round((naturalWidth * height) / naturalHeight);

  if (scaledWidth >= width) {
    return sharp(photo)
      .resize(width, height, { fit: "cover", position: "centre", kernel: "lanczos3" })
      .png()
      .toBuffer();
  }

  const gap = width - scaledWidth;
  const photoLayer = await sharp(photo)
    .resize({ width: scaledWidth, height, fit: "fill" })
    .toBuffer();

  // 从原片最左侧取一条竖带，水平镜像后铺满左侧空白：镜像条的右边缘 = 原片左边缘，像素连续无接缝
  const stripSourceWidth = Math.min(naturalWidth, Math.max(240, Math.round((gap / scaledWidth) * naturalWidth) + 60));
  const strip = await sharp(photo)
    .extract({ left: 0, top: 0, width: stripSourceWidth, height: naturalHeight })
    .flop()
    .resize({ width: Math.max(gap, 1), height, fit: "fill" })
    .modulate({ brightness: 1.06, saturation: 0.82 })
    .blur(Math.max(2, Math.round(gap / 60)))
    .toBuffer();

  const average: any = await sharp(photo).stats();
  const dominant = average?.dominant || { r: 245, g: 242, b: 236 };
  const background = { r: dominant.r, g: dominant.g, b: dominant.b, alpha: 1 };

  return sharp({
    create: { width, height, channels: 4, background },
  })
    .composite([
      { input: strip, left: 0, top: 0 },
      { input: photoLayer, left: gap, top: 0 },
      { input: veilSvg(width, height, veil, veilTone), left: 0, top: 0 },
    ])
    .png()
    .toBuffer();
}

async function buildBase(options: {
  sharp: SharpLike;
  photo: Buffer;
  width: number;
  height: number;
  veil: number;
  veilTone: "white" | "black";
  mode: string;
}): Promise<{ buffer: Buffer; engine: string }> {
  const mode = options.mode;
  if (mode === "off") {
    const resized = await options.sharp(options.photo)
      .resize(options.width, options.height, { fit: "cover", position: "centre" })
      .png()
      .toBuffer();
    if (options.veil <= 0) {
      return { buffer: resized, engine: "crop" };
    }
    // 不扩图也要贴遮罩：否则亮色标题直接压在浅色照片上几乎看不清
    const buffer = await options.sharp(resized)
      .composite([{ input: veilSvg(options.width, options.height, options.veil, options.veilTone), left: 0, top: 0 }])
      .png()
      .toBuffer();
    return { buffer, engine: "crop" };
  }
  if (mode === "model") {
    try {
      log("🎨 正在用图生图向左侧扩图...");
      const input = await prepareOutpaintInput(options.sharp, options.photo);
      const generated = await callArkImageGen({
        prompt: buildOutpaintPrompt(),
        imageBuffer: input,
        size: targetOutpaintSize(options.width, options.height),
      });
      const buffer = await options.sharp(generated)
        .resize(options.width, options.height, {
          fit: "cover",
          position: "centre",
          kernel: "lanczos3",
        })
        .png()
        .toBuffer();
      log("✅ 图生图扩图完成");
      return { buffer, engine: "img2img" };
    } catch (err) {
      log("⚠️ 在线扩图暂不可用，已自动改用本地扩图（不影响最终出图）");
      logErr(`[outpaint] 图生图失败细节：${(err as Error).message}`);
    }
  }
  log(`🖌️ 本地扩图（镜像虚化 + ${options.veilTone === "black" ? "深色" : "浅色"}渐变）...`);
  const buffer = await localExtend(options.sharp, options.photo, options.width, options.height, options.veil, options.veilTone);
  return { buffer, engine: "local-extend" };
}

// ---------------------------------------------------------------------------
// 确定性中文排版
// ---------------------------------------------------------------------------

function measure(font: any, text: string, size: number, spacing: number): number {
  const upem = font.unitsPerEm || 1000;
  let width = 0;
  for (const ch of text) {
    const glyph = font.charToGlyph(ch);
    const advance = (glyph.advanceWidth || upem) * (size / upem);
    width += advance + spacing;
  }
  return Math.max(0, width - spacing);
}

function textToPath(font: any, text: string, x: number, baseline: number, size: number, spacing: number): string {
  const upem = font.unitsPerEm || 1000;
  let cursor = x;
  const parts: string[] = [];
  for (const ch of text) {
    const glyph = font.charToGlyph(ch);
    if (glyph && glyph.index !== 0) {
      const p = glyph.getPath(cursor, baseline, size, { font });
      parts.push(p.toPathData(2));
    }
    cursor += (glyph?.advanceWidth || upem) * (size / upem) + spacing;
  }
  return parts.join(" ");
}

interface Layout {
  size: number;
  lineHeight: number;
  blockTop: number;
  accountTop: number;
  maxWidth: number;
}

function computeLayout(font: any, lines: string[], width: number, height: number): Layout {
  const maxWidth = Math.round(width * MAX_TITLE_WIDTH_RATIO);
  let size = TITLE_SIZE;
  let longest = 0;
  for (const line of lines) {
    longest = Math.max(longest, measure(font, line, size, LETTER_SPACING));
  }
  if (longest > maxWidth) {
    size = Math.max(TITLE_MIN_SIZE, Math.floor((size * maxWidth) / longest));
  }
  const lineHeight = Math.round((TITLE_LINE_HEIGHT * size) / TITLE_SIZE);
  const blockHeight = lines.length * lineHeight;
  const blockTop = Math.max(70, Math.round((height - blockHeight) / 2) - 30);
  const accountTop = Math.max(26, blockTop - 62);
  return { size, lineHeight, blockTop, accountTop, maxWidth };
}

function buildTextSvg(options: {
  font: any;
  lines: string[];
  account: string;
  accent: string;
  width: number;
  height: number;
  textColor: string;
}): string {
  const { font, lines, account, accent, width, height, textColor } = options;
  const layout = computeLayout(font, lines, width, height);
  const paths: string[] = [];

  // 栏目行（公众号名称）
  if (account) {
    const accountBaseline = layout.accountTop + Math.round(ACCOUNT_SIZE * 0.86);
    paths.push(
      `<path d="${textToPath(font, account, PAD_X, accountBaseline, ACCOUNT_SIZE, 1)}" fill="${accent}"/>`,
    );
    const ruleY = accountBaseline + 14;
    paths.push(
      `<rect x="${PAD_X}" y="${ruleY}" width="26" height="3" rx="1.5" fill="${accent}" opacity="0.85"/>`,
    );
  }

  // 主标题
  // 亮色字（金色/白色）在照片上容易发飘：叠一圈极淡的暗描边提升边缘对比度
  const titleStroke = colorLuminance(textColor) >= LIGHT_TEXT_LUMINANCE
    ? ' stroke="#000000" stroke-opacity="0.22" stroke-width="1.2"'
    : "";
  for (let i = 0; i < lines.length; i++) {
    const baseline = layout.blockTop + i * layout.lineHeight + Math.round(layout.size * 0.86);
    paths.push(
      `<path d="${textToPath(font, lines[i], PAD_X, baseline, layout.size, LETTER_SPACING)}" fill="${textColor}"${titleStroke}/>`,
    );
  }

  return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}">${paths.join("")}</svg>`;
}

async function typeset(options: {
  sharp: SharpLike;
  opentype: any;
  base: Buffer;
  config: TypesetConfig;
  fontPath: string;
}): Promise<{ buffer: Buffer; size: number; lines: string[] }> {
  const { sharp, opentype, base, config } = options;
  const font = await loadFontFile(opentype, options.fontPath);
  const lines = normalizeLines(config.lines);
  if (lines.length === 0) throw new Error("标题为空，无法排版");
  const layout = computeLayout(font, lines, config.width, config.height);
  if (layout.size < TITLE_SIZE) {
    log(`ℹ️ 标题较长，字号自动调整为 ${layout.size}px`);
  }
  const svg = buildTextSvg({
    font,
    lines,
    account: config.account,
    accent: config.accent,
    width: config.width,
    height: config.height,
    textColor: config.textColor || "#151515",
  });
  const buffer = await sharp(base)
    .resize(config.width, config.height, { fit: "cover", position: "centre" })
    .composite([{ input: Buffer.from(svg), left: 0, top: 0 }])
    .png()
    .toBuffer();
  return { buffer, size: layout.size, lines };
}

async function finalize(buffer: Buffer, sharp: SharpLike, width: number, height: number): Promise<Buffer> {
  const meta: any = await sharp(buffer).metadata();
  if (meta?.width === width && meta?.height === height && meta?.format === "png") {
    return buffer;
  }
  return sharp(buffer)
    .resize(width, height, { fit: "cover", position: "centre", kernel: "lanczos3" })
    .png()
    .toBuffer();
}

// ---------------------------------------------------------------------------
// 子命令
// ---------------------------------------------------------------------------

async function runPhoto(flags: Args): Promise<void> {
  const sharp = loadSharp();
  const opentype = loadOpentype();
  const width = num(flags, "width", DEFAULT_WIDTH);
  const height = num(flags, "height", DEFAULT_HEIGHT);
  const account = str(flags, "account").trim();
  const lines = collectTitle(flags);
  if (!account) throw new Error("缺少 --account（公众号名称/栏目名）");
  if (lines.length === 0) throw new Error("缺少 --title（主标题，多行用 | 分隔）");

  const outFile = path.resolve(
    str(flags, "out") || path.join(os.tmpdir(), `aiset-cover-${Date.now()}.png`),
  );
  await mkdir(path.dirname(outFile), { recursive: true });
  const workDir = path.resolve(str(flags, "work-dir") || path.join(os.tmpdir(), "aiset-cover-work"));
  const source = (str(flags, "source") || "photo").toLowerCase();
  const outpaintMode = (str(flags, "outpaint") || "model").toLowerCase();
  const veilFlag = str(flags, "veil");
  let veil = Math.min(0.85, Math.max(0, num(flags, "veil", 0.5)));
  const explicitPhoto = str(flags, "photo");
  const query = str(flags, "query") || lines[0].slice(0, 8);
  const accentInput = str(flags, "accent");
  // 标题颜色：用户指定时必须生效（以前漏传导致金色需求被静默吞掉）
  const textColor = normalizeHexColor(str(flags, "text-color"));
  // 亮色标题不能配浅色遮罩（白底金字会糊）：改成深色遮罩压暗照片
  const brightText = !!textColor && colorLuminance(textColor) >= LIGHT_TEXT_LUMINANCE;
  const veilTone: "white" | "black" = brightText ? "black" : "white";
  if (brightText) {
    veil = veilFlag ? Math.max(veil, 0.35) : LIGHT_TEXT_DARK_VEIL;
    log(`ℹ️ 标题为亮色 ${textColor}，左侧遮罩改用深色 ${veil} 保证可读`);
  }

  await resolveEnv();

  let photoBuffer: Buffer | null = null;
  let credit: PhotoCredit = {};
  let sourceEngine = "ai";

  if (source === "photo") {
    try {
      const acquired = await acquirePhoto({
        query,
        dir: workDir,
        explicit: explicitPhoto || undefined,
        pexelsKey: process.env.PEXELS_API_KEY || "",
      });
      photoBuffer = await capPhotoBuffer(sharp, acquired.buffer);
      credit = acquired.credit;
      sourceEngine = acquired.engine;
      log(`🗂️ 底图来源：${sourceEngine}${credit.author ? ` / ${credit.author}` : ""}`);
    } catch (err) {
      log("⚠️ 照片来源不可用，改用 AI 底图");
      logErr(`[pexels] 选图失败细节：${(err as Error).message}`);
    }
  }

  if (!photoBuffer) {
    log("🤖 正在生成无文字的宽幅底图...");
    photoBuffer = await callArkImageGen({
      prompt:
        "一张宽幅横版摄影图，2.35:1 构图。主体位于画面右侧 40%，左侧 45% 为通透干净、明亮柔和的浅色背景（大面积留白），" +
        "整体色调低饱和、自然光、浅景深，画面中不要出现任何文字、水印、logo 或边框。",
      imageBuffer: Buffer.alloc(0),
      size: targetOutpaintSize(width, height),
    });
    sourceEngine = "ai";
    credit = { provider: "ai" };
  }

  const accent = accentInput || (await deriveAccent(sharp, photoBuffer, "#3a5750"));
  log(`🎨 强调色：${accent}`);

  const { buffer: base, engine } = await buildBase({
    sharp,
    photo: photoBuffer,
    width,
    height,
    veil,
    veilTone,
    mode: outpaintMode,
  });

  const composed = await typeset({
    sharp,
    opentype,
    base,
    fontPath: resolveFontPath(),
    config: { width, height, account, lines, accent, veil, textColor: textColor || undefined },
  });

  const finalBuffer = await finalize(composed.buffer, sharp, width, height);
  await writeFile(outFile, finalBuffer);

  const meta: any = await sharp(finalBuffer).metadata();
  log(`✅ 封面已生成：${meta.width}x${meta.height} → ${outFile}`);
  log(
    RESULT_MARKER +
      JSON.stringify({
        ok: true,
        outputPath: outFile,
        width: meta.width,
        height: meta.height,
        account,
        lines: composed.lines,
        titleSize: composed.size,
        accent,
        textColor: textColor || "#151515",
        veil,
        source: sourceEngine,
        credit,
        engine,
      }),
  );
}

async function runTypeset(flags: Args): Promise<void> {
  const sharp = loadSharp();
  const opentype = loadOpentype();
  const width = num(flags, "width", DEFAULT_WIDTH);
  const height = num(flags, "height", DEFAULT_HEIGHT);
  const account = str(flags, "account").trim();
  const lines = collectTitle(flags);
  const input = str(flags, "photo") || str(flags, "input") || str(flags, "base");
  if (!input) throw new Error("缺少 --input（底图路径）");
  if (lines.length === 0) throw new Error("缺少 --title（主标题，多行用 | 分隔）");
  const outFile = path.resolve(str(flags, "out") || path.join(os.tmpdir(), `aiset-cover-${Date.now()}.png`));
  await mkdir(path.dirname(outFile), { recursive: true });

  const base = await readFile(path.resolve(input));
  const accent = str(flags, "accent") || (await deriveAccent(sharp, base, "#3a5750"));
  const textColor = normalizeHexColor(str(flags, "text-color"));
  const composed = await typeset({
    sharp,
    opentype,
    base,
    fontPath: resolveFontPath(),
    config: { width, height, account, lines, accent, veil: num(flags, "veil", 0), textColor: textColor || undefined },
  });
  const finalBuffer = await finalize(composed.buffer, sharp, width, height);
  await writeFile(outFile, finalBuffer);
  const meta: any = await sharp(finalBuffer).metadata();
  log(`✅ 排版完成：${meta.width}x${meta.height} → ${outFile}`);
  log(
    RESULT_MARKER +
      JSON.stringify({
        ok: true,
        outputPath: outFile,
        width: meta.width,
        height: meta.height,
        textColor: textColor || "#151515",
      }),
  );
}

function printHelp() {
  log(`aiset-cover-image 可执行入口

用法：
  main.ts photo   --account "公众号名称" --title "第一行|第二行" [选项]
  main.ts typeset --input 底图.png --account "公众号名称" --title "第一行|第二行" [选项]
  main.ts help

photo 选项：
  --account <名称>     栏目/公众号名称（显示在左上角），必填
  --title <文本>       主标题，多行用 | 或换行分隔，最多 3 行，必填
  --query <关键词>     Pexels 搜图关键词，缺省取标题前 8 字
  --photo <路径>       直接指定本地底图，跳过联网搜图
  --accent <#RRGGBB>   强调色（栏目/分隔线），缺省从底图主色推导
  --text-color <#RRGGBB>  主标题颜色，缺省 #151515 深色；传亮色（如金色 #D4AF37）自动改用深色遮罩保可读性
  --source photo|ai    底图来源，默认 photo（无 PEXELS_API_KEY 时自动回退 ai）
  --outpaint model|local|off  扩图方式，默认 model（失败自动回退 local）
  --veil <0-0.85>      左侧渐变遮罩强度，默认 0.5（白色）；亮色标题自动改用黑色遮罩 0.55
  --out <路径>         输出 PNG，缺省写入系统临时目录
  --width/--height     画布尺寸，默认 1080x460

环境变量：
  PEXELS_API_KEY       Pexels 选图（未配置则回退 AI 底图）
  ARK_API_KEY/aiset_API_KEY + aiset_BASE_URL   ARK 图生图扩图与 AI 底图
  COVER_FONT_PATH      覆盖打包字体（默认 assets/fonts/NotoSansSC-Bold.otf）
  COVER_OUTPAINT_MODEL 覆盖扩图模型

输出：最后一行以 ${RESULT_MARKER} 开头的 JSON，包含输出路径、来源与照片署名。
`);
}

async function main() {
  const argv = process.argv.slice(2);
  const command = argv[0] || "help";
  const { flags } = parseArgs(argv.slice(1));
  try {
    if (command === "photo") {
      await runPhoto(flags);
      return;
    }
    if (command === "typeset") {
      await runTypeset(flags);
      return;
    }
    if (command === "help" || command === "--help" || command === "-h") {
      printHelp();
      return;
    }
    if (command === "selftest") {
      const opentype = loadOpentype();
      const font = await loadFontFile(opentype, resolveFontPath());
      const family = font.getEnglishName?.("fontFamily") || font.names?.fontFamily?.en || "unknown";
      log(
        `字体已加载：${family}，字形数 ${font.numGlyphs}，opentype.js v${opentypeVersion(opentype)}`,
      );
      log(RESULT_MARKER + JSON.stringify({ ok: true, font: resolveFontPath() }));
      return;
    }
    printHelp();
    process.exitCode = 2;
  } catch (err) {
    const message = (err as Error)?.message || String(err);
    log(`❌ ${message}`);
    log(RESULT_MARKER + JSON.stringify({ ok: false, error: message }));
    process.exitCode = 1;
  }
}

main();
