#!/usr/bin/env bash
# 把一份已构建的 dist 按 tenants/<id>/ 铺成 out/<id>/。
# 只做拷贝、字面量替换和校验。不读表格，不生成图片，不部署。
#
# tenants/<id>/ 与 dist 使用相同相对路径，另加 tenant.env（不会拷进产物）：
#   tenant-config.js          release 必须为 true，域名必须是 https
#   manifest.webmanifest
#   tenant.env                APP_NAME_HTML、APP_NAME_JS、SITE_URL、SUPPORT_EMAIL
# SUPPORT_EMAIL 为空时不替换客服邮箱，模板里的原邮箱保留。
# googleClientId 按租户配置原样写入，没有 Google 登录时就是空字符串。
#   icons/、apple-touch-icon*.png、favicon.ico
#   oauth-home/icon.png
#   official/assets/favicon.svg
#   img/imgs/common/launchLogo.webp
#
# tenant.env 的值按目标文件已经转义好。本脚本不做 HTML / JS 转义。
# 模板包里的旧文案是 Datly、DATLY、https://1v1.video/、heqiliang1101@gmail.com。
# DATLY 优先用 tenant.env 的 APP_NAME_UPPER，没有则把 APP_NAME_HTML 转成大写。
#
# 正式构建会把本脚本和 tenants/ 放进 dist/。
# 铺开后从每个 out/<id>/ 删除这两项，租户资料不进入网站目录。
#
# 用法：scripts/tenant-apply.sh [dist目录] [tenants目录] [输出目录] [只处理的租户目录名]
set -euo pipefail
shopt -u patsub_replacement 2>/dev/null || true
export LC_ALL=C.UTF-8

FROM_APP_NAME='Datly'
FROM_APP_NAME_UPPER='DATLY'
FROM_SITE_URL='https://1v1.video/'
FROM_EMAIL='heqiliang1101@gmail.com'

OVERLAY_FILES=(
  tenant-config.js
  manifest.webmanifest
  icons/icon-192.png
  icons/icon-512.png
  icons/favicon.png
  icons/apple-touch-icon.png
  apple-touch-icon-180x180.png
  apple-touch-icon-192.png
  apple-touch-icon-precomposed.png
  apple-touch-icon.png
  favicon.ico
  oauth-home/icon.png
  official/assets/favicon.svg
  img/imgs/common/launchLogo.webp
)

TEXT_FILES=(
  index.html
  privacy.html
  terms.html
  official/index.html
  official/assets/site.js
  oauth-home/index.html
)

DIST_DIR=${1:-dist}
TENANTS_DIR=${2:-tenants}
OUT_DIR=${3:-out}
ONLY_ID=${4:-}

errors=()

die() {
  printf '%s\n' "$*" >&2
  exit 1
}

note_error() {
  errors+=("$1")
}

env_value() {
  local file=$1 want=$2 line key
  while IFS= read -r line || [[ -n $line ]]; do
    [[ -z $line || $line == \#* ]] && continue
    key=${line%%=*}
    if [[ $key == "$want" ]]; then
      printf '%s' "${line#*=}"
      return 0
    fi
  done < "$file"
  return 1
}

js_field() {
  local file=$1 key=$2 line
  while IFS= read -r line || [[ -n $line ]]; do
    if [[ $line =~ ^[[:space:]]*${key}:[[:space:]]*\'([^\']*)\' ]]; then
      printf '%s' "${BASH_REMATCH[1]}"
      return 0
    fi
  done < "$file"
  return 1
}

require_file() {
  local id=$1 path=$2
  if [[ ! -s $path ]]; then
    note_error "$id 缺少或为空: ${path#"$TENANTS_DIR/$id/"}"
  fi
}

validate_tenant() {
  local id=$1 root=$2 env_file=$3 field value
  local -a required_keys=(APP_NAME_HTML APP_NAME_JS SITE_URL)

  if [[ ! $id =~ ^[A-Za-z0-9._-]+$ ]]; then
    note_error "非法租户目录名: $id"
    return
  fi
  if [[ ! -f $env_file ]]; then
    note_error "$id 缺少 tenant.env"
    return
  fi

  for field in "${required_keys[@]}"; do
    if ! value=$(env_value "$env_file" "$field"); then
      note_error "$id 的 tenant.env 缺少 $field"
      continue
    fi
    if [[ -z $value ]]; then
      note_error "$id 的 $field 为空"
    fi
  done

  if value=$(env_value "$env_file" SITE_URL); then
    case $value in
      https://*) ;;
      *) note_error "$id 的 SITE_URL 不是 https 地址" ;;
    esac
  fi
  if value=$(env_value "$env_file" SUPPORT_EMAIL); then
    case $value in
      '') ;;
      *@*.*) ;;
      *) note_error "$id 的 SUPPORT_EMAIL 不是邮箱" ;;
    esac
  fi

  local rel
  for rel in "${OVERLAY_FILES[@]}"; do
    require_file "$id" "$root/$rel"
  done

  local config=$root/tenant-config.js
  if [[ -s $config ]]; then
    if ! grep -E -q "^[[:space:]]*release:[[:space:]]*true[[:space:]]*,?[[:space:]]*$" "$config"; then
      note_error "$id 的 tenant-config.js 未设置 release: true"
    fi
    for field in baseRequestUrl baseSocketUrl logBaseRequestUrl; do
      value=$(js_field "$config" "$field" || true)
      case $value in
        https://*) ;;
        *) note_error "$id 的 $field 不是 https 地址" ;;
      esac
    done
    for field in pkg appName; do
      value=$(js_field "$config" "$field" || true)
      if [[ -z $value ]]; then
        note_error "$id 的 tenant-config.js 缺少 $field"
      fi
    done
  fi
}

write_replaced() {
  local file=$1 from=$2 to=$3 content
  [[ -n $from && -n $to ]] || die "替换文本不能为空: $file"
  IFS= read -r -d '' content < "$file" || true
  content=${content//"$from"/"$to"}
  printf '%s' "$content" > "$file.tmp"
  mv "$file.tmp" "$file"
}

assert_token_gone() {
  local file=$1 token=$2 allowed=$3
  [[ $token == "$allowed" ]] && return 0
  if grep -F -q -- "$token" "$file"; then
    die "产物仍残留模板文案于 ${file#"$OUT_DIR/"}"
  fi
}

apply_tenant() {
  local id=$1 root=$2 dest=$3
  local app_html app_js app_upper site_url email rel file

  app_html=$(env_value "$root/tenant.env" APP_NAME_HTML)
  app_js=$(env_value "$root/tenant.env" APP_NAME_JS)
  app_upper=$(env_value "$root/tenant.env" APP_NAME_UPPER || true)
  if [[ -z $app_upper ]]; then
    app_upper=$(printf '%s' "$app_html" | tr '[:lower:]' '[:upper:]')
  fi
  site_url=$(env_value "$root/tenant.env" SITE_URL)
  email=$(env_value "$root/tenant.env" SUPPORT_EMAIL)

  rm -rf "$dest"
  mkdir -p "$(dirname "$dest")"
  cp -a "$DIST_DIR" "$dest"

  for rel in "${OVERLAY_FILES[@]}"; do
    mkdir -p "$(dirname "$dest/$rel")"
    cp -f "$root/$rel" "$dest/$rel"
  done

  for rel in "${TEXT_FILES[@]}"; do
    file=$dest/$rel
    [[ -f $file ]] || die "$id 的基础包缺少 $rel"
    if [[ $rel == *.js ]]; then
      write_replaced "$file" "$FROM_APP_NAME" "$app_js"
      assert_token_gone "$file" "$FROM_APP_NAME" "$app_js"
    else
      write_replaced "$file" "$FROM_APP_NAME" "$app_html"
      write_replaced "$file" "$FROM_APP_NAME_UPPER" "$app_upper"
      write_replaced "$file" "$FROM_SITE_URL" "$site_url"
      if [[ -n $email ]]; then
        write_replaced "$file" "$FROM_EMAIL" "$email"
      fi
      assert_token_gone "$file" "$FROM_APP_NAME" "$app_html"
      assert_token_gone "$file" "$FROM_APP_NAME_UPPER" "$app_upper"
    fi
    assert_token_gone "$file" "$FROM_SITE_URL" "$site_url"
    if [[ -n $email ]]; then
      assert_token_gone "$file" "$FROM_EMAIL" "$email"
    fi
  done

  rm -rf "$dest/tenant-apply.sh" "$dest/tenants"
  if [[ -e $dest/tenant.env || -e $dest/tenant-apply.sh || -d $dest/tenants ]]; then
    die "$id 的产物里出现了租户资料或铺包脚本"
  fi
  printf '已写出 %s\n' "$id"
}

main() {
  local id root
  local -a ids=()

  [[ -d $DIST_DIR ]] || die "找不到基础包目录: $DIST_DIR"
  [[ -d $TENANTS_DIR ]] || die "找不到租户目录: $TENANTS_DIR"

  if [[ -n $ONLY_ID ]]; then
    [[ -d $TENANTS_DIR/$ONLY_ID ]] || die "找不到租户: $ONLY_ID"
    ids=("$ONLY_ID")
  else
    while IFS= read -r root; do
      [[ -n $root ]] || continue
      ids+=("$(basename "$root")")
    done < <(find "$TENANTS_DIR" -mindepth 1 -maxdepth 1 -type d | sort)
  fi

  ((${#ids[@]} > 0)) || die "租户目录为空: $TENANTS_DIR"

  for id in "${ids[@]}"; do
    validate_tenant "$id" "$TENANTS_DIR/$id" "$TENANTS_DIR/$id/tenant.env"
  done
  if ((${#errors[@]} > 0)); then
    printf '%s\n' "${errors[@]}" >&2
    die "校验失败，未写出任何产物"
  fi

  mkdir -p "$OUT_DIR"
  for id in "${ids[@]}"; do
    apply_tenant "$id" "$TENANTS_DIR/$id" "$OUT_DIR/$id"
  done
}

main "$@"
