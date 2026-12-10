import {
  Database,
  FlaskConical,
  Globe2,
  PackageSearch,
  PanelLeftClose,
  PanelLeftOpen,
  UserRoundCheck,
} from "lucide-react";
import { NavLink } from "react-router-dom";
import { useOverview } from "../hooks/useOverview";
import { formatSyncTime } from "../lib/format";
import { BrandMark } from "./BrandMark";
import { ThemeToggle } from "./ThemeToggle";

interface SidebarProps {
  mobileOpen: boolean;
  collapsed: boolean;
  onClose: () => void;
  onToggleCollapse: () => void;
}

const NAV_ITEMS = [
  {
    to: "/registration",
    label: "注册状态",
    english: "Registration",
    icon: UserRoundCheck,
    module: "registration" as const,
    index: "01",
    meta: null,
  },
  {
    to: "/materials",
    label: "研发原料",
    english: "Materials",
    icon: FlaskConical,
    module: "materials" as const,
    index: "02",
    meta: null,
  },
  {
    to: "/portal",
    label: "官网 · 白包",
    english: "Website & White",
    icon: Globe2,
    module: null,
    index: "03",
    meta: "IFRAME",
  },
  {
    to: "/materials-query",
    label: "料子查询",
    english: "Materials Query",
    icon: PackageSearch,
    module: null,
    index: "04",
    meta: "IFRAME",
  },
];

export function Sidebar({
  mobileOpen,
  collapsed,
  onClose,
  onToggleCollapse,
}: SidebarProps) {
  const { data } = useOverview();
  const moduleMap = new Map(
    data?.modules.map((module) => [module.module, module]) ?? [],
  );
  const latestSync = data?.modules
    .map((module) => module.last_synced_at)
    .filter(Boolean)
    .sort()
    .at(-1);

  return (
    <>
      <button
        type="button"
        className={`sidebar-scrim${mobileOpen ? " is-visible" : ""}`}
        aria-label="关闭导航"
        tabIndex={mobileOpen ? 0 : -1}
        onClick={onClose}
      />
      <aside className={`sidebar${mobileOpen ? " is-open" : ""}`}>
        <div className="sidebar__top">
          <div className="brand">
            <span className="brand__mark">
              <BrandMark />
            </span>
            <span className="brand__copy">
              <strong>ATLAS</strong>
              <span>运营数据台</span>
            </span>
          </div>
          <button
            type="button"
            className="icon-button sidebar__close"
            onClick={onClose}
            aria-label="关闭导航"
          >
            <PanelLeftClose size={18} strokeWidth={1.7} />
          </button>
          <button
            type="button"
            className="icon-button sidebar__collapse"
            onClick={onToggleCollapse}
            aria-label={collapsed ? "展开模块列表" : "收起模块列表"}
            aria-expanded={!collapsed}
            title={collapsed ? "展开模块列表" : "收起模块列表"}
          >
            {collapsed ? (
              <PanelLeftOpen size={17} strokeWidth={1.7} />
            ) : (
              <PanelLeftClose size={17} strokeWidth={1.7} />
            )}
          </button>
        </div>

        <div className="sidebar__section-label">
          <span>Workspace</span>
          <span className="sidebar__section-rule" />
        </div>

        <nav className="nav" aria-label="功能模块">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const module = item.module ? moduleMap.get(item.module) : undefined;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                title={item.label}
                aria-label={item.label}
                className={({ isActive }) =>
                  `nav-item${isActive ? " is-active" : ""}`
                }
                onClick={onClose}
              >
                <span className="nav-item__icon">
                  <Icon size={18} strokeWidth={1.7} />
                </span>
                <span className="nav-item__copy">
                  <span className="nav-item__title">{item.label}</span>
                  <span className="nav-item__english">{item.english}</span>
                </span>
                <span className="nav-item__meta">
                  {module
                    ? module.visible_record_count ?? module.record_count
                    : item.meta ?? "—"}
                </span>
                <span className="nav-item__index">{item.index}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="sidebar__footer">
          <div className="sidebar__theme-full">
            <ThemeToggle />
          </div>
          <div className="sidebar__theme-compact">
            <ThemeToggle compact />
          </div>
          <div className="source-status" title="飞书多维表格已连接">
            <span className="source-status__icon">
              <Database size={16} strokeWidth={1.6} />
            </span>
            <div className="source-status__copy">
              <span className="source-status__label">飞书多维表格</span>
              <span className="source-status__detail">
                <span className="live-dot" aria-hidden="true" />
                数据源已连接
              </span>
            </div>
          </div>
          <div className="sidebar__sync">
            <span>最近同步</span>
            <span>{formatSyncTime(latestSync)}</span>
          </div>
          <div className="sidebar__fineprint">
            <span>Atlas Console</span>
            <span>v1.0</span>
          </div>
        </div>
      </aside>
    </>
  );
}
