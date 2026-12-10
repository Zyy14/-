from fastapi.testclient import TestClient

from backend.app.main import app


def client() -> TestClient:
    return TestClient(app)


def test_health_and_meta() -> None:
    with client() as api:
        health = api.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        meta = api.get("/api/modules/registration/meta").json()
        assert meta["title"] == "注册状态"
        assert len(meta["fields"]) == 40
        assert [item["field"] for item in meta["fixed_filters"]] == [
            "审核月份",
            "当前进度",
        ]

        material_meta = api.get("/api/modules/materials/meta").json()
        assert material_meta["eligible_record_count"] == 208
        assert len(material_meta["fields"]) == 50
        assert [item["field"] for item in material_meta["fixed_filters"]] == [
            "提审月份",
            "审核状态",
        ]
        material_months = {
            option["value"]
            for option in material_meta["fixed_filters"][0]["options"]
        }
        assert {"26年8月", "26年9月"}.issubset(material_months)
        month_options = {
            option["value"]
            for option in meta["fixed_filters"][0]["options"]
        }
        assert month_options == {
            "26年5月",
            "26年6月",
            "26年7月",
            "26年8月",
            "26年9月",
            "__empty__",
        }

        blank_months = api.post(
            "/api/modules/registration/query",
            json={"months": ["__empty__"], "page_size": 20},
        ).json()
        assert blank_months["total"] == 7

        overview = api.get("/api/overview").json()
        counts = {
            item["module"]: item["visible_record_count"]
            for item in overview["modules"]
        }
        assert counts == {"registration": 718, "materials": 208}


def test_registration_fixed_and_advanced_filters() -> None:
    with client() as api:
        months = api.post(
            "/api/modules/registration/query",
            json={"months": ["26年8月", "26年9月"], "page_size": 5},
        )
        assert months.status_code == 200
        payload = months.json()
        assert payload["total"] == 588
        assert payload["stats"]["total"] == payload["total"]
        assert payload["stats"]["success"] == 133
        assert payload["stats"]["completed"] == 3
        assert payload["stats"]["needs_attention"] == 75
        assert payload["stats"]["registered_total"] == 212
        assert payload["stats"]["available"] == 132
        assert payload["stats"]["available_no_website"] == 78
        assert payload["stats"]["success_status_counts"] == {
            "完成企业验证": 3,
            "完成官网验证": 3,
            "完成手机号验证": 0,
            "完成开发者验证": 127,
        }

        for category, expected in (
            ("success", 133),
            ("failure", 75),
            ("available", 132),
        ):
            filtered_by_category = api.post(
                "/api/modules/registration/query",
                json={
                    "months": ["26年8月", "26年9月"],
                    "registration_category": category,
                    "page_size": 20,
                },
            ).json()
            assert filtered_by_category["total"] == expected
            # Category cards remain fixed to the pre-category filter scope.
            assert filtered_by_category["stats"]["total"] == 588
        assert len(payload["items"]) == 5

        filtered = api.post(
            "/api/modules/registration/query",
            json={
                "months": ["26年8月", "26年9月"],
                "progress": ["完成开发者验证"],
                "filters": [
                    {
                        "field": "安全等级",
                        "operator": "is_any",
                        "values": ["高安全"],
                    }
                ],
                "page_size": 20,
            },
        )
        assert filtered.status_code == 200
        filtered_payload = filtered.json()
        assert filtered_payload["total"] > 0
        assert filtered_payload["stats"]["total"] == filtered_payload["total"]
        for item in filtered_payload["items"]:
            assert item["values"]["审核月份"] in {"26年8月", "26年9月"}
            assert "完成开发者验证" in item["values"]["当前进度"]


def test_link_and_attachment_option_filters() -> None:
    with client() as api:
        linked = api.post(
            "/api/modules/materials/query",
            json={
                "filters": [
                    {
                        "field": "关联开发者账号",
                        "operator": "is_any",
                        "values": ["已关联"],
                    }
                ],
                "page_size": 10,
            },
        ).json()
        assert linked["total"] == 208

        unlinked = api.post(
            "/api/modules/materials/query",
            json={
                "filters": [
                    {
                        "field": "关联开发者账号",
                        "operator": "is_any",
                        "values": ["未关联"],
                    }
                ],
                "page_size": 10,
            },
        ).json()
        assert unlinked["total"] == 0


def test_material_eligibility_and_required_stats() -> None:
    with client() as api:
        response = api.post(
            "/api/modules/materials/query",
            json={"statuses": ["过审"], "page_size": 100},
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 64
        assert payload["stats"]["submitted"] == 14
        assert payload["stats"]["approved"] == 64
        assert payload["stats"]["delisted"] == 24
        assert payload["stats"]["rejected"] == 0
        assert payload["stats"]["eligible_total"] == 208
        for item in payload["items"]:
            values = item["values"]
            assert str(values.get("应用名称") or "").strip()
            assert values.get("关联开发者账号")


def test_material_submission_month_filter() -> None:
    with client() as api:
        response = api.post(
            "/api/modules/materials/query",
            json={
                "months": ["26年8月", "26年9月"],
                "page_size": 100,
            },
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["total"] == 123
        assert payload["stats"]["eligible_total"] == 208
        for item in payload["items"]:
            assert item["values"]["提审月份"] in {"26年8月", "26年9月"}


def test_pagination_and_search() -> None:
    with client() as api:
        page = api.post(
            "/api/modules/registration/query",
            json={"q": "DEMO-0001", "page": 1, "page_size": 10},
        )
        payload = page.json()
        assert payload["total"] == 1
        assert payload["items"][0]["values"]["账号"] == "DEMO-0001"

        second_page = api.post(
            "/api/modules/materials/query",
            json={"page": 2, "page_size": 10, "sort_field": "原料编号"},
        ).json()
        assert second_page["page"] == 2
        assert len(second_page["items"]) == 10


def test_unknown_module() -> None:
    with client() as api:
        assert api.get("/api/modules/nope/meta").status_code == 404


def test_field_options_and_presets() -> None:
    with client() as api:
        options = api.get(
            "/api/modules/registration/field-options",
            params={"field": "账号", "q": "DEMO-0001", "limit": 1000},
        ).json()
        assert options["field"] == "账号"
        assert "items" in options

        initial = api.get("/api/modules/registration/filters").json()
        assert "config" in initial
        assert isinstance(initial["saved"], bool)

        preset = {
            "fields": [
                {"field": "审核月份", "values": ["26年8月", "26年9月"]},
                {"field": "安全等级", "values": ["高安全"]},
            ]
        }
        saved = api.post("/api/modules/registration/filters", json=preset)
        assert saved.status_code == 200
        assert saved.json()["saved"] is True
        reread = api.get("/api/modules/registration/filters").json()
        assert reread["saved"] is True
        assert reread["config"]["fields"][0]["field"] == "审核月份"
        assert "26年8月" in reread["config"]["fields"][0]["values"]


def test_field_filters_and_batch_accounts() -> None:
    with client() as api:
        filtered = api.post(
            "/api/modules/registration/query",
            json={
                "field_filters": [
                    {"field": "审核月份", "values": ["26年8月", "26年9月"]},
                    {"field": "当前进度", "values": ["完成开发者验证"]},
                ],
                "page_size": 10,
            },
        ).json()
        assert filtered["total"] > 0
        assert all(
            item["values"]["审核月份"] in {"26年8月", "26年9月"}
            and "完成开发者验证" in item["values"]["当前进度"]
            for item in filtered["items"]
        )

        batch = api.post(
            "/api/modules/registration/query",
            json={
                "batch_accounts": ["DEMO-0001", "NOT-EXISTS-999"],
                "months": ["26年1月"],
                "page_size": 10,
            },
        ).json()
        assert batch["batch"]["active"] is True
        assert batch["batch"]["requested"] == 2
        assert batch["batch"]["missing_accounts"] == ["NOT-EXISTS-999"]
        assert batch["total"] == batch["batch"]["matched_records"]


def test_portal_settings_roundtrip() -> None:
    with client() as api:
        initial = api.get("/api/portal/settings")
        assert initial.status_code == 200
        assert initial.json()["base_url"].startswith("http://")
        assert initial.json()["is_default"] is True

        saved = api.put(
            "/api/portal/settings",
            json={"base_url": "192.168.11.20:9000"},
        )
        assert saved.status_code == 200
        assert saved.json()["base_url"] == "http://192.168.11.20:9000"
        assert saved.json()["saved_at"]

        reread = api.get("/api/portal/settings").json()
        assert reread["base_url"] == "http://192.168.11.20:9000"
        assert reread["is_default"] is False

        invalid = api.put(
            "/api/portal/settings",
            json={"base_url": "javascript:alert(1)"},
        )
        assert invalid.status_code == 422


def test_material_query_portal_settings() -> None:
    with client() as api:
        initial = api.get("/api/portals/materials-query/settings")
        assert initial.status_code == 200
        assert initial.json()["base_url"] == "http://192.168.11.87:8765"
        assert initial.json()["is_default"] is True

        saved = api.put(
            "/api/portals/materials-query/settings",
            json={"base_url": "192.168.11.88:9001/"},
        )
        assert saved.status_code == 200
        assert saved.json()["base_url"] == "http://192.168.11.88:9001"

        reread = api.get("/api/portals/materials-query/settings").json()
        assert reread["base_url"] == "http://192.168.11.88:9001"

        missing = api.get("/api/portals/not-a-portal/settings")
        assert missing.status_code == 404
