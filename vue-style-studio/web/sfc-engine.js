/* Offline SFC adapter. compiler-source.js must load before this classic script. */
(function () {
  'use strict';

  function fail(message) { throw new Error(message); }
  function errors(items, label) {
    if (items && items.length) {
      fail(label + '：' + items.map(function (item) {
        return typeof item === 'string' ? item : item.message || String(item);
      }).join('\n'));
    }
  }

  // All module rewrites use Babel offsets, never regular expressions over user code.
  function parseModule(code) {
    return window.VueSFC.babelParse(code, { sourceType: 'module' });
  }
  function visit(node, callback) {
    if (!node || typeof node !== 'object') return;
    if (typeof node.type === 'string') callback(node);
    Object.keys(node).forEach(function (key) {
      if (key === 'loc' || key === 'tokens' || key === 'comments') return;
      var child = node[key];
      if (Array.isArray(child)) child.forEach(function (value) { visit(value, callback); });
      else if (child && typeof child === 'object') visit(child, callback);
    });
  }
  function checkModule(ast, allowRenderExport) {
    visit(ast.program, function (node) {
      if (node.type === 'ImportExpression' ||
          (node.type === 'CallExpression' && node.callee.type === 'Import')) {
        fail('暂不支持动态 import；请直接使用 Vue 的命名导入。');
      }
      if (node.type === 'MetaProperty' && node.meta.name === 'import') {
        fail('离线预览暂不支持 import.meta。');
      }
    });
    ast.program.body.forEach(function (node) {
      if (node.type === 'ImportDeclaration') {
        if (node.source.value !== 'vue') fail('离线预览不支持导入外部模块「' + node.source.value + '」；仅支持从 vue 导入。');
        if (!node.specifiers.length || node.specifiers.some(function (s) { return s.type !== 'ImportSpecifier'; })) {
          fail('请使用 Vue 的命名导入，例如 import { ref as myRef } from "vue"。');
        }
      } else if (/^Export/.test(node.type)) {
        var renderExport = allowRenderExport && node.type === 'ExportNamedDeclaration' &&
          node.declaration && node.declaration.type === 'FunctionDeclaration' && node.declaration.id.name === 'render';
        if (node.type !== 'ExportDefaultDeclaration' && !renderExport) {
          fail('暂不支持额外的 export；普通 script 请仅使用 export default，或改用 script setup。');
        }
      }
    });
  }
  function uniqueName(code, base) {
    while (code.indexOf(base) !== -1) base += '_';
    return base;
  }
  function rewriteModule(code, kind) {
    var ast = parseModule(code);
    checkModule(ast, kind === 'template');
    var resultName = uniqueName(code, '__studio_result');
    var edits = [];
    var hasResult = false;
    ast.program.body.forEach(function (node) {
      if (node.type === 'ImportDeclaration') {
        var bindings = node.specifiers.map(function (specifier) {
          var imported = specifier.imported.name || specifier.imported.value;
          return JSON.stringify(imported) + ': ' + specifier.local.name;
        });
        edits.push({ start: node.start, end: node.end, text: 'const { ' + bindings.join(', ') + ' } = Vue;' });
      } else if (node.type === 'ExportDefaultDeclaration') {
        if (kind === 'template') fail('模板编译产生了不支持的默认导出。');
        hasResult = true;
        edits.push({ start: node.start, end: node.declaration.start, text: 'const ' + resultName + ' = ' });
        // A declaration can end without a semicolon; keep following statements separate.
        edits.push({ start: node.end, end: node.end, text: ';' });
      } else if (node.type === 'ExportNamedDeclaration') {
        hasResult = true;
        edits.push({ start: node.start, end: node.declaration.start, text: '' });
      }
    });
    edits.sort(function (a, b) { return b.start - a.start; }).forEach(function (edit) {
      code = code.slice(0, edit.start) + edit.text + code.slice(edit.end);
    });
    var returned = kind === 'template' ? 'render' : hasResult ? resultName : '{}';
    // Script and template have separate lexical scopes, so their helper names cannot collide.
    return '(function(){\n' + code + '\n;return ' + returned + ';\n})()';
  }
  function scopeHash(source) {
    var hash = 2166136261;
    for (var i = 0; i < source.length; i++) hash = Math.imul(hash ^ source.charCodeAt(i), 16777619);
    return (hash >>> 0).toString(16);
  }

  function compile(source) {
    var compiler = window.VueSFC;
    if (!compiler) fail('离线 Vue 编译器尚未加载，请重新打开应用。');
    if (typeof source !== 'string') fail('Vue 组件源码必须是字符串。');
    var parsed = compiler.parse(source, { filename: 'StudioComponent.vue' });
    var descriptor = parsed.descriptor;
    // An empty editor or a CSS-only draft is useful while editing. Vue's parser
    // reports its missing-block diagnostic; preserve every actual syntax error.
    errors(parsed.errors.filter(function (error) {
      return !(!descriptor.template && !descriptor.script && !descriptor.scriptSetup &&
        /^At least one <template> or <script> is required/.test(error.message || String(error)));
    }), '组件解析失败');
    var scripts = [descriptor.script, descriptor.scriptSetup].filter(Boolean);
    scripts.forEach(function (block) {
      if (block.src) fail('离线预览不支持 script src，请把代码放进组件。');
      if (block.lang && block.lang !== 'js' && block.lang !== 'javascript') {
        fail('暂不支持 TypeScript、JSX 或其他脚本语言，请使用 JavaScript。');
      }
      checkModule(parseModule(block.content), false);
    });
    if (descriptor.template && (descriptor.template.src || descriptor.template.lang && descriptor.template.lang !== 'html')) {
      fail('模板请直接使用 HTML，暂不支持 src 或模板预处理器。');
    }
    var id = 'data-v-' + scopeHash(source);
    var scoped = descriptor.styles.some(function (style) { return style.scoped; });
    var scriptExpression = '{}';
    var bindings;
    if (scripts.length) {
      var script = compiler.compileScript(descriptor, {
        id: id,
        inlineTemplate: Boolean(descriptor.scriptSetup),
        templateOptions: { compilerOptions: { scopeId: scoped ? id : undefined } }
      });
      bindings = script.bindings;
      scriptExpression = rewriteModule(script.content, 'script');
    }
    var renderExpression;
    if (descriptor.template && !descriptor.scriptSetup) {
      var template = compiler.compileTemplate({
        source: descriptor.template.content,
        filename: 'StudioComponent.vue', id: id, scoped: scoped,
        compilerOptions: { bindingMetadata: bindings || {} }
      });
      errors(template.errors, '模板编译失败');
      renderExpression = rewriteModule(template.code, 'template');
    }
    var css = descriptor.styles.map(function (style) {
      if (style.src || style.lang && style.lang !== 'css') fail('样式请使用普通 CSS，暂不支持 src、Sass 或 Less。');
      if (style.module) fail('暂不支持 CSS Modules，请使用普通 style 或 style scoped。');
      var result = compiler.compileStyle({ filename: 'StudioComponent.vue', source: style.content, id: id, scoped: style.scoped });
      errors(result.errors, '样式编译失败');
      return result.code;
    }).join('\n');
    var code = '(function(){\nconst __component = ' + scriptExpression + ';\n';
    if (renderExpression) code += '__component.render = ' + renderExpression + ';\n';
    if (scoped) code += '__component.__scopeId = ' + JSON.stringify(id) + ';\n';
    code += 'return __component;\n})()';
    // Parse once more to report unsupported JavaScript before executing it in the preview.
    compiler.babelParse('(' + code + ')', { sourceType: 'script' });
    return { componentCode: code, css: css };
  }

  window.StudioSFC = Object.freeze({ compile: compile });
})();
