/* Offline HTML adapter. VueSFC supplies Babel; DOMParser keeps parsing inert. */
(function () {
  'use strict';

  function fail(message) { throw new Error(message); }

  function isVueURL(value, esmOnly) {
    var url;
    try { url = new URL(value); } catch (_) { return false; }
    if (url.protocol !== 'https:' && url.protocol !== 'http:') return false;
    var path = url.pathname;
    var version = '(?:@[^/]+)?';
    var build = esmOnly ? 'esm-browser' : '(?:esm-browser|global)';
    var file = '/dist/vue\\.' + build + '(?:\\.prod)?\\.js';
    if (url.hostname === 'unpkg.com') {
      return new RegExp('^/vue' + version + file + '$').test(path) ||
        (!esmOnly && new RegExp('^/vue' + version + '/?$').test(path));
    }
    if (url.hostname === 'cdn.jsdelivr.net') {
      return new RegExp('^/npm/vue' + version + '(?:' + file + '|/\\+esm)$').test(path) ||
        (!esmOnly && new RegExp('^/npm/vue' + version + '/?$').test(path));
    }
    return (url.hostname === 'esm.sh' && /^\/vue(?:@[^/]+)?\/?$/.test(path)) ||
      (url.hostname === 'cdn.skypack.dev' && /^\/vue(?:@[^/]+)?\/?$/.test(path)) ||
      (url.hostname === 'cdnjs.cloudflare.com' &&
        new RegExp('^/ajax/libs/vue/[^/]+' + file.replace('/dist', '') + '$').test(path));
  }

  function visit(node, callback) {
    if (!node || typeof node !== 'object') return;
    if (typeof node.type === 'string') callback(node);
    Object.keys(node).forEach(function (key) {
      if (key === 'loc' || key === 'tokens' || key === 'comments') return;
      var child = node[key];
      if (Array.isArray(child)) child.forEach(function (item) { visit(item, callback); });
      else if (child && typeof child === 'object') visit(child, callback);
    });
  }

  function rewriteScript(code, module) {
    if (!window.VueSFC || typeof window.VueSFC.babelParse !== 'function') {
      fail('离线 JavaScript 编译器尚未加载，请重新打开应用。');
    }
    var ast;
    try {
      ast = window.VueSFC.babelParse(code, { sourceType: module ? 'module' : 'script' });
    } catch (error) {
      fail('HTML 脚本语法错误：' + error.message);
    }
    visit(ast.program, function (node) {
      if (node.type === 'ImportExpression' ||
          (node.type === 'CallExpression' && node.callee && node.callee.type === 'Import')) {
        fail('离线 HTML 预览暂不支持动态 import；请使用从 vue 导入的静态声明。');
      }
      if (node.type === 'MetaProperty' && node.meta.name === 'import') {
        fail('离线 HTML 预览暂不支持 import.meta。');
      }
      if (/^Export/.test(node.type)) fail('HTML 脚本暂不支持 export 导出声明。');
    });
    var edits = [];
    ast.program.body.forEach(function (node) {
      if (node.type !== 'ImportDeclaration') return;
      var source = node.source.value;
      if (source !== 'vue' && !isVueURL(source, true)) {
        fail('离线 HTML 预览不支持外部模块「' + source + '」；请仅从 vue 或 Vue 官方 CDN 构建导入。');
      }
      var statements = [];
      var named = [];
      node.specifiers.forEach(function (specifier) {
        if (specifier.type === 'ImportSpecifier') {
          var imported = specifier.imported.name || specifier.imported.value;
          named.push(JSON.stringify(imported) + ': ' + specifier.local.name);
        } else if (specifier.type === 'ImportNamespaceSpecifier' || specifier.type === 'ImportDefaultSpecifier') {
          // The supplied global runtime also stands in for a default Vue import.
          if (specifier.local.name !== 'Vue') statements.push('const ' + specifier.local.name + ' = Vue;');
        } else {
          fail('暂不支持此 Vue 导入语法，请使用命名导入或命名空间导入。');
        }
      });
      if (named.length) statements.push('const { ' + named.join(', ') + ' } = Vue;');
      edits.push({ start: node.start, end: node.end, text: statements.join('\n') });
    });
    edits.reverse().forEach(function (edit) {
      code = code.slice(0, edit.start) + edit.text + code.slice(edit.end);
    });
    return code;
  }

  function compile(source) {
    if (typeof source !== 'string') fail('HTML 源码必须是字符串。');
    var doc = new DOMParser().parseFromString(source, 'text/html');
    var scripts = [];
    Array.prototype.forEach.call(doc.querySelectorAll('script'), function (element) {
      var type = (element.getAttribute('type') || '').trim().toLowerCase();
      if (type === 'importmap' || type === 'speculationrules') {
        element.remove();
        return;
      }
      var module = type === 'module';
      var executable = module || !type || /^(?:text|application)\/(?:x-)?(?:java|ecma)script(?:\s*;.*)?$/.test(type);
      if (!executable) return; // JSON and template data remain inert in the snippet.
      var src = element.getAttribute('src');
      if (src !== null) {
        if (!isVueURL(src, module)) {
          fail('离线 HTML 预览不支持外部脚本「' + src + '」；Vue 运行时已内置，请将其他脚本内联。');
        }
      } else if (!(element.hasAttribute('nomodule'))) {
        scripts.push({ code: rewriteScript(element.textContent || '', module), module: module });
      }
      element.remove();
    });
    Array.prototype.forEach.call(doc.querySelectorAll('base, meta[http-equiv]'), function (element) {
      var policy = (element.getAttribute('http-equiv') || '').trim().toLowerCase();
      if (element.tagName.toLowerCase() === 'base' || policy === 'content-security-policy' ||
          policy === 'content-security-policy-report-only') element.remove();
    });
    return { bodyHTML: doc.body.innerHTML, headHTML: doc.head.innerHTML, scripts: scripts };
  }

  window.StudioHTML = Object.freeze({ compile: compile });
})();
