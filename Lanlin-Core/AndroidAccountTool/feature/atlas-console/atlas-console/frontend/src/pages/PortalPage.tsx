import {
  ArrowUpRight,
  Check,
  Globe2,
  Loader2,
  Maximize2,
  Minimize2,
  RefreshCw,
  Save,
} from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { toast } from "sonner";
import { api } from "../lib/api";
import { formatSyncTime } from "../lib/format";
import type { PortalSettings } from "../types";

interface PortalPageProps {
  portalId: string;
  title: string;
  description: string;
  defaultUrl: string;
}

export function PortalPage({
  portalId,
  title,
  description,
  defaultUrl,
}: PortalPageProps) {
  const [settings, setSettings] = useState<PortalSettings | null>(null);
  const [address, setAddress] = useState(defaultUrl);
  const [savedUrl, setSavedUrl] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [isFrameLoading, setIsFrameLoading] = useState(true);
  const [isFrameSlow, setIsFrameSlow] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const frameShellRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    setIsLoading(true);
    setSettings(null);
    setSavedUrl("");
    setAddress(defaultUrl);
    setError(null);
    api
      .getPortalSettings(portalId, controller.signal)
      .then((response) => {
        setSettings(response);
        setAddress(response.base_url);
        setSavedUrl(response.base_url);
      })
      .catch((reason: Error) => {
        if (reason.name === "AbortError") return;
        setAddress(defaultUrl);
        setSavedUrl(defaultUrl);
        setError(reason.message);
        toast.error(`${title}地址加载失败`, {
          description: "已使用默认地址，保存后会持久化。",
        });
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });
    return () => controller.abort();
  }, [defaultUrl, portalId, title]);

  useEffect(() => {
    if (!savedUrl) return;
    setIsFrameLoading(true);
    setIsFrameSlow(false);
  }, [savedUrl, reloadKey]);

  useEffect(() => {
    if (!savedUrl || !isFrameLoading) return;
    const timer = window.setTimeout(() => {
      setIsFrameLoading(false);
      setIsFrameSlow(true);
    }, 8000);
    return () => window.clearTimeout(timer);
  }, [savedUrl, reloadKey, isFrameLoading]);

  useEffect(() => {
    const handleFullscreen = () =>
      setIsFullscreen(Boolean(document.fullscreenElement));
    document.addEventListener("fullscreenchange", handleFullscreen);
    return () =>
      document.removeEventListener("fullscreenchange", handleFullscreen);
  }, []);

  const isDirty = address.trim() !== savedUrl;
  const canSave = Boolean(address.trim()) && isDirty && !isSaving && !isLoading;

  const saveAddress = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canSave) return;
    setIsSaving(true);
    setError(null);
    try {
      const response = await api.savePortalSettings(portalId, address.trim());
      setSettings(response);
      setAddress(response.base_url);
      setSavedUrl(response.base_url);
      setReloadKey((value) => value + 1);
      toast.success(`${title}地址已保存`, {
        description: response.base_url,
      });
    } catch (reason) {
      const message = (reason as Error).message;
      setError(message);
      toast.error("地址保存失败", { description: message });
    } finally {
      setIsSaving(false);
    }
  };

  const refreshFrame = () => {
    setReloadKey((value) => value + 1);
    setIsFrameLoading(true);
    setIsFrameSlow(false);
  };

  const toggleFullscreen = async () => {
    try {
      if (document.fullscreenElement) {
        await document.exitFullscreen();
      } else {
        await frameShellRef.current?.requestFullscreen();
      }
    } catch {
      toast.error("当前浏览器不支持全屏预览");
    }
  };

  const frameStatus = isFrameSlow
    ? "加载较慢"
    : isFrameLoading
      ? "正在载入"
      : "已载入";

  return (
    <div className="portal-page">
      <header className="portal-head">
        <div className="portal-head__identity">
          <span className="section-kicker">EMBEDDED PORTAL</span>
          <div className="portal-head__title-line">
            <h1>{title}</h1>
            <span className="portal-mode-tag">IFRAME</span>
          </div>
          <p>{description}</p>
        </div>

        <form className="portal-address-form" onSubmit={saveAddress}>
          <label htmlFor={`portal-address-${portalId}`}>服务地址</label>
          <div className={`portal-address-control${error ? " has-error" : ""}`}>
            <Globe2 size={16} strokeWidth={1.7} aria-hidden="true" />
            <input
              id={`portal-address-${portalId}`}
              type="text"
              inputMode="url"
              spellCheck={false}
              autoComplete="off"
              value={address}
              onChange={(event) => {
                setAddress(event.target.value);
                if (error) setError(null);
              }}
              placeholder={defaultUrl.replace(/^https?:\/\//, "")}
              disabled={isSaving || isLoading}
              aria-invalid={Boolean(error)}
              aria-describedby={
                error
                  ? `portal-address-error-${portalId}`
                  : `portal-address-hint-${portalId}`
              }
            />
            <button
              type="submit"
              className="portal-save-button"
              disabled={!canSave}
              aria-label="保存服务地址"
            >
              {isSaving ? (
                <Loader2 size={14} className="spin" />
              ) : isDirty ? (
                <Save size={14} />
              ) : (
                <Check size={14} />
              )}
              <span>{isSaving ? "保存中" : "保存"}</span>
            </button>
          </div>
          <div className="portal-address-meta">
            {error ? (
              <span
                id={`portal-address-error-${portalId}`}
                className="portal-address-error"
              >
                {error}
              </span>
            ) : (
              <span id={`portal-address-hint-${portalId}`}>
                {settings?.saved_at
                  ? `已保存于 ${formatSyncTime(settings.saved_at)}`
                  : "支持 IP:端口或完整 URL"}
              </span>
            )}
          </div>
        </form>

        <div className="portal-actions">
          <span className={`portal-frame-status${isFrameSlow ? " is-warn" : ""}`}>
            <span className="live-dot" />
            {frameStatus}
          </span>
          <a
            className="ghost-button"
            href={savedUrl || undefined}
            target="_blank"
            rel="noreferrer"
            aria-disabled={!savedUrl}
          >
            新窗口打开
            <ArrowUpRight size={14} />
          </a>
          <button
            type="button"
            className="icon-button"
            onClick={refreshFrame}
            aria-label="刷新内嵌页面"
            title="刷新内嵌页面"
            disabled={!savedUrl}
          >
            <RefreshCw size={16} strokeWidth={1.8} />
          </button>
          <button
            type="button"
            className="icon-button"
            onClick={() => void toggleFullscreen()}
            aria-label={isFullscreen ? "退出全屏" : "全屏访问"}
            title={isFullscreen ? "退出全屏" : "全屏访问"}
          >
            {isFullscreen ? (
              <Minimize2 size={16} strokeWidth={1.8} />
            ) : (
              <Maximize2 size={16} strokeWidth={1.8} />
            )}
          </button>
        </div>
      </header>

      <div className="portal-frame-shell" ref={frameShellRef}>
        {isFrameLoading && savedUrl ? (
          <div className="portal-frame-loading">
            <span className="portal-frame-loading__mark">
              <Loader2 size={20} className="spin" />
            </span>
            <span>正在载入内嵌系统</span>
          </div>
        ) : null}
        {savedUrl ? (
          <iframe
            key={`${savedUrl}-${reloadKey}`}
            className="portal-frame"
            src={savedUrl}
            title={`${title}内嵌系统`}
            allow="clipboard-read; clipboard-write; fullscreen"
            onLoad={() => {
              setIsFrameLoading(false);
              setIsFrameSlow(false);
            }}
          />
        ) : (
          <div className="portal-frame-loading">
            <Loader2 size={20} className="spin" />
            <span>正在读取服务地址</span>
          </div>
        )}
        {isFrameSlow && !isFrameLoading ? (
          <div className="portal-frame-offline">
            <span className="portal-frame-offline__icon">
              <Globe2 size={22} strokeWidth={1.5} />
            </span>
            <h3>暂时无法载入{title}</h3>
            <p>请确认服务已启动，且当前网络可以访问下面的地址。</p>
            <code>{savedUrl}</code>
            <div className="portal-frame-offline__actions">
              <button type="button" className="primary-button" onClick={refreshFrame}>
                <RefreshCw size={14} />
                重新加载
              </button>
              <a
                className="ghost-button"
                href={savedUrl || undefined}
                target="_blank"
                rel="noreferrer"
              >
                新窗口打开
                <ArrowUpRight size={14} />
              </a>
            </div>
          </div>
        ) : null}
        {isFullscreen ? (
          <button
            type="button"
            className="portal-exit-fullscreen"
            onClick={() => void toggleFullscreen()}
          >
            <Minimize2 size={15} />
            退出全屏
          </button>
        ) : null}
      </div>
    </div>
  );
}
