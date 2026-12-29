# vie

一个在本机编写 Vue、即时查看样式的独立桌面小工具。编辑区在上方，预览区在下方；界面采用暗灰色和绿色 V／图标。

v1.3.4 加入开始标签自动配对与空标签对回车缩进，保留迷你编辑、焦点修复和撤销重做。应用名称为 **vie**。Mac 图标在 1024 像素画布上采用居中的 832 像素主体和四周 96 像素透明留白，无黑边；旧版草稿及窗口设置继续保留。

整个应用的操作集中为右上角小图标：侧栏、开始示例、上次草稿、导出、运行、编辑、置顶、迷你/展开、最小化、缩放和隐藏。图标提供中文悬停提示与键盘辅助标签。普通窗口与迷你窗口均不使用系统标题栏；迷你模式隐藏所有应用标题、文件名和预览标题，仅保留内容与右上角图标。拖动顶部左侧空白区域移动窗口，右下边缘可调整大小。

## 下载与安装

前往 [vie v1.3.4 发布页](https://github.com/Zyy14/-/releases/tag/vie-v1.3.4)。

| 平台 | 下载文件 | 使用方式 |
| --- | --- | --- |
| Mac，Apple Silicon | `vie-1.3.4-AppleSilicon.dmg` | 打开 DMG，把应用拖入 Applications |
| Windows x64 | `vie-1.3.4-Windows-x64-Portable.exe` | 下载后双击运行，无需安装开发环境 |

Mac 版本面向 macOS 11 及以上的 M 系列设备。Windows 版本面向 Windows 10/11 x64，自带 Electron 运行环境；首次打开便携包需要解压运行文件。Mac 使用本机 ad-hoc 签名；发行包未购买 Apple Developer ID 或 Windows 代码签名证书。

## 使用

- **默认开始内容**与 Vue 官方教程第一步相同：`Hello World!`，不附带自定义卡片样式。
- **HTML 模式**只有 `index.html`，在同一文件内编写 HTML、`<style>` 和 `<script type="module">`。可以直接使用 `import { createApp, ref } from 'vue'`，Vue 已内置并离线运行。
- **单文件模式**只有 `App.vue`。组合式使用 `<script setup>`；选项式使用 `<script>` 与 `export default`。支持普通 CSS 与 `style scoped`。
- 四种模式各自保存草稿。改变 API 偏好不会猜测或改写手写代码，编译器按实际源码执行。
- 拖动中间分隔条调整上下高度。在预览底部输入像素宽度，或留空自适应窗口。
- 预览底色可选择暗灰、浅灰、白色和跟随代码。明确选择底色时覆盖页面背景，组件自己的内部卡片背景仍由代码控制。
- 关闭窗口后保留在菜单栏或托盘，点击菜单可以恢复或退出。

### 迷你窗口

点击右上角向内对角箭头图标，或按 Mac 的 `Command+Shift+M` / Windows 的 `Ctrl+Shift+M`。

迷你模式默认展开编辑：上方编写、下方实时预览。点击右上角铅笔可收起为纯预览，再次点击恢复编辑。点击向外对角箭头图标恢复普通窗口；图钉切换窗口置顶，叉号隐藏窗口。切换复用同一页面，不重置代码或当前预览里的按钮计数等状态；手动运行或修改代码仍会重新渲染。

### 撤销与重做

右上角左弯箭头撤销，右弯箭头重做，普通和迷你模式均可使用。Mac 支持 `Command+Z`、`Command+Shift+Z`；Windows 支持 `Ctrl+Z`、`Ctrl+Shift+Z` 和 `Ctrl+Y`。菜单与图标使用同一编辑历史；宽度等其他输入框仍使用各自的原生撤销。

连续输入按短时间合并，粘贴、删除、缩进及一次中文输入分别保留可回退记录。撤销恢复代码、光标、选区和滚动位置；撤销后输入新内容会清除该分支的重做记录。载入开始示例也能撤销。每份编辑内容最多保留 100 个快照，历史总预算约 8 MiB，仅在当前进程内保留，重新启动以磁盘草稿为起点。

### 标签自动补全

输入开始标签最后的 `>`，自动补上结束标签，光标留在中间，例如 `<div>|</div>`、`<style>|</style>`（`|` 表示光标）。空标签对中按 Enter 会展开成两行标签与中间的缩进空行。标签名保留大小写，支持 Vue 自定义组件及带引号属性。

`br`、`img`、`input` 等 HTML 空元素和 `<MyComponent />` 不补结束标签；已有的对应结束标签不重复插入，并区分嵌套同名标签中属于父级的结束标签。注释、DOCTYPE、Vue 插值和 script/style 原始内容中的字符串或注释不误补。粘贴和输入法提交保持原文，不触发自动插入。在普通模板上下文输入 `</` 时，可续写当前未闭合标签名。

补全及其触发的 `>` 是同一次撤销操作，回车展开也能一次撤销／重做。此行为参考 [Vue REPL 加载的 CodeMirror 标签扩展](https://github.com/vuejs/repl/blob/main/src/codemirror/codemirror.ts)和 [closetag 机制](https://github.com/codemirror/codemirror5/blob/master/addon/edit/closetag.js)，当前没有引入整个 CodeMirror 编辑器，不声称支持其全部补全和语法服务。

API／文件模式仍保持原有草稿逻辑；此前确认的“完全参考网页重载同一示例”尚未在本版实施。

| 仅预览 | 小窗口内编写 |
| --- | --- |
| ![迷你预览](docs/mini-preview.png) | ![迷你编辑](docs/mini-edit.png) |

普通和迷你窗口分别记住尺寸及位置，可继续缩小并自动紧凑排列。代码字号不随窗口缩小。长代码可以在编辑区滚动，预览内容超出窗口时也可以滚动查看。

### HTML 示例

```html
<script type="module">
import { createApp, ref } from 'vue'

createApp({
  setup() {
    const count = ref(0)
    return { count }
  }
}).mount('#app')
</script>

<div id="app">
  <button @click="count++">点击次数：{{ count }}</button>
</div>

<style>
button { padding: 10px 16px; border-radius: 8px; }
</style>
```

## 保存与隐私

源码和发行包托管在本 GitHub 仓库。应用草稿保存在用户自己的设备，不随代码提交或 Release 上传。

Mac 草稿位置：`~/Library/Application Support/VueStyleStudio/draft.json`。Windows 草稿位于应用的用户数据目录。界面自动保存四种模式的内容；“开始示例”载入前会保留一份可通过“切换上次草稿”恢复的副本。

预览在隔离框架中运行，不能直接访问桌面文件或原生保存接口。源代码指定的 HTTPS 图片、字体仍可能需要联网。导出 HTML 会包含自己输入的全部代码与内置 Vue，请按自己的内容决定分享范围。

## 开发与构建

Mac 原生外壳使用 Swift、AppKit 和 WebKit，运行 `bash build.sh` 构建。脚本会编译、签名、运行功能检查并生成 DMG。

Windows 外壳使用 Electron，共用 `web` 目录里的编辑与预览功能。在 Windows 上进入 `windows` 目录，运行 `npm ci` 和相应的构建脚本。依赖锁定在该目录的锁文件中。

源码压缩包包含 `docs/release-workflow-template.yml` 工作流模板，用于在 Mac 与 Windows 环境分别构建和运行检查，成功后发布 GitHub Release 与 `SHA256SUMS.txt`。启用时需把模板放到仓库根目录 `.github/workflows`，提交所用 GitHub 令牌需要工作流写权限；仓库源文件本身不代表 Actions 已启用。发布标签使用 `vie-v*`，避免与仓库其他项目混淆。

本工具参考 [Vue 官方教程的文件生成规则](https://github.com/vuejs/docs/blob/main/src/examples/utils.ts)，不包含完整 15 课教程或其说明内容。暂不支持 npm 外部依赖、TypeScript、多文件工程或 `.vue` 文件导入。

Vue 与 Vue SFC 编译器使用 MIT 许可证，相关许可证随源码和应用打包。Electron 及其依赖的许可证随 Windows 发行包附带。
