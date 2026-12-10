"""Logo 生产结果的下载文件名与一键打包。"""
from __future__ import annotations

import zipfile
from io import BytesIO

import pytest
from PIL import Image


@pytest.fixture
def client():
    import app
    app.app.config.update(TESTING=True)
    return app.app.test_client()


def test_output_filename_uses_app_name_logo():
    from core.logo_prompt_v2.naming import logo_archive_filename, logo_output_filename

    assert logo_output_filename("萌宠", 1, "png") == "萌宠-logo-1.png"
    assert logo_output_filename("A/B:C", 2, "png") == "A_B_C-logo-2.png"
    assert logo_output_filename("   ", 3, "png") == "logo-3.png"
    assert logo_archive_filename("萌宠") == "萌宠-logo.zip"
    assert logo_archive_filename("   ") == "logo.zip"
    from core.logo_prompt_v2.naming import safe_logo_download_name
    assert safe_logo_download_name("../萌宠-logo-1.png", "png") == "萌宠-logo-1.png"
    assert safe_logo_download_name("萌宠-logo-1.png\r\nSet-Cookie: x", "png") == "萌宠-logo-1.png_Set-Cookie_ x.png"


def test_job_download_zips_outputs_with_app_prefix(client, tmp_path, monkeypatch):
    import web.logo_prompt_v2 as module

    png = tmp_path / "logo.png"
    Image.new("RGB", (2, 2), "red").save(png)

    class FakeGeneration:
        def get(self, job_id):
            assert job_id == "gen_1"
            return {
                "job_id": "gen_1",
                "outputs": [
                    {"asset_id": "asset_" + "a" * 32, "index": 1, "app_name": "萌宠", "extension": "png"},
                    {"asset_id": "asset_" + "b" * 32, "index": 2, "app_name": "萌宠", "extension": "png"},
                    {"asset_id": "asset_" + "c" * 32, "index": 1, "app_name": "萌宠", "extension": "png"},
                ],
            }

    monkeypatch.setattr(module, "generation", FakeGeneration())
    monkeypatch.setattr(module.assets, "locate", lambda asset_id: ({"extension": "png"}, png))
    response = client.get("/api/logo-production/jobs/gen_1/download")
    assert response.status_code == 200
    assert "attachment" in response.headers.get("Content-Disposition", "")
    names = zipfile.ZipFile(BytesIO(response.data)).namelist()
    assert names == ["萌宠-logo-1.png", "萌宠-logo-1_2.png", "萌宠-logo-2.png"]
    disposition = response.headers.get("Content-Disposition", "")
    assert "萌宠-logo.zip" in disposition or "%E8%90%8C%E5%AE%A0-logo.zip" in disposition


def test_single_image_download_uses_utf8_content_disposition(client, tmp_path, monkeypatch):
    # 回归：单张下载以前只靠 <a download="中文名">。Chrome 会把这个名字按 Latin-1
    # 存盘，中文就变成乱码。下载必须由响应头 filename* 用 UTF-8 给出。
    import web.logo_prompt_v2 as module

    png = tmp_path / "asset.png"
    Image.new("RGB", (2, 2), "red").save(png)
    asset_id = "asset_" + "a" * 32
    monkeypatch.setattr(
        module.assets, "locate", lambda asset_id: ({"extension": "png", "media_type": "image/png"}, png),
    )
    response = client.get(f"/api/logo-production/assets/{asset_id}?name=萌宠-logo-1.png")
    disposition = response.headers.get("Content-Disposition", "")
    assert response.status_code == 200
    assert disposition.lower().startswith("attachment")
    assert "filename*=UTF-8''" in disposition
    assert "%E8%90%8C%E5%AE%A0-logo-1.png" in disposition
    plain = disposition.split("filename*", 1)[0]
    assert "萌宠" not in plain


def test_single_image_preview_stays_inline(client, tmp_path, monkeypatch):
    import web.logo_prompt_v2 as module

    png = tmp_path / "asset.png"
    Image.new("RGB", (2, 2), "red").save(png)
    asset_id = "asset_" + "b" * 32
    monkeypatch.setattr(
        module.assets, "locate", lambda asset_id: ({"extension": "png", "media_type": "image/png"}, png),
    )
    response = client.get(f"/api/logo-production/assets/{asset_id}")
    disposition = response.headers.get("Content-Disposition", "")
    assert response.status_code == 200
    assert not disposition.lower().startswith("attachment")


def test_job_download_missing_outputs_is_404(client, monkeypatch):
    import web.logo_prompt_v2 as module

    class FakeGeneration:
        def get(self, job_id):
            return {"job_id": job_id, "outputs": []}

    monkeypatch.setattr(module, "generation", FakeGeneration())
    response = client.get("/api/logo-production/jobs/gen_empty/download")
    assert response.status_code == 404
