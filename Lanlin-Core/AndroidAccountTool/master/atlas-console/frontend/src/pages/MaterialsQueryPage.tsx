import { useEffect, useRef } from "react";
import { useTheme, type Theme } from "../hooks/useTheme";
import { PortalPage } from "./PortalPage";

/**
 * The material lookup portal keeps the dark canvas shown in its reference
 * design. If the application was in light mode, switch to dark on entry and
 * restore the previous theme on exit unless the user manually changes it.
 */
export function MaterialsQueryPage() {
  const { theme, setTheme } = useTheme();
  const entryTheme = useRef<Theme>("dark");
  const previousTheme = useRef<Theme>(theme);
  const forcedDark = useRef(false);
  const manualOverride = useRef(false);
  const lastTheme = useRef<Theme>(theme);

  useEffect(() => {
    const current =
      document.documentElement.dataset.theme === "light" ? "light" : "dark";
    entryTheme.current = current;
    previousTheme.current = current;
    if (current !== "dark") {
      forcedDark.current = true;
      setTheme("dark");
    }
    return () => {
      if (forcedDark.current && !manualOverride.current) {
        setTheme(previousTheme.current);
      }
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (lastTheme.current === theme) return;
    if (forcedDark.current && theme === "light") {
      manualOverride.current = true;
    }
    lastTheme.current = theme;
  }, [theme]);

  return (
    <PortalPage
      portalId="materials-query"
      title="料子查询"
      description="内嵌料子查询系统"
      defaultUrl="http://192.168.11.87:8765"
    />
  );
}
