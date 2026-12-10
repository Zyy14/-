from __future__ import annotations

import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "static" / "collage_contract.js"


def _run_contract(expression: str):
    script = f"""
const contract = require({json.dumps(str(CONTRACT))});
const result = {expression};
process.stdout.write(JSON.stringify(result));
"""
    completed = subprocess.run(
        ["node", "-e", script], check=True, capture_output=True, text=True,
    )
    return json.loads(completed.stdout)


def test_collage_contract_validates_ordered_distinct_source_pages():
    expression = """({
  valid: contract.validateConfig([{id: 'tpl', need: 3}], {
    template_id: 'tpl', source_pages: [3, 1, 2], options: {}
  }),
  duplicate: contract.validateConfig([{id: 'tpl', need: 3}], {
    template_id: 'tpl', source_pages: [1, 1, 2], options: {}
  }),
  short: contract.validateConfig([{id: 'tpl', need: 3}], {
    template_id: 'tpl', source_pages: [1, 2], options: {}
  })
})"""

    assert _run_contract(expression) == {
        "valid": "",
        "duplicate": "每个素材位必须选择不同截图",
        "short": "模板需要 3 张截图",
    }


def test_collage_contract_designer_template_allows_fewer_source_pages():
    expression = """({
  short: contract.validateConfig([{id: 'tpl', need: 4, engine: 'designer_ai'}], {
    template_id: 'tpl', source_pages: [1, 2], options: {}
  }),
  duplicate: contract.validateConfig([{id: 'tpl', need: 4, engine: 'designer_ai'}], {
    template_id: 'tpl', source_pages: [1, 1], options: {}
  }),
  handwritten: contract.validateConfig([{id: 'tpl', need: 4}], {
    template_id: 'tpl', source_pages: [1, 2], options: {}
  })
})"""

    assert _run_contract(expression) == {
        "short": "",
        "duplicate": "每个素材位必须选择不同截图",
        "handwritten": "模板需要 4 张截图",
    }


def test_collage_contract_random_config_skips_source_page_validation():
    expression = """contract.validateConfig(
  [{id: 'tpl', need: 3}], {random: true}
)"""

    assert _run_contract(expression) == ""


def test_collage_contract_builds_nested_payload_without_mutating_standard_payload():
    expression = """(() => {
  const standard = {project_ids: ['p1', 'p2'], variants: 2, model: null};
  const config = {template_id: 'tpl', source_pages: [3, 1], options: {parallel: true}};
  const payload = contract.requestPayload(standard, config);
  return {payload, standard};
})()"""

    assert _run_contract(expression) == {
        "payload": {
            "project_ids": ["p1", "p2"],
            "variants": 2,
            "model": None,
            "engine": "collage",
            "collage": {
                "template_id": "tpl",
                "source_pages": [3, 1],
                "options": {"parallel": True},
            },
        },
        "standard": {"project_ids": ["p1", "p2"], "variants": 2, "model": None},
    }


def test_collage_contract_groups_dynamic_artifacts_by_set_and_position():
    expression = """contract.resultRows([
  {ok: true, engine: 'collage', batch: 'b2', variant: 1, position: 3, rel_path: '03.png', template_id: 'tpl'},
  {ok: true, engine: 'standard', batch: 'b2', variant: 1, page_index: 1},
  {ok: true, engine: 'collage', batch: 'b2', variant: 1, position: 1, rel_path: '01.png', template_id: 'tpl'},
  {ok: false, engine: 'collage', batch: 'b2', variant: 2, position: 1},
  {ok: true, engine: 'collage', batch: 'b2', variant: 1, position: 2, rel_path: '02.png', template_id: 'tpl'}
]).map((row) => ({
  engine: row.engine,
  batch: row.batch,
  variant: row.variant,
  paths: row.cells.map((cell) => cell.rel_path)
}))"""

    assert _run_contract(expression) == [{
        "engine": "collage",
        "batch": "b2",
        "variant": 1,
        "paths": ["01.png", "02.png", "03.png"],
    }]


def test_collage_contract_formats_warning_step_and_fallback_details():
    expression = """contract.warningDetails([{
  message: 'used fallback', step_id: 'hero', fallback: 'pil'
}, {
  message: 'provider unavailable', step_id: 'background'
}])"""

    assert _run_contract(expression) == [
        "used fallback (step_id: hero; fallback: pil)",
        "provider unavailable (step_id: background)",
    ]


def test_collage_contract_uses_diagnostic_code_when_warning_message_is_empty():
    expression = """contract.warningDetails([{
  message: '', code: 'screen_photo_not_found', stage: 'shot3',
  retryable: false, fallback: 'original_screenshot'
}])"""

    assert _run_contract(expression) == [
        "screen_photo_not_found (stage: shot3; fallback: original_screenshot; retryable: false)",
    ]


def test_collage_contract_never_stringifies_an_unlabelled_warning_object():
    expression = """contract.warningDetails([{
  message: '', stage: 'render', step_id: 'hero', fallback: 'pil'
}])"""

    assert _run_contract(expression) == [
        "模板生成警告 (stage: render; step_id: hero; fallback: pil)",
    ]


def test_collage_warning_trigger_is_button_and_opens_formatted_details():
    expression = """(() => {
  class FakeElement {
    constructor(tagName) {
      this.tagName = tagName.toUpperCase();
      this.listeners = {};
      this.attributes = {};
    }
    addEventListener(name, listener) { this.listeners[name] = listener; }
    setAttribute(name, value) { this.attributes[name] = value; }
    click() { this.listeners.click({stopPropagation() {}}); }
  }
  const document = {createElement: (tagName) => new FakeElement(tagName)};
  let opened = null;
  if (typeof contract.createWarningTrigger !== 'function') return {missing: true};
  const trigger = contract.createWarningTrigger(document, [{
    message: 'used fallback', step_id: 'hero', fallback: 'pil'
  }, {
    message: 'provider unavailable', step_id: 'background'
  }], (details) => { opened = details; });
  trigger.click();
  return {
    tagName: trigger.tagName,
    type: trigger.type,
    text: trigger.textContent,
    ariaLabel: trigger.attributes['aria-label'],
    opened,
  };
})()"""

    assert _run_contract(expression) == {
        "tagName": "BUTTON",
        "type": "button",
        "text": "⚠ 2",
        "ariaLabel": "查看 2 条模板生成警告",
        "opened": [
            "used fallback (step_id: hero; fallback: pil)",
            "provider unavailable (step_id: background)",
        ],
    }


def test_collage_pending_and_completed_rows_share_the_same_grid_class():
    expression = """(() => {
  if (typeof contract.resultGridClass !== 'function') return {missing: true};
  return {
    pending: contract.resultGridClass('collage'),
    completed: contract.resultGridClass('collage'),
    standard: contract.resultGridClass('standard')
  };
})()"""

    assert _run_contract(expression) == {
        "pending": "results-row-grid collage-results-row-grid",
        "completed": "results-row-grid collage-results-row-grid",
        "standard": "results-row-grid",
    }


def test_collage_contract_normalizes_template_preview_navigation():
    expression = """({
  wrapped: contract.previewState([
    {label: 'A', url: '/a'}, {label: 'B', url: '/b'}
  ], 2),
  previous: contract.previewState([
    {label: 'A', url: '/a'}, {label: 'B', url: '/b'}
  ], -1),
  empty: contract.previewState([], 4)
})"""

    assert _run_contract(expression) == {
        "wrapped": {
            "index": 0, "total": 2,
            "current": {"label": "A", "url": "/a"},
            "hasNavigation": True,
        },
        "previous": {
            "index": 1, "total": 2,
            "current": {"label": "B", "url": "/b"},
            "hasNavigation": True,
        },
        "empty": {
            "index": 0, "total": 0, "current": None, "hasNavigation": False,
        },
    }


def test_collage_ui_wires_contract_and_set_rerun_route():
    html = (ROOT / "templates" / "index.html").read_text(encoding="utf-8")
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")

    assert "collage_contract.js" in html
    assert 'data-engine="standard" aria-pressed="true"' in html
    assert "window.CollageContract.requestPayload" in script
    assert "window.CollageContract.resultRows" in script
    assert "fetch('/api/collage/rerun'," in script
    assert "fetch('/api/collage/retry_page'," in script
    assert "designer-page-retry" in script
    assert "use_snapshot: true" in script
    assert "重试失败方案" in script


def test_batch_generation_has_independent_standard_or_random_template_mode():
    html = (ROOT / "templates" / "index.html").read_text(encoding="utf-8")
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")

    assert 'id="batch-generation-mode"' in html
    assert 'data-batch-engine="standard"' in html
    assert 'data-batch-engine="random-collage"' in html
    assert "let batchGenerationMode = 'standard';" in script
    assert "selectedBatchGenerationMode()" in script
    assert "const batchMode = selectedBatchGenerationMode();" in script
    assert "batchMode === 'random-collage'" in script
    assert "Promise.allSettled(projectIds.map" in script
    assert "project_ids: [pid]" in script


def test_collage_ui_exposes_accessible_template_preview_dialog():
    html = (ROOT / "templates" / "index.html").read_text(encoding="utf-8")

    assert 'id="collage-preview-trigger"' in html
    assert 'id="collage-template-preview"' in html
    assert 'role="dialog"' in html
    assert 'aria-modal="true"' in html
    assert 'id="collage-preview-image"' in html
    assert 'id="collage-preview-count"' in html
