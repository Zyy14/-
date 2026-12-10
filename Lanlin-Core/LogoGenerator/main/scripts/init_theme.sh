#!/bin/bash
# 主题初始化脚本
# 用法: bash scripts/init_theme.sh <theme_name>

set -e

if [ -z "$1" ]; then
    echo "❌ 错误: 请提供主题名称"
    echo "用法: bash scripts/init_theme.sh <theme_name>"
    echo "示例: bash scripts/init_theme.sh fruit"
    exit 1
fi

THEME=$1
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
REFER_DIR="$ROOT_DIR/refer"
WORKFLOW_DIR="$ROOT_DIR/logo_workflow/$THEME"

echo "🚀 初始化主题: $THEME"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# 1. 检查参考图目录
echo ""
echo "📁 步骤 1/4: 检查参考图目录"
REFER_DIRS=("${THEME}_logo1" "${THEME}_logo2" "${THEME}_logo3")
FOUND_DIRS=()

for dir in "${REFER_DIRS[@]}"; do
    if [ -d "$REFER_DIR/$dir" ]; then
        COUNT=$(find "$REFER_DIR/$dir" -type f \( -iname "*.png" -o -iname "*.jpg" -o -iname "*.jpeg" \) | wc -l | tr -d ' ')
        echo "   ✓ $dir 存在 ($COUNT 张图片)"
        FOUND_DIRS+=("$dir")
    else
        echo "   ⚠️  $dir 不存在，将创建空目录"
        mkdir -p "$REFER_DIR/$dir"
        FOUND_DIRS+=("$dir")
    fi
done

if [ ${#FOUND_DIRS[@]} -eq 0 ]; then
    echo "   ❌ 未找到任何参考图目录"
    exit 1
fi

# 2. 创建主题工作目录
echo ""
echo "📂 步骤 2/4: 创建主题工作目录"
if [ -d "$WORKFLOW_DIR" ]; then
    echo "   ⚠️  目录已存在: $WORKFLOW_DIR"
else
    mkdir -p "$WORKFLOW_DIR"
    echo "   ✓ 创建目录: $WORKFLOW_DIR"
fi

# 3. 初始化配置文件
echo ""
echo "📝 步骤 3/4: 初始化配置文件"

# feedback_library.json
if [ ! -f "$WORKFLOW_DIR/feedback_library.json" ]; then
    echo '{"categories":{}}' > "$WORKFLOW_DIR/feedback_library.json"
    echo "   ✓ 创建 feedback_library.json"
else
    echo "   ⚠️  feedback_library.json 已存在，跳过"
fi

# splash_feedback_library.json
if [ ! -f "$WORKFLOW_DIR/splash_feedback_library.json" ]; then
    echo '[]' > "$WORKFLOW_DIR/splash_feedback_library.json"
    echo "   ✓ 创建 splash_feedback_library.json"
else
    echo "   ⚠️  splash_feedback_library.json 已存在，跳过"
fi

# 4. 提示下一步操作
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "✅ 主题初始化完成！"
echo ""
echo "📋 下一步操作："
echo ""
echo "1️⃣  确保参考图已放入以下目录："
for dir in "${FOUND_DIRS[@]}"; do
    echo "   - refer/$dir/"
done
echo ""
echo "2️⃣  运行分析脚本生成词库："
echo "   python3 scripts/analyze_logos.py --theme $THEME --build-library"
echo ""
echo "3️⃣  生成 LOGO："
echo "   python3 logo_workflow.py generate --theme $THEME --count 20"
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
