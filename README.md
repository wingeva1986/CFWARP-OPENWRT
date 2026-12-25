# OpenWrt 版 WARP

轻量级 LuCI 应用：注册 Cloudflare WARP，并通过用户态 AmneziaWG 创建独立的
`warp` 接口。它不会修改 DNS、防火墙或用户流量的路由：需要你在 Forkop、PBR
或其他路由系统中自行选择该接口。

常驻安装的只有 WARP 本体、LuCI 中文翻译包和 AWG 后端。最小化的非交互式注册与
AWG 端点探测助手在首次使用时下载到 `/tmp`，经 SHA-256 校验并解包后复制到
`/etc/warp/warpscout`，同时写入 `/etc/warp/warpscout.meta` 记录版本、架构和
二进制校验值；临时文件随即删除。重启或后续扫描会直接复用该缓存，只有缓存缺失、
校验失败或扫描器版本/架构变化时才重新下载。它会长期占用约 9.2 MB 存储空间。

## 安装

支持使用 `apk` 的 OpenWrt 上的 `aarch64` 与 `aarch64_cortex-a53`：

```sh
wget -qO- https://raw.githubusercontent.com/wingeva1986/CFWARP-OPENWRT/main/install.sh | sh
```

可以向安装脚本传递可选参数：

```sh
wget -qO- https://raw.githubusercontent.com/wingeva1986/CFWARP-OPENWRT/main/install.sh |
WARP_SNI=ozon.ru \
WARP_NODE_COUNTRIES=NL \
WARP_NODES=hkg,nrt,sin \
WARP_EXCLUDE_NODE_COUNTRIES=RU \
WARP_EXCLUDE_NODES=DME \
WARP_UPSTREAM_INTERFACE=foreign_awg sh
```

`WARP_NODES` 默认是 `hkg,nrt,sin`；显式设置为空字符串可取消 colo 过滤。所有下载的
APK 和扫描器都会按公开的 SHA-256 校验。重复安装时会保留现有设置，除非设置了对应
的环境变量；已有配置中的空节点列表会迁移为 `hkg,nrt,sin`。旧版本遗留的
`warp-warpscout` 包会被自动删除。
安装脚本会安装 `luci-i18n-warp-zh-cn` 中文语言包；如果发布资产中暂时没有中文包，
仍会完成核心功能安装（界面显示英文源文案），待构建发布后即可自动启用中文。

## 管理

打开 LuCI → 网络 → WARP。

- 「重新连接」会快速重启当前端点，不执行端点搜索。
- 「查找其他端点」会使用已缓存的扫描器，用真实流量验证候选端点并保存最佳结果；
  缓存缺失或损坏时才自动下载。
- 首次快速扫描优先检查 `8.35.211.0/24`、`8.39.125.0/24`、`8.47.69.0/24`，
  并按 colo 过滤 `hkg,nrt,sin`。
- 看门狗在连续五次检查失败后，会重启当前端点，不扫描也不下载辅助组件。
- 延迟监控会测量隧道内的平均 ping。连续三次超过阈值后，它会将当前端点与新鲜
  候选进行比较，只有扫描器选出另一个更优端点时才切换。自动搜索最多每 30 分钟
  执行一次（冷却时间重启后仍会保留）。

主要设置：

- 接口 —— `warp`；
- MTU —— `1280`；
- 持久保活（Persistent Keepalive）—— `25` 秒；
- 高延迟阈值 —— `250` 毫秒；
- 每个子网的候选数 —— `3`；增大可提高搜索深度，但会消耗更多时间和临时内存；
- 伪装主机名 —— 仅用于首个 AWG 数据包；
- 必需与排除的国家/地区 —— Cloudflare 入口节点所在国家/地区；
- 必需与排除的节点 —— 三字母代码，默认必需节点为 `hkg,nrt,sin`；
- 上游接口 —— 已有的境外隧道，用于连接 WARP 端点。

重要提示：节点 `HKG`/`NRT`/`SIN` 或节点国家 `NL` 并不保证获得对应地区的公网 IP。
Cloudflare 使用 anycast，通常会分配靠近建立会话位置的 WARP 出口。因此，可以先建立
自己的 AWG 或 VPN 隧道到目标地区，并把它的 OpenWrt 逻辑接口名填为上游接口。WARP
只会通过该隧道添加一条到自身 IPv4 端点的点对点路由，并在停止时删除。如果需要严格
保证目标地区 IP，直接把所需流量导向自己的目标地区 VPN 更可靠，而不是叠加第二层 WARP。

检查状态：

```sh
/usr/libexec/warp-manager status
ip -s link show dev warp
logread -e warp-awg -e warp-watchdog -e warp
```

状态中会显示端点、观测到的 Cloudflare 节点和出口国家/地区，以及看门狗最近一次
有效延迟测量值。无需修改主路由即可手动检查出口：

```sh
curl -4 --interface warp --connect-timeout 10 --max-time 20 \
    https://1.1.1.1/cdn-cgi/trace |
    grep -E '^(ip|colo|loc|warp|gateway)='
```

预期值为 `warp=on`。

在不修改当前 WARP 配置的情况下，检查通过 WAN 是否可直接访问最近的境外
Cloudflare 节点：

```sh
wget -qO /tmp/warp-region-test.sh \
    https://raw.githubusercontent.com/wingeva1986/CFWARP-OPENWRT/main/tools/test-direct-regions.sh
sh /tmp/warp-region-test.sh
```

脚本会临时停止正在运行的 WARP，仅通过 WAN 对北欧、中欧和西欧的最近节点做一次
抽样检测，完成后恢复原隧道。列表中包括 `FI/HEL`、`SE/ARN`、`EE/TLL`、
`LV/RIX`、`LT/VNO`、`PL/WAW`、`DE/FRA` 和 `NL/AMS` 等。UCI 和已保存的端点不会
被修改。如需更深入的检查：

```sh
WARP_TEST_SAMPLE=24 sh /tmp/warp-region-test.sh
```

境外的 `NODE` 并不代表境外公网地址：最终结果以报告中的 `SEEN AS` 列为准。

管理命令：

```sh
/usr/libexec/warp-manager reconnect  # 快速重启当前端点
/usr/libexec/warp-manager rescan     # 查找并应用其他端点
/usr/libexec/warp-manager disable
/usr/libexec/warp-manager enable
```

最近一次自动恢复尝试以及当时可用内存会记录在 `/etc/warp/last_recovery`。意外
重启后：

```sh
cat /etc/warp/last_recovery 2>/dev/null
free -m
logread | grep -Ei 'warp|oom|out of memory|killed process|watchdog|panic|thermal'
dmesg | grep -Ei 'oom|out of memory|killed process|watchdog|panic|thermal'
```

最近一次自动端点比较结果：

```sh
cat /etc/warp/last_optimization 2>/dev/null
logread -e warp-watchdog
```

## 卸载

```sh
/usr/libexec/warp-manager unregister
apk del luci-i18n-warp-zh-cn luci-app-warp warp-awg
rm -f /etc/warp/warpscout /etc/warp/warpscout.meta
```

如果还保留旧版本的辅助包：

```sh
apk del warp-warpscout
```

## 安全与兼容性

- 密钥和令牌保存在 `/etc/warp/awg-account.json`，权限为 `0600`；
- AWG 配置保存在 `/etc/warp/awg.conf`，权限为 `0600`；
- 扫描器缓存在 `/etc/warp/warpscout`，元数据为 `/etc/warp/warpscout.meta`；仅在
  缺失、校验失败或版本/架构变化时重新下载；
- 用户态后端不依赖内核版本，也不需要 `kmod-amneziawg`；
- 不会自动修改 Zapret、sing-box、Forkop、PBR、DNS 和防火墙；
- 未设置上游接口时，应用不会添加任何路由；
- IPv4 和 IPv6 可在同一接口内使用，传输端点使用 IPv4/UDP。

## 构建与自动发布

本仓库通过 GitHub Actions 自动执行主机端测试，并使用 OpenWrt 25.12.6 SDK
构建 `aarch64`（armsr/armv8）和 `aarch64_cortex-a53`（qualcommax/ipq807x）两套 APK。
每套构建包含 LuCI 主程序、中文语言包、用户态 AWG 后端和 WARPSCOUT 辅助包。

- 推送到 `main` 或提交 Pull Request：自动测试并构建 APK，作为 Actions Artifact 保存。
- 推送 `v*` 标签：自动构建、生成 `SHA256SUMS` 并创建 GitHub Release。
- 发布清单由同一次构建产生，安装器和首次下载 WARPSCOUT 的管理器均从该清单校验 APK，避免硬编码旧构建哈希。

本地运行主机端测试：

```sh
# Debian/Ubuntu
sudo apt-get update && sudo apt-get install -y gettext build-essential
./tests/run.sh
```

构建结果和校验清单位于
[GitHub Actions](https://github.com/wingeva1986/CFWARP-OPENWRT/actions) 与
[GitHub Releases](https://github.com/wingeva1986/CFWARP-OPENWRT/releases)。
旧实现保存在分支
[`archive/masque-v2.0.1`](https://github.com/wingeva1986/CFWARP-OPENWRT/tree/archive/masque-v2.0.1)。
