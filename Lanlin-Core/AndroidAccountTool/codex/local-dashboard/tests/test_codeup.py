from __future__ import annotations

import json

from codeup.cli import load_repository_ids, main, parse_repository_target
from codeup.client import CodeupApiError, CodeupClient


class FakeResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self.payload = payload

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return json.dumps(self.payload).encode("utf-8")


def test_client_adds_repository_member_with_expected_request() -> None:
    captured = {}

    def opener(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return FakeResponse({"success": True, "result": []})

    client = CodeupClient(
        "org-example",
        "secret-token",
        opener=opener,
        timeout=12,
    )
    payload = client.add_repository_member("12345", "998877", access_level=30)

    request = captured["request"]
    assert payload["success"] is True
    assert request.method == "POST"
    assert "/oapi/v1/codeup/organizations/org-example/repositories/12345/members" in request.full_url
    assert "accessLevel=30" in request.full_url
    assert "userId=998877" in request.full_url
    assert request.headers["X-yunxiao-token"] == "secret-token"
    assert captured["timeout"] == 12


def test_client_raises_for_api_level_failure() -> None:
    client = CodeupClient(
        "org-example",
        "secret-token",
        opener=lambda request, timeout: FakeResponse(
            {"success": False, "errorCode": "Forbidden", "errorMessage": "denied"}
        ),
    )

    try:
        client.add_repository_member("12345", "998877")
    except CodeupApiError as exc:
        assert "Forbidden denied" in str(exc)
    else:
        raise AssertionError("expected CodeupApiError")


def test_load_repository_ids_deduplicates_and_reads_files(tmp_path) -> None:
    project_file = tmp_path / "projects.txt"
    project_file.write_text("# comment\n200\n100\n\n", encoding="utf-8")

    assert load_repository_ids(["100"], ["300"], [project_file]) == [
        "100",
        "300",
        "200",
    ]


def test_load_repository_values_extracts_markdown_links(tmp_path) -> None:
    project_file = tmp_path / "projects.txt"
    project_file.write_text(
        "[Demo](https://codeup.aliyun.com/org/Demo.git)\n", encoding="utf-8"
    )
    assert load_repository_ids([], [], [project_file]) == [
        "https://codeup.aliyun.com/org/Demo.git"
    ]


def test_parse_repository_target_from_codeup_url() -> None:
    target = parse_repository_target(
        "https://devops.aliyun.com/organization/org-example/project/123/repository/456"
    )
    assert target.repository_id == "456"
    assert target.organization_id == "org-example"


def test_parse_repository_target_from_query_url() -> None:
    target = parse_repository_target(
        "https://devops.aliyun.com/code?organizationId=org-example&repositoryId=456"
    )
    assert target.repository_id == "456"
    assert target.organization_id == "org-example"


def test_parse_repository_target_from_codeup_short_url() -> None:
    target = parse_repository_target(
        "https://codeup.aliyun.com/6366640f0cd435624679b545/Orvane_flutter"
    )
    assert target.organization_id == "6366640f0cd435624679b545"
    assert target.repository_id == "Orvane_flutter"


def test_parse_repository_target_strips_git_suffix() -> None:
    target = parse_repository_target(
        "https://codeup.aliyun.com/6366640f0cd435624679b545/Jovaris-Flutter.git"
    )
    assert target.repository_id == "Jovaris-Flutter"


def test_cli_defaults_to_dry_run_without_credentials(capsys) -> None:
    status = main(["--user-id", "998877", "100", "200"])

    output = json.loads(capsys.readouterr().out)
    assert status == 0
    assert output["mode"] == "dry-run"
    assert output["repository_ids"] == ["100", "200"]
    assert output["access_level"] == 30


def test_cli_dry_run_accepts_repository_url(capsys) -> None:
    status = main(
        [
            "--user-id",
            "998877",
            "https://devops.aliyun.com/organization/org-example/repository/456",
        ]
    )
    output = json.loads(capsys.readouterr().out)
    assert status == 0
    assert output["repository_ids"] == ["456"]
    assert output["repository_sources"][0].startswith("https://")


def test_cli_reads_user_id_from_env(monkeypatch, capsys) -> None:
    monkeypatch.setenv("CODEUP_USER_ID", "998877")
    status = main(["100"])
    output = json.loads(capsys.readouterr().out)
    assert status == 0
    assert output["user_id"] == "998877"


def test_cli_apply_continues_after_repository_failure(monkeypatch, capsys) -> None:
    class FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def add_repository_member(self, repository_id, user_id, *, access_level):
            if repository_id == "200":
                raise CodeupApiError("failed example")
            return {"success": True}

    monkeypatch.setattr("codeup.cli.CodeupClient", FakeClient)
    monkeypatch.setenv("CODEUP_ACCESS_TOKEN", "secret-token")
    status = main(
        [
            "--apply",
            "--organization-id",
            "org-example",
            "--user-id",
            "998877",
            "100",
            "200",
            "300",
        ]
    )

    output = json.loads(capsys.readouterr().out)
    assert status == 1
    assert output["success_count"] == 2
    assert output["failed_count"] == 1
    assert [item["status"] for item in output["results"]] == [
        "success",
        "failed",
        "success",
    ]
