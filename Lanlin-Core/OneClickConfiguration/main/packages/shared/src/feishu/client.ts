export class FeishuApiError extends Error {
  constructor(
    message: string,
    readonly code?: number,
    readonly detail?: unknown
  ) {
    super(message);
    this.name = "FeishuApiError";
  }
}

interface TenantTokenResponse {
  code: number;
  msg: string;
  tenant_access_token?: string;
  expire?: number;
}

interface FeishuListResponse<T> {
  code: number;
  msg: string;
  data?: T;
}

let cachedToken: { value: string; expiresAt: number } | null = null;

export function resetFeishuTokenCache(): void {
  cachedToken = null;
}

export async function getTenantAccessToken(
  appId: string,
  appSecret: string
): Promise<string> {
  const now = Date.now();
  if (cachedToken && cachedToken.expiresAt > now + 60_000) {
    return cachedToken.value;
  }

  const res = await fetch(
    "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ app_id: appId, app_secret: appSecret }),
    }
  );

  const body = (await res.json()) as TenantTokenResponse;
  if (!res.ok || body.code !== 0 || !body.tenant_access_token) {
    throw new FeishuApiError(
      body.msg || `获取 tenant_access_token 失败 (HTTP ${res.status})`,
      body.code,
      body
    );
  }

  cachedToken = {
    value: body.tenant_access_token,
    expiresAt: now + (body.expire ?? 7200) * 1000,
  };
  return body.tenant_access_token;
}

export async function feishuPost<T>(
  accessToken: string,
  path: string,
  body: unknown,
  query?: Record<string, string | undefined>
): Promise<T> {
  const url = new URL(`https://open.feishu.cn/open-apis${path}`);
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== "") {
        url.searchParams.set(key, value);
      }
    }
  }

  const res = await fetch(url, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${accessToken}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });

  const responseBody = (await res.json()) as FeishuListResponse<T>;
  if (!res.ok || responseBody.code !== 0) {
    throw new FeishuApiError(
      responseBody.msg || `飞书 API 请求失败 (HTTP ${res.status})`,
      responseBody.code,
      responseBody
    );
  }
  if (responseBody.data === undefined) {
    throw new FeishuApiError("飞书 API 返回空 data", responseBody.code, responseBody);
  }
  return responseBody.data;
}

export async function feishuGet<T>(
  accessToken: string,
  path: string,
  query?: Record<string, string | undefined>
): Promise<T> {
  const url = new URL(`https://open.feishu.cn/open-apis${path}`);
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== "") {
        url.searchParams.set(key, value);
      }
    }
  }

  const res = await fetch(url, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });

  const body = (await res.json()) as FeishuListResponse<T>;
  if (!res.ok || body.code !== 0) {
    throw new FeishuApiError(
      body.msg || `飞书 API 请求失败 (HTTP ${res.status})`,
      body.code,
      body
    );
  }
  if (body.data === undefined) {
    throw new FeishuApiError("飞书 API 返回空 data", body.code, body);
  }
  return body.data;
}
