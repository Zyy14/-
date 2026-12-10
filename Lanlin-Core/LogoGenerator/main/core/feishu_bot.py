"""
飞书机器人核心模块

职责：
  1. 通过长连接（WebSocket）接收用户消息
  2. 解析指令，调用 ImageGenerator 生成图片
  3. 上传图片到飞书，并回复给用户

支持两种生图模式：
  - 纯文字生图：/img <描述>
  - 上传参考图生图：发送图片消息，附带文字描述（在消息中或图片注释里）
"""
from __future__ import annotations

import io
import json
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import lark_oapi as lark
from lark_oapi.api.im.v1 import *

from config.settings import settings
from core.auto_refresh import AutoRefresh
from core.image_generator import ImageGenerator, ImageInput
from core.style_analyzer import StyleAnalyzer
from utils.logger import logger

_WORKFLOW_ROOT = Path(__file__).parent.parent

# ── 帮助文档 ─────────────────────────────────────────────────────────────────

HELP_TEXT = """**🤖 Claude Image 飞书机器人使用指南**

**文字生图：**

`/img <描述>` — 生成图片（默认 1024x1024）
`/image <描述>` — 同上
`/图片 <描述>` — 同上

**自定义尺寸：**
`/img 1024x500 <描述>` — 指定任意尺寸

**其他指令：**
`/help` 或 `/使用说明` — 查看本帮助
`/info` — 查看当前配置

**LOGO 工作流（批量 LOGO + 启动图）：**

`/logo generate [--count N] [--provider xxx] [--mode direct|llm|img2img] [--theme cartoon|beauty|fruit|word] [--with-names]`
  批量生成 LOGO，完成后自动同步到飞书表格（默认10张）
  --mode direct: 直接使用词库原始prompt生图，跳过LLM（默认）
  --mode llm: LLM基于词库维度生成变体
  --mode img2img: 随机参考图+固定prompt图生图，使用openai_official
  --theme: 词库主题，cartoon=卡通（默认），beauty=美女，fruit=水果，word=文字
  --with-names: 从飞书表格读取有效 app_name（B列有名字且未生成过的行），每个名字生成一张图并回填，--count 参数忽略

`/logo approve --session SESSION_ID`
  从飞书表格读取「已通过」的 LOGO，写入本地优质 prompt 库

`/logo sync-good [--theme cartoon|beauty|fruit|word] [--no-distill] [--dry-run]`
  一次性核对所有 session 的飞书审核结果，增量补齐 good_prompts（省去逐个 approve）
  --theme: 只处理指定主题，默认处理所有主题
  --no-distill: 跳过风格蒸馏（避免大量 LLM 调用）
  --dry-run: 只统计将新增多少条，不写任何文件

`/logo status [--session SESSION_ID]`
  查看最近5个 session 的进度，或指定 session 详情

`/splash generate --session SESSION_ID [--provider xxx]`
  为已 approve 的 LOGO 批量生成启动图，完成后回填到飞书表格

`/splash approve --session SESSION_ID`
  从飞书表格读取「已通过」的启动图，触发 prompt 蒸馏

**LOGO 工作流完整流程：**
1. `/logo generate --count 20`
2. 在飞书表格审核，满意的改为「已通过」
3. `/logo approve --session SESSION_ID`
4. `/splash generate --session SESSION_ID`
5. 在飞书表格审核启动图，满意的改为「已通过」
6. `/splash approve --session SESSION_ID`

**带 app_name 的流程：**
1. 在飞书表格 B 列填入 app_name（其他列留空）
2. `/logo generate --theme cartoon --with-names`

**多主题批量流程（/batch，对接新表「设计批量生产记录表2.0」）：**

`/batch generate [--provider xxx] [--mode direct|llm|img2img]`
  读新表，按 C 列「主题」分组，跨主题批量生成（无需 --theme）
  每个主题各生成一个独立 session，结果回填到对应行

`/batch approve --session SESSION_ID`
  从新表读取「已通过」的 LOGO，写入优质 prompt 库

`/batch sync-good [--theme] [--no-distill] [--dry-run]`
  核对新表全表，增量补齐 good_prompts

`/batch status [--session SESSION_ID]`
  查看 session 进度（同 /logo status）

`/batch splash generate --session SESSION_ID [--provider xxx]`
  以新表已通过 LOGO 生成启动图，回写新表 J–M 列

`/batch splash approve --session SESSION_ID`
  从新表读取「已通过」的启动图，写入优质 prompt 库

新表流程：在 B 列填 app_name、C 列填主题（cartoon/beauty/fruit/word），然后 `/batch generate`；
LOGO 通过后 `/batch splash generate --session xxx` 出启动图（需先在新表加 J–M 列表头）

**支持的供应商（--provider 参数）：**
{providers_section}"""


def _build_help_text(providers: list[str], default: str) -> str:
    lines = []
    for p in providers:
        tag = "（默认）" if p == default else ""
        lines.append(f"  `{p}`{tag}")
    return HELP_TEXT.format(providers_section="\n".join(lines))

INFO_TEMPLATE = """**📋 当前配置**

供应商：`{provider}`
API 地址：`{base_url}`
默认模型：`{model}`（默认尺寸 `{size}`）

已注册供应商：`{registered}`
当前默认：`{default_provider}`"""

# ── 尺寸验证正则 ─────────────────────────────────────────────────────────────
_SIZE_PATTERN = re.compile(r"^(\d+)x(\d+)$")


@dataclass
class ParsedCommand:
    """解析后的指令结果。"""

    prompt: str
    size: Optional[str] = None
    image_key: Optional[str] = None  # 飞书图片 key（用户上传的参考图）
    provider: Optional[str] = None
    message_id: Optional[str] = None  # post 消息图片需要 message_id 才能下载


class FeishuBot:
    """
    飞书机器人，使用长连接（WebSocket）接收消息事件。

    用法:
        bot = FeishuBot()
        bot.start()   # 阻塞启动
    """

    def __init__(self) -> None:
        self._app_id = settings.FEISHU_APP_ID
        self._app_secret = settings.FEISHU_APP_SECRET
        self._generator = ImageGenerator()
        self._analyzer = StyleAnalyzer(settings)

        # 动态生成帮助文本（含供应商列表）
        self._help_text = _build_help_text(
            providers=self._generator._registry.names(),
            default=self._generator._registry.default_name,
        )

        # 飞书 API 客户端（用于上传图片 & 发消息）
        self._api_client = (
            lark.Client.builder()
            .app_id(self._app_id)
            .app_secret(self._app_secret)
            .log_level(lark.LogLevel.DEBUG)
            .build()
        )

        # 记录启动时间（秒级时间戳），用于过滤启动前的历史消息
        import time
        self._start_time = int(time.time())
        logger.info(f"飞书机器人初始化完成，启动时间: {self._start_time}")

        # 事件处理器
        self._event_handler = self._build_event_handler()

    # ── 公共方法 ──────────────────────────────────────────────────────────────

    def start(self) -> None:
        """启动 WebSocket 长连接，阻塞当前线程。"""
        if not self._app_id or not self._app_secret:
            logger.error(
                "FEISHU_APP_ID 或 FEISHU_APP_SECRET 未配置，请检查 .env 文件"
            )
            return

        logger.info("正在启动飞书长连接客户端…")
        ws_client = lark.ws.Client(
            self._app_id,
            self._app_secret,
            event_handler=self._event_handler,
            log_level=lark.LogLevel.DEBUG,
        )
        ws_client.start()

    def start_async(self) -> threading.Thread:
        """在后台线程启动长连接，返回线程对象。"""
        t = threading.Thread(target=self.start, daemon=True)
        t.start()
        logger.info("飞书机器人后台线程已启动")
        return t

    # ── 事件处理 ──────────────────────────────────────────────────────────────

    def _build_event_handler(self) -> lark.EventDispatcherHandler:
        """构造事件处理器，注册 im.message.receive_v1 事件。"""
        return (
            lark.EventDispatcherHandler.builder("", "")
            .register_p2_im_message_receive_v1(self._on_message_received)
            .build()
        )

    def _on_message_received(
        self, data: lark.im.v1.P2ImMessageReceiveV1
    ) -> None:
        """
        收到消息事件的回调。

        支持的消息类型：
          - text：文字消息，解析 /img 等指令
          - image：图片消息，附带注释文字作为 prompt
        """
        try:
            event = data.event
            if not event:
                logger.warning("收到空事件")
                return

            message = event.message
            sender = event.sender
            if not message or not sender:
                logger.warning("事件缺少 message 或 sender")
                return

            chat_id = message.chat_id
            chat_type = message.chat_type
            msg_type = message.message_type  # "text" | "image" | ...

            # 过滤启动前的历史消息（飞书可能推送旧消息）
            msg_create_time = message.create_time
            if msg_create_time:
                # create_time 可能是秒级或毫秒级，统一转换为秒级比较
                # 注意：create_time 可能是字符串，需要先转换为整数
                msg_create_time_int = int(msg_create_time) if isinstance(msg_create_time, str) else msg_create_time
                msg_time_sec = msg_create_time_int if msg_create_time_int < 10000000000 else msg_create_time_int // 1000
                if msg_time_sec < self._start_time:
                    logger.info(
                        f"忽略启动前的历史消息: message_id={message.message_id}, "
                        f"create_time={msg_create_time} (< {self._start_time})"
                    )
                    return

            # 群聊中只响应 @机器人 的消息（飞书规范：机器人被@时 key 固定为 "@_user_1"）
            if chat_type == "group":
                mentions = message.mentions or []
                if not any(getattr(m, "key", None) == "@_user_1" for m in mentions):
                    return

            content_str = message.content
            if not content_str:
                logger.warning("消息内容为空")
                return

            try:
                content = json.loads(content_str)
            except json.JSONDecodeError:
                logger.warning(f"消息内容不是合法 JSON: {content_str}")
                return

            logger.info(
                f"收到消息: chat_type={chat_type}, msg_type={msg_type}, "
                f"chat_id={chat_id}, content={content_str[:500]}"
            )

            # ── 图片消息：忽略 ────────────────────────────────────────────────
            if msg_type == "image":
                return

            # ── 富文本消息（post）：图片 + 文字，必须带 /img 前缀才生图 ────
            if msg_type == "post":
                post_image_key, post_prompt = self._parse_post_message(content)
                if post_image_key and post_prompt:
                    parsed = self._parse_command(post_prompt, chat_type or "")
                    if parsed is not None:
                        parsed.image_key = post_image_key
                        parsed.message_id = message.message_id
                        self._send_processing_message(chat_id)
                        threading.Thread(
                            target=self._handle_image_request,
                            args=(chat_id, parsed),
                            daemon=True,
                        ).start()
                return

            # ── 文字消息 ──────────────────────────────────────────────────────
            text = (content.get("text") or "").strip()
            if not text:
                return

            # 去掉 @提及 前缀
            clean_text = self._strip_mention(text)

            # /refresh 指令优先处理
            if clean_text in ("/refresh", "/刷新"):
                self._send_text_message(chat_id, "🔄 正在处理中，请稍候...")
                threading.Thread(target=self._handle_refresh, args=(chat_id,), daemon=True).start()
                return

            # 帮助/信息指令（即时响应）
            if clean_text in ("/help", "/帮助", "/使用说明"):
                self._send_text_message(
                    chat_id, self._help_text, msg_type="interactive"
                )
                return

            if clean_text in ("/info", "/配置", "/status"):
                self._send_text_message(
                    chat_id,
                    INFO_TEMPLATE.format(
                        provider=settings.IMAGE_PROVIDER,
                        base_url=settings.IMAGE_API_BASE,
                        model=settings.IMAGE_MODEL,
                        size=settings.image_size,
                        registered=", ".join(self._generator._registry.names()),
                        default_provider=self._generator._registry.default_name,
                    ),
                    msg_type="interactive",
                )
                return

            # Logo 工作流指令
            logo_cmd = self._parse_logo_command(clean_text)
            if logo_cmd is not None:
                caller_open_id = (
                    sender.sender_id.open_id
                    if sender and sender.sender_id
                    else None
                )
                threading.Thread(
                    target=self._handle_logo_command,
                    args=(chat_id, logo_cmd, caller_open_id),
                    daemon=True,
                ).start()
                return

            # 解析图片生成指令
            parsed = self._parse_command(clean_text, chat_type or "")
            if parsed is None:
                return

            self._send_processing_message(chat_id)
            threading.Thread(
                target=self._handle_image_request,
                args=(chat_id, parsed),
                daemon=True,
            ).start()

        except Exception as e:
            logger.exception(f"处理消息事件异常: {e}")

    # ── 指令解析 ──────────────────────────────────────────────────────────────

    @staticmethod
    def _parse_post_message(content: dict) -> tuple[Optional[str], Optional[str]]:
        """
        从 post 富文本消息中提取第一张图片的 image_key 和拼接后的文字。
        返回 (image_key, prompt)，任一为空则返回 (None, None)。
        """
        image_key: Optional[str] = None
        text_parts: list[str] = []

        for block in content.get("content", []):
            for node in block:
                tag = node.get("tag")
                if tag == "img" and not image_key:
                    image_key = node.get("image_key")
                elif tag == "text":
                    t = node.get("text", "").strip()
                    if t:
                        text_parts.append(t)

        prompt = " ".join(text_parts).strip()
        # 去掉 @提及 前缀
        prompt = re.sub(r"^@\S+\s*", "", prompt).strip()

        if image_key and prompt:
            return image_key, prompt
        return None, None

    @staticmethod
    def _strip_mention(text: str) -> str:
        """去掉飞书群聊中的 @提及 前缀。"""
        return re.sub(r"^@_user_\d+\s*", "", text).strip()

    def _parse_command(
        self, text: str, chat_type: str
    ) -> Optional[ParsedCommand]:
        """
        解析消息中的图片生成指令。

        支持格式:
          - ``/img <prompt>``
          - ``/img 1536x1024 <prompt>``  （自定义尺寸）
          - 单聊中直接发送文本也视为 prompt
        """
        text = text.strip()

        prompt_text: Optional[str] = None
        for prefix in ("/img ", "/image ", "/图片 "):
            if text.startswith(prefix):
                prompt_text = text[len(prefix):].strip()
                break

        if not prompt_text:
            return None

        return self._parse_size_prefix(prompt_text)

    @staticmethod
    def _parse_size_prefix(raw: str) -> ParsedCommand:
        """
        解析可能带尺寸前缀的 prompt。

        格式: [size] prompt...
        例如: "1536x1024 一只柴犬" 或 "1024x500 一只柴犬"
        """
        # 提取并移除 --provider=xxx 选项（多次出现时取最后一个）
        provider: Optional[str] = None
        provider_matches = list(re.finditer(r"--provider=(\S+)", raw))
        if provider_matches:
            provider = provider_matches[-1].group(1)
            raw = re.sub(r"\s*--provider=\S+", "", raw).strip()

        parts = raw.split()
        size: Optional[str] = None

        if len(parts) > 1:
            m = _SIZE_PATTERN.match(parts[0])
            if m:
                w, h = int(m.group(1)), int(m.group(2))
                if 64 <= w <= 4096 and 64 <= h <= 4096:
                    size = parts[0]
                    prompt = " ".join(parts[1:])
                    return ParsedCommand(
                        prompt=prompt, size=size, provider=provider
                    )

        return ParsedCommand(prompt=raw, size=None, provider=provider)

    @staticmethod
    def _parse_logo_command(text: str) -> Optional[dict]:
        """
        解析 logo 工作流指令，返回 dict 或 None。

        支持格式：
          /logo generate [--count N] [--provider xxx]
          /logo approve --session SESSION_ID
          /logo status [--session SESSION_ID]
          /splash generate --session SESSION_ID [--provider xxx]
          /splash approve --session SESSION_ID
        """
        text = text.strip()

        # 提取 --session
        session_match = re.search(r"--session[=\s]+(\S+)", text)
        session_id = session_match.group(1) if session_match else None

        # 提取 --count
        count_match = re.search(r"--count[=\s]+(\d+)", text)
        count = int(count_match.group(1)) if count_match else 10

        # 提取 --provider
        provider_match = re.search(r"--provider[=\s]+(\S+)", text)
        provider = provider_match.group(1) if provider_match else None

        # 提取 --mode
        mode_match = re.search(r"--mode[=\s]+(\S+)", text)
        mode = mode_match.group(1) if mode_match else "direct"

        # 提取 --theme
        theme_match = re.search(r"--theme[=\s]+(\S+)", text)
        theme = theme_match.group(1) if theme_match else "cartoon"

        # 提取 --with-names
        with_names = bool(re.search(r"--with-names\b", text))

        if text.startswith("/logo generate") or text.startswith("/logo gen"):
            return {"action": "logo_generate", "count": count, "provider": provider, "mode": mode, "theme": theme, "with_names": with_names}

        if text.startswith("/logo approve"):
            return {"action": "logo_approve", "session_id": session_id}

        if text.startswith("/logo sync-good") or text.startswith("/logo sync"):
            # theme 仅在用户显式传 --theme 时生效；否则处理所有主题
            explicit_theme = theme if theme_match else None
            no_distill = bool(re.search(r"--no-distill\b", text))
            dry_run = bool(re.search(r"--dry-run\b", text))
            return {
                "action": "logo_sync_good",
                "theme": explicit_theme,
                "no_distill": no_distill,
                "dry_run": dry_run,
            }

        if text.startswith("/logo status") or text == "/logo status":
            return {"action": "logo_status", "session_id": session_id}

        if text.startswith("/splash generate") or text.startswith("/splash gen"):
            return {"action": "splash_generate", "session_id": session_id, "provider": provider}

        if text.startswith("/splash approve"):
            return {"action": "splash_approve", "session_id": session_id}

        # ── /batch 系列（新表多主题流程）────────────────────────────────────
        # /batch splash 须先于 /batch generate 判断（前者也以 /batch 开头）
        if text.startswith("/batch splash generate") or text.startswith("/batch splash gen"):
            return {"action": "batch_splash_generate", "session_id": session_id, "provider": provider}

        if text.startswith("/batch splash approve"):
            return {"action": "batch_splash_approve", "session_id": session_id}

        if text.startswith("/batch generate") or text.startswith("/batch gen"):
            return {"action": "batch_generate", "provider": provider, "mode": mode}

        if text.startswith("/batch approve"):
            return {"action": "batch_approve", "session_id": session_id}

        if text.startswith("/batch sync-good") or text.startswith("/batch sync"):
            explicit_theme = theme if theme_match else None
            no_distill = bool(re.search(r"--no-distill\b", text))
            dry_run = bool(re.search(r"--dry-run\b", text))
            return {
                "action": "batch_sync_good",
                "theme": explicit_theme,
                "no_distill": no_distill,
                "dry_run": dry_run,
            }

        if text.startswith("/batch status"):
            return {"action": "logo_status", "session_id": session_id}

        return None

    # ── Logo 工作流处理 ───────────────────────────────────────────────────────

    def _handle_logo_command(self, chat_id: str, cmd: dict, caller_open_id: str | None = None) -> None:
        """分发 logo 相关指令到对应处理方法。"""
        action = cmd["action"]
        try:
            if action == "logo_generate":
                self._handle_logo_generate(chat_id, cmd, caller_open_id)
            elif action == "logo_approve":
                self._handle_logo_approve(chat_id, cmd)
            elif action == "logo_sync_good":
                self._handle_logo_sync_good(chat_id, cmd)
            elif action == "logo_status":
                self._handle_logo_status(chat_id, cmd)
            elif action == "splash_generate":
                self._handle_splash_generate(chat_id, cmd, caller_open_id)
            elif action == "splash_approve":
                self._handle_splash_approve(chat_id, cmd)
            elif action == "batch_generate":
                self._handle_batch_generate(chat_id, cmd, caller_open_id)
            elif action == "batch_approve":
                self._handle_batch_approve(chat_id, cmd)
            elif action == "batch_sync_good":
                self._handle_batch_sync_good(chat_id, cmd)
            elif action == "batch_splash_generate":
                self._handle_batch_splash_generate(chat_id, cmd, caller_open_id)
            elif action == "batch_splash_approve":
                self._handle_batch_splash_approve(chat_id, cmd)
        except Exception as e:
            logger.exception(f"logo 指令处理异常: {e}")
            self._send_text_message(chat_id, f"❌ 执行失败: {e}")

    def _run_workflow_with_progress(
        self,
        chat_id: str,
        args: list,
    ) -> tuple[int, str, str]:
        """
        用 Popen 运行子进程，收集 stdout/stderr。
        返回 (returncode, stdout, stderr)。
        """
        import subprocess, sys, time, queue
        # -u 强制子进程 stdout/stderr 无缓冲，确保实时读取
        proc = subprocess.Popen(
            [sys.executable, "-u"] + args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=str(_WORKFLOW_ROOT),
        )

        stdout_lines: list[str] = []
        stderr_q: queue.Queue = queue.Queue()

        # 后台线程消费 stderr，防止缓冲区满死锁
        def _drain_stderr() -> None:
            for line in proc.stderr:
                stderr_q.put(line.rstrip())

        threading.Thread(target=_drain_stderr, daemon=True).start()

        for line in proc.stdout:
            line = line.rstrip()
            stdout_lines.append(line)

        proc.wait()
        stderr_lines = []
        while not stderr_q.empty():
            stderr_lines.append(stderr_q.get())
        return proc.returncode, "\n".join(stdout_lines), "\n".join(stderr_lines)

    def _handle_logo_generate(self, chat_id: str, cmd: dict, caller_open_id: str | None = None) -> None:
        count = cmd.get("count", 10)
        provider = cmd.get("provider") or "openai_images"
        mode = cmd.get("mode", "direct")
        theme = cmd.get("theme", "cartoon")
        with_names = cmd.get("with_names", False)
        if with_names:
            self._send_text_message(
                chat_id,
                f"🚀 开始批量生成 LOGO（供应商: {provider}，模式: {mode}，主题: {theme}，--with-names 模式：从飞书读取 app_name）…",
            )
        else:
            self._send_text_message(
                chat_id,
                f"🚀 开始批量生成 {count} 张 LOGO（供应商: {provider}，模式: {mode}，主题: {theme}）…",
            )
        args = ["logo_workflow.py", "generate", "--count", str(count), "--provider", provider, "--mode", mode, "--theme", theme]
        if with_names:
            args.append("--with-names")
        rc, stdout, stderr = self._run_workflow_with_progress(chat_id, args)
        if rc == 0:
            session_match = re.search(r"session\s*[:：]\s*(\S+)", stdout)
            session_id = session_match.group(1) if session_match else "（见日志）"
            summary_match = re.search(r"成功\s*(\d+)/(\d+)\s*张", stdout)
            if summary_match:
                ok, total = summary_match.group(1), summary_match.group(2)
                summary = f"成功 {ok}/{total} 张"
            else:
                summary = "（见日志）"
            at_prefix = f'<at user_id="{caller_open_id}"></at> ' if caller_open_id else ""
            self._send_text_message(
                chat_id,
                f"{at_prefix}✅ LOGO 生成完成！{summary}\n"
                f"session: `{session_id}`\n\n"
                f"请在飞书表格中审核，将满意的 LOGO 状态改为「已通过」，然后发送：\n"
                f"`/splash generate --session {session_id}`\n\n"
                f"飞书文档：https://uag96dwdynp.feishu.cn/wiki/JyvqwLmmNicqCtkhAJtcp33Anig?from=from_copylink",
            )
        else:
            detail = stdout[-600:] if stdout.strip() else stderr[-600:]
            self._send_text_message(
                chat_id,
                f"❌ LOGO 生成失败（退出码 {rc}）：\n```\n{detail}\n```",
            )

    def _handle_logo_approve(self, chat_id: str, cmd: dict) -> None:
        import subprocess, sys
        session_id = cmd.get("session_id")
        if not session_id:
            self._send_text_message(chat_id, "❌ 请指定 session，例如：`/logo approve --session 20260518_120000`")
            return
        self._send_text_message(chat_id, f"📥 正在从飞书读取已通过的 LOGO（session: {session_id}）…")
        result = subprocess.run(
            [sys.executable, "logo_workflow.py", "approve",
             "--session", session_id, "--from-feishu"],
            capture_output=True, text=True,
            cwd=str(_WORKFLOW_ROOT),
        )
        if result.returncode == 0:
            self._send_text_message(
                chat_id,
                f"✅ LOGO approve 完成！\n{result.stdout[-400:]}\n\n"
                f"下一步生成启动图：\n`/splash generate --session {session_id}`",
            )
        else:
            self._send_text_message(chat_id, f"❌ approve 失败：\n```\n{result.stderr[-400:]}\n```")

    def _handle_logo_sync_good(self, chat_id: str, cmd: dict) -> None:
        """一次性核对所有 session 的飞书审核结果，增量补齐 good_prompts。"""
        theme = cmd.get("theme")
        no_distill = cmd.get("no_distill", False)
        dry_run = cmd.get("dry_run", False)

        scope = f"主题 {theme}" if theme else "所有主题"
        extra = []
        if dry_run:
            extra.append("dry-run")
        if no_distill:
            extra.append("跳过蒸馏")
        suffix = f"（{', '.join(extra)}）" if extra else ""
        self._send_text_message(chat_id, f"📥 正在核对全部 session 并补齐 good_prompts（{scope}）{suffix}…")

        args = ["logo_workflow.py", "sync-good"]
        if theme:
            args += ["--theme", theme]
        if no_distill:
            args.append("--no-distill")
        if dry_run:
            args.append("--dry-run")

        rc, stdout, stderr = self._run_workflow_with_progress(chat_id, args)
        if rc == 0:
            self._send_text_message(chat_id, f"✅ sync-good 完成！\n```\n{stdout[-600:]}\n```")
        else:
            detail = stdout[-600:] if stdout.strip() else stderr[-600:]
            self._send_text_message(chat_id, f"❌ sync-good 失败（退出码 {rc}）：\n```\n{detail}\n```")

    def _handle_logo_status(self, chat_id: str, cmd: dict) -> None:
        """列出最近的 session 或指定 session 的进度。"""
        import json as _json
        sessions_dir = _WORKFLOW_ROOT / "output" / "logo_sessions"
        if not sessions_dir.exists():
            self._send_text_message(chat_id, "暂无任何 session。")
            return

        session_id = cmd.get("session_id")
        if session_id:
            dirs = [sessions_dir / session_id] if (sessions_dir / session_id).exists() else []
        else:
            dirs = sorted(sessions_dir.iterdir(), key=lambda p: p.name, reverse=True)[:5]

        if not dirs:
            self._send_text_message(chat_id, "找不到指定 session。")
            return

        lines = []
        for d in dirs:
            sf = d / "session.json"
            if not sf.exists():
                continue
            try:
                s = _json.loads(sf.read_text())
                logos = s.get("logos", [])
                approved = sum(1 for l in logos if l.get("approved"))
                failed = sum(1 for l in logos if l.get("failed"))
                lines.append(
                    f"**{d.name}** — 共 {len(logos)} 张，已通过 {approved}，失败 {failed}"
                )
            except Exception:
                lines.append(f"**{d.name}** — 读取失败")

        self._send_text_message(chat_id, "📊 **LOGO Session 状态**\n\n" + "\n".join(lines))

    def _handle_splash_generate(self, chat_id: str, cmd: dict, caller_open_id: str | None = None) -> None:
        session_id = cmd.get("session_id")
        if not session_id:
            self._send_text_message(chat_id, "❌ 请指定 session，例如：`/splash generate --session 20260518_120000`")
            return
        provider = cmd.get("provider") or "responses"
        self._send_text_message(
            chat_id,
            f"🚀 开始生成启动图（session: {session_id}，供应商: {provider}）…",
        )
        rc, stdout, stderr = self._run_workflow_with_progress(
            chat_id,
            ["logo_workflow.py", "splash", "generate",
             "--session", session_id, "--provider", provider],
        )
        if rc == 0:
            summary_match = re.search(r"成功\s*(\d+)/(\d+)\s*张", stdout)
            if summary_match:
                ok, total = summary_match.group(1), summary_match.group(2)
                summary = f"成功 {ok}/{total} 张"
            else:
                summary = "（见日志）"
            at_prefix = f'<at user_id="{caller_open_id}"></at> ' if caller_open_id else ""
            self._send_text_message(
                chat_id,
                f"{at_prefix}✅ 启动图生成完成！{summary}\n\n"
                f"请在飞书表格中审核，将满意的启动图状态改为「已通过」，然后发送：\n"
                f"`/splash approve --session {session_id}`\n\n"
                f"飞书文档：https://uag96dwdynp.feishu.cn/wiki/JyvqwLmmNicqCtkhAJtcp33Anig?from=from_copylink",
            )
        else:
            self._send_text_message(chat_id, f"❌ 启动图生成失败（退出码 {rc}）：\n```\n{stderr[-400:]}\n```")

    def _handle_splash_approve(self, chat_id: str, cmd: dict) -> None:
        import subprocess, sys
        session_id = cmd.get("session_id")
        if not session_id:
            self._send_text_message(chat_id, "❌ 请指定 session，例如：`/splash approve --session 20260518_120000`")
            return
        self._send_text_message(chat_id, f"📥 正在从飞书读取已通过的启动图（session: {session_id}）…")
        result = subprocess.run(
            [sys.executable, "logo_workflow.py", "splash", "approve",
             "--session", session_id, "--from-feishu"],
            capture_output=True, text=True,
            cwd=str(_WORKFLOW_ROOT),
        )
        if result.returncode == 0:
            self._send_text_message(
                chat_id,
                f"✅ 启动图 approve 完成！\n{result.stdout[-400:]}",
            )
        else:
            self._send_text_message(chat_id, f"❌ approve 失败：\n```\n{result.stderr[-400:]}\n```")

    # ── /batch 工作流处理（新表多主题）─────────────────────────────────────────

    def _handle_batch_generate(self, chat_id: str, cmd: dict, caller_open_id: str | None = None) -> None:
        """读新表、按主题分组、跨主题批量生成 LOGO。无需 --theme（主题来自表 C 列）。"""
        provider = cmd.get("provider") or "openai_images"
        mode = cmd.get("mode", "direct")
        self._send_text_message(
            chat_id,
            f"🚀 开始多主题批量生成 LOGO（新表，供应商: {provider}，模式: {mode}）…",
        )
        rc, stdout, stderr = self._run_workflow_with_progress(
            chat_id,
            ["logo_workflow.py", "batch", "generate", "--provider", provider, "--mode", mode],
        )
        if rc == 0:
            at_prefix = f'<at user_id="{caller_open_id}"></at> ' if caller_open_id else ""
            self._send_text_message(
                chat_id,
                f"{at_prefix}✅ 多主题批量生成完成！\n```\n{stdout[-700:]}\n```\n\n"
                f"请在新表中审核，将满意的 LOGO 状态改为「已通过」，然后发送：\n"
                f"`/batch sync-good`",
            )
        else:
            detail = stdout[-600:] if stdout.strip() else stderr[-600:]
            self._send_text_message(
                chat_id,
                f"❌ 多主题批量生成失败（退出码 {rc}）：\n```\n{detail}\n```",
            )

    def _handle_batch_approve(self, chat_id: str, cmd: dict) -> None:
        """从新表读已通过 LOGO，写 good_prompts。"""
        import subprocess, sys
        session_id = cmd.get("session_id")
        if not session_id:
            self._send_text_message(chat_id, "❌ 请指定 session，例如：`/batch approve --session 20260518_120000`")
            return
        self._send_text_message(chat_id, f"📥 正在从新表读取已通过的 LOGO（session: {session_id}）…")
        result = subprocess.run(
            [sys.executable, "logo_workflow.py", "approve",
             "--session", session_id, "--from-feishu", "--sheet2"],
            capture_output=True, text=True,
            cwd=str(_WORKFLOW_ROOT),
        )
        if result.returncode == 0:
            self._send_text_message(chat_id, f"✅ batch approve 完成！\n{result.stdout[-400:]}")
        else:
            self._send_text_message(chat_id, f"❌ approve 失败：\n```\n{result.stderr[-400:]}\n```")

    def _handle_batch_sync_good(self, chat_id: str, cmd: dict) -> None:
        """核对新表全表，增量补齐 good_prompts。"""
        theme = cmd.get("theme")
        no_distill = cmd.get("no_distill", False)
        dry_run = cmd.get("dry_run", False)

        scope = f"主题 {theme}" if theme else "所有主题"
        extra = []
        if dry_run:
            extra.append("dry-run")
        if no_distill:
            extra.append("跳过蒸馏")
        suffix = f"（{', '.join(extra)}）" if extra else ""
        self._send_text_message(chat_id, f"📥 正在核对新表并补齐 good_prompts（{scope}）{suffix}…")

        args = ["logo_workflow.py", "sync-good", "--sheet2"]
        if theme:
            args += ["--theme", theme]
        if no_distill:
            args.append("--no-distill")
        if dry_run:
            args.append("--dry-run")

        rc, stdout, stderr = self._run_workflow_with_progress(chat_id, args)
        if rc == 0:
            self._send_text_message(chat_id, f"✅ batch sync-good 完成！\n```\n{stdout[-600:]}\n```")
        else:
            detail = stdout[-600:] if stdout.strip() else stderr[-600:]
            self._send_text_message(chat_id, f"❌ sync-good 失败（退出码 {rc}）：\n```\n{detail}\n```")

    def _handle_batch_splash_generate(self, chat_id: str, cmd: dict, caller_open_id: str | None = None) -> None:
        """以新表已通过 LOGO 生成启动图，回写新表 J–M 列。"""
        session_id = cmd.get("session_id")
        if not session_id:
            self._send_text_message(chat_id, "❌ 请指定 session，例如：`/batch splash generate --session 20260518_120000`")
            return
        provider = cmd.get("provider") or "openai_official"
        self._send_text_message(
            chat_id,
            f"🚀 开始生成启动图（新表，session: {session_id}，供应商: {provider}）…",
        )
        rc, stdout, stderr = self._run_workflow_with_progress(
            chat_id,
            ["logo_workflow.py", "batch", "splash", "generate",
             "--session", session_id, "--provider", provider],
        )
        if rc == 0:
            summary_match = re.search(r"成功\s*(\d+)/(\d+)\s*张", stdout)
            summary = f"成功 {summary_match.group(1)}/{summary_match.group(2)} 张" if summary_match else "（见日志）"
            at_prefix = f'<at user_id="{caller_open_id}"></at> ' if caller_open_id else ""
            self._send_text_message(
                chat_id,
                f"{at_prefix}✅ 启动图生成完成！{summary}\n\n"
                f"请在新表中审核，将满意的启动图状态改为「已通过」，然后发送：\n"
                f"`/batch splash approve --session {session_id}`",
            )
        else:
            detail = stdout[-400:] if stdout.strip() else stderr[-400:]
            self._send_text_message(chat_id, f"❌ 启动图生成失败（退出码 {rc}）：\n```\n{detail}\n```")

    def _handle_batch_splash_approve(self, chat_id: str, cmd: dict) -> None:
        """从新表读已通过启动图，写 good_splash_prompts。"""
        import subprocess, sys
        session_id = cmd.get("session_id")
        if not session_id:
            self._send_text_message(chat_id, "❌ 请指定 session，例如：`/batch splash approve --session 20260518_120000`")
            return
        self._send_text_message(chat_id, f"📥 正在从新表读取已通过的启动图（session: {session_id}）…")
        result = subprocess.run(
            [sys.executable, "logo_workflow.py", "batch", "splash", "approve",
             "--session", session_id, "--from-feishu"],
            capture_output=True, text=True,
            cwd=str(_WORKFLOW_ROOT),
        )
        if result.returncode == 0:
            self._send_text_message(chat_id, f"✅ 启动图 approve 完成！\n{result.stdout[-400:]}")
        else:
            self._send_text_message(chat_id, f"❌ approve 失败：\n```\n{result.stderr[-400:]}\n```")

    # ── 图片生成与发送 ────────────────────────────────────────────────────────

    _IMAGE_TIMEOUT = 120  # 总超时秒数
    _PROGRESS_INTERVAL = 15  # 进度更新间隔秒数

    def _handle_refresh(self, chat_id: str) -> None:
        try:
            refresh = AutoRefresh(
                url=settings.REFRESH_URL,
                username=settings.REFRESH_USERNAME,
                password=settings.REFRESH_PASSWORD,
                nginx_username=settings.REFRESH_NGINX_USERNAME or None,
                nginx_password=settings.REFRESH_NGINX_PASSWORD or None,
                headless=True,
            )
            success = refresh.open_and_login()
            if success:
                self._send_text_message(chat_id, "✅ 刷新成功")
            else:
                self._send_text_message(chat_id, "❌ 刷新失败，请检查日志")
        except Exception as e:
            logger.error(f"refresh 指令执行出错: {e}")
            self._send_text_message(chat_id, f"❌ 刷新出错: {e}")

    def _handle_image_request(
        self, chat_id: str, parsed: ParsedCommand
    ) -> None:
        """
        完整流程：(下载参考图) -> 生成图片 -> 上传飞书 -> 发送图片消息。
        在后台线程执行，附带进度汇报和超时处理。
        """
        logger.info(f"开始处理图片请求: prompt={parsed.prompt[:100]}, has_ref_image={parsed.image_key is not None}")

        try:
            # 如果有参考图，先从飞书下载
            reference_image: Optional[ImageInput] = None
            if parsed.image_key:
                if parsed.message_id:
                    reference_image = self._download_message_resource(parsed.message_id, parsed.image_key)
                else:
                    reference_image = self._download_feishu_image(parsed.image_key)
                if reference_image is None:
                    self._send_text_message(
                        chat_id, "❌ 无法下载参考图片，请重新发送"
                    )
                    return

            # 若 prompt 是默认占位值且有参考图，则先用 Gemini 分析风格，再用描述文字生图（节省后续批量生成的 token）
            final_prompt = parsed.prompt
            if reference_image and parsed.prompt == "请根据这张参考图生成一张相似风格的图片":
                try:
                    style_description = self._analyzer.analyze([reference_image])
                    final_prompt = (
                        f"请生成一张图片，风格如下：{style_description}"
                    )
                    logger.info(
                        f"风格分析完成，使用文字描述生图: {style_description[:80]}"
                    )
                    # 分析成功后不再携带参考图，避免重复计费
                    reference_image = None
                except Exception as e:
                    logger.warning(
                        f"风格分析失败，回退到携带参考图模式: {e}"
                    )
                    # 分析失败则回退：保留 reference_image，使用原 prompt

            # 使用 Event 同步后台生成线程
            done_event = threading.Event()
            result: list[io.BytesIO] = []
            error: list[Exception] = []

            def _generate_worker() -> None:
                try:
                    bio = self._generator.generate_to_bytesio(
                        final_prompt,
                        size=parsed.size,
                        provider=parsed.provider,
                        reference_image=reference_image,
                    )
                    result.append(bio)
                except Exception as e:
                    error.append(e)
                finally:
                    done_event.set()

            threading.Thread(target=_generate_worker, daemon=True).start()

            # 轮询等待，期间发送进度更新
            waited = 0
            while not done_event.wait(timeout=self._PROGRESS_INTERVAL):
                waited += self._PROGRESS_INTERVAL
                if waited < self._IMAGE_TIMEOUT:
                    logger.info(f"图片生成中，已等待 {waited} 秒")
                    self._send_text_message(
                        chat_id,
                        f"⏳ 图片正在生成中（已等待 {waited} 秒）…",
                    )
                else:
                    logger.warning(f"图片生成超时（超过 {self._IMAGE_TIMEOUT} 秒）")
                    self._send_text_message(
                        chat_id,
                        f"❌ 图片生成超时（超过 {self._IMAGE_TIMEOUT} 秒），请稍后重试",
                    )
                    return

            if error:
                raise error[0]

            bio = result[0]
            logger.info(
                f"图片生成完成: {bio.name} ({len(bio.getvalue())} bytes)"
            )

            # 上传图片到飞书
            image_key = self._upload_image(bio)
            if not image_key:
                self._send_text_message(
                    chat_id, "❌ 图片上传到飞书失败，请稍后重试"
                )
                return

            logger.info(f"图片上传成功: image_key={image_key}")

            # 发送图片消息
            self._send_image_message(chat_id, image_key)

        except Exception as e:
            logger.exception("图片生成/发送失败")
            self._send_text_message(
                chat_id, f"❌ 图片生成失败: {e}"
            )

    def _download_feishu_image(self, image_key: str) -> Optional[ImageInput]:
        """
        从飞书下载图片，返回 ImageInput 对象。

        Args:
            image_key: 飞书图片 key

        Returns:
            ImageInput 对象，失败返回 None
        """
        try:
            req = (
                GetImageRequest.builder()
                .image_key(image_key)
                .build()
            )
            resp: GetImageResponse = self._api_client.im.v1.image.get(req)

            if not resp.success():
                logger.error(
                    f"下载图片失败: code={resp.code}, msg={resp.msg}, "
                    f"log_id={resp.get_log_id()}"
                )
                return None

            # resp.data.file 是文件流
            image_bytes = resp.data.file.read()
            if not image_bytes:
                logger.error("下载图片内容为空")
                return None

            # 根据图片头部猜测格式
            media_type = _detect_media_type(image_bytes)
            logger.info(
                f"图片下载成功: image_key={image_key}, "
                f"size={len(image_bytes)} bytes, media_type={media_type}"
            )
            return ImageInput(image_bytes=image_bytes, media_type=media_type)

        except Exception as e:
            logger.exception(f"下载图片异常: {e}")
            return None

    def _download_message_resource(self, message_id: str, file_key: str) -> Optional[ImageInput]:
        """通过消息资源接口下载 post 消息中的图片（需要 message_id）。"""
        try:
            from lark_oapi.api.im.v1 import GetMessageResourceRequest, GetMessageResourceResponse
            req = (
                GetMessageResourceRequest.builder()
                .message_id(message_id)
                .file_key(file_key)
                .type("image")
                .build()
            )
            resp: GetMessageResourceResponse = self._api_client.im.v1.message_resource.get(req)
            if not resp.success():
                logger.error(
                    f"下载消息资源失败: code={resp.code}, msg={resp.msg}, "
                    f"message_id={message_id}, file_key={file_key}"
                )
                return None
            image_bytes = resp.file.read()
            if not image_bytes:
                logger.error("下载消息资源内容为空")
                return None
            media_type = _detect_media_type(image_bytes)
            logger.info(f"消息资源下载成功: file_key={file_key}, size={len(image_bytes)} bytes")
            return ImageInput(image_bytes=image_bytes, media_type=media_type)
        except Exception as e:
            logger.exception(f"下载消息资源异常: {e}")
            return None

    def _upload_image(self, image_bio: io.BytesIO) -> Optional[str]:
        """
        将图片上传到飞书，返回 image_key。

        Args:
            image_bio: 图片的 BytesIO 对象（需有 .name 属性标识格式）

        Returns:
            image_key 字符串，失败返回 None
        """
        try:
            req = (
                CreateImageRequest.builder()
                .request_body(
                    CreateImageRequestBody.builder()
                    .image_type("message")
                    .image(image_bio)
                    .build()
                )
                .build()
            )

            resp: CreateImageResponse = self._api_client.im.v1.image.create(req)

            if not resp.success():
                logger.error(
                    f"上传图片失败: code={resp.code}, msg={resp.msg}, "
                    f"log_id={resp.get_log_id()}"
                )
                return None

            return resp.data.image_key

        except Exception as e:
            logger.exception(f"上传图片异常: {e}")
            return None

    # ── 消息发送 ──────────────────────────────────────────────────────────────

    def _send_processing_message(self, chat_id: str) -> None:
        """发送「正在生成」提示消息。"""
        content = json.dumps({"text": "🎨 正在生成图片，请稍候…"})

        req = (
            CreateMessageRequest.builder()
            .receive_id_type("chat_id")
            .request_body(
                CreateMessageRequestBody.builder()
                .receive_id(chat_id)
                .msg_type("text")
                .content(content)
                .build()
            )
            .build()
        )

        resp: CreateMessageResponse = self._api_client.im.v1.message.create(req)

        if resp.success():
            logger.debug(f"处理中消息已发送: chat_id={chat_id}")
        else:
            logger.warning(
                f"发送处理中消息失败: code={resp.code}, msg={resp.msg}"
            )

    def _send_image_message(self, chat_id: str, image_key: str) -> None:
        """向指定会话发送图片消息。"""
        content = json.dumps({"image_key": image_key})

        req = (
            CreateMessageRequest.builder()
            .receive_id_type("chat_id")
            .request_body(
                CreateMessageRequestBody.builder()
                .receive_id(chat_id)
                .msg_type("image")
                .content(content)
                .build()
            )
            .build()
        )

        resp: CreateMessageResponse = self._api_client.im.v1.message.create(req)

        if resp.success():
            logger.info(f"图片消息发送成功: chat_id={chat_id}")
        else:
            logger.error(
                f"发送图片消息失败: code={resp.code}, msg={resp.msg}, "
                f"log_id={resp.get_log_id()}"
            )

    def _send_text_message(
        self, chat_id: str, text: str, msg_type: str = "text"
    ) -> None:
        """
        向指定会话发送消息。

        Args:
            chat_id: 会话 ID
            text: 消息内容（纯文本或 markdown）
            msg_type: "text"（纯文本）或 "interactive"（富文本卡片）
        """
        if msg_type == "interactive":
            card = {
                "schema": "2.0",
                "header": {
                    "title": {
                        "tag": "plain_text",
                        "content": "🤖 Claude Image Bot",
                    },
                    "template": "blue",
                },
                "body": {
                    "elements": [
                        {
                            "tag": "markdown",
                            "content": text,
                        }
                    ]
                },
            }
            content = json.dumps(card, ensure_ascii=False)
            actual_msg_type = "interactive"
        else:
            content = json.dumps({"text": text})
            actual_msg_type = "text"

        req = (
            CreateMessageRequest.builder()
            .receive_id_type("chat_id")
            .request_body(
                CreateMessageRequestBody.builder()
                .receive_id(chat_id)
                .msg_type(actual_msg_type)
                .content(content)
                .build()
            )
            .build()
        )

        resp: CreateMessageResponse = self._api_client.im.v1.message.create(req)

        if not resp.success():
            logger.error(
                f"发送消息失败: code={resp.code}, msg={resp.msg}, "
                f"log_id={resp.get_log_id()}"
            )


# ── 工具函数 ──────────────────────────────────────────────────────────────────

def _detect_media_type(image_bytes: bytes) -> str:
    """根据图片文件头部魔数检测 MIME 类型。"""
    if image_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if image_bytes[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if image_bytes[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"  # 默认
