import nodeFetch from "node-fetch";
import { readFile } from "node:fs/promises";
import * as path from "node:path";

// 豆包/ARK 图像生成接口
// main.ts 调用方式: generateImage(prompt, model, args)
//
// 支持两种模式：
// - 文生图：只传 prompt（原有行为）
// - 图生图：args.referenceImages 非空时，把参考图转成 ARK 的 image 字段（URL 或 data URI），
//   用于「保持底图不变、向指定方向扩图」「按参考图改配色/风格」等场景。

// 2026-11-26 实测：5-0-260128 等旧代已被火山退役（ClosedEndpoint），
// 5-5-261028/5-0-flash 账号未开通；5-0-pro 为账号当前可用最高质量档（探测 200 出图）
const DEFAULT_MODEL = "doubao-seedream-5-0-pro-260628";

function isHttpUrl(value: string): boolean {
  return /^https?:\/\//i.test(value);
}

// 解析宽高比，转为 size
// doubao-seedream-5-0-pro 要求像素数 >= 3686400（约 1920x1920），以下档位均满足（2048x2048 已实测通过）
function parseAspectToSize(arStr: string): string {
  if (!arStr) return "2048x2048";
  const [w, h] = arStr.split(":").map(Number);
  if (!w || !h) return "2048x2048";
  const ratio = w / h;
  if (ratio >= 2.1) return "3456x1472"; // 21:9 超宽横版（1080x460 一类的公众号封面）
  if (ratio >= 1.7) return "3840x2160"; // 16:9 横版
  if (ratio >= 1.3) return "2560x1920"; // 4:3 横版
  if (ratio >= 0.9) return "2048x2048"; // 1:1 方形
  if (ratio >= 0.65) return "1920x2560"; // 3:4 竖版
  return "1440x2880"; // 1:2 竖版
}

/** 显式 --size WIDTHxHEIGHT 优先，其次按 --ar 换算 */
function resolveSize(args: any): string {
  const explicit = typeof args?.size === "string" ? args.size.trim() : "";
  const match = explicit.match(/^(\d{3,4})\s*[x×*]\s*(\d{3,4})$/i);
  if (match) return `${Number(match[1])}x${Number(match[2])}`;
  return parseAspectToSize(args?.ar || args?.aspect || "1:1");
}

function mimeFromPath(filePath: string): string {
  const ext = path.extname(filePath).toLowerCase();
  if (ext === ".png") return "image/png";
  if (ext === ".webp") return "image/webp";
  return "image/jpeg";
}

/** 参考图 → ARK 的 image 字段：http(s) 直接透传，本地文件转 data URI */
async function buildImageField(references: string[]): Promise<string | string[]> {
  const values: string[] = [];
  for (const ref of references) {
    if (isHttpUrl(ref)) {
      values.push(ref);
      continue;
    }
    const buffer = await readFile(path.resolve(ref));
    values.push(`data:${mimeFromPath(ref)};base64,${buffer.toString("base64")}`);
  }
  return values.length === 1 ? values[0] : values;
}

async function requestImage(
  baseUrl: string,
  apiKey: string,
  body: Record<string, unknown>
): Promise<any> {
  const resp = await (nodeFetch as any)(`${baseUrl}/images/generations`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${apiKey}`,
    },
    body: JSON.stringify(body),
  });
  if (!resp.ok) {
    const errText = await resp.text();
    throw new Error(`ARK API 错误 ${resp.status}: ${errText}`);
  }
  return resp.json();
}

function looksLikeSizeRejection(message: string): boolean {
  return /size|resolution|分辨率|width|height|像素|pixel/i.test(message);
}

export async function generateImage(
  prompt: string,
  model: string,
  args: any
): Promise<Uint8Array> {
  const apiKey =
    process.env.aiset_API_KEY ||
    process.env.ARK_API_KEY ||
    process.env.OPENAI_API_KEY ||
    "";

  if (!apiKey) {
    throw new Error(
      "API Key EMPTY: 请设置 aiset_API_KEY 或 ARK_API_KEY 环境变量"
    );
  }

  const baseUrl = (
    process.env.aiset_BASE_URL ||
    process.env.DOUBAO_BASE_URL ||
    "https://ark.cn-beijing.volces.com/api/v3"
  ).replace(/\/+$/, "");

  const references: string[] = Array.isArray(args?.referenceImages)
    ? args.referenceImages.filter((item: unknown) => typeof item === "string" && item)
    : [];

  const size = resolveSize(args);
  const actualModel = model || DEFAULT_MODEL;
  const baseBody: Record<string, unknown> = {
    model: actualModel,
    prompt,
    n: 1,
    size,
    response_format: "url",
    watermark: false,
  };

  if (references.length > 0) {
    baseBody.image = await buildImageField(references);
  }

  console.error(
    `[aiset] Generating image: model=${actualModel}, size=${size}, ` +
      `refs=${references.length}, prompt=${prompt.slice(0, 50)}...`
  );

  let json: any;
  try {
    json = await requestImage(baseUrl, apiKey, baseBody);
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    // 尺寸被拒时退到通用方形尺寸重试一次，避免整个任务直接失败
    if (!looksLikeSizeRejection(message) || !baseBody.image) {
      throw error;
    }
    console.error(`[aiset] size ${size} 被拒绝，改用 2048x2048 重试`);
    json = await requestImage(baseUrl, apiKey, {
      ...baseBody,
      size: "2048x2048",
    });
  }

  const imageUrl = json?.data?.[0]?.url;
  if (!imageUrl) {
    throw new Error(`ARK API 返回异常: ${JSON.stringify(json)}`);
  }

  console.error(`[aiset] 图片 URL 获取成功，开始下载...`);

  // 下载图片并返回二进制
  const imgResp = await (nodeFetch as any)(imageUrl);
  if (!imgResp.ok) {
    throw new Error(`下载图片失败 ${imgResp.status}`);
  }
  const buffer = await imgResp.buffer();
  return new Uint8Array(buffer);
}

export function getDefaultModel(): string {
  return DEFAULT_MODEL;
}
