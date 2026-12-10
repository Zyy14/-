from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from dotenv import load_dotenv

from .client import DEFAULT_ENDPOINT, CodeupApiError, CodeupClient


ACCESS_LEVEL_NAMES = {20: "浏览者", 30: "开发者", 40: "管理员"}


@dataclass(frozen=True)
class RepositoryTarget:
    repository_id: str
    organization_id: str | None = None
    source: str = ""


def parse_repository_target(value: str) -> RepositoryTarget:
    """Extract Codeup repository and organization IDs from an ID or browser URL."""
    raw = value.strip()
    if not raw:
        raise ValueError("代码库地址不能为空")
    if not re.match(r"^[a-z][a-z0-9+.-]*://", raw, re.IGNORECASE):
        return RepositoryTarget(repository_id=raw, source=raw)

    parsed = urlsplit(raw)
    if not parsed.netloc:
        raise ValueError(f"无法解析代码库地址：{raw}")
    query = parse_qs(parsed.query)
    organization_id = _first_query_value(query, "organizationId", "organization_id", "orgId")
    repository_id = _first_query_value(query, "repositoryId", "repository_id", "repoId")
    segments = [unquote(item) for item in parsed.path.split("/") if item]
    lowered = [item.lower() for item in segments]
    if not organization_id:
        organization_id = _value_after_label(segments, lowered, "organization")
    if not repository_id:
        repository_id = _value_after_label(segments, lowered, "repository", "repo")
    if not repository_id:
        numeric_segments = [item for item in segments if item.isdigit()]
        if numeric_segments:
            repository_id = numeric_segments[-1]
    if not organization_id and parsed.netloc.lower().startswith("codeup.") and segments:
        organization_id = segments[0]
    if not repository_id and parsed.netloc.lower().startswith("codeup."):
        if len(segments) < 2:
            raise ValueError(f"无法从代码库地址解析仓库路径：{raw}")
        repository_id = "/".join(segments[1:])
    if not repository_id:
        raise ValueError(
            f"无法从代码库地址解析数字 repositoryId：{raw}；请使用云效详情页地址或直接传代码库 ID"
        )
    if repository_id.lower().endswith(".git"):
        repository_id = repository_id[:-4]
    return RepositoryTarget(repository_id, organization_id, raw)


def _first_query_value(query: dict[str, list[str]], *names: str) -> str | None:
    for name in names:
        values = query.get(name)
        if values and values[0].strip():
            return values[0].strip()
    return None


def _value_after_label(
    segments: list[str], lowered: list[str], *labels: str
) -> str | None:
    for label in labels:
        try:
            index = lowered.index(label.lower())
        except ValueError:
            continue
        if index + 1 < len(segments) and segments[index + 1].strip():
            return segments[index + 1].strip()
    return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="将一个阿里云账号批量添加为多个 Codeup 代码库的成员（默认仅预览）"
    )
    parser.add_argument(
        "repositories",
        nargs="*",
        metavar="REPOSITORY_URL",
        help="Codeup 代码库地址；也兼容直接传代码库 ID，可一次传入多个",
    )
    parser.add_argument(
        "--repository-id",
        "--project-id",
        action="append",
        default=[],
        help="代码库地址或 ID；可重复指定",
    )
    parser.add_argument(
        "--projects-file",
        action="append",
        default=[],
        type=Path,
        help="代码库地址文件，每行一个；可重复指定",
    )
    parser.add_argument(
        "--user-id",
        "--userid",
        help="要添加的阿里云账号 ID（aliyunPk）；未指定时读取 CODEUP_USER_ID",
    )
    parser.add_argument(
        "--organization-id",
        help="云效企业 ID；默认读取 CODEUP_ORGANIZATION_ID",
    )
    parser.add_argument(
        "--access-level",
        type=int,
        choices=sorted(ACCESS_LEVEL_NAMES),
        default=30,
        help="成员权限：20=浏览者，30=开发者，40=管理员（默认：30）",
    )
    parser.add_argument(
        "--access-token-env",
        default="CODEUP_ACCESS_TOKEN",
        help="个人访问令牌所在的环境变量（默认：CODEUP_ACCESS_TOKEN）",
    )
    parser.add_argument(
        "--endpoint",
        help="Codeup API 地址；默认读取 CODEUP_ENDPOINT，未设置时使用杭州端点",
    )
    parser.add_argument(
        "--timeout", type=float, default=30.0, help="单个请求超时秒数（默认：30）"
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="实际添加成员；不指定时只输出预览，不访问 Codeup",
    )
    return parser


def load_repository_values(
    positional: list[str], repeated: list[str], files: list[Path]
) -> list[str]:
    candidates = [*positional, *repeated]
    for path in files:
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            value = line.strip()
            if value and not value.startswith("#"):
                candidates.append(value)

    repository_values: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        value = candidate.strip()
        markdown_match = re.match(r"^\[[^]]*\]\((https?://[^)]+)\)$", value)
        if markdown_match:
            value = markdown_match.group(1)
        if value and value not in seen:
            repository_values.append(value)
            seen.add(value)
    return repository_values


def load_repository_ids(
    positional: list[str], repeated: list[str], files: list[Path]
) -> list[str]:
    """Backward-compatible helper retaining the old public test/API name."""
    return load_repository_values(positional, repeated, files)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    load_dotenv(override=False)
    try:
        repository_values = load_repository_values(
            args.repositories, args.repository_id, args.projects_file
        )
    except OSError as exc:
        print(f"读取代码库 ID 失败：{exc}", file=sys.stderr)
        return 2

    if not repository_values:
        print("错误：请传入至少一个代码库地址或 ID", file=sys.stderr)
        return 2
    try:
        targets = [parse_repository_target(value) for value in repository_values]
    except ValueError as exc:
        print(f"代码库地址错误：{exc}", file=sys.stderr)
        return 2
    repository_ids = [target.repository_id for target in targets]
    url_organizations = {
        target.organization_id for target in targets if target.organization_id
    }
    if len(url_organizations) > 1:
        print("错误：传入的代码库地址属于不同的 Codeup 企业", file=sys.stderr)
        return 2
    user_id = (args.user_id or os.environ.get("CODEUP_USER_ID", "")).strip()
    if not user_id or "," in user_id:
        print(
            "错误：请通过 --user-id 或 CODEUP_USER_ID 设置单个阿里云账号 ID",
            file=sys.stderr,
        )
        return 2
    if args.timeout <= 0:
        print("错误：--timeout 必须大于 0", file=sys.stderr)
        return 2

    preview = {
        "mode": "apply" if args.apply else "dry-run",
        "user_id": user_id,
        "access_level": args.access_level,
        "access_level_name": ACCESS_LEVEL_NAMES[args.access_level],
        "repository_count": len(repository_ids),
        "repository_ids": repository_ids,
        "repository_sources": repository_values,
    }
    if not args.apply:
        print(json.dumps(preview, ensure_ascii=False, indent=2))
        return 0

    organization_id = (
        args.organization_id
        or next(iter(url_organizations), None)
        or os.environ.get("CODEUP_ORGANIZATION_ID", "")
    ).strip()
    access_token = os.environ.get(args.access_token_env, "").strip()
    endpoint = (
        args.endpoint
        or os.environ.get("CODEUP_ENDPOINT", "")
        or DEFAULT_ENDPOINT
    )
    if not organization_id:
        print(
            "错误：请通过 --organization-id 或 CODEUP_ORGANIZATION_ID 设置云效企业 ID",
            file=sys.stderr,
        )
        return 2
    if not access_token:
        print(f"错误：环境变量 {args.access_token_env} 未设置", file=sys.stderr)
        return 2

    try:
        client = CodeupClient(
            organization_id,
            access_token,
            endpoint=endpoint,
            timeout=args.timeout,
        )
    except ValueError as exc:
        print(f"Codeup 配置错误：{exc}", file=sys.stderr)
        return 2

    results: list[dict[str, str]] = []
    failed = 0
    for repository_id in repository_ids:
        try:
            target = targets[len(results)]
            if not repository_id.isdigit() and target.organization_id:
                repository_id = f"{target.organization_id}/{repository_id}"
            client.add_repository_member(
                repository_id, user_id, access_level=args.access_level
            )
            results.append(
                {
                    "repository_id": repository_id,
                    "source": target.source,
                    "status": "success",
                }
            )
        except (CodeupApiError, ValueError) as exc:
            failed += 1
            results.append(
                {
                    "repository_id": repository_id,
                    "source": targets[len(results)].source,
                    "status": "failed",
                    "error": str(exc),
                }
            )

    print(
        json.dumps(
            {
                **preview,
                "success_count": len(repository_ids) - failed,
                "failed_count": failed,
                "results": results,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
