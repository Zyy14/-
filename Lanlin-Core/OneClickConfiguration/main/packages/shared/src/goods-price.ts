import type { ApiClient } from "./api-client.js";
import type { GoodsRecord, PaginatedRecords } from "./types.js";

export async function findGoodsCodeByPrice(
  client: ApiClient,
  pkgCode: string,
  originalPrice: number,
  isPromotion: boolean
): Promise<string | undefined> {
  const res = await client.post<PaginatedRecords<GoodsRecord>>(
    "/coin/goods/list",
    {
      authPkgNames: [pkgCode],
      isDisabled: false,
      isPromotion,
      limit: 10000,
      page: 1,
    }
  );
  const data = client.assertSuccess(res, "获取商品列表");
  const match = (data.records ?? []).find(
    (r) => r.originalPrice === originalPrice || r.price === originalPrice
  );
  return match ? String(match.code) : undefined;
}
