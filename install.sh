#!/bin/sh

set -eu
umask 077

REPOSITORY="wingeva1986/CFWARP-OPENWRT"
RELEASE_TAG="v4.2.0"
RELEASE_URL="https://github.com/$REPOSITORY/releases/download/$RELEASE_TAG"
LUCI_PACKAGE="luci-app-warp-4.2.0-r3.apk"
# 安装简体中文语言包；文件名与 Release 资产及 SHA256SUMS 保持一致。
I18N_PACKAGE="luci-i18n-warp-zh-cn.apk"
SNI_SET="${WARP_SNI+x}"
NODE_COUNTRIES_SET="${WARP_NODE_COUNTRIES+x}"
NODES_SET="${WARP_NODES+x}"
EXCLUDE_NODE_COUNTRIES_SET="${WARP_EXCLUDE_NODE_COUNTRIES+x}${WARP_EXCLUDE_COUNTRIES+x}"
EXCLUDE_NODES_SET="${WARP_EXCLUDE_NODES+x}"
UPSTREAM_INTERFACE_SET="${WARP_UPSTREAM_INTERFACE+x}"
MASKING_SNI="${WARP_SNI:-}"
NODE_COUNTRIES="${WARP_NODE_COUNTRIES:-}"
NODES="${WARP_NODES-hkg,nrt,sin}"
EXCLUDE_NODE_COUNTRIES="${WARP_EXCLUDE_NODE_COUNTRIES:-${WARP_EXCLUDE_COUNTRIES:-}}"
EXCLUDE_NODES="${WARP_EXCLUDE_NODES:-}"
UPSTREAM_INTERFACE="${WARP_UPSTREAM_INTERFACE:-}"

die() {
	printf '错误：%s\n' "$*" >&2
	exit 1
}

download() {
	url=$1
	destination=$2
	if command -v curl >/dev/null 2>&1; then
		curl -fL --connect-timeout 15 --max-time 300 "$url" -o "$destination"
	elif command -v wget >/dev/null 2>&1; then
		wget -T 30 -O "$destination" "$url"
	elif command -v uclient-fetch >/dev/null 2>&1; then
		uclient-fetch -T 30 -O "$destination" "$url"
	else
		die '未找到 curl、wget 或 uclient-fetch'
	fi
}

verify_file() {
	file=$1
	expected=$(awk -v name="${file##*/}" '$2 == name { print $1; exit }' "$INSTALL_DIR/SHA256SUMS")
	[ -n "$expected" ] || die "发布清单中缺少 ${file##*/} 的校验和"
	actual=$(sha256sum "$file" | awk '{ print $1 }')
	[ "$actual" = "$expected" ] || die "${file##*/} 的 SHA-256 校验不匹配"
}

[ "$(id -u)" -eq 0 ] || die '请以 root 身份运行安装脚本'
command -v apk >/dev/null 2>&1 || die '仅支持使用 apk 的 OpenWrt'
command -v uci >/dev/null 2>&1 || die '未找到 UCI'

ARCH=$(sed -n 's/^DISTRIB_ARCH=//p' /etc/openwrt_release 2>/dev/null | sed -n '1p' | tr -d "'\"")
if [ -z "$ARCH" ]; then
	ARCH=$(sed -n 's/^OPENWRT_ARCH=//p' /usr/lib/os-release 2>/dev/null | sed -n '1p' | tr -d "'\"")
fi
[ -n "$ARCH" ] || ARCH=$(apk --print-arch 2>/dev/null | sed -n '1p')
case "$ARCH" in
	aarch64|aarch64_cortex-a53)
		AWG_PACKAGE="warp-awg-3.1.20260828-r3-$ARCH.apk"
		;;
	*)
		die "架构 $ARCH 暂无 AWG 后端；仅支持 aarch64 和 aarch64_cortex-a53"
		;;
esac

INSTALL_DIR=$(mktemp -d /tmp/cfwarp-install.XXXXXX) || die '无法创建临时目录'
trap 'rm -rf "$INSTALL_DIR"' EXIT HUP INT TERM

printf '正在下载 WARP %s（%s）...\n' "$RELEASE_TAG" "$ARCH"
download "$RELEASE_URL/SHA256SUMS" "$INSTALL_DIR/SHA256SUMS"
for package in "$AWG_PACKAGE" "$LUCI_PACKAGE"; do
	download "$RELEASE_URL/$package" "$INSTALL_DIR/$package"
	verify_file "$INSTALL_DIR/$package"
done

if awk -v name="$I18N_PACKAGE" '$2 == name { found = 1 } END { exit !found }' "$INSTALL_DIR/SHA256SUMS"; then
	download "$RELEASE_URL/$I18N_PACKAGE" "$INSTALL_DIR/$I18N_PACKAGE"
	verify_file "$INSTALL_DIR/$I18N_PACKAGE"
else
	I18N_PACKAGE=
	printf '%s\n' '提示：发布清单中没有中文语言包；核心功能仍会安装，界面可能显示英文。' >&2
fi

printf '正在安装已校验的软件包...\n'
set -- "$INSTALL_DIR/$AWG_PACKAGE" "$INSTALL_DIR/$LUCI_PACKAGE"
[ -z "$I18N_PACKAGE" ] || set -- "$@" "$INSTALL_DIR/$I18N_PACKAGE"
apk add --allow-untrusted "$@"

[ "$SNI_SET" = x ] || MASKING_SNI=$(uci -q get warp.main.sni 2>/dev/null || true)
[ -n "$MASKING_SNI" ] || MASKING_SNI=ozon.ru
if [ "$NODE_COUNTRIES_SET" != x ]; then
	NODE_COUNTRIES=$(uci -q get warp.main.node_countries 2>/dev/null || true)
fi
if [ "$NODES_SET" != x ]; then
	NODES=$(uci -q get warp.main.nodes 2>/dev/null || true)
	[ -n "$NODES" ] || NODES='hkg,nrt,sin'
fi
if [ -z "$EXCLUDE_NODE_COUNTRIES_SET" ]; then
	if EXCLUDE_NODE_COUNTRIES=$(uci -q get warp.main.exclude_node_countries 2>/dev/null); then
		:
	elif EXCLUDE_NODE_COUNTRIES=$(uci -q get warp.main.exclude_countries 2>/dev/null); then
		:
	else
		EXCLUDE_NODE_COUNTRIES=RU
	fi
fi
if [ "$EXCLUDE_NODES_SET" != x ]; then
	if EXCLUDE_NODES=$(uci -q get warp.main.exclude_nodes 2>/dev/null); then
		:
	else
		EXCLUDE_NODES=DME
	fi
fi
if [ "$UPSTREAM_INTERFACE_SET" != x ]; then
	UPSTREAM_INTERFACE=$(uci -q get warp.main.upstream_interface 2>/dev/null || true)
fi

uci set warp.main.sni="$MASKING_SNI"
uci set warp.main.node_countries="$NODE_COUNTRIES"
uci set warp.main.nodes="$NODES"
uci set warp.main.exclude_node_countries="$EXCLUDE_NODE_COUNTRIES"
uci set warp.main.exclude_nodes="$EXCLUDE_NODES"
uci set warp.main.upstream_interface="$UPSTREAM_INTERFACE"
uci -q delete warp.main.exclude_countries 2>/dev/null || true
uci commit warp

# WARPSCOUT 首次使用时下载并校验，随后缓存到 /etc/warp/warpscout。
# 这里清理旧版本遗留的常驻包。
if apk info -e warp-warpscout >/dev/null 2>&1; then
	apk del warp-warpscout
fi

/etc/init.d/rpcd restart
rm -f /tmp/luci-indexcache.*
rm -rf /tmp/luci-modulecache/

printf '正在注册并启动 WARP...\n'
if ! result=$(/usr/libexec/warp-manager enable); then
	printf '%s\n' 'warp-manager enable 执行失败。' >&2
	printf '%s\n' '诊断：请查看 /etc/warp/backend.log 和 logread -e warp-awg -e warp-watchdog -e warp' >&2
	exit 1
fi
printf '%s\n' "$result"
case "$result" in
	*'"ok":true'*) ;;
	*)
		printf '%s\n' '诊断：请查看 /etc/warp/backend.log 和 logread -e warp-awg -e warp-watchdog -e warp' >&2
		exit 1
		;;
esac

/usr/libexec/warp-manager status
printf '%s\n' '安装完成。DNS 和防火墙未被修改；只有在设置上游接口时才会添加端点路由。'
