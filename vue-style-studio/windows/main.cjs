'use strict';
const { app, BrowserWindow, Menu, Tray, ipcMain, dialog, shell, screen } = require('electron');
const fs = require('node:fs/promises');
const path = require('node:path');
const { pathToFileURL } = require('node:url');

// Keep existing drafts and window preferences when the public app name changes.
app.setPath('userData', path.join(app.getPath('appData'), 'Vue Style Studio'));
app.setName('vie');

const selfTest = process.argv.includes('--self-test');
if (selfTest) app.disableHardwareAcceleration();
const webRoot = app.isPackaged ? path.join(process.resourcesPath, 'web') : path.resolve(__dirname, '../web');
const entryURL = pathToFileURL(path.join(webRoot, 'index.html')).href;
const icon = path.join(__dirname, 'assets', 'icon.ico');
let win, tray, quitting = false, mini = false, pinned = false, initialized = false;
let normalBounds = { width: 1060, height: 780 }, miniBounds = { width: 360, height: 322 };
let writes = Promise.resolve();
let geometryTimer;
let testStarted = false;
const execute = code => win.webContents.executeJavaScript(code);

function showWindow() {
  if (win.isMinimized()) win.restore();
  win.show(); win.focus();
}

async function editHistory(action) {
  const handled = await execute(`(() => {
    const active = document.activeElement;
    if (active?.id !== 'code' && !['undo', 'redo'].includes(active?.id)) return false;
    window.studio.${action}();
    return true;
  })()`);
  if (!handled) win.webContents[action]();
}

function safeBounds(bounds) {
  const display = screen.getDisplayMatching({ x: bounds.x ?? 0, y: bounds.y ?? 0, width: bounds.width, height: bounds.height }).workArea;
  bounds = { ...bounds, width: Math.min(bounds.width, display.width), height: Math.min(bounds.height, display.height) };
  return {
    ...bounds,
    x: Math.max(display.x, Math.min(bounds.x ?? display.x + 40, display.x + display.width - bounds.width)),
    y: Math.max(display.y, Math.min(bounds.y ?? display.y + 40, display.y + display.height - bounds.height))
  };
}

async function setMini(enabled) {
  enabled = enabled === true;
  if (mini !== enabled) {
    const oldBounds = win.isMaximized() ? win.getNormalBounds() : win.getBounds();
    if (mini) miniBounds = oldBounds; else normalBounds = oldBounds;
    if (win.isMaximized()) win.unmaximize();
    mini = enabled;
    win.setMinimumSize(280, mini ? 220 : 260);
    win.setBounds(safeBounds(mini ? miniBounds : normalBounds));
  }
  await execute(`window.studio.setMini(${mini})`);
  refreshTray();
  saveGeometry();
}

async function setPinned(enabled) {
  pinned = enabled === true;
  win.setAlwaysOnTop(pinned);
  if (initialized) await execute(`window.studio.setPinned(${pinned})`);
  refreshTray();
}

function validBounds(value, minimumHeight) {
  return value && ['width', 'height'].every(key => Number.isFinite(value[key])) && value.width >= 280 && value.height >= minimumHeight &&
    ['x', 'y'].every(key => value[key] === undefined || Number.isFinite(value[key]));
}

async function readGeometry() {
  if (selfTest) return;
  try {
    const saved = JSON.parse(await fs.readFile(path.join(app.getPath('userData'), 'window.json'), 'utf8'));
    if (validBounds(saved.normalBounds, 260)) normalBounds = safeBounds(saved.normalBounds);
    if (validBounds(saved.miniBounds, 220)) miniBounds = safeBounds(saved.miniBounds);
    mini = saved.mini === true;
  } catch (error) { if (error.code !== 'ENOENT') reportError(error); }
}

function recordGeometry() {
  if (!win || win.isDestroyed() || win.isMinimized()) return;
  const bounds = win.isMaximized() ? win.getNormalBounds() : win.getBounds();
  if (mini) miniBounds = bounds; else normalBounds = bounds;
  clearTimeout(geometryTimer); geometryTimer = setTimeout(saveGeometry, 180);
}

function saveGeometry() {
  if (selfTest) return;
  clearTimeout(geometryTimer);
  const value = JSON.stringify({ normalBounds, miniBounds, mini });
  writes = writes.then(async () => {
    const directory = app.getPath('userData');
    await fs.mkdir(directory, { recursive: true });
    const temporary = path.join(directory, 'window.json.tmp');
    await fs.writeFile(temporary, value, 'utf8');
    await fs.rename(temporary, path.join(directory, 'window.json'));
  }).catch(reportError);
}

function refreshTray() {
  if (!tray) return;
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: '显示 vie', click: showWindow },
    { label: '窗口置顶', type: 'checkbox', checked: pinned, click: item => setPinned(item.checked).catch(reportError) },
    { label: '迷你模式', type: 'checkbox', checked: mini, click: () => { showWindow(); setMini(!mini).catch(reportError); } },
    { type: 'separator' },
    { label: '退出', click: () => app.quit() }
  ]));
}

function reportError(error) { console.error(error); }

async function readDraft() {
  if (selfTest) return null;
  try { return JSON.parse(await fs.readFile(path.join(app.getPath('userData'), 'draft.json'), 'utf8')); }
  catch (error) { if (error.code !== 'ENOENT') reportError(error); return null; }
}

function saveDraft(value) {
  if (selfTest) return;
  writes = writes.then(async () => {
    const parsed = JSON.parse(value);
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw Error('Invalid draft');
    const directory = app.getPath('userData');
    const target = path.join(directory, 'draft.json');
    const temporary = path.join(directory, 'draft.json.tmp');
    await fs.mkdir(directory, { recursive: true });
    await fs.writeFile(temporary, JSON.stringify(parsed), 'utf8');
    await fs.rename(temporary, target);
    if (!win.isDestroyed()) await execute('window.studio.saved(true)');
  }).catch(async error => {
    reportError(error);
    if (!win.isDestroyed()) await execute('window.studio.saved(false)').catch(reportError);
  });
}

async function exportHTML(value) {
  if (selfTest) return;
  const result = await dialog.showSaveDialog(win, {
    title: '导出离线 HTML', defaultPath: 'vue-preview.html',
    filters: [{ name: 'HTML', extensions: ['html'] }]
  });
  if (!result.canceled && result.filePath) await fs.writeFile(result.filePath, value, 'utf8');
}

function trustedSender(event) {
  return win && event.sender === win.webContents && event.senderFrame === win.webContents.mainFrame && event.senderFrame.url === entryURL;
}

ipcMain.on('studio:native', (event, message) => {
  if (!trustedSender(event) || !message || typeof message !== 'object') return;
  const { action, value } = message;
  if (action === 'ready' && !initialized) {
    initialized = true;
    (async () => {
      await execute("document.body.classList.add('windows-shell')");
      await execute(`window.studio.restore(${JSON.stringify(await readDraft())})`);
      await setPinned(pinned);
      await setMini(mini);
      if (selfTest && !testStarted) { testStarted = true; await runSelfTest(); }
    })().catch(error => selfTest ? finishTest({ passed: false, error: String(error) }) : reportError(error));
  } else if (initialized && action === 'toggleMini') setMini(!mini).catch(reportError);
  else if (initialized && action === 'togglePin') setPinned(!pinned).catch(reportError);
  else if (initialized && action === 'focusEditor') { win.focus(); win.webContents.focus(); }
  else if (initialized && action === 'windowMinimize') win.minimize();
  else if (initialized && action === 'windowMaximize') { if (win.isMaximized()) win.unmaximize(); else win.maximize(); }
  else if (initialized && action === 'windowClose') win.close();
  else if (initialized && typeof value === 'string' && Buffer.byteLength(value, 'utf8') <= 20 * 1024 * 1024) {
    if (action === 'save') saveDraft(value);
    if (action === 'export') exportHTML(value).catch(reportError);
  }
});

async function finishTest(result) {
  clearTimeout(testTimeout);
  const output = JSON.stringify(result, null, 2);
  console.log(output);
  try { if (process.env.STUDIO_TEST_RESULT) await fs.writeFile(process.env.STUDIO_TEST_RESULT, output, 'utf8'); }
  catch (error) { console.error(error); result.passed = false; }
  app.exit(result.passed ? 0 : 1);
}

async function runSelfTest() {
  const result = await execute('window.studio.selfTest()');
  const check = (name, passed) => result.checks.push({ name, passed: !!passed });
  const waitFor = async predicate => {
    const deadline = Date.now() + 3000;
    do {
      if (await predicate()) return true;
      await new Promise(resolve => setTimeout(resolve, 20));
    } while (Date.now() < deadline);
    return false;
  };
  check('应用名称 vie', app.getName() === 'vie');
  check('保留原草稿和窗口配置目录', app.getPath('userData') === path.join(app.getPath('appData'), 'Vue Style Studio'));
  check('普通窗口没有系统标题栏', win.getContentBounds().height === win.getBounds().height);
  check('Windows 原生窗口控制图标可见', await execute(`document.body.classList.contains('windows-shell') && ['windowMinimize', 'windowMaximize', 'windowClose'].every(id => document.getElementById(id)?.getClientRects().length > 0)`));
  check('原生普通窗口最小尺寸', JSON.stringify(win.getMinimumSize()) === '[280,260]');
  await execute(`window.__nativeMiniProbe = { source: document.getElementById('code').value, frame: document.getElementById('preview'), runtime: document.getElementById('preview').contentWindow, document: document, srcdoc: document.getElementById('preview').srcdoc }; true;`);
  const before = win.getBounds();
  await setMini(true);
  check('原生迷你窗口最小尺寸', JSON.stringify(win.getMinimumSize()) === '[280,220]');
  check('原生迷你模式默认显示编辑区', await execute(`document.body.classList.contains('mini-mode') && getComputedStyle(document.getElementById('editorPane')).display !== 'none'`));
  check('迷你窗口没有系统标题栏', win.getContentBounds().height === win.getBounds().height);
  await execute("document.getElementById('miniPin').click(); true");
  check('置顶图标同步原生窗口开启', await waitFor(async () => pinned && win.isAlwaysOnTop() && await execute("document.getElementById('miniPin').getAttribute('aria-pressed') === 'true'")));
  const miniBefore = win.getBounds();
  await setMini(false);
  check('展开窗口保留置顶状态', pinned && win.isAlwaysOnTop() && await execute("document.getElementById('miniPin').getAttribute('aria-pressed') === 'true'"));
  const after = win.getBounds();
  check('普通窗口尺寸恢复', before.width === after.width && before.height === after.height);
  check('切换保留源码及预览运行时', await execute(`(() => { const p = window.__nativeMiniProbe; return p.source === document.getElementById('code').value && p.frame === document.getElementById('preview') && p.runtime === document.getElementById('preview').contentWindow && p.document === document && p.srcdoc === document.getElementById('preview').srcdoc && !document.body.classList.contains('mini-mode'); })()`));
  await setMini(true);
  check('迷你窗口尺寸恢复', win.getBounds().width === miniBefore.width && win.getBounds().height === miniBefore.height);
  await execute("document.getElementById('miniPin').click(); true");
  check('置顶图标同步原生窗口关闭', await waitFor(async () => !pinned && !win.isAlwaysOnTop() && await execute("document.getElementById('miniPin').getAttribute('aria-pressed') === 'false'")));
  await setMini(false);
  check('原生桥仅在主框架', await execute(`!!window.webkit?.messageHandlers?.native && document.getElementById('preview').sandbox.contains('allow-scripts') && !document.getElementById('preview').sandbox.contains('allow-same-origin')`));
  const clickElement = async id => {
    app.focus({ steal: true }); win.focus(); win.webContents.focus();
    await waitFor(() => execute('document.hasFocus()'));
    const bounds = await execute(`(() => { const r = document.getElementById(${JSON.stringify(id)}).getBoundingClientRect(); return { x: Math.round(r.left + Math.min(r.width / 2, 30)), y: Math.round(r.top + Math.min(r.height / 2, 20)) }; })()`);
    win.webContents.sendInputEvent({ type: 'mouseDown', ...bounds, button: 'left', clickCount: 1 });
    win.webContents.sendInputEvent({ type: 'mouseUp', ...bounds, button: 'left', clickCount: 1 });
    return waitFor(() => execute(`document.hasFocus() && document.activeElement.id === ${JSON.stringify(id)}`));
  };
  const typeCharacter = character => {
    win.webContents.sendInputEvent({ type: 'keyDown', keyCode: character });
    win.webContents.sendInputEvent({ type: 'char', keyCode: character });
    win.webContents.sendInputEvent({ type: 'keyUp', keyCode: character });
  };
  const value = () => execute("document.getElementById('code').value");
  const nativeMenu = id => Menu.getApplicationMenu().getMenuItemById(id).click();
  win.show(); win.focus(); win.webContents.focus();
  await setMini(true);
  const originalSource = await value();
  const originalPreview = await execute("document.getElementById('preview').srcdoc");
  check('迷你窗口真实鼠标点击聚焦编辑器', await clickElement('code'));
  await execute("document.getElementById('code').setSelectionRange(document.getElementById('code').value.length, document.getElementById('code').value.length)");
  typeCharacter('x');
  const firstInput = await waitFor(async () => await value() === originalSource + 'x');
  check('迷你窗口真实键盘输入修改源码', firstInput);
  check('真实输入触发预览重建', await waitFor(() => execute(`document.getElementById('preview').srcdoc !== ${JSON.stringify(originalPreview)} && document.getElementById('renderStatus').textContent === '已更新'`)));
  check('预览重建保留编辑焦点', await execute("document.activeElement.id === 'code'"));
  typeCharacter('y');
  check('预览重建后继续真实输入', await waitFor(async () => await value() === originalSource + 'xy'));
  const beforePinSource = await value();
  await clickElement('miniPin');
  check('真实置顶点击保留编辑焦点', await waitFor(async () => pinned && await execute("document.activeElement.id === 'code'")));
  typeCharacter('z');
  check('置顶后继续真实输入', await waitFor(async () => await value() === beforePinSource + 'z'));
  nativeMenu('editorUndo');
  check('原生编辑菜单撤销实际输入', await waitFor(async () => await value() !== beforePinSource + 'z'));
  nativeMenu('editorRedo');
  check('原生编辑菜单重做实际输入', await waitFor(async () => await value() === beforePinSource + 'z'));
  nativeMenu('editorUndo');
  await waitFor(async () => await value() !== beforePinSource + 'z');
  nativeMenu('editorRedoAlternate');
  check('Ctrl+Y 菜单入口重做实际输入', await waitFor(async () => await value() === beforePinSource + 'z'));
  const otherWindow = new BrowserWindow({ width: 200, height: 150, show: true });
  await otherWindow.loadURL('about:blank');
  otherWindow.focus();
  win.show(); win.focus();
  check('窗口重新激活后真实点击可聚焦', await clickElement('code'));
  await execute("document.getElementById('code').setSelectionRange(document.getElementById('code').value.length, document.getElementById('code').value.length)");
  const activationSource = await value();
  typeCharacter('a');
  check('窗口重新激活后真实输入有效', await waitFor(async () => await value() === activationSource + 'a'));
  otherWindow.destroy();
  await setPinned(false);
  await setMini(false);
  const sourceBeforeWidth = await value();
  await clickElement('width');
  win.webContents.insertText('640');
  check('宽度框接收原生输入', await waitFor(() => execute("document.getElementById('width').value === '640'")));
  nativeMenu('editorUndo');
  check('宽度框原生撤销不修改代码历史', await waitFor(() => execute("document.getElementById('width').value === ''")) && await value() === sourceBeforeWidth);
  // Only reached with --self-test: its ephemeral partition and disabled draft writes
  // keep these real renderer input probes away from the user's saved workspace.
  const seedEditor = async (source, caret = source.length) => {
    await execute(`(() => {
      const editor = document.getElementById('code'); editor.focus();
      editor.setSelectionRange(0, editor.value.length);
      editor.dispatchEvent(new InputEvent('beforeinput', { bubbles: true, cancelable: true, inputType: 'insertFromPaste', data: ${JSON.stringify(source)} }));
      editor.setRangeText(${JSON.stringify(source)}, 0, editor.value.length, 'end');
      editor.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertFromPaste', data: ${JSON.stringify(source)} }));
      editor.setSelectionRange(${caret}, ${caret});
    })()`);
  };
  const caretAt = position => execute(`document.getElementById('code').selectionStart === ${position} && document.getElementById('code').selectionEnd === ${position}`);
  await seedEditor('<div');
  typeCharacter('>');
  check('真实右尖括号自动闭合标签并定位内部', await waitFor(async () => await value() === '<div></div>' && await caretAt(5)));
  nativeMenu('editorUndo');
  check('原生菜单一步撤销自动标签和右尖括号', await waitFor(async () => await value() === '<div' && await caretAt(4)));
  nativeMenu('editorRedo');
  check('原生菜单重做自动标签并恢复光标', await waitFor(async () => await value() === '<div></div>' && await caretAt(5)));
  typeCharacter('Enter');
  check('真实回车展开标签并缩进', await waitFor(async () => await value() === '<div>\n  \n</div>' && await caretAt(8)));
  nativeMenu('editorUndo');
  check('原生菜单一步撤销标签内回车', await waitFor(async () => await value() === '<div></div>' && await caretAt(5)));
  nativeMenu('editorRedo');
  check('原生菜单重做标签内回车', await waitFor(async () => await value() === '<div>\n  \n</div>' && await caretAt(8)));
  const nested = '<div>\n  <span></span>\n</div>';
  await seedEditor(nested, nested.indexOf('</span>'));
  typeCharacter('Enter');
  check('真实回车保留嵌套标签缩进', await waitFor(async () => await value() === '<div>\n  <span>\n    \n  </span>\n</div>' && await caretAt(19)));
  const css = '<style>\n.foo::after { content: "<span';
  await seedEditor(css);
  typeCharacter('>');
  check('真实输入不补全 style 原始 CSS 内容', await waitFor(async () => await value() === css + '>'));
  await seedEditor('<img');
  typeCharacter('>');
  check('真实输入不补全 img 空元素', await waitFor(async () => await value() === '<img>'));
  await seedEditor('<article>');
  check('粘贴完整起始标签不触发自动补全', await value() === '<article>');
  result.passed = result.checks.every(item => item.passed);
  await finishTest(result);
}

const testTimeout = selfTest ? setTimeout(() => finishTest({ passed: false, error: 'Native self-test timed out' }), 60000) : undefined;

if (!selfTest && !app.requestSingleInstanceLock()) app.quit();
else {
  app.on('second-instance', () => { if (win) showWindow(); });
  app.whenReady().then(async () => {
    await readGeometry();
    win = new BrowserWindow({
      ...safeBounds(mini ? miniBounds : normalBounds), minWidth: 280, minHeight: mini ? 220 : 260, title: 'vie', icon,
      show: !selfTest, frame: false, autoHideMenuBar: true, backgroundColor: '#303030',
      webPreferences: {
        preload: path.join(__dirname, 'preload.cjs'), contextIsolation: true,
        sandbox: true, nodeIntegration: false, webviewTag: false, backgroundThrottling: false,
        ...(selfTest ? { partition: 'studio-self-test' } : {})
      }
    });
    Menu.setApplicationMenu(Menu.buildFromTemplate([
      { label: '文件', submenu: [
        { label: '运行预览', accelerator: 'CmdOrCtrl+Return', click: () => execute('window.studio.run()').catch(reportError) },
        { label: '保存草稿', accelerator: 'CmdOrCtrl+S', click: () => execute('window.studio.save()').catch(reportError) },
        { label: '导出 HTML', accelerator: 'CmdOrCtrl+Shift+E', click: () => execute('window.studio.exportHTML()').catch(reportError) },
        { label: '迷你模式', accelerator: 'CmdOrCtrl+Shift+M', click: () => setMini(!mini).catch(reportError) },
        { role: 'quit', label: '退出' }
      ] },
      { label: '编辑', submenu: [
        { id: 'editorUndo', label: '撤销', accelerator: 'CmdOrCtrl+Z', click: () => editHistory('undo').catch(reportError) },
        { id: 'editorRedo', label: '重做', accelerator: 'CmdOrCtrl+Shift+Z', click: () => editHistory('redo').catch(reportError) },
        { id: 'editorRedoAlternate', label: '重做', accelerator: 'Ctrl+Y', visible: false, acceleratorWorksWhenHidden: true, click: () => editHistory('redo').catch(reportError) },
        { type: 'separator' }, { role: 'cut' }, { role: 'copy' }, { role: 'paste' }, { role: 'selectAll' }
      ] }
    ]));
    const openExternal = url => { try { if (new URL(url).protocol === 'https:') shell.openExternal(url).catch(reportError); } catch {} };
    win.webContents.setWindowOpenHandler(({ url }) => { openExternal(url); return { action: 'deny' }; });
    win.webContents.on('will-navigate', (event, url) => {
      if (url !== entryURL) { event.preventDefault(); openExternal(url); }
    });
    win.webContents.on('will-redirect', event => event.preventDefault());
    win.webContents.on('will-attach-webview', event => event.preventDefault());
    win.webContents.session.setPermissionRequestHandler((_contents, _permission, callback) => callback(false));
    win.on('focus', () => win.webContents.focus());
    win.on('resize', recordGeometry); win.on('move', recordGeometry);
    win.on('close', event => {
      if (!quitting && !selfTest) {
        event.preventDefault(); recordGeometry(); saveGeometry();
        if (initialized) execute('window.studio.save()').catch(reportError);
        win.hide();
      }
    });
    if (!selfTest) {
      tray = new Tray(icon); tray.setToolTip('vie');
      tray.on('double-click', showWindow); refreshTray();
    }
    await win.loadURL(entryURL);
  }).catch(error => selfTest ? finishTest({ passed: false, error: String(error) }) : (reportError(error), app.exit(1)));
}
app.on('before-quit', event => {
  if (!quitting && !selfTest) {
    event.preventDefault(); quitting = true;
    (async () => {
      if (win && !win.isDestroyed() && initialized) {
        await execute('window.studio.save()').catch(reportError);
        await new Promise(resolve => setTimeout(resolve, 75));
      }
      recordGeometry(); saveGeometry(); await writes;
      app.quit();
    })().catch(error => { reportError(error); app.exit(1); });
  } else quitting = true;
});
app.on('activate', () => { if (win) showWindow(); });
