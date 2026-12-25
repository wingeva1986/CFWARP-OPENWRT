#!/bin/sh

set -eu
umask 077

REPOSITORY="wingeva1986/CFWARP-OPENWRT"
RELEASE_TAG="v4.2.0"
RELEASE_URL="https://github.com/$REPOSITORY/releases/download/$RELEASE_TAG"
SCOUT_VERSION="0.16.0-r5"
ACCOUNT_FILE="/etc/warp/awg-account.json"
WAN_INTERFACE="${WARP_TEST_INTERFACE:-wan}"
WAN_DEVICE="${WARP_TEST_DEVICE:-}"
SAMPLE="${WARP_TEST_SAMPLE:-8}"
JOBS="${WARP_TEST_JOBS:-2}"
PING_COUNT="${WARP_TEST_PING_COUNT:-10}"
PING_TARGET="${WARP_TEST_PING_TARGET:-8.8.8.8}"
REGIONS="${WARP_TEST_REGIONS:-FI:HEL SE:ARN SE:GOT EE:TLL LV:RIX LT:VNO PL:WAW PL:WRO DE:FRA DE:TXL DE:MUC DE:DUS DE:HAM NL:AMS DK:CPH NO:OSL CZ:PRG AT:VIE RO:OTP BG:SOF TR:IST FR:CDG GB:LHR}"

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

valid_uint_range() {
	value=$1
	minimum=$2
	maximum=$3
	case "$value" in ''|*[!0-9]*) return 1 ;; esac
	[ "$value" -ge "$minimum" ] && [ "$value" -le "$maximum" ]
}

append_csv() {
	current=$1
	value=$2
	if [ -n "$current" ]; then
		printf '%s,%s' "$current" "$value"
	else
		printf '%s' "$value"
	fi
}

cleanup_done=0
was_up=false
temp_dir=

cleanup() {
	[ "$cleanup_done" -eq 0 ] || return 0
	cleanup_done=1
	trap - EXIT HUP INT TERM
	if [ -n "$temp_dir" ]; then
		case "$temp_dir" in
			/tmp/warp-region-test-bin.*) rm -rf -- "$temp_dir" ;;
		esac
	fi
	if [ "$was_up" = true ]; then
		printf '\n正在恢复原 WARP...\n' >&2
		if ! /usr/libexec/warp-manager reconnect >&2; then
			printf '%s\n' '未能自动恢复 WARP。请执行 /usr/libexec/warp-manager reconnect' >&2
		fi
	fi
}

trap cleanup EXIT
trap 'exit 130' HUP INT TERM

[ "$(id -u)" -eq 0 ] || die '请以 root 身份运行脚本'
[ -r "$ACCOUNT_FILE" ] || die "未找到已注册的账号 $ACCOUNT_FILE"
[ -x /usr/libexec/warp-manager ] || die '未找到 /usr/libexec/warp-manager'
command -v apk >/dev/null 2>&1 || die '未找到 apk'
command -v sha256sum >/dev/null 2>&1 || die '未找到 sha256sum'
command -v ubus >/dev/null 2>&1 || die '未找到 ubus'
command -v jsonfilter >/dev/null 2>&1 || die '未找到 jsonfilter'
valid_uint_range "$SAMPLE" 1 64 || die 'WARP_TEST_SAMPLE 必须是 1 到 64 之间的数字'
valid_uint_range "$JOBS" 1 4 || die 'WARP_TEST_JOBS 必须是 1 到 4 之间的数字'
valid_uint_range "$PING_COUNT" 3 30 || die 'WARP_TEST_PING_COUNT 必须是 3 到 30 之间的数字'

if [ -z "$WAN_DEVICE" ]; then
	wan_status=$(ubus call "network.interface.$WAN_INTERFACE" status 2>/dev/null) ||
		die "逻辑接口 $WAN_INTERFACE 不可用；请设置 WARP_TEST_INTERFACE 或 WARP_TEST_DEVICE"
	WAN_DEVICE=$(printf '%s\n' "$wan_status" | jsonfilter -e '@.l3_device' 2>/dev/null || true)
fi
[ -n "$WAN_DEVICE" ] || die '无法确定 WAN 的 L3 设备'
[ -e "/sys/class/net/$WAN_DEVICE" ] || die "网络设备 $WAN_DEVICE 不存在"

countries=
nodes=
for pair in $REGIONS; do
	country=${pair%%:*}
	node=${pair#*:}
	printf '%s' "$country" | grep -Eq '^[A-Za-z]{2}$' || die "条目 $pair 中的国家/地区代码无效"
	printf '%s' "$node" | grep -Eq '^[A-Za-z]{3}$' || die "条目 $pair 中的节点代码无效"
	country=$(printf '%s' "$country" | tr '[:lower:]' '[:upper:]')
	node=$(printf '%s' "$node" | tr '[:lower:]' '[:upper:]')
	countries=$(append_csv "$countries" "$country")
	nodes=$(append_csv "$nodes" "$node")
done
[ -n "$countries" ] && [ -n "$nodes" ] || die 'WARP_TEST_REGIONS 列表为空'

architecture=$(sed -n 's/^DISTRIB_ARCH=//p' /etc/openwrt_release 2>/dev/null | sed -n '1p' | tr -d "'\"")
if [ -z "$architecture" ]; then
	architecture=$(apk --print-arch 2>/dev/null | sed -n '1p')
fi
case "$architecture" in
	aarch64|aarch64_cortex-a53) ;;
	*) die "架构 $architecture 不支持" ;;
esac

temp_dir=$(mktemp -d /tmp/warp-region-test-bin.XXXXXX) || die '无法创建临时目录'
package="warp-warpscout-$SCOUT_VERSION-$architecture.apk"
download "$RELEASE_URL/SHA256SUMS" "$temp_dir/SHA256SUMS"
scout_sha=$(awk -v name="$package" '$2 == name { print $1; exit }' "$temp_dir/SHA256SUMS")
printf '%s\n' "$scout_sha" | grep -Eq '^[0-9a-f]{64}$' || die '发布清单缺少有效的扫描器 SHA-256'
download "$RELEASE_URL/$package" "$temp_dir/$package"
actual_sha=$(sha256sum "$temp_dir/$package" | awk '{ print $1 }')
[ "$actual_sha" = "$scout_sha" ] || die '临时扫描器的 SHA-256 校验不匹配'
mkdir "$temp_dir/root" || die '无法创建扫描器解压目录'
apk --allow-untrusted extract --destination "$temp_dir/root" "$temp_dir/$package" >/dev/null
scout="$temp_dir/root/usr/libexec/warp-warpscout"
[ -x "$scout" ] || die 'APK 中未找到可执行的 WARPSCOUT'

port=$(sed -n 's/^[[:space:]]*Endpoint[[:space:]]*=[[:space:]]*[0-9.]*:\([0-9][0-9]*\)[[:space:]]*$/\1/p' /etc/warp/awg.conf 2>/dev/null | sed -n '1p')
[ -n "$port" ] || port=2408
valid_uint_range "$port" 1 65535 || die "UDP 端口 $port 无效"
sni=$(uci -q get warp.main.sni 2>/dev/null || true)
[ -n "$sni" ] || sni=ozon.ru

result_dir="/tmp/warp-region-test.$(date +%s)"
mkdir "$result_dir" || die '无法创建结果目录'
chmod 700 "$result_dir"
report="$result_dir/report.txt"

status=$(/usr/libexec/warp-manager status 2>/dev/null || true)
case "$status" in *'"up":true'*) was_up=true ;; esac

printf '%s\n' '检查不会修改 UCI 和已保存的端点。'
printf '测试期间 WARP 将被停止并在结束后恢复：%s\n' "$was_up"
printf '直连接口：%s（%s）\n' "$WAN_INTERFACE" "$WAN_DEVICE"
printf '组合：%s\n' "$REGIONS"
printf '采样：每个子网 %s 个地址，workers=%s，UDP 端口=%s\n' "$SAMPLE" "$JOBS" "$port"
printf '结果：%s\n\n' "$result_dir"

if command -v curl >/dev/null 2>&1; then
	printf '%s\n' '=== 测试前 WAN 直连出口 ==='
	curl -4 --interface "$WAN_DEVICE" -sS --connect-timeout 10 --max-time 20 \
		https://1.1.1.1/cdn-cgi/trace 2>/dev/null |
		grep -E '^(ip|colo|loc|warp)=' || true
	printf '\n'
fi

if [ "$was_up" = true ]; then
	printf '%s\n' '测试期间正在停止当前 WARP...'
	/etc/init.d/warp-watchdog stop >/dev/null 2>&1 || true
	/etc/init.d/warp stop >/dev/null 2>&1 || true
fi

printf '%s\n' '=== 直接通过 WAN 搜索境外节点 ==='
printf '%s\n' '境外的 NODE 本身并不足够：请查看 SEEN AS 列。'

if GOMEMLIMIT=64MiB GOMAXPROCS=1 NO_COLOR=1 "$scout" scan --plain \
	--account "$ACCOUNT_FILE" \
	--proto awg \
	--gen-i1 quic \
	--i1-sni "$sni" \
	--interface "$WAN_DEVICE" \
	--port "$port" \
	--sample "$SAMPLE" \
	--tunnel-jobs "$JOBS" \
	--tun-ping-count "$PING_COUNT" \
	--ping-target "$PING_TARGET" \
	--country "$countries" \
	--node "$nodes" \
	--output "$report"; then
	printf '\n%s\n' '=== 简要汇总 ==='
	sed -n '1p' "$report"
	awk '
		/^# [0-9]+ torn down/ { exit }
		$1 ~ /^[0-9]+\./ { seen[$5] = 1; nodes[$6] = 1 }
		END {
			printf "SEEN AS:"
			for (value in seen) printf " %s", value
			printf "\nNODE:"
			for (value in nodes) printf " %s", value
			printf "\n"
		}
	' "$report"
	printf '完整报告：%s\n' "$report"
	working=$(sed -n 's/^# WARP endpoints: \([0-9][0-9]*\) working.*/\1/p' "$report")
	case "$working" in ''|*[!0-9]*) working=0 ;; esac
	if [ "$working" -gt 0 ]; then
		printf '%s\n' 'SEEN AS 代码不是 RU 表示找到了稳定的境外直连出口。'
	else
		printf '%s\n' '没有稳定的境外端点；torn down 行不算有效。'
		exit 3
	fi
else
	printf '\n%s\n' '本次采样未找到合适的境外节点。'
	printf '%s\n' '可使用 WARP_TEST_SAMPLE=24 进行更深入的检查。'
	exit 2
fi
