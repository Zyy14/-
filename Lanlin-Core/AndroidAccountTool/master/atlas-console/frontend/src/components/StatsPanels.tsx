import {
  BadgeCheck,
  Check,
  CircleAlert,
  Info,
  PackageMinus,
  Send,
  ShieldX,
  UserRoundPlus,
} from "lucide-react";
import type {
  MaterialStats,
  ModuleStats,
  RegistrationCategory,
  RegistrationStats,
} from "../types";
import { Skeleton } from "./Skeleton";

function isRegistrationStats(stats: ModuleStats): stats is RegistrationStats {
  return "completed" in stats;
}

function pct(value: number, total: number): string {
  if (!total) return "0%";
  const ratio = (value / total) * 100;
  return `${ratio.toFixed(ratio < 10 ? 1 : 0)}%`;
}

interface RegistrationOverviewProps {
  stats: ModuleStats | null;
  loading: boolean;
  selectedCategory: RegistrationCategory | null;
  onToggleCategory: (category: RegistrationCategory) => void;
}

const DISTRIBUTION_GROUPS = [
  { key: "success", label: "注册成功", statuses: [], tone: "green" },
  { key: "completed", label: "单独完成注册", statuses: ["完成注册"], tone: "amber" },
  { key: "verifying", label: "账号验证中", statuses: ["账号验证中"], tone: "blue" },
  { key: "not-started", label: "未开始", statuses: ["未开始"], tone: "neutral" },
  {
    key: "verification-failed",
    label: "身份验证失败",
    statuses: ["身份验证失败"],
    tone: "clay",
  },
  {
    key: "registration-failed",
    label: "注册失败",
    statuses: ["注册失败"],
    tone: "red",
  },
  { key: "paused", label: "暂不注册", statuses: ["暂不注册"], tone: "charcoal" },
] as const;

export function RegistrationOverview({
  stats,
  loading,
  selectedCategory,
  onToggleCategory,
}: RegistrationOverviewProps) {
  if (loading || !stats || !isRegistrationStats(stats)) {
    return <OverviewSkeleton count={3} card />;
  }

  const verificationFailed = stats.failure_status_counts["身份验证失败"] ?? 0;
  const registrationFailed = stats.failure_status_counts["注册失败"] ?? 0;
  const distribution = DISTRIBUTION_GROUPS.map((group) => {
    const count =
      group.key === "success"
        ? stats.success
        : group.statuses.reduce(
            (total, status) => total + (stats.progress_counts[status] ?? 0),
            0,
          );
    return {
      ...group,
      count,
      percentage: stats.total ? (count / stats.total) * 100 : 0,
    };
  });

  const statusCards = [
    {
      key: "success" as const,
      label: "注册成功",
      value: stats.success,
      tone: "success",
      icon: BadgeCheck,
      detail: "完成 4 项验证状态",
      accessibleLabel: "筛选注册成功账号",
    },
    {
      key: "failure" as const,
      label: "注册失败",
      value: stats.needs_attention,
      tone: "danger",
      icon: ShieldX,
      detail: `验证失败 ${verificationFailed} · 注册失败 ${registrationFailed}`,
      accessibleLabel: "筛选注册失败账号",
    },
    {
      key: "available" as const,
      label: "可用账号",
      value: stats.available,
      tone: "teal",
      icon: UserRoundPlus,
      detail: `已准备好 · 未注册 · 缺官网 ${stats.available_no_website}`,
      accessibleLabel: "筛选可用账号",
    },
  ];

  const distributionLabel = distribution
    .map((group) => `${group.label} ${group.count} 个`)
    .join("，");

  return (
    <section className="status-overview" aria-label="注册状态统计">
      <div className="status-overview__head">
        <div>
          <span className="section-kicker">
            <span className="live-dot" aria-hidden="true" />
            注册状态总览
          </span>
          <p className="status-overview__sub">
            基于当前筛选结果统计 · 点击状态卡片可筛选列表
          </p>
        </div>
        <span className="status-overview__total">
          已注册 <strong>{stats.registered_total}</strong> · 统计范围{" "}
          <strong>{stats.total}</strong> 条
        </span>
      </div>

      <p className="sr-only" aria-live="polite">
        当前筛选共 {stats.total} 个账号，注册成功 {stats.success} 个，注册失败{" "}
        {stats.needs_attention} 个，可用账号 {stats.available} 个。
      </p>

      <div className="status-grid status-grid--three">
        {statusCards.map((card) => {
          const active = selectedCategory === card.key;
          const Icon = card.icon;
          return (
            <button
              type="button"
              key={card.key}
              className={`status-card status-card--${card.tone}${
                active ? " is-active" : ""
              }`}
              onClick={() => onToggleCategory(card.key)}
              aria-pressed={active}
              aria-label={card.accessibleLabel}
              title={active ? "再次点击取消该分类筛选" : card.accessibleLabel}
            >
              <span className="status-card__top">
                <span className="status-card__icon">
                  <Icon size={18} strokeWidth={1.7} />
                </span>
                <span className="status-card__ratio">
                  {pct(card.value, stats.total)}
                </span>
              </span>
              <span className="status-card__value">
                {card.value}
                <small>个</small>
              </span>
              <span className="status-card__label">{card.label}</span>
              <span className="status-card__foot">
                <span>{card.detail}</span>
                <span className="status-card__bar" aria-hidden="true">
                  <span
                    style={{
                      width: `${Math.min(
                        100,
                        (card.value / Math.max(stats.total, 1)) * 100,
                      )}%`,
                    }}
                  />
                </span>
              </span>
            </button>
          );
        })}
      </div>

      <div className="registration-distribution registration-distribution--standalone">
        <div className="registration-distribution__head">
          <span>注册进度分布</span>
          <span>共 {stats.total} 个账号</span>
        </div>
        {stats.total > 0 ? (
          <>
            <div
              className="distribution-bar"
              role="img"
              aria-label={`注册状态分布：${distributionLabel}`}
            >
              {distribution.map((group) =>
                group.count > 0 ? (
                  <span
                    key={group.key}
                    className={`distribution-bar__segment distribution-bar__segment--${group.tone}`}
                    style={{ width: `${group.percentage}%` }}
                    title={`${group.label} ${group.count} 个`}
                  />
                ) : null,
              )}
            </div>
            <div className="distribution-legend">
              {distribution.map((group) => (
                <span className="distribution-legend__item" key={group.key}>
                  <span
                    className={`distribution-legend__dot distribution-legend__dot--${group.tone}`}
                    aria-hidden="true"
                  />
                  <span>{group.label}</span>
                  <strong>{group.count}</strong>
                  <span className="distribution-legend__pct">
                    {pct(group.count, stats.total)}
                  </span>
                </span>
              ))}
            </div>

            <div className="success-criteria" aria-label="注册成功统计口径">
              <span className="success-criteria__label">
                注册成功口径
                <span className="success-criteria__hint">默认勾选</span>
              </span>
              <div className="success-criteria__items">
                {stats.success_statuses.map((status) => (
                  <span className="success-criteria__item" key={status}>
                    <span className="success-criteria__check" aria-hidden="true">
                      <Check size={8} strokeWidth={3} />
                    </span>
                    {status}
                    <strong>{stats.success_status_counts[status] ?? 0}</strong>
                  </span>
                ))}
              </div>
              <span className="success-criteria__note">
                单独完成注册不计入注册成功
              </span>
            </div>
            <p className="available-criteria-note">
              可用账号口径：前期准备为「已准备好可以注册」且当前进度为「未开始」；其中{" "}
              {stats.available_no_website} 个尚未配置官网。
            </p>
          </>
        ) : (
          <p className="distribution-empty">当前筛选条件下暂无注册数据</p>
        )}
      </div>
    </section>
  );
}

interface MaterialStatusOverviewProps {
  stats: MaterialStats | null;
  loading: boolean;
  selectedStatuses: string[];
  onToggleStatus: (status: string) => void;
}

const STATUS_CARDS = [
  {
    key: "submitted",
    label: "已提审",
    tone: "info",
    icon: Send,
    detail: "等待审核结果",
  },
  {
    key: "approved",
    label: "过审",
    tone: "success",
    icon: BadgeCheck,
    detail: "已通过审核",
  },
  {
    key: "delisted",
    label: "下架",
    tone: "dark",
    icon: PackageMinus,
    detail: "当前已下架",
  },
  {
    key: "rejected",
    label: "被拒",
    tone: "danger",
    icon: ShieldX,
    detail: "审核未通过",
  },
] as const;

export function MaterialStatusOverview({
  stats,
  loading,
  selectedStatuses,
  onToggleStatus,
}: MaterialStatusOverviewProps) {
  if (loading || !stats) {
    return <OverviewSkeleton count={4} card />;
  }

  return (
    <section className="status-overview" aria-label="研发原料审核状态统计">
      <div className="status-overview__head">
        <div>
          <span className="section-kicker">
            <span className="live-dot" aria-hidden="true" />
            审核状态总览
          </span>
          <p className="status-overview__sub">
            统计口径：应用名称与关联开发者账号均已填写的研发原料
          </p>
        </div>
        <span className="status-overview__total">
          有效数据 <strong>{stats.eligible_total}</strong> 条
        </span>
      </div>

      <div className="status-grid">
        {STATUS_CARDS.map((card) => {
          const value = stats[card.key];
          const active = selectedStatuses.includes(card.label);
          const Icon = card.icon;
          return (
            <button
              type="button"
              key={card.key}
              className={`status-card status-card--${card.tone}${
                active ? " is-active" : ""
              }`}
              onClick={() => onToggleStatus(card.label)}
              aria-pressed={active}
              title={
                active
                  ? "再次点击取消该状态筛选"
                  : `筛选「${card.label}」状态的原料`
              }
            >
              <span className="status-card__top">
                <span className="status-card__icon">
                  <Icon size={18} strokeWidth={1.7} />
                </span>
                <span className="status-card__ratio">
                  {pct(value, stats.eligible_total)}
                </span>
              </span>
              <span className="status-card__value">
                {value}
                <small>个</small>
              </span>
              <span className="status-card__label">{card.label}</span>
              <span className="status-card__foot">
                <span>{card.detail}</span>
                <span className="status-card__bar" aria-hidden="true">
                  <span style={{ width: `${Math.min(100, (value / Math.max(stats.eligible_total, 1)) * 100)}%` }} />
                </span>
              </span>
            </button>
          );
        })}
      </div>

      {stats.missing_app_total > 0 ? (
        <div className="data-note" role="note">
          <Info size={15} strokeWidth={1.7} />
          <span>
            另有 <strong>{stats.missing_app_total}</strong>{" "}
            条已关联账号的原料缺少应用名称
            {stats.rejected_missing_app > 0
              ? `（其中 ${stats.rejected_missing_app} 条为被拒）`
              : ""}
            ，未计入有效数据统计。
          </span>
        </div>
      ) : null}
    </section>
  );
}

export function QueryErrorPanel({
  message,
  onRetry,
}: {
  message: string;
  onRetry: () => void;
}) {
  return (
    <div className="error-panel" role="alert">
      <span className="error-panel__icon">
        <CircleAlert size={20} strokeWidth={1.8} />
      </span>
      <div>
        <strong>数据加载失败</strong>
        <p>{message}</p>
      </div>
      <button type="button" className="ghost-button" onClick={onRetry}>
        重新加载
      </button>
    </div>
  );
}

function OverviewSkeleton({
  count,
  card = false,
}: {
  count: number;
  card?: boolean;
}) {
  return (
    <div className={card ? "status-grid" : "overview-grid"}>
      {Array.from({ length: count }).map((_, index) => (
        <div
          className={card ? "status-card skeleton-card" : "overview-stat"}
          key={index}
        >
          <Skeleton width="36%" height="11px" />
          <Skeleton width="46%" height="36px" />
          <Skeleton width="62%" height="11px" />
        </div>
      ))}
    </div>
  );
}
