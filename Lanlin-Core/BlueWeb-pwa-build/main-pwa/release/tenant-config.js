/**
 * 纯 Web 租户配置。dev / test 使用这份测试值。
 * release 必须保持 false。正式包由流水线覆盖本文件，并把 release 写成 true，否则拒绝启动。
 * 字段与 src/services/net/env.ts 的 webClientSharedConfigTest 保持一致。
 */
window.__TENANT__ = {
  baseRequestUrl: 'https://test-app.bigegg.work/',
  baseSocketUrl: 'https://test-im.bigegg.work',
  logBaseRequestUrl: 'https://test-log.bigegg.work/',
  pkg: 'test.duckegg.ios',
  ver: '1.1.0',
  pVer: '1',
  platform: 'web',
  appleServiceId: 'test.duckegg.web',
  googleClientId: '234570436909-vrsg4j14jlm5q69mn63i5ppsoamcs0t5.apps.googleusercontent.com',
  appleRedirectUri: '',
  appName: 'Datly',
  release: false,
}
