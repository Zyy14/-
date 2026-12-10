"""出图供应商 provider 包。

每个 provider 只负责「按 size 出 bytes」这一供应商相关的底层实现，供 `ai_client`
门面按 backend 选用；供应商无关的后处理（抠绿 / resize 归一 / RGBA 转换）留在门面。
当前只有 `openai_image`（gpt-image）；161/162 会并列 gemini provider。
"""
