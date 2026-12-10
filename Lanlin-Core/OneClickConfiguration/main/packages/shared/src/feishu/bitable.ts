import { feishuGet, feishuPost } from "./client.js";

export interface BitableRecord {
  record_id: string;
  fields: Record<string, unknown>;
}

interface ListRecordsData {
  has_more: boolean;
  page_token?: string;
  items?: BitableRecord[];
}

export interface BitableRecordFilterCondition {
  field_name: string;
  operator: "is" | "isNot" | "contains" | "isEmpty" | "isNotEmpty";
  value?: string[];
}

export interface BitableRecordFilter {
  conjunction: "and" | "or";
  conditions: BitableRecordFilterCondition[];
}

export interface ListBitableRecordsOptions {
  appToken: string;
  tableId: string;
  viewId?: string;
  pageSize?: number;
  filter?: BitableRecordFilter;
}

async function fetchRecordPage(
  accessToken: string,
  options: ListBitableRecordsOptions,
  pageToken?: string
): Promise<ListRecordsData> {
  const pageSize = String(options.pageSize ?? 500);

  if (options.filter) {
    return feishuPost<ListRecordsData>(
      accessToken,
      `/bitable/v1/apps/${options.appToken}/tables/${options.tableId}/records/search`,
      {
        filter: options.filter,
        view_id: options.viewId,
      },
      {
        page_size: pageSize,
        page_token: pageToken,
      }
    );
  }

  return feishuGet<ListRecordsData>(
    accessToken,
    `/bitable/v1/apps/${options.appToken}/tables/${options.tableId}/records`,
    {
      page_size: pageSize,
      page_token: pageToken,
      view_id: options.viewId,
    }
  );
}

export async function listBitableRecords(
  accessToken: string,
  options: ListBitableRecordsOptions
): Promise<BitableRecord[]> {
  const records: BitableRecord[] = [];
  let pageToken: string | undefined;

  do {
    const data = await fetchRecordPage(accessToken, options, pageToken);

    for (const item of data.items ?? []) {
      records.push(item);
    }

    if (!data.has_more) break;
    pageToken = data.page_token;
  } while (pageToken);

  return records;
}
