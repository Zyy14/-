import { Moon, Sun } from "lucide-react";
import { useTheme } from "../hooks/useTheme";

interface ThemeToggleProps {
  compact?: boolean;
}

export function ThemeToggle({ compact = false }: ThemeToggleProps) {
  const { theme, toggleTheme } = useTheme();
  const isDark = theme === "dark";
  const label = isDark ? "切换到亮色主题" : "切换到暗色主题";

  if (compact) {
    return (
      <button
        type="button"
        className="icon-button theme-toggle-compact"
        onClick={toggleTheme}
        aria-label={label}
        title={label}
      >
        {isDark ? <Sun size={17} strokeWidth={1.8} /> : <Moon size={17} strokeWidth={1.8} />}
      </button>
    );
  }

  return (
    <button
      type="button"
      className="theme-toggle"
      onClick={toggleTheme}
      aria-label={label}
      title={label}
    >
      <span className="theme-toggle__icon">
        {isDark ? <Moon size={15} strokeWidth={1.8} /> : <Sun size={15} strokeWidth={1.8} />}
      </span>
      <span className="theme-toggle__copy">
        <span>界面主题</span>
        <strong>{isDark ? "暗色" : "亮色"}</strong>
      </span>
      <span className={`theme-toggle__track${isDark ? " is-dark" : ""}`} aria-hidden="true">
        <span className="theme-toggle__thumb" />
      </span>
    </button>
  );
}
