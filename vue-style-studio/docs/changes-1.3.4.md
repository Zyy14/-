# vie 1.3.4：标签自动配对

## 修改原因

用户指出官方网页编辑器输入前面的标签会自动延续后面的标签，要求核对其机制。Vue REPL 的 CodeMirror 实现加载 `addon/edit/closetag.js`，扩展支持输入开始标签 `>` 自动插入结束标签，以及在合适上下文输入 `</` 续写未闭合标签。这是编辑器输入功能，不能用浏览器渲染后自动补齐 DOM 代替。

参考：

- https://github.com/vuejs/repl/blob/main/src/codemirror/codemirror.ts
- https://github.com/codemirror/codemirror5/blob/master/addon/edit/closetag.js

## 实现范围

- 新增无依赖的 `web/tag-completion.js`，在文本框真实输入后、记录历史之前处理单字符 `>`。
- 为 HTML 与 Vue 自定义组件补齐结束标签，保留名称大小写与光标位置。
- 空标签对内按 Enter 插入换行和两空格子级缩进，保留已有父级缩进。
- 普通模板中输入 `</` 可续写最内层尚未闭合标签，不在 JS／CSS 正文中猜测。
- 解析状态区分引号属性、注释、DOCTYPE、Vue 插值，以及 script/style/textarea/title 原始文本；不在其中把尖括号当标签。
- HTML 空元素、自闭合、结束标签和已有对应结束标签不重复补齐。嵌套同名标签按祖先关系计数，父标签的结束标签不能被错误当作内层已闭合。
- 只处理键入字符；粘贴与输入法组合保持原文。
- 自动配对与触发字符共同形成单个撤销历史，回车缩进也可一次撤销和重做。

该功能参考网页常用交互，不是移植 CodeMirror 全部功能，也不是格式化现有文档或自动修复用户完整代码。

## 验证与兼容

`node scripts/test-tag-completion.cjs` 覆盖普通／自定义标签、嵌套、属性比较符、原始脚本样式、注释、空元素、自闭合、现有结束标签、输入法、粘贴和回车缩进。

Mac WebKit 自检覆盖输入事件、光标、一次撤销重做和预览；Electron 外壳进一步使用实际键盘事件输入 `>` 与 Enter 并检查结果。Windows EXE 为 Mac 交叉构建，尚未完成 Windows 实机启动验证。

保留旧稿、迷你默认编辑、置顶及既有编辑历史规则。文件模式偏好切换未在本次改变。
