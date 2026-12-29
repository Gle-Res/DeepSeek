const { app, BrowserWindow, Menu, Tray, globalShortcut, shell, dialog, net, WebContentsView, ipcMain } = require('electron');
const path = require('path');
const fs = require('fs');
const { exec, spawn } = require('child_process');

let mainWindow = null;
let tray = null;
let isQuitting = false;
let webView = null;
let currentTheme = 'windows';

const CURRENT_VERSION = 'v' + app.getVersion();
const VERSION_URL = 'https://raw.githubusercontent.com/Gle-Res/DeepSeek/main/version.json';

const appDataPath = path.join(app.getPath('appData'), 'DeepSeek');
const cachePath = path.join(appDataPath, 'Cache');
const settingsDir = path.join(appDataPath, 'Settings');
const settingsPath = path.join(settingsDir, 'Settings.json');
const versionPath = path.join(appDataPath, 'version.json');

app.setPath('userData', cachePath);
app.commandLine.appendSwitch('enable-features', 'PersistentCookies');
app.commandLine.appendSwitch('disable-background-timer-throttling');

function initSettings() {
  if (!fs.existsSync(settingsDir)) fs.mkdirSync(settingsDir, { recursive: true });
  if (fs.existsSync(settingsPath)) {
    try {
      const data = JSON.parse(fs.readFileSync(settingsPath, 'utf-8'));
      currentTheme = data.theme || 'windows';
    } catch (e) {}
  } else {
    fs.writeFileSync(settingsPath, JSON.stringify({ theme: 'windows' }));
  }
}

function reloadThemeFromDisk() {
  try {
    if (fs.existsSync(settingsPath)) {
      const data = JSON.parse(fs.readFileSync(settingsPath, 'utf-8'));
      currentTheme = data.theme || 'windows';
    }
  } catch (e) {}
}

function saveSettings(theme) {
  currentTheme = theme;
  try {
    fs.writeFileSync(settingsPath, JSON.stringify({ theme }));
  } catch (e) {}
  if (mainWindow && mainWindow.webContents) {
    mainWindow.webContents.send('apply-theme', theme);
  }
}

function saveLocalVersion() {
  try {
    if (!fs.existsSync(appDataPath)) fs.mkdirSync(appDataPath, { recursive: true });
    const payload = {
      version: CURRENT_VERSION,
      intro: '',
      url: ''
    };
    fs.writeFileSync(versionPath, JSON.stringify(payload, null, 2), 'utf-8');
  } catch (e) {}
}

function getResourcePath(fileName) {
  return app.isPackaged
    ? path.join(process.resourcesPath, 'app', fileName)
    : path.join(__dirname, 'app', fileName);
}

function launchExternalBrowser(url) {
  const browserPath = path.resolve(getResourcePath('Browser.exe'));
  if (fs.existsSync(browserPath)) {
    const command = `start "" "${browserPath}" "${url}"`;
    exec(command, { windowsHide: true }, (error) => {
      if (error) shell.openExternal(url);
    });
  } else {
    shell.openExternal(url);
  }
}

function launchSettings() {
  const settingsExe = path.resolve(getResourcePath('Settings.exe'));
  if (fs.existsSync(settingsExe)) {
    try {
      spawn(settingsExe, [], { detached: true, stdio: 'ignore' }).unref();
    } catch (e) {
      dialog.showErrorBox('启动设置失败', `无法启动 Settings.exe：\n${e.message}`);
    }
  } else {
    dialog.showMessageBox(mainWindow, {
      type: 'error',
      title: '未找到',
      message: '找不到 Settings.exe，请确认已放入 app 文件夹。'
    });
  }
}

function isNewerVersion(a, b) {
  const pa = String(a).replace(/^v/i, '').split('.').map(Number);
  const pb = String(b).replace(/^v/i, '').split('.').map(Number);
  for (let i = 0; i < 3; i++) {
    const va = pa[i] || 0;
    const vb = pb[i] || 0;
    if (va !== vb) return va > vb;
  }
  return false;
}

function triggerUpdate() {
  const request = net.request(VERSION_URL);

  const timeoutId = setTimeout(() => {
    try { request.abort(); } catch (e) {}
    dialog.showErrorBox('检查更新超时', `当前版本：${CURRENT_VERSION}\n连接更新服务器超时。`);
  }, 10000);

  request.on('response', (response) => {
    clearTimeout(timeoutId);
    let data = '';
    response.on('data', (chunk) => { data += chunk; });
    response.on('end', () => {
      let remoteInfo;
      try {
        const cleaned = data.replace(/,\s*([}\]])/g, '$1');
        remoteInfo = JSON.parse(cleaned);
      } catch (e) {
        dialog.showErrorBox(
          '检查更新失败',
          `当前版本：${CURRENT_VERSION}\n版本信息格式错误：${e.message}\n\n请检查 version.json：\n${data.slice(0, 300)}`
        );
        return;
      }

      if (isNewerVersion(remoteInfo.version, CURRENT_VERSION)) {
        dialog.showMessageBox(mainWindow, {
          type: 'info',
          title: '发现新版本',
          message: `发现新版本 ${remoteInfo.version}`,
          detail: `当前版本：${CURRENT_VERSION}\n最新版本：${remoteInfo.version}\n\n更新内容：\n${remoteInfo.intro || '无说明'}\n\n是否前往 GitHub 下载？`,
          buttons: ['立即前往', '稍后再说'],
          defaultId: 0,
          cancelId: 1
        }).then(({ response: btnIndex }) => {
          if (btnIndex === 0) {
            shell.openExternal(`https://github.com/Gle-Res/DeepSeek/releases/tag/${remoteInfo.version}`);
          }
        });
      } else {
        dialog.showMessageBox(mainWindow, {
          type: 'info',
          title: '检查更新',
          message: '当前已是最新版本',
          detail: `您的客户端 (${CURRENT_VERSION}) 已是最新状态。`,
          buttons: ['确定']
        });
      }
    });
  });

  request.on('error', (err) => {
    clearTimeout(timeoutId);
    dialog.showErrorBox('网络错误', `当前版本：${CURRENT_VERSION}\n无法连接到更新服务器。\n` + err.message);
  });

  request.end();
}

function toggleTheme() {
  saveSettings(currentTheme === 'windows' ? 'macos' : 'windows');
}

function goBack() {
  if (!webView) return;
  const hist = webView.webContents.navigationHistory;
  if (hist && typeof hist.canGoBack === 'function') {
    if (hist.canGoBack()) hist.goBack();
  } else if (webView.webContents.canGoBack()) {
    webView.webContents.goBack();
  }
}

function goForward() {
  if (!webView) return;
  const hist = webView.webContents.navigationHistory;
  if (hist && typeof hist.canGoForward === 'function') {
    if (hist.canGoForward()) hist.goForward();
  } else if (webView.webContents.canGoForward()) {
    webView.webContents.goForward();
  }
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 800,
    minWidth: 900,
    minHeight: 600,
    title: 'DeepSeek',
    frame: false,
    autoHideMenuBar: true,
    icon: getResourcePath('icon/icon.ico'),
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      nodeIntegration: false,
      contextIsolation: true,
      devTools: false
    }
  });

  Menu.setApplicationMenu(null);
  mainWindow.loadFile('renderer/index.html');

  webView = new WebContentsView({
    webPreferences: {
      partition: 'persist:deepseek_session',
      nodeIntegration: false,
      contextIsolation: true
    }
  });
  webView.webContents.loadURL('https://chat.deepseek.com/').catch(() => {});
  mainWindow.contentView.addChildView(webView);

  const resizeWebView = () => {
    if (!mainWindow || !webView) return;
    const { width, height } = mainWindow.getContentBounds();
    webView.setBounds({ x: 0, y: 40, width, height: Math.max(0, height - 40) });
  };

  mainWindow.on('resize', resizeWebView);
  mainWindow.on('maximize', resizeWebView);
  mainWindow.on('unmaximize', resizeWebView);
  mainWindow.on('enter-full-screen', resizeWebView);
  mainWindow.on('leave-full-screen', resizeWebView);
  mainWindow.webContents.on('did-finish-load', resizeWebView);
  setTimeout(resizeWebView, 100);

  mainWindow.on('maximize', () => mainWindow.webContents.send('window-maximized'));
  mainWindow.on('unmaximize', () => mainWindow.webContents.send('window-unmaximized'));
  mainWindow.on('focus', () => mainWindow.webContents.send('window-focus'));
  mainWindow.on('blur', () => mainWindow.webContents.send('window-blur'));

  const isDeepSeekUrl = (u) => {
    try {
      const host = new URL(u).hostname;
      return host === 'deepseek.com' || host.endsWith('.deepseek.com');
    } catch {
      return false;
    }
  };

  webView.webContents.on('will-navigate', (event, url) => {
    if (!isDeepSeekUrl(url)) {
      event.preventDefault();
      launchExternalBrowser(url);
    }
  });

  webView.webContents.setWindowOpenHandler(({ url }) => {
    if (!isDeepSeekUrl(url)) {
      launchExternalBrowser(url);
      return { action: 'deny' };
    }
    webView.webContents.loadURL(url).catch(() => {});
    return { action: 'deny' };
  });

  webView.webContents.on('before-input-event', (event, input) => {
    if (input.type !== 'keyDown') return;
    const ctrl = input.control;
    const shift = input.shift;
    const key = input.key.toLowerCase();

    if (ctrl && shift && key === 'x') {
      event.preventDefault();
      goBack();
      return;
    }
    if (ctrl && shift && key === 'y') {
      event.preventDefault();
      goForward();
      return;
    }

    if (ctrl && !shift && key === 'i') {
      event.preventDefault();
      launchSettings();
      return;
    }

    if (input.key === 'F12' || (ctrl && shift && key === 'i')) {
      event.preventDefault();
      return;
    }

    if (ctrl && key === 'r') { event.preventDefault(); webView.webContents.reload(); return; }
    if (ctrl && key === 'm') { event.preventDefault(); toggleTheme(); return; }
    if (ctrl && key === 'u') { event.preventDefault(); triggerUpdate(); return; }
  });

  webView.webContents.on('context-menu', () => {
    const template = [
      { label: '后退', accelerator: 'Ctrl+Shift+X', click: () => goBack() },
      { label: '前进', accelerator: 'Ctrl+Shift+Y', click: () => goForward() },
      { type: 'separator' },
      { label: '撤销', accelerator: 'Ctrl+Z', click: () => webView.webContents.undo() },
      { label: '重做', accelerator: 'Ctrl+Y', click: () => webView.webContents.redo() },
      { type: 'separator' },
      { label: '剪切', accelerator: 'Ctrl+X', click: () => webView.webContents.cut() },
      { label: '复制', accelerator: 'Ctrl+C', click: () => webView.webContents.copy() },
      { label: '粘贴', accelerator: 'Ctrl+V', click: () => webView.webContents.paste() },
      { label: '全选', accelerator: 'Ctrl+A', click: () => webView.webContents.selectAll() },
      { type: 'separator' },
      { label: '刷新页面', accelerator: 'Ctrl+R', click: () => webView.webContents.reload() },
      { type: 'separator' },
      { label: '设置', accelerator: 'Ctrl+I', click: () => launchSettings() }
    ];
    Menu.buildFromTemplate(template).popup({ window: mainWindow });
  });

  mainWindow.on('page-title-updated', (event) => {
    event.preventDefault();
    mainWindow.setTitle('DeepSeek');
  });

  mainWindow.on('close', (event) => {
    if (!isQuitting) {
      event.preventDefault();
      mainWindow.hide();
    }
  });

  mainWindow.webContents.on('did-finish-load', () => {
    reloadThemeFromDisk();
    mainWindow.webContents.send('apply-theme', currentTheme);
  });

  webView.webContents.on('did-finish-load', () => {
    reloadThemeFromDisk();
    if (mainWindow && mainWindow.webContents) {
      mainWindow.webContents.send('apply-theme', currentTheme);
    }
  });
}

function createTray() {
  tray = new Tray(getResourcePath('icon/icon.ico'));
  tray.setToolTip('DeepSeek');
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: '打开 DeepSeek 窗口', click: () => { mainWindow.show(); mainWindow.focus(); } },
    { type: 'separator' },
    { label: '设置', click: () => launchSettings() },
    { label: '检查更新', click: () => triggerUpdate() },
    { type: 'separator' },
    { label: '退出', click: () => { isQuitting = true; app.quit(); } }
  ]));
  tray.on('click', () => {
    mainWindow.show();
    mainWindow.focus();
  });
}

ipcMain.on('window-min', () => mainWindow.minimize());
ipcMain.on('window-max', () => {
  if (mainWindow.isMaximized()) mainWindow.unmaximize();
  else mainWindow.maximize();
});
ipcMain.on('window-close', () => mainWindow.close());

ipcMain.handle('get-theme', () => {
  reloadThemeFromDisk();
  return currentTheme;
});

const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.show();
      mainWindow.focus();
    }
  });

  app.whenReady().then(() => {
    initSettings();
    saveLocalVersion();
    globalShortcut.register('F12', () => false);
    globalShortcut.register('Control+Shift+I', () => false);
    createWindow();
    createTray();
  });
}

app.on('before-quit', () => {
  isQuitting = true;
});

app.on('will-quit', () => {
  globalShortcut.unregisterAll();
});
