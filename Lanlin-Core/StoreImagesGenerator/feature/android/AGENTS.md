# 项目约定

## Skill 同步

- 项目 skill 的唯一事实源是 `.claude/skills/`。
- 新增或修改 skill 时，只维护 `.claude/skills/<skill-name>/`；不要在 `.codex/skills/` 新建、复制或修改副本。
- `.codex/skills` 必须始终是指向 `../.claude/skills` 的相对符号链接。新增的 skill 会因此自动供 Codex 使用。
- 新增或更新后，使用 `/Users/hql/.codex/skills/.system/skill-creator/scripts/quick_validate.py .claude/skills/<skill-name>` 校验 skill 结构。
