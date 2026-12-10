const button = document.getElementById("refresh");
const status = document.getElementById("sync-status");
const navigationLinks = document.querySelectorAll(".nav-links a");
const pageLoading = document.getElementById("page-loading");

let navigating = false;

for (const link of navigationLinks) {
  link.addEventListener("click", (event) => {
    if (
      event.defaultPrevented ||
      event.button !== 0 ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey
    ) {
      return;
    }
    const target = new URL(link.href, window.location.href);
    if (target.origin !== window.location.origin) {
      return;
    }
    event.preventDefault();
    if (navigating || target.href === window.location.href) {
      return;
    }
    navigating = true;
    for (const item of navigationLinks) {
      item.removeAttribute("aria-current");
    }
    link.setAttribute("aria-current", "page");
    document.body.classList.add("is-navigating");
    if (pageLoading) {
      pageLoading.hidden = false;
    }
    window.requestAnimationFrame(() => {
      window.requestAnimationFrame(() => window.location.assign(target.href));
    });
  });
}

function cookie(name) {
  const value = document.cookie
    .split("; ")
    .find((item) => item.startsWith(`${name}=`));
  return value ? decodeURIComponent(value.split("=").slice(1).join("=")) : "";
}

if (button && status) {
  button.onclick = async () => {
    button.disabled = true;
    status.hidden = false;
    status.textContent = "正在连接飞书...";
    const response = await fetch("/api/sync/start", {
      method: "POST",
      headers: {"X-CSRF-Token": cookie("dashboard_csrf")},
    });
    const job = await response.json();
    if (!job.job_id) {
      status.textContent = job.message || job.detail || "无法启动刷新";
      button.disabled = false;
      return;
    }
    const poll = async () => {
      const result = await fetch(`/api/sync/status/${job.job_id}`);
      const data = await result.json();
      status.textContent = data.status === "running"
        ? `${data.stage} · 第 ${data.table_index} 张表 · 已读取 ${data.record_count} 条`
        : data.status === "completed"
          ? "同步完成，正在载入新快照"
          : `同步失败：${data.error_summary || "请查看同步记录"}`;
      if (data.status === "running") {
        setTimeout(poll, 800);
      } else {
        button.disabled = false;
        if (data.status === "completed") {
          setTimeout(() => location.reload(), 700);
        }
      }
    };
    poll();
  };
}
