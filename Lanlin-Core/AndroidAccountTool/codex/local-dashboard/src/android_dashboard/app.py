from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from feishu import FeishuClient

from .config import DashboardSettings
from .db import Database
from .migrations import apply_migrations
from .repositories import SessionRepository, SnapshotRepository
from .routes.auth import router as auth_router
from .routes.dashboard import router as dashboard_router
from .routes.sync import router as sync_router
from .routes.system import router as system_router
from .sync import SyncService
from .forward_service import ForwardTaskService, ForwardScheduleRunner, ImapMailbox, SmtpMailSender
from .forward_repository import ForwardCheckRepository, ForwardMessageRepository, SenderMailboxRepository
from .routes.system import _assign_senders_for_targets, _parse_sender_overrides
from .projection import build_projection
from .index import SnapshotIndex, normalize_text
import json


BASE = Path(__file__).parent


def create_app(
    settings: DashboardSettings | str | Path = DashboardSettings(),
    snapshot: dict[str, Any] | None = None,
    *,
    client_factory: Callable[..., FeishuClient] = FeishuClient,
) -> FastAPI:
    if not isinstance(settings, DashboardSettings):
        settings = DashboardSettings.from_env(settings)
    database = Database(settings.db_path)
    apply_migrations(database)

    _shutdown_hooks: list[Callable[[], None]] = []

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        yield
        for hook in _shutdown_hooks:
            hook()

    app = FastAPI(title="Android 账号生产看板", version="1.0.0", lifespan=lifespan)
    templates = Jinja2Templates(directory=str(BASE / "templates"))
    app.mount(
        "/static",
        StaticFiles(directory=str(BASE / "templates" / "static")),
        name="static",
    )
    app.state.settings = settings
    app.state.database = database
    app.state.templates = templates
    app.state.client_factory = client_factory
    mailbox = None
    mailbox_config = Path("local_data/forwarding_mailbox_bluedgo.json")
    if mailbox_config.exists():
        try:
            cfg = json.loads(mailbox_config.read_text(encoding="utf-8"))
            mailbox = ImapMailbox(cfg["host"], cfg["username"], cfg["password"], port=int(cfg.get("port", 993)), folder=cfg.get("folder", "INBOX"), ssl=bool(cfg.get("ssl", True)))
        except (OSError, ValueError, KeyError, TypeError):
            mailbox = None
    sender_repo = SenderMailboxRepository(database)
    def sender_factory(sender):
        from .forward_service import create_mail_sender
        return create_mail_sender({"provider": sender.provider, "host": sender.host, "port": sender.port, "use_tls": sender.use_tls})

    forward_service = ForwardTaskService(database, sender_factory=sender_factory, mailbox=mailbox, poll=(lambda uid=0: mailbox.fetch_since(uid) if mailbox else []))
    from .forward_repository import ForwardRuntimeSettingsRepository as _RtIntervalRepo
    try:
        forward_service.send_interval_seconds = float(_RtIntervalRepo(database).get_all().get("send_interval_seconds", 2))
    except (TypeError, ValueError):
        forward_service.send_interval_seconds = 2.0
    llm_provider = settings.create_llm_provider()
    if llm_provider is None:
        from .forward_repository import ForwardRuntimeSettingsRepository as _RtRepo
        from .llm_provider import create_llm_provider as _create_llm
        _rt = _RtRepo(database).get_all()
        _api_key = _rt.get("llm_api_key") or ""
        if _api_key:
            try:
                llm_provider = _create_llm(
                    _rt.get("llm_provider") or settings.llm_provider_name or "deepseek",
                    _api_key,
                    model=_rt.get("llm_model") or settings.llm_model or None,
                    base_url=_rt.get("llm_base_url") or settings.llm_base_url or None,
                )
            except Exception:
                llm_provider = None
    scenario_engine = None
    if llm_provider:
        from .scenario_engine import ScenarioEngine
        from .forward_repository import ScenarioRepository, AccountProgressRepository, MatchPhraseRepository
        scenario_engine = ScenarioEngine(
            ScenarioRepository(database),
            AccountProgressRepository(database),
            MatchPhraseRepository(database),
            llm_provider,
        )
    forward_service.scenario_engine = scenario_engine
    app.state.scenario_engine = scenario_engine
    forward_service.recover_stale_runs()
    app.state.forward_task_service = forward_service
    import secrets as _secrets
    from .forward_monitor_repository import ForwardMonitorRepository
    from .forward_repository import ForwardRuntimeSettingsRepository as _RtSettingsRepo
    _rt_settings = _RtSettingsRepo(database).get_all()
    _hb_secret = _rt_settings.get("heartbeat_secret")
    if not _hb_secret:
        _hb_secret = _secrets.token_hex(32)
        _RtSettingsRepo(database).set_many({"heartbeat_secret": _hb_secret})
    forward_service._heartbeat_secret = _hb_secret
    app.state.heartbeat_secret = _hb_secret

    snapshots = SnapshotRepository(database)

    def sync_monitors() -> dict[str, int] | None:
        """Sync forward_monitors from the latest Feishu snapshot.

        Returns created/updated counts, or None if no snapshot is available.
        Called at startup, by schedule execution, and by manual trigger.
        """
        snap = snapshots.current()
        if snap is None:
            return None
        try:
            from .forward_repository import ForwardRuntimeSettingsRepository as _SyncRt
            rt = _SyncRt(database).get_all()
            secret = rt.get("heartbeat_secret", "")
            if not secret:
                return None
            stages = [s.strip() for s in rt.get("monitor_stages", "白包通过,投放阶段").split(",") if s.strip()]
            tbl = rt.get("feishu_source_table") or "谷歌开发者账号池子"
            ef = rt.get("feishu_email_field") or "开发者邮箱"
            idx = SnapshotIndex(snap.payload)
            proj = build_projection(snap.payload)
            from .forward_monitor_repository import extract_relay_email
            relay_by_acct: dict[str, str] = {}
            for info in idx.records("谷歌账号信息表"):
                raw_relay = normalize_text(idx.field("谷歌账号信息表", info, "邮箱转发"))
                relay_val = extract_relay_email(raw_relay)
                if relay_val:
                    for linked_id in idx.linked_ids(idx.field("谷歌账号信息表", info, "关联账号")):
                        relay_by_acct[linked_id] = relay_val
            accounts: list[dict[str, Any]] = []
            for account in proj.get("accounts", []):
                acct_id = str(account.get("record_id", ""))
                source = idx.record(tbl, acct_id)
                email = normalize_text(idx.field(tbl, source, ef)) if source else ""
                if email:
                    accounts.append({
                        "target_email": email,
                        "google_account": account.get("account"),
                        "lifecycle": str(account.get("lifecycle", "")),
                        "relay_email": relay_by_acct.get(acct_id, ""),
                    })
            if not accounts:
                return {"created": 0, "updated": 0}
            return ForwardMonitorRepository(database).bulk_upsert_from_sync(
                accounts, secret, monitored_stages=stages
            )
        except Exception:
            return None

    app.state.sync_monitors = sync_monitors
    sync_monitors()

    if forward_service.acquire_lock():
        app.state.forward_mailbox_listener = forward_service.start_listener()
    else:
        app.state.forward_mailbox_listener = None

    def execute_schedule(schedule: dict[str, Any]) -> int | None:
        snapshot = snapshots.current()
        senders = sender_repo.list(sendable_only=True)
        if snapshot is None or not senders:
            return None
        from .forward_repository import ForwardRuntimeSettingsRepository as _RtRepo
        _rt = _RtRepo(database).get_all()
        if not (_rt.get("llm_api_key") or os.environ.get("LLM_API_KEY") or os.environ.get("DEEPSEEK_API_KEY")):
            return None
        scope = schedule.get("scope", {})
        selected = set(scope.get("account_ids", []))
        selected_package = str(scope.get("package_name", "")).strip()
        selected_stages = set(scope.get("stages", []))
        skip_stages = {"封号", "废弃使用", "已停用"}
        table_name = _rt.get("feishu_source_table") or "谷歌开发者账号池子"
        email_field = _rt.get("feishu_email_field") or "开发者邮箱"
        projection = build_projection(snapshot.payload)
        index = SnapshotIndex(snapshot.payload)
        sync_monitors()
        country_by_email: dict[str, str] = {}
        for gmail in index.records("Gmail池子"):
            gmail_email = normalize_text(index.field("Gmail池子", gmail, "邮箱")).casefold()
            if gmail_email and gmail_email not in country_by_email:
                country_by_email[gmail_email] = normalize_text(index.field("Gmail池子", gmail, "国家"))
        zh_regions = {"中国", "中国大陆", "香港", "澳门", "台湾", "cn", "hk", "mo", "tw"}
        candidates: list[dict[str, Any]] = []
        for account in projection.get("accounts", []):
            account_id = str(account.get("record_id", ""))
            lifecycle = str(account.get("lifecycle", ""))
            if lifecycle in skip_stages:
                continue
            if selected and account_id not in selected:
                if not selected_stages and not selected_package:
                    continue
                if selected_stages and lifecycle not in selected_stages:
                    continue
            elif not selected and selected_stages and lifecycle not in selected_stages:
                continue
            if selected_package and str(account.get("package", "")) != selected_package:
                continue
            source = index.record(table_name, account_id)
            target_email = normalize_text(index.field(table_name, source, email_field)) if source else ""
            if not target_email:
                continue
            country = country_by_email.get(target_email.casefold(), "")
            language = "zh" if not country or country.casefold() in zh_regions else "en"
            candidates.append({
                "account_id": account_id,
                "target_email": target_email,
                "google_account": account.get("account"),
                "package": account.get("package"),
                "owner": account.get("owner"),
                "lifecycle": lifecycle,
                "language": language,
                "senders": [],
                "available": True,
            })
        bindings_by_email = sender_repo.find_for_targets([item["target_email"] for item in candidates])
        counts = sender_repo.count_active_targets()
        enabled_senders = {sender.id: sender for sender in senders}
        capacities = {sender.id: counts.get(sender.id, 0) for sender in senders}
        for item in candidates:
            bindings = bindings_by_email.get(str(item["target_email"]).casefold(), [])
            item["senders"] = [binding.sender_id for binding in bindings]
            item["available"] = bool(item["senders"]) or any(
                capacities[sid] < enabled_senders[sid].max_targets for sid in capacities
            )
        rows = _assign_senders_for_targets(
            candidates,
            {item["account_id"] for item in candidates},
            _parse_sender_overrides(scope.get("sender_overrides")),
            sender_repo=sender_repo,
            enabled_senders=enabled_senders,
            capacities=capacities,
            token_kind="schedule",
            strict_overrides=False,
        )
        if not rows:
            return None
        run_id = ForwardCheckRepository(database).create_run(rows, scope=schedule.get("scope", {}), template_mode=schedule.get("template_mode", "rotate"))
        forward_service.start(run_id, templates={}, senders={sender.id: sender for sender in senders})
        return run_id

    app.state.snapshots = snapshots
    schedule_runner = ForwardScheduleRunner(database, execute_schedule)
    app.state.forward_schedule_runner = schedule_runner
    if app.state.forward_mailbox_listener is not None:
        schedule_runner.start()
    app.state.projection_cache_lock = Lock()
    app.state.projection_cache_id = object()
    app.state.projection_cache_value = None
    app.state.migration_preview_cache_id = object()
    app.state.migration_preview_cache_value = None
    app.state.developer_targets_cache_lock = Lock()
    app.state.developer_targets_cache_id = object()
    app.state.developer_targets_cache_value = None
    app.state.developer_targets_cache_time = 0.0
    app.state.developer_targets_cache_display_time = ""
    app.state.scenario_options_cache_lock = Lock()
    app.state.scenario_options_cache_value = None
    app.state.scenario_options_cache_time = 0.0
    sync_service = SyncService(
        database,
        client_factory=client_factory,
        source=settings.feishu_source,
    )
    sync_service.interrupt_running()
    app.state.sync_service = sync_service
    if snapshot is not None:
        snapshots.import_local(snapshot, actor_id=None, partial=True)

    @app.middleware("http")
    async def load_user(request: Request, call_next):
        request.state.user = SessionRepository(database).resolve(
            request.cookies.get("dashboard_session", "")
        )
        return await call_next(request)

    app.include_router(auth_router)
    app.include_router(sync_router)
    app.include_router(dashboard_router)
    app.include_router(system_router)

    _shutdown_hooks.append(forward_service.shutdown)
    if schedule_runner is not None:
        _shutdown_hooks.append(schedule_runner.shutdown)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": "1.0.0"}

    return app
