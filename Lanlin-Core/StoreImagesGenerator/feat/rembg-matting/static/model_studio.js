const $ = (s) => document.querySelector(s);
const apiEnabled = $(".ms-main").dataset.apiEnabled === "true";
const polishEnabled = $(".ms-main").dataset.polishEnabled === "true";
let pickedFiles = [];

// ---------- AI 润色：主题片段 / 基底模板 ----------
async function polishText(mode, text, instruction) {
  const r = await fetch("/api/model/polish", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mode, text, instruction: instruction || "" }),
  });
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || "润色失败");
  return j.result;
}

function setStatus(el, msg, kind) {
  el.textContent = msg || "";
  el.className = "ms-inline-status" + (kind ? ` ms-${kind}` : "");
}

if ($("#ms-theme-polish")) {
  $("#ms-theme-polish").addEventListener("click", async () => {
    const ta = $("#ms-theme");
    const text = ta.value.trim();
    if (!text) { alert("请先填写主题再润色"); return; }
    const btn = $("#ms-theme-polish");
    const status = $("#ms-theme-status");
    btn.disabled = true;
    setStatus(status, "润色中…");
    try {
      ta.value = await polishText("theme", text);
      setStatus(status, "已润色 ✅", "ok");
    } catch (e) {
      setStatus(status, "❌ " + e.message, "err");
    } finally {
      btn.disabled = false;
    }
  });
}

// 默认基底模板：加载、保存、润色
async function loadBasePrompt() {
  const ta = $("#ms-base-prompt");
  if (!ta) return;
  try {
    const j = await (await fetch("/api/model/base_prompt")).json();
    ta.value = j.base || "";
  } catch (e) {
    ta.placeholder = "加载失败";
  }
}

if ($("#ms-base-save")) {
  $("#ms-base-save").addEventListener("click", async () => {
    const status = $("#ms-base-status");
    const base = $("#ms-base-prompt").value.trim();
    if (!base) { alert("基底模板不能为空"); return; }
    setStatus(status, "保存中…");
    const r = await fetch("/api/model/base_prompt", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ base }),
    });
    const j = await r.json();
    if (!r.ok) { setStatus(status, "❌ " + (j.error || "保存失败"), "err"); return; }
    setStatus(status, "已保存 ✅", "ok");
  });
}

if ($("#ms-base-polish")) {
  $("#ms-base-polish").addEventListener("click", async () => {
    const ta = $("#ms-base-prompt");
    const status = $("#ms-base-status");
    const instruction = ($("#ms-base-instruction") ? $("#ms-base-instruction").value : "").trim();
    const text = ta.value.trim();
    if (!text) { alert("基底模板为空，无法润色"); return; }
    const btn = $("#ms-base-polish");
    btn.disabled = true;
    setStatus(status, (instruction ? "按要求改写中…" : "优化措辞中…") + "（完成后请记得保存）");
    try {
      ta.value = await polishText("base", text, instruction);
      setStatus(status, "已改写，请检查后点「保存模板」", "ok");
    } catch (e) {
      setStatus(status, "❌ " + e.message, "err");
    } finally {
      btn.disabled = false;
    }
  });
}

$("#ms-files").addEventListener("change", (e) => {
  pickedFiles = Array.from(e.target.files);
  const box = $("#ms-thumbs");
  box.innerHTML = "";
  pickedFiles.forEach((f) => {
    const img = document.createElement("img");
    img.src = URL.createObjectURL(f);
    box.appendChild(img);
  });
});

$("#ms-save").addEventListener("click", async () => {
  const theme = $("#ms-theme").value.trim();
  if (!theme) { alert("请填写主题"); return; }
  if (pickedFiles.length === 0) { alert("请至少上传 1 张参考图"); return; }
  const fd = new FormData();
  fd.append("name", $("#ms-name").value.trim());
  fd.append("theme", theme);
  pickedFiles.forEach((f) => fd.append("refs", f));
  const r = await fetch("/api/model/upload", { method: "POST", body: fd });
  const j = await r.json();
  if (!r.ok) { alert(j.error || "保存失败"); return; }
  $("#ms-name").value = ""; $("#ms-theme").value = "";
  $("#ms-files").value = ""; $("#ms-thumbs").innerHTML = ""; pickedFiles = [];
  await loadProjects();
});

let currentGalleryPid = null;

async function loadProjects() {
  const j = await (await fetch("/api/model/projects")).json();
  const list = $("#ms-project-list");
  list.innerHTML = "";
  j.projects.forEach((p) => {
    const card = document.createElement("div");
    card.className = "ms-project-card";
    const n = p.result_count || 0;
    card.innerHTML = `
      <input type="checkbox" class="ms-pick" value="${p.id}">
      <div class="meta"><b>${p.name}</b><br><small>${p.theme}</small>
        <br><small>${p.refs.length} 张参考图${n ? ` · ${n} 张结果` : ""}</small></div>
      <button data-view="${p.id}" ${n ? "" : "disabled"}>查看结果</button>
      <button data-zip="${p.id}">下载 ZIP</button>
      <button data-del="${p.id}">删除</button>`;
    list.appendChild(card);
  });
  list.querySelectorAll("[data-del]").forEach((b) =>
    b.addEventListener("click", async () => {
      if (!confirm("删除该项目及其结果？")) return;
      await fetch(`/api/model/project/${b.dataset.del}/delete`, { method: "POST" });
      if (currentGalleryPid === b.dataset.del) { currentGalleryPid = null; await loadGallery(null); }
      await loadProjects();
    }));
  list.querySelectorAll("[data-zip]").forEach((b) =>
    b.addEventListener("click", () => {
      window.location = `/api/model/download_zip?project_id=${b.dataset.zip}`;
    }));
  list.querySelectorAll("[data-view]").forEach((b) =>
    b.addEventListener("click", () => loadGallery(b.dataset.view)));
  $("#ms-generate").disabled = !apiEnabled;

  // 首次加载时自动回填最近一个有结果的项目，避免刷新后结果区空白
  if (currentGalleryPid === null) {
    const withResults = j.projects.find((p) => (p.result_count || 0) > 0);
    await loadGallery(withResults ? withResults.id : null);
  }
}

// 进行中任务记到 localStorage，刷新/返回页面后可恢复进度条（仅服务进程未重启时有效）
const ACTIVE_JOB_KEY = "ms_active_job";
function saveActiveJob(jobId, firstPid) {
  try { localStorage.setItem(ACTIVE_JOB_KEY, JSON.stringify({ jobId, firstPid })); } catch (e) {}
}
function clearActiveJob() {
  try { localStorage.removeItem(ACTIVE_JOB_KEY); } catch (e) {}
}

$("#ms-generate").addEventListener("click", async () => {
  const ids = Array.from(document.querySelectorAll(".ms-pick:checked")).map((c) => c.value);
  if (ids.length === 0) { alert("请勾选至少一个项目"); return; }
  const backendEl = $("#ms-backend");
  const modelBackend = backendEl ? backendEl.value : undefined;
  const r = await fetch("/api/model/generate", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ project_ids: ids, model_backend: modelBackend }),
  });
  const j = await r.json();
  if (!r.ok) { alert(j.error || "生成失败"); return; }
  saveActiveJob(j.job_id, ids[0]);
  pollJob(j.job_id, ids[0]);
});

async function pollJob(jobId, firstPid) {
  const box = $("#ms-progress");
  box.hidden = false;
  box.classList.remove("ms-failed", "ms-partial");
  const tick = async () => {
    const resp = await fetch(`/api/model/job/${jobId}`);
    if (resp.status === 404) {
      // 任务在服务端已不存在（多为进程重启）：停止恢复，提示去画廊查看
      clearActiveJob();
      box.classList.add("ms-partial");
      box.textContent = "⚠️ 之前的生成任务已结束或服务已重启，请在下方画廊查看结果";
      if (firstPid) await loadGallery(firstPid);
      return;
    }
    const job = await resp.json();
    box.textContent = `进度：${job.done_images}/${job.total_images} 张` +
      (job.current_project ? `（当前：${job.current_project.name}）` : "");
    if (job.status === "done" || job.status === "error") {
      clearActiveJob();
      if (job.status === "error") {
        // 整批未产出任何图片
        box.classList.add("ms-failed");
        box.textContent = `❌ 生成失败：${job.error || "未产出任何图片"}`;
      } else if (job.fail_images > 0) {
        // 部分成功
        box.classList.add("ms-partial");
        box.textContent =
          `⚠️ 部分失败：成功 ${job.ok_images} 张，失败 ${job.fail_images} 张` +
          (job.error ? `（原因：${job.error}）` : "");
      } else {
        box.textContent += " ✅ 完成";
      }
      await loadGallery(firstPid);
      await loadProjects();
      return;
    }
    setTimeout(tick, 5000);
  };
  tick();
}

function resumeActiveJob() {
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(ACTIVE_JOB_KEY) || "null"); } catch (e) {}
  if (saved && saved.jobId) pollJob(saved.jobId, saved.firstPid);
}

async function loadGallery(pid) {
  const grid = $("#ms-gallery-grid");
  const label = $("#ms-gallery-label");
  const empty = $("#ms-gallery-empty");
  currentGalleryPid = pid;
  grid.innerHTML = "";
  if (!pid) {
    label.textContent = "";
    empty.hidden = false;
    return;
  }
  const j = await (await fetch(`/api/model/gallery?project_id=${pid}`)).json();
  const proj = Array.from(document.querySelectorAll(".ms-pick"))
    .find((c) => c.value === pid);
  const name = proj ? proj.closest(".ms-project-card").querySelector("b").textContent : pid;
  label.textContent = `：${name}（${j.items.length} 张）`;
  empty.hidden = j.items.length > 0;
  j.items.forEach((it) => {
    const img = document.createElement("img");
    img.src = `/model_outputs/${it.rel_path}`;
    img.addEventListener("click", () => {
      $("#ms-lightbox-img").src = img.src;
      $("#ms-lightbox").hidden = false;
    });
    grid.appendChild(img);
  });
}

$("#ms-lightbox").addEventListener("click", () => { $("#ms-lightbox").hidden = true; });

loadProjects();
loadBasePrompt();
resumeActiveJob();
