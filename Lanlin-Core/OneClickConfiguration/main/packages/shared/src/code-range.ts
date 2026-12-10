export interface CodeRange {
  start: number;
  end: number;
}

export interface TemplateCodeRangeSpec {
  pkgName: string;
  range: CodeRange;
}

/** 解析 `{包名} {start}-{end}` */
export function parseTemplateCodeRange(spec: string): TemplateCodeRangeSpec {
  const trimmed = spec.trim();
  const spaceIdx = trimmed.indexOf(" ");
  if (spaceIdx <= 0) {
    throw new Error(`模板 code 区间格式无效: ${spec}，应为「包名 start-end」`);
  }
  const pkgName = trimmed.slice(0, spaceIdx).trim();
  const range = parseSimpleCodeRange(trimmed.slice(spaceIdx + 1).trim());
  return { pkgName, range };
}

/** 配置商品 code 区间：统一连字符、去除空格后再解析 */
export function normalizeSimpleCodeRangeSpec(spec: string): string {
  return spec
    .replace(/[\u2010-\u2015\u2212\uFE58\uFE63\uFF0D]/g, "-")
    .replace(/\s+/g, "");
}

/** 解析 `{start}-{end}` */
export function parseSimpleCodeRange(spec: string): CodeRange {
  const normalized = normalizeSimpleCodeRangeSpec(spec);
  const m = normalized.match(/^(\d+)-(\d+)$/);
  if (!m) {
    throw new Error(`code 区间格式无效: ${spec}，应为「start-end」`);
  }
  const start = Number(m[1]);
  const end = Number(m[2]);
  if (start > end) {
    throw new Error(`code 区间 start 不能大于 end: ${normalized}`);
  }
  return { start, end };
}

export function codesInRange(range: CodeRange): number[] {
  const codes: number[] = [];
  for (let c = range.start; c <= range.end; c++) codes.push(c);
  return codes;
}

/** 模板 code 列表与目标 code 列表按序一一映射 */
export function mapCodeRanges(
  templateRange: CodeRange,
  targetRange: CodeRange
): Map<string, string> {
  const tplCodes = codesInRange(templateRange);
  const tgtCodes = codesInRange(targetRange);
  if (tplCodes.length !== tgtCodes.length) {
    throw new Error(
      `模板与目标 code 个数不一致: ${tplCodes.length} vs ${tgtCodes.length}`
    );
  }
  const map = new Map<string, string>();
  for (let i = 0; i < tplCodes.length; i++) {
    map.set(String(tplCodes[i]), String(tgtCodes[i]));
  }
  return map;
}

export function codeInRange(code: string | number, range: CodeRange): boolean {
  const n = Number(code);
  return !Number.isNaN(n) && n >= range.start && n <= range.end;
}

/** 从「订阅Code」多行文本（含标题行、价格：code、备注）提取商品 code 列表 */
export function extractProductCodesFromLines(text: string): number[] {
  const codes: number[] = [];
  for (const line of text.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed) continue;

    const afterColon = trimmed.match(/[:：]\s*(\d+)/);
    if (afterColon) {
      codes.push(Number(afterColon[1]));
      continue;
    }

    const rangeOnly = normalizeSimpleCodeRangeSpec(trimmed);
    if (/^\d+-\d+$/.test(rangeOnly)) continue;

    const longDigits = trimmed.match(/\b\d{5,}\b/g);
    if (longDigits) {
      for (const part of longDigits) codes.push(Number(part));
    }
  }
  return [...new Set(codes)].sort((a, b) => a - b);
}

/**
 * 将订阅商品多行文本解析为 `start-end` 区间。
 * 已是 `8124551-8124553` 格式时原样规范化返回。
 */
export function parseCodeRangeFromProductLines(text: string): string {
  const trimmed = text.trim();
  if (!trimmed) return "";

  const asRange = normalizeSimpleCodeRangeSpec(trimmed);
  if (/^\d+-\d+$/.test(asRange)) {
    return asRange;
  }

  const codes = extractProductCodesFromLines(trimmed);
  if (codes.length === 0) {
    throw new Error(
      "订阅Code 中未解析到有效商品 code（期望「价格：code」多行，或 start-end 区间）"
    );
  }

  if (codes.length === 1) {
    return `${codes[0]}-${codes[0]}`;
  }

  for (let i = 1; i < codes.length; i++) {
    if (codes[i] !== codes[i - 1] + 1) {
      throw new Error(
        `订阅Code 中的商品 code 不连续，无法合并为区间: ${codes.join(", ")}`
      );
    }
  }

  return `${codes[0]}-${codes[codes.length - 1]}`;
}

/** 规范化配置订阅商品 code 区间（支持订阅Code 多行或 start-end） */
export function normalizeTargetSubscriptionGoodsRange(raw: string): string {
  return parseCodeRangeFromProductLines(raw);
}
