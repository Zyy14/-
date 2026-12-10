const GROUP_ORDER = [
  "gemini_image",
  "openai_image_1k",
  "openai_image_hd",
  "gemini_text",
  "openai_text",
];

const SOURCE_LABEL = { page: "页面", env: ".env", unknown: "未知" };

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

function setStatus(kind, text) {
  const box = document.getElementById("status");
  box.replaceChildren();
  if (!text) return;
  box.appendChild(el("div", "banner " + kind, text));
}

function showWarnings(warnings) {
  if (!warnings || !warnings.length) return;
  setStatus("warn", warnings.join(" "));
}

async function readError(response) {
  try {
    const data = await response.json();
    return data.error || "保存失败";
  } catch (_err) {
    return "保存失败";
  }
}

function keyPlaceholder(row, source) {
  if (!row.configured) return "API Key";
  if (source === "page") {
    return row.key_hint
      ? "已配置，末四位 " + row.key_hint + "，留空表示不修改"
      : "已配置，留空表示不修改";
  }
  return row.key_hint
    ? "来自 .env，末四位 " + row.key_hint + "。要修改请粘贴完整 Key"
    : "来自 .env。要修改请粘贴完整 Key";
}

function addRow(list, row, source) {
  const line = el("div", "cred-row row");
  line.dataset.keep = source === "page" && row.configured ? "1" : "0";
  const baseLabel = el("label", "field", "Base URL");
  const base = el("input");
  base.type = "text";
  base.className = "base-input";
  base.value = row.api_base || "";
  base.placeholder = "https://relay.example.com";
  baseLabel.appendChild(base);
  const keyLabel = el("label", "field", "API Key");
  const key = el("input");
  key.type = "text";
  key.className = "key-input";
  key.placeholder = keyPlaceholder(row, source);
  key.autocomplete = "off";
  keyLabel.appendChild(key);
  const clear = el("button", "danger", "清除");
  clear.type = "button";
  clear.addEventListener("click", () => line.remove());
  line.append(baseLabel, keyLabel, clear);
  list.appendChild(line);
}

function collectRows(list) {
  return [...list.querySelectorAll(".cred-row")].map((line) => ({
    api_key: line.querySelector(".key-input").value.trim(),
    api_base: line.querySelector(".base-input").value.trim(),
    keep: line.dataset.keep === "1",
  }));
}

function renderGroup(state, groupId) {
  const group = state.groups[groupId];
  const card = el("section", "card");
  const head = el("div", "head");
  head.appendChild(el("h2", "", group.label));
  head.appendChild(el("span", "badge", "凭据来源：" + (SOURCE_LABEL[group.source] || group.source)));
  card.appendChild(head);
  const hint = group.source === "env"
    ? "这一组仍使用 .env。保存后只保留粘贴了完整 Key 的行，没粘贴的备用位不会再回退到 .env。"
    : "留空的 Key 会保留原值。点「清除」删掉某一对。";
  card.appendChild(el("p", "hint", hint));

  let modelInput = null;
  if (group.model) {
    const label = el("label", "field", "模型名（来源：" + (SOURCE_LABEL[group.model.source] || group.model.source) + "）");
    modelInput = el("input");
    modelInput.type = "text";
    modelInput.value = group.model.value || "";
    modelInput.placeholder = "留空再保存，则回到 .env 或默认值";
    label.appendChild(modelInput);
    card.appendChild(label);
  }

  const list = el("div", "cred-list");
  (group.credentials || []).forEach((row) => addRow(list, row, group.source));
  if (!(group.credentials || []).length) addRow(list, {}, group.source);
  card.appendChild(list);

  const actions = el("div", "actions");
  const add = el("button", "ghost", "添加一对");
  add.type = "button";
  const save = el("button", "", "保存这一组");
  save.type = "button";
  const reset = el("button", "ghost", "恢复为 .env");
  reset.type = "button";

  function refreshAdd() {
    add.disabled = list.querySelectorAll(".cred-row").length >= group.max_slots;
  }
  refreshAdd();
  add.addEventListener("click", () => {
    if (list.querySelectorAll(".cred-row").length >= group.max_slots) return;
    addRow(list, {}, "page");
    refreshAdd();
  });
  list.addEventListener("click", refreshAdd);

  save.addEventListener("click", async () => {
    const payload = { credentials: collectRows(list) };
    if (modelInput) payload.model = modelInput.value;
    setStatus("", "");
    const response = await fetch("/api/relay-settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ groups: { [groupId]: payload } }),
    });
    if (!response.ok) {
      setStatus("err", await readError(response));
      return;
    }
    const data = await response.json();
    render(data);
    if (data.warnings && data.warnings.length) setStatus("warn", data.warnings.join(" "));
    else setStatus("ok", group.label + " 已保存");
  });
  reset.addEventListener("click", async () => {
    setStatus("", "");
    const response = await fetch("/api/relay-settings/reset", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ group: groupId }),
    });
    if (!response.ok) {
      setStatus("err", await readError(response));
      return;
    }
    render(await response.json());
    setStatus("ok", group.label + " 已恢复为 .env");
  });

  actions.append(add, save, reset);
  card.appendChild(actions);
  return card;
}

function renderShared(state) {
  const shared = state.openai_image_model;
  const card = el("section", "card");
  const head = el("div", "head");
  head.appendChild(el("h2", "", "OpenAI 生图模型名（1K 与 HD 共用）"));
  head.appendChild(el("span", "badge", "来源：" + (SOURCE_LABEL[shared.source] || shared.source)));
  card.appendChild(head);
  card.appendChild(el("p", "hint", "清空再保存会回到 .env 或默认模型名。恢复 1K 或 HD 凭据不会改这里。"));
  const label = el("label", "field", "模型名");
  const input = el("input");
  input.type = "text";
  input.value = shared.value || "";
  label.appendChild(input);
  card.appendChild(label);
  const actions = el("div", "actions");
  const save = el("button", "", "保存模型名");
  save.type = "button";
  const reset = el("button", "ghost", "恢复为 .env");
  reset.type = "button";
  save.addEventListener("click", async () => {
    setStatus("", "");
    const response = await fetch("/api/relay-settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ openai_image_model: input.value }),
    });
    if (!response.ok) {
      setStatus("err", await readError(response));
      return;
    }
    const data = await response.json();
    render(data);
    if (data.warnings && data.warnings.length) setStatus("warn", data.warnings.join(" "));
    else setStatus("ok", "OpenAI 生图模型名已保存");
  });
  reset.addEventListener("click", async () => {
    setStatus("", "");
    const response = await fetch("/api/relay-settings/reset", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ group: "openai_image_model" }),
    });
    if (!response.ok) {
      setStatus("err", await readError(response));
      return;
    }
    render(await response.json());
    setStatus("ok", "OpenAI 生图模型名已恢复为 .env");
  });
  actions.append(save, reset);
  card.appendChild(actions);
  return card;
}

function render(state) {
  const root = document.getElementById("groups");
  root.replaceChildren();
  GROUP_ORDER.forEach((groupId) => {
    root.appendChild(renderGroup(state, groupId));
    if (groupId === "openai_image_hd") root.appendChild(renderShared(state));
  });
}

async function load() {
  const response = await fetch("/api/relay-settings");
  if (!response.ok) {
    setStatus("err", await readError(response));
    return;
  }
  const data = await response.json();
  render(data);
  showWarnings(data.warnings);
}

load();
