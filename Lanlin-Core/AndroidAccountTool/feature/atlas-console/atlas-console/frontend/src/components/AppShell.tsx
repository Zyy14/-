import { Menu } from "lucide-react";
import { useEffect, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { BrandMark } from "./BrandMark";
import { Sidebar } from "./Sidebar";
import { ThemeToggle } from "./ThemeToggle";

const SIDEBAR_STORAGE_KEY = "atlas-sidebar-collapsed";

function readSidebarCollapsed(): boolean {
  try {
    return window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

export function AppShell() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(readSidebarCollapsed);
  const location = useLocation();
  const isPortal = ["/portal", "/materials-query"].includes(location.pathname);

  useEffect(() => {
    try {
      window.localStorage.setItem(
        SIDEBAR_STORAGE_KEY,
        String(sidebarCollapsed),
      );
    } catch {
      // Persisting the rail preference is a progressive enhancement.
    }
  }, [sidebarCollapsed]);

  useEffect(() => {
    setMobileOpen(false);
    window.scrollTo({ top: 0, behavior: "instant" });
  }, [location.pathname]);

  useEffect(() => {
    if (!mobileOpen) return;
    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMobileOpen(false);
    };
    document.addEventListener("keydown", handleEscape);
    return () => document.removeEventListener("keydown", handleEscape);
  }, [mobileOpen]);

  return (
    <div
      className={`app-shell${sidebarCollapsed ? " is-sidebar-collapsed" : ""}`}
    >
      <a className="skip-link" href="#main-content">
        跳到主要内容
      </a>
      <Sidebar
        mobileOpen={mobileOpen}
        collapsed={sidebarCollapsed}
        onClose={() => setMobileOpen(false)}
        onToggleCollapse={() => setSidebarCollapsed((value) => !value)}
      />
      <header className="mobile-header">
        <div className="mobile-header__brand">
          <BrandMark />
          <span>ATLAS</span>
        </div>
        <div className="mobile-header__actions">
          <ThemeToggle compact />
          <button
            type="button"
            className="icon-button"
            aria-label="打开导航"
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen(true)}
          >
            <Menu size={20} />
          </button>
        </div>
      </header>
      <main
        className={`main${isPortal ? " main--portal" : ""}`}
        id="main-content"
      >
        <div
          className={`main__inner${isPortal ? " main__inner--portal" : ""}`}
        >
          <Outlet />
        </div>
      </main>
    </div>
  );
}
