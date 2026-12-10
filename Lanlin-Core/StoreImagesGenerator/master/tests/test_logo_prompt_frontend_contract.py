from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from flask import Flask

import config
from web import logo_prompt_studio


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "static" / "logo_prompt_studio_contract.js"


def run_contract(expression: str):
    script = f"""
const studio = require({json.dumps(str(CONTRACT))});
const fixtures = {{
  wordLetterStyle() {{
    return {{
      module_type: 'dimension', schema_version: '1.0', id: 'letter_style',
      label: '文字造型', description_zh: '控制字形的视觉方向', required: true,
      options: [{{
        id: 'bubble', label: '果冻气泡字', description_zh: '圆润充气',
        prompt_fragment: 'rounded inflated jelly lettering', weight: 1.0,
        enabled: true, references: []
      }}]
    }};
  }},
  analysis() {{
    return {{
      theme: 'word', revision_id: 'word-r1',
      dimensions: [
        {{
          dimension_id: 'letter_style', label: '文字造型',
          observation_zh: '圆润有弹性的字形', confidence: 0.98,
          existing_match: {{ option_id: 'bubble', label: '果冻气泡字', similarity: 0.92 }},
          evidence: [{{ asset_id: 'asset-1', label: '字形轮廓' }}],
        }},
        {{
          dimension_id: 'outline_system', label: '描边系统',
          observation_zh: '双层白色描边', confidence: 0.88,
          suggested_option: {{
            id: 'double-white', label: '双层白描边', description_zh: '双层白色描边',
            prompt_fragment: 'double white outline around the lettering',
          }},
          evidence: [{{ asset_id: 'asset-1', label: '描边细节' }}],
        }},
        {{
          dimension_id: 'decoration', label: '装饰',
          observation_zh: '无额外装饰', confidence: 0.76,
          suggested_option: {{ id: 'sparkles', label: '星光装饰', description_zh: '少量星光', prompt_fragment: 'subtle sparkles' }},
          evidence: [],
        }},
      ],
    }};
  }},
  leftRevision() {{
    return {{
      theme: 'word', revision_id: 'word-r1',
      modules: {{
        'dimension/letter_style': {{ module_type: 'dimension', id: 'letter_style', options: [{{ id: 'bubble', label: '果冻气泡字' }}, {{ id: 'new-only', label: '新方向' }}] }},
        'dimension/outline_system': {{ module_type: 'dimension', id: 'outline_system', options: [{{ id: 'single-white', label: '单层白描边' }}] }},
      }},
    }};
  }},
  rightRevision() {{
    return {{
      theme: 'word', revision_id: 'word-r2',
      modules: {{
        'dimension/letter_style': {{ module_type: 'dimension', id: 'letter_style', options: [{{ id: 'bubble', label: '果冻气泡字' }}] }},
        'dimension/outline_system': {{ module_type: 'dimension', id: 'outline_system', options: [{{ id: 'double-white', label: '双层白描边' }}] }},
      }},
    }};
  }}
}};
const result = {expression};
process.stdout.write(JSON.stringify(result));
"""
    completed = subprocess.run(
        ["node", "-e", script], check=True, capture_output=True, text=True
    )
    return json.loads(completed.stdout)


def test_contract_creates_copies_disables_options_and_hides_numeric_weight():
    result = run_contract("""(() => {
      const original = fixtures.wordLetterStyle();
      const created = studio.createOptionDraft(original, {
        id: 'soft-ribbon', label: '软丝带字', description_zh: '像柔软丝带弯曲',
        prompt_fragment: 'soft folded ribbon lettering', frequency: 'often'
      });
      const copied = studio.copyOption(created, 'soft-ribbon', 'soft-ribbon-copy');
      const disabled = studio.setOptionEnabled(copied, 'soft-ribbon-copy', false);
      return {
        originalCount: original.options.length,
        created: created.options.at(-1),
        copied: disabled.options.at(-1),
        label: studio.frequencyLabel(created.options.at(-1).weight)
      };
    })()""")

    assert result["originalCount"] == 1
    assert result["created"] == {
        "id": "soft-ribbon",
        "label": "软丝带字",
        "description_zh": "像柔软丝带弯曲",
        "prompt_fragment": "soft folded ribbon lettering",
        "weight": 2,
        "enabled": True,
        "references": [],
    }
    assert result["copied"]["id"] == "soft-ribbon-copy"
    assert result["copied"]["enabled"] is False
    assert result["label"] == "经常"


def test_contract_sets_reference_usage_per_image_with_analysis_only_default():
    result = run_contract("""(() => {
      let option = studio.addReference({references: []}, {asset_id: 'a1', media_type: 'image/png'});
      option = studio.addReference(option, {asset_id: 'a2', media_type: 'image/png'});
      option = studio.updateReferenceUsage(option, 'a2', 'generation_input');
      return option.references;
    })()""")

    assert result == [
        {"asset_id": "a1", "media_type": "image/png", "usage": "analysis_only"},
        {"asset_id": "a2", "media_type": "image/png", "usage": "generation_input"},
    ]


def test_contract_renders_every_first_release_module_and_blocks_unknown_modules():
    result = run_contract("""({
      known: [
        'identity', 'categories', 'dimension', 'styles', 'references', 'rules',
        'recipes', 'direct_template', 'llm_template', 'img2img_template'
      ].map((module_type) => studio.editorDescriptor({module_type, schema_version: '1.0'})),
      unknown: studio.editorDescriptor({module_type: 'new_magic', schema_version: '1.0'})
    })""")

    assert result["known"] == [
        {"supported": True, "renderer": module_type}
        for module_type in (
            "identity",
            "categories",
            "dimension",
            "styles",
            "references",
            "rules",
            "recipes",
            "direct_template",
            "llm_template",
            "img2img_template",
        )
    ]
    assert result["unknown"] == {
        "supported": False,
        "blockingCode": "unknown_module_type",
    }


def test_contract_exposes_dimensions_first_and_preserves_other_schema_modules():
    result = run_contract("""studio.visibleModules({modules: {
      identity: {module_type: 'identity', label: '文字'},
      rules: {module_type: 'rules', items: []},
      'dimension/outline': {module_type: 'dimension', id: 'outline', label: '描边与层次'},
      'dimension/letter_style': {module_type: 'dimension', id: 'letter_style', label: '文字造型'},
      future: {module_type: 'new_magic'}
    }})""")

    assert [item["key"] for item in result] == [
        "dimension/outline",
        "dimension/letter_style",
        "identity",
        "rules",
        "future",
    ]
    assert result[-1]["supported"] is False
    assert result[-1]["blockingCode"] == "unknown_module_type"


def test_contract_groups_modules_for_designer_navigation():
    result = run_contract("""({
      order: studio.moduleGroupOrder(),
      dimension: studio.moduleGroupMeta({module_type: 'dimension'}),
      resource: studio.moduleGroupMeta({module_type: 'categories'}),
      rules: studio.moduleGroupMeta({module_type: 'rules'}),
      advanced: studio.moduleGroupMeta({module_type: 'direct_template'}),
      unknown: studio.moduleGroupMeta({module_type: 'future_module'})
    })""")

    assert result["order"] == ["dimensions", "resources", "rules", "advanced"]
    assert result["dimension"] == {
        "id": "dimensions",
        "title": "设计维度（本主题专属）",
        "description": "可以新增、修改或停用的视觉方向；每次生成会按适用范围选择。",
    }
    assert result["resource"]["id"] == "resources"
    assert result["rules"]["id"] == "rules"
    assert result["advanced"]["id"] == "advanced"
    assert result["unknown"]["id"] == "advanced"


def test_contract_keeps_each_primary_module_group_independently_collapsible():
    result = run_contract("""({
      initial: studio.moduleGroupDisclosure(null),
      customized: studio.moduleGroupDisclosure(['resources', 'rules'])
    })""")

    assert result["initial"] == {
        "dimensions": True,
        "resources": False,
        "rules": False,
        "advanced": False,
    }
    assert result["customized"] == {
        "dimensions": False,
        "resources": True,
        "rules": True,
        "advanced": False,
    }


def test_contract_builds_independent_collapsible_dimension_navigation():
    result = run_contract("""({
      collapsed: studio.dimensionDisclosure(
        {key: 'dimension/letter_style', module: fixtures.wordLetterStyle()},
        'dimension/letter_style', []
      ),
      expanded: studio.dimensionDisclosure(
        {key: 'dimension/letter_style', module: fixtures.wordLetterStyle()},
        'dimension/outline_system', ['dimension/letter_style']
      )
    })""")

    assert result["collapsed"] == {
        "collapsible": True,
        "selected": True,
        "expanded": False,
        "enabledCount": 1,
        "optionCount": 1,
        "options": [{"id": "bubble", "label": "果冻气泡字", "enabled": True}],
    }
    assert result["expanded"]["selected"] is False
    assert result["expanded"]["expanded"] is True


def test_contract_explains_the_complete_logo_generation_flow():
    assert run_contract("studio.generationFlow()") == [
        {"id": "category", "label": "确定主体", "detail": "选择要生成的 Logo 主体类别"},
        {"id": "style", "label": "确定风格", "detail": "选择与主体兼容的整体画法"},
        {"id": "dimensions", "label": "抽取维度", "detail": "按适用范围和频率，从各维度的启用方向中各选一个"},
        {"id": "prompt", "label": "合成 Prompt", "detail": "拼接各方向的英文生成描述"},
        {"id": "constraints", "label": "加入约束", "detail": "叠加品质规则和参与生图的参考图"},
        {"id": "image", "label": "生成 Logo", "detail": "发送给图片模型生成最终结果"},
    ]


def test_contract_explains_prompt_fields_precedence_and_compile_modes():
    result = run_contract("studio.promptAssemblyGuide()")

    assert result["selection_precedence"] == ["组合方向必选", "手动固定", "组合方向优选", "按权重抽取"]
    assert [field["id"] for field in result["fields"]] == [
        "app_name", "description", "logo_requirement", "category", "branch",
        "style", "dimensions", "references", "rules",
    ]
    assert result["fields"][6] == {
        "id": "dimensions",
        "label": "设计维度",
        "source": "每个适用维度中选中的方向",
        "value": "各方向的 prompt_fragment，按维度逐行拼接",
    }
    assert result["fields"][7]["value"] == "优质案例的构图氛围 Prompt"
    assert result["fields"][8]["value"] == "所有适用品质规则的 prompt_fragment"
    assert result["modes"] == [
        {"id": "direct", "label": "直接生成", "template": "direct_template", "result": "渲染后直接成为图片 Prompt"},
        {"id": "llm", "label": "创意生成", "template": "llm_template", "result": "先由文本模型扩写，再成为图片 Prompt"},
        {"id": "img2img", "label": "参考图生成", "template": "img2img_template", "result": "渲染后与参与生图的参考图一起发送"},
    ]
    assert result["final_step"] == "最后追加当前主题适配器的硬约束"


@pytest.mark.parametrize(
    ("expression", "message"),
    [
        (
            "studio.createOptionDraft(fixtures.wordLetterStyle(), {id:'x', label:' ', description_zh:'ok', prompt_fragment:'valid prompt', frequency:'balanced'})",
            "中文名称不能为空",
        ),
        (
            "studio.createOptionDraft(fixtures.wordLetterStyle(), {id:'x', label:'名称', description_zh:' ', prompt_fragment:'valid prompt', frequency:'balanced'})",
            "视觉描述不能为空",
        ),
        (
            "studio.createOptionDraft(fixtures.wordLetterStyle(), {id:'x', label:'名称', description_zh:'描述', prompt_fragment:'', frequency:'balanced'})",
            "英文描述不合法",
        ),
        (
            "studio.createOptionDraft(fixtures.wordLetterStyle(), {id:'bubble', label:'名称', description_zh:'描述', prompt_fragment:'valid prompt', frequency:'balanced'})",
            "方向 ID 已存在",
        ),
        (
            "studio.updateReferenceUsage({references:[{asset_id:'a1'}]}, 'a1', 'sometimes')",
            "参考图用途不合法",
        ),
        (
            "studio.buildModulePatch('draft_word', 'rules', null, {module_type:'rules'})",
            "草稿版本缺失",
        ),
    ],
)
def test_contract_rejects_invalid_edits_before_network_calls(expression, message):
    result = run_contract(f"""(() => {{
      try {{ {expression}; return {{ok: true}}; }}
      catch (error) {{ return {{ok: false, message: error.message}}; }}
    }})()""")

    assert result == {"ok": False, "message": message}


def test_contract_edits_immutably_and_builds_patch_payload():
    result = run_contract("""(() => {
      const original = fixtures.wordLetterStyle();
      const edited = studio.updateOption(original, 'bubble', {
        label: '透明果冻字', description_zh: '通透又圆润',
        prompt_fragment: 'clear rounded jelly lettering', frequency: 'occasionally'
      });
      return {
        original: original.options[0].label,
        edited: edited.options[0],
        payload: studio.buildModulePatch('draft_word_1', 'dimension/letter_style', 3, edited)
      };
    })()""")

    assert result["original"] == "果冻气泡字"
    assert result["edited"]["label"] == "透明果冻字"
    assert result["edited"]["weight"] == 0.5
    assert result["payload"] == {
        "draftId": "draft_word_1",
        "body": {
            "module_key": "dimension/letter_style",
            "expected_version": 3,
            "module": result["payload"]["body"]["module"],
        },
    }


def test_analysis_decisions_can_mix_existing_new_ignore_and_recipe_bindings():
    result = run_contract("""studio.analysisDecisionPayload(fixtures.analysis(), {
      letter_style: {action: 'use_existing', option_id: 'bubble', binding: 'hard'},
      outline_system: {action: 'create_new', option_id: 'double-white', binding: 'preferred'},
      decoration: {action: 'ignore', binding: 'free'}
    })""")
    assert result["module_updates"][0]["module_key"] == "dimension/outline_system"
    assert result["recipe"]["bindings"] == {
        "letter_style": {"option_id": "bubble", "mode": "hard"},
        "outline_system": {"option_id": "double-white", "mode": "preferred"},
    }
    assert "decoration" not in result["recipe"]["bindings"]


def test_restore_payload_distinguishes_whole_theme_module_and_dimension():
    result = run_contract("""({
      all: studio.restorePayload('word', 'word-r1', null),
      rules: studio.restorePayload('word', 'word-r1', ['rules']),
      dimension: studio.restorePayload('word', 'word-r1', ['dimension/letter_style'])
    })""")
    assert result["all"]["restore_all"] is True
    assert result["rules"]["module_keys"] == ["rules"]
    assert result["dimension"]["module_keys"] == ["dimension/letter_style"]


def test_comparison_requires_explicit_policy_when_fixed_option_is_incompatible():
    result = run_contract("studio.comparisonCompatibility(fixtures.leftRevision(), fixtures.rightRevision(), {letter_style: 'new-only'})")
    assert result == {"compatible": False, "missing": {"right": ["letter_style:new-only"]},
                      "requiresPolicyChoice": True}


def test_recipe_free_binding_stays_unbound_for_schema_validation():
    result = run_contract("""studio.analysisDecisionPayload(fixtures.analysis(), {
      letter_style: {action: 'use_existing', option_id: 'bubble', binding: 'free'},
      outline_system: {action: 'create_new', option_id: 'double-white', binding: 'preferred'},
      decoration: {action: 'ignore', binding: 'free'}
    })""")
    assert result["recipe"]["bindings"] == {
        "outline_system": {"option_id": "double-white", "mode": "preferred"},
    }


def test_analysis_payload_preserves_real_analyzer_prompt_fields():
    result = run_contract("""studio.analysisDecisionPayload({
      theme: 'word', snapshot_hash: 'sha256:abc', dimensions: [{
        dimension_id: 'outline_system', observation_zh: '双层白色描边',
        suggested_name_zh: '双层白描边',
        suggested_prompt_fragment: 'double white outline around the lettering',
        matched_option_id: null, similarity: 0.2, confidence: 0.94,
        visible_evidence: '外轮廓可见两层白边', suggested_action: 'create_new',
        requires_confirmation: false,
      }]
    }, {outline_system: {action: 'create_new', option_id: 'double-white', binding: 'hard'}}).module_updates[0].option""")
    assert result["label"] == "双层白描边"
    assert result["description_zh"] == "双层白色描边"
    assert result["prompt_fragment"] == "double white outline around the lettering"


def test_studio_page_renders_designer_workspace_assets_and_bootstrap(monkeypatch):
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_READ_ENABLED", True)
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_WRITE_ENABLED", False)
    app = Flask(__name__, template_folder=str(ROOT / "templates"), static_folder=str(ROOT / "static"))
    app.register_blueprint(logo_prompt_studio.bp)

    response = app.test_client().get("/logo-prompt-studio")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert 'id="logo-prompt-studio"' in html
    assert 'id="lps-theme-select"' in html
    assert 'id="lps-module-list"' in html
    assert 'id="lps-editor"' in html
    assert 'id="lps-inspector"' in html
    assert 'id="lps-theme-overview"' in html
    assert "logo_prompt_studio_contract.js" in html
    assert "logo_prompt_studio.js" in html
    assert "logo_prompt_studio.css" in html
    assert '"read_enabled":true' in html
    assert '"write_enabled":false' in html
