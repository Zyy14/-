'use strict';
const { contextBridge, ipcRenderer } = require('electron');

// The sandboxed preview must never receive the native bridge.
if (process.isMainFrame) {
  contextBridge.exposeInMainWorld('webkit', {
    messageHandlers: {
      native: {
        postMessage(message) {
          if (!message || typeof message !== 'object') return;
          if (!['ready', 'save', 'export', 'toggleMini', 'togglePin', 'focusEditor', 'windowMinimize', 'windowMaximize', 'windowClose'].includes(message.action)) return;
          ipcRenderer.send('studio:native', { action: message.action, value: message.value });
        }
      }
    }
  });
}
