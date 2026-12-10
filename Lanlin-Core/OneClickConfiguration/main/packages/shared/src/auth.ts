import type { ApiClient } from "./api-client.js";
import type { CaptchaData } from "./types.js";

export interface LoginParams {
  username: string;
  password: string;
  verifyCode: string;
  verifyKey: string;
}

function resolveCaptchaFields(data: CaptchaData): {
  verifyCode: string;
  verifyKey: string;
} {
  const verifyKey = data.verifyKey ?? data.verify ?? "";
  const verifyCode = data.verifyCode ?? data.code ?? "";
  return { verifyCode, verifyKey };
}

export async function fetchCaptcha(client: ApiClient): Promise<CaptchaData> {
  const res = await client.get<CaptchaData>("/security/getVerifyCode");
  return client.assertSuccess(res, "获取验证码");
}

export async function login(
  client: ApiClient,
  params: LoginParams
): Promise<string> {
  const res = await client.postForm<string>("/security/login", {
    userName: params.username,
    password: params.password,
    passWord: params.password,
    verifyCode: params.verifyCode,
    verifyKey: params.verifyKey,
  });
  const token = client.assertSuccess(res, "登录");
  if (typeof token !== "string" || !token) {
    throw new Error("登录返回的 token 无效");
  }
  client.setToken(token);
  return token;
}

/** 拉取验证码并用接口返回的 verifyKey、verifyCode 自动登录 */
export async function autoLogin(
  client: ApiClient,
  credentials: { username: string; password: string }
): Promise<string> {
  const captcha = await fetchCaptcha(client);
  const { verifyCode, verifyKey } = resolveCaptchaFields(captcha);

  if (!verifyKey) {
    throw new Error("验证码接口未返回 verifyKey（或 verify）");
  }
  if (!verifyCode) {
    throw new Error("验证码接口未返回 verifyCode（或 code），无法自动登录");
  }

  return login(client, {
    username: credentials.username,
    password: credentials.password,
    verifyCode,
    verifyKey,
  });
}
