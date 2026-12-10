# Windows 运行文档

本文档说明如何在 Windows 上部署并运行「八级商店图生成 Web 应用」。项目主体跨平台，
Windows 与 macOS 使用同一套代码，仅启动脚本和字体兜底不同（已内置适配）。

---

## 1. 前置要求

| 依赖 | 说明 |
| --- | --- |
| Python 3.10+ | 到 [python.org](https://www.python.org/downloads/windows/) 下载安装。**安装时务必勾选 “Add Python to PATH”**。 |
| Git（可选） | 用于拉取代码；也可直接拷贝项目文件夹。 |
| 网络 | 生成图片需访问 Google Vertex / OpenAI 兼容接口。 |

验证 Python 已就绪（在 PowerShell 或 CMD 执行）：

```bat
python --version
```

能打印出 `Python 3.x.x` 即可。若提示找不到命令，说明安装时没勾 PATH，重装或手动加入环境变量。

---

## 2. 获取项目

将整个项目文件夹拷贝到 Windows 机器（例如 `D:\StoreImagesGenerator`），或用 Git 克隆。

> 注意：`outputs/`、`uploads/`、`model_outputs/` 等运行产物目录不必拷贝，程序会自动创建。
> 但 `assets/`（含字体、素材）必须完整拷贝。

---

## 3. 配置环境变量 `.env`

项目根目录下有 `.env.example`，复制一份改名为 `.env`，按需填写：

```bat
copy .env.example .env
```

用记事本或 VS Code 打开 `.env`，关键项：

| 变量 | 说明 |
| --- | --- |
| `GCP_PROJECT_ID` | Google Cloud 项目 ID（用 Vertex 后端时必填）。 |
| `GCP_LOCATION` | 区域，如 `us-central1`。 |
| `GOOGLE_APPLICATION_CREDENTIALS` | ADC 凭据 JSON 的路径。**支持相对路径**（相对项目根目录），也可写 Windows 绝对路径。 |
| `IMAGE_MODEL` | 图像模型名。 |
| `OPENAI_IMAGE_API_KEY` 等 | 使用 ChatGPT/OpenAI 兼容图像后端时填写。 |

### Windows 路径写法提醒

- 相对路径最省事，推荐把凭据 JSON 放进项目里，例如：
  ```
  GOOGLE_APPLICATION_CREDENTIALS=credentials\gcp-key.json
  ```
  程序会自动解析为绝对路径（见 `config.py`）。
- 若写绝对路径，反斜杠建议写成双反斜杠或正斜杠，避免转义问题：
  ```
  GOOGLE_APPLICATION_CREDENTIALS=D:\\keys\\gcp-key.json
  GOOGLE_APPLICATION_CREDENTIALS=D:/keys/gcp-key.json
  ```

---

## 4. 启动

双击 `run.bat`，或在项目根目录打开 CMD / PowerShell 执行：

```bat
run.bat
```

首次运行会自动：
1. 创建虚拟环境 `.venv`；
2. 安装 `requirements.txt` 中的依赖；
3. 启动服务。

看到下面这行即启动成功：

```
启动服务: http://127.0.0.1:5002
```

浏览器打开 **http://127.0.0.1:5002** 即可使用。局域网内其他机器可用 `http://本机IP:5002` 访问。

停止服务：在运行窗口按 `Ctrl + C`。

---

## 5. 字体说明（视觉效果相关）

标题文字由程序用 PIL 精确叠加，字体查找顺序为：

1. `assets/fonts/` 目录下的自带字体（**跨平台一致，最优先**）；
2. 系统字体兜底链（已同时包含 macOS / Windows / Linux 常见粗体）；
3. 都缺失时回落 PIL 内置位图字体（不会崩，但样式较朴素）。

macOS 上用的是圆润粗体（Arial Rounded / SF Rounded），Windows 系统没有等价圆体，
兜底会退到 Arial Black / Arial Bold / Segoe UI Bold。**若要与 macOS 保持完全一致的视觉效果，
建议把圆体字体文件放进 `assets/fonts/`**（如开源的 Baloo 2、Nunito），程序启动时会自动扫描注册，
两个平台表现即可对齐。

> 放入字体后需重启服务生效（注册表在进程启动时扫描一次）。

---

## 6. 常见问题

**Q：双击 `run.bat` 窗口一闪而过。**
多为 Python 未装或未加入 PATH。改用 CMD 手动执行 `run.bat` 查看报错信息。

**Q：控制台中文乱码。**
`run.bat` 已通过 `chcp 65001` 切到 UTF-8。若仍乱码，把 CMD 字体改为「新宋体」或使用 Windows Terminal / PowerShell。

**Q：依赖安装失败。**
检查网络；国内可给 pip 配置镜像源，例如：
```bat
.venv\Scripts\pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

**Q：端口 5002 被占用。**
修改 `app.py` 末尾 `app.run(..., port=5002, ...)` 中的端口号后重启。

**Q：想重装环境。**
删除项目下的 `.venv` 文件夹，再次运行 `run.bat` 即可重建。

---

## 7. 与 macOS 的差异小结

| 项 | macOS | Windows |
| --- | --- | --- |
| 启动脚本 | `run.sh` | `run.bat` |
| 虚拟环境可执行文件 | `.venv/bin/` | `.venv\Scripts\` |
| 默认标题字体 | 系统圆体 | Arial Black 等粗体兜底（建议自备圆体放 `assets/fonts/`） |
| 其余（依赖、路径、编码、临时文件） | 完全一致，无需改动 | |
