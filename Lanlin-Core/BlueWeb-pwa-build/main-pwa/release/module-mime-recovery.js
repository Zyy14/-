/**
 * 仅在入口模块因 text/html 失败后注册。
 * 同域 .js 先强制回源；响应仍不是脚本时，再换一个带 `_` 的地址。
 */
self.addEventListener('install', (event) => {
  event.waitUntil(self.skipWaiting())
})

self.addEventListener('activate', (event) => {
  event.waitUntil(self.clients.claim())
})

const isJavaScript = (response) => {
  const type = (response.headers.get('content-type') || '').toLowerCase()
  return type.includes('javascript') || type.includes('ecmascript')
}

const loadScript = (request) => {
  return fetch(request, { cache: 'reload', credentials: 'same-origin' }).then((response) => {
    if (isJavaScript(response)) return response
    const busted = new URL(request.url)
    busted.searchParams.set('_', String(Date.now()))
    return fetch(busted.href, { cache: 'reload', credentials: 'same-origin' })
  })
}

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url)
  if (url.origin !== self.location.origin) return
  if (!url.pathname.endsWith('.js')) return
  if (/\/(sw|module-mime-recovery)\.js$/i.test(url.pathname)) return
  event.respondWith(loadScript(event.request))
})
