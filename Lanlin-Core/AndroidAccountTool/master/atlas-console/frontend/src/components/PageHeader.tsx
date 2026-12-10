import { ArrowUpRight, Loader2, RefreshCw } from "lucide-react";
import { formatSyncTime } from "../lib/format";
import type { ModuleMeta } from "../types";

interface PageHeaderProps {
  meta: ModuleMeta | null;
  fallbackTitle: string;
  fallbackSubtitle: string;
  isSyncing: boolean;
  onSync: () => void;
}

export function PageHeader({
  meta,
  fallbackTitle,
  fallbackSubtitle,
  isSyncing,
  onSync,
}: PageHeaderProps) {
  const title = meta?.title ?? fallbackTitle;
  const subtitle = meta?.subtitle ?? fallbackSubtitle;

  return (
    <header className="page-header">
      <div className="page-header__main">
        <div className="eyebrow">
          <span className="eyebrow__line" />
          <span>{subtitle} / OPERATIONS</span>
        </div>
        <div className="page-header__title-row">
          <h1>{title}</h1>
          <span className="live-pill">
            <span className="live-dot" aria-hidden="true" />
            LIVE
          </span>
        </div>
        <p className="page-header__description">
          {meta?.description ?? "正在连接飞书数据源…"}
        </p>
        <div className="page-header__meta">
          <span className="meta-chip">
            <span className="meta-chip__label">视图</span>
            <span>{meta?.view_name ?? "加载中"}</span>
          </span>
          <span className="meta-separator" />
          <span>{meta ? `${meta.eligible_record_count} 条可用数据` : "—"}</span>
          <span className="meta-separator" />
          <span>最近同步 {formatSyncTime(meta?.last_synced_at)}</span>
        </div>
      </div>

      <div className="page-header__actions">
        {meta ? (
          <a
            className="ghost-button source-link"
            href={meta.source_url}
            target="_blank"
            rel="noreferrer"
          >
            查看源表
            <ArrowUpRight size={15} strokeWidth={1.8} />
          </a>
        ) : null}
        <button
          type="button"
          className="sync-button"
          onClick={onSync}
          disabled={isSyncing}
          aria-busy={isSyncing}
        >
          {isSyncing ? (
            <Loader2 size={16} className="spin" />
          ) : (
            <RefreshCw size={16} strokeWidth={1.9} />
          )}
          <span>{isSyncing ? "正在同步" : "同步飞书"}</span>
        </button>
      </div>
    </header>
  );
}
