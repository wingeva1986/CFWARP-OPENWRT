# OpenWrt 的 Cloudflare WARP

这是一个轻量级 LuCI 应用，用于注册 Cloudflare WARP，并通过用户空间版 AmneziaWG（AWG）创建独立的 `warp` 网络接口。

本应用**不会修改 DNS、防火墙或用户流量的路由规则**。创建接口后，需要在 Forkop、PBR 或其他策略路由系统中自行选择 `warp` 接口。

常驻安装的组件只有 WARP、LuCI 翻译文件和 AWG 后端。用于注册账户及检测 AWG Endpoint 的精简非交互式辅助程序会临时下载到 `/tmp`，使用 SHA-256 校验，并在首次注册或手动搜索其他 Endpoint 后立即删除。因此，该辅助程序约 9.2 MB 的体积不会长期占用路由器 Flash 空间。

## 安装

目前支持使用 `apk` 包管理器的 OpenWrt，目标架构为 `aarch64` 和 `aarch64_cortex-a53`：

```sh
wget -qO- https://raw.githubusercontent.com/BAzeRlok/CFWARP-OPENWRT/main/install.sh | sh
```

也可以向安装脚本传入可选参数：

```sh
wget -qO- https://raw.githubusercontent.com/BAzeRlok/CFWARP-OPENWRT/main/install.sh |
WARP_SNI=ozon.ru \
WARP_NODE_COUNTRIES=NL \
WARP_NODES=AMS \
WARP_EXCLUDE_NODE_COUNTRIES=RU \
WARP_EXCLUDE_NODES=DME \
WARP_UPSTREAM_INTERFACE=foreign_awg sh
```

所有下载的 APK 软件包和临时扫描程序都会使用项目发布的 SHA-256 值进行校验。重新安装时，如果没有通过对应环境变量指定新值，则保留已有设置。旧版本遗留的 `warp-warpscout` 软件包会自动删除。

## 管理

打开 LuCI：**网络 → WARP**。

- **重新连接**：快速重启当前 Endpoint，不执行节点搜索。
- **寻找其他 Endpoint**：下载临时扫描程序，使用真实流量检测候选节点，并保存检测结果最好的节点。
- **Watchdog（看门狗）**：连续 5 次检查失败后，重启当前 Endpoint；此过程不会扫描节点，也不会下载辅助组件。
- **延迟监控**：测量隧道内部的平均 Ping。连续 3 次超过阈值后，将当前 Endpoint 与新候选节点进行比较；只有扫描器选出更好的其他 Endpoint 时才会切换。自动搜索频率不高于每 30 分钟一次。

### 主要设置

- 网络接口：`warp`。
- MTU：`1280`。
- Persistent Keepalive（持久保活）：`25` 秒。
- 高延迟阈值：`250` 毫秒。
- 每个子网的候选节点数量：`3`。增加该值可以扩大搜索深度，但会增加搜索耗时和临时内存占用。
- 伪装名称：仅用于第一个 AWG 数据包。
- 指定国家和排除国家：指 Cloudflare **入口节点**所在国家。
- 指定节点和排除节点：使用三字母城市代码，例如 `AMS` 或 `DME`。
- 上游接口：用于连接 WARP Endpoint 的现有境外隧道接口。

> **注意：**选择 `AMS` 节点或指定入口节点国家为 `NL`，并不能保证获得荷兰公网 IP。Cloudflare 使用 Anycast 网络，WARP 出口通常位于建立会话的位置附近。
>
> 如果希望通过荷兰网络接入，可以先建立自己的荷兰 AWG 或 VPN 隧道，再将该隧道在 OpenWrt 中的逻辑接口名称设置为上游接口。WARP 只会通过该隧道为自己的 IPv4 Endpoint 添加一条精确路由，并在停止时删除该路由。
>
> 如果必须确保使用荷兰公网 IP，更可靠的方式是将需要指定出口的流量直接路由到自己的荷兰 VPN，而不是再套一层 WARP。

## 检查运行状态

执行以下命令查看状态、接口统计信息和相关日志：

```sh
/usr/libexec/warp-manager status
ip -s link show dev warp
logread -e warp-awg -e warp-watchdog -e warp
```

状态信息会显示 Endpoint、Cloudflare 实际观测到的节点和出口国家，以及最近一次有效的延迟测量结果（前提是 Watchdog 已执行过检测）。

可以通过以下命令手动检查 WARP 出口，且不会改变系统默认路由：

```sh
curl -4 --interface warp --connect-timeout 10 --max-time 20 \
    https://1.1.1.1/cdn-cgi/trace |
    grep -E '^(ip|colo|loc|warp|gateway)='
```

预期结果中应包含：

```text
warp=on
```

其中，`ip` 表示公网出口 IP，`colo` 表示 Cloudflare 数据中心代码，`loc` 表示出口国家代码，`warp` 表示 WARP 状态。

## 检查 WAN 能否直连境外 Cloudflare 节点

可以在不改变当前 WARP 配置的情况下，检测 WAN 是否能够直连附近的境外 Cloudflare 节点：

```sh
wget -qO /tmp/warp-region-test.sh \
    https://raw.githubusercontent.com/BAzeRlok/CFWARP-OPENWRT/main/tools/test-direct-regions.sh
sh /tmp/warp-region-test.sh
```

脚本会暂时停止正在运行的 WARP，严格通过 WAN 对北欧、中欧和西欧附近节点进行一轮抽样检测，然后恢复原来的隧道。检测范围包括但不限于：

| 国家代码 | 城市代码 | 城市 |
|---|---|---|
| FI | HEL | 赫尔辛基 |
| SE | ARN | 斯德哥尔摩 |
| EE | TLL | 塔林 |
| LV | RIX | 里加 |
| LT | VNO | 维尔纽斯 |
| PL | WAW | 华沙 |
| DE | FRA | 法兰克福 |
| NL | AMS | 阿姆斯特丹 |

该脚本不会修改 UCI 配置或已保存的 Endpoint。

如需进行更深入的检测，可以增加抽样数量：

```sh
WARP_TEST_SAMPLE=24 sh /tmp/warp-region-test.sh
```

**注意：**报告中的境外 `NODE` 并不意味着最终公网地址也在境外；最终结果应以报告中的 `SEEN AS`（实际观测到的出口）列为准。

## 管理命令

```sh
# 快速重启当前 Endpoint
/usr/libexec/warp-manager reconnect

# 重新搜索并应用其他 Endpoint
/usr/libexec/warp-manager rescan

# 禁用 WARP
/usr/libexec/warp-manager disable

# 启用 WARP
/usr/libexec/warp-manager enable
```

最后一次自动恢复尝试及当时可用的内存信息会记录在 `/etc/warp/last_recovery`。如果路由器发生意外重启，可以执行以下命令排查：

```sh
cat /etc/warp/last_recovery 2>/dev/null
free -m
logread | grep -Ei 'warp|oom|out of memory|killed process|watchdog|panic|thermal'
dmesg | grep -Ei 'oom|out of memory|killed process|watchdog|panic|thermal'
```

查看最近一次自动 Endpoint 比较结果：

```sh
cat /etc/warp/last_optimization 2>/dev/null
logread -e warp-watchdog
```

## 卸载

先注销 WARP 账户并清理相关状态：

```sh
/usr/libexec/warp-manager unregister
```

然后删除软件包：

```sh
apk del luci-i18n-warp-zh-cn luci-app-warp warp-awg
```

如果系统中还残留旧版本的辅助软件包：

```sh
apk del warp-warpscout
```

## 安全性与兼容性

- WARP 密钥和 Token 保存在 `/etc/warp/awg-account.json` 中，文件权限为 `0600`。
- AWG 配置保存在 `/etc/warp/awg.conf` 中，文件权限为 `0600`。
- 临时扫描程序仅在注册账户或手动搜索 Endpoint 时下载。
- 用户空间后端不依赖特定内核版本，也不需要安装 `kmod-amneziawg`。
- 不会自动修改 Zapret、sing-box、Forkop、PBR、DNS 或防火墙配置。
- 未指定上游接口时，本应用不会主动添加路由。
- 同一个网络接口内部支持 IPv4 和 IPv6；Endpoint 传输使用 IPv4/UDP。

## 编译

仓库根目录用于构建 LuCI 软件包。

- `warp-awg/`：包含用户空间版 AmneziaWG 及精简 UAPI 控制器的 OpenWrt 构建配方。
- `warp-warpscout/`：包含专用临时辅助程序的构建配方，该程序用于注册 WARP 账户及检测 AWG Endpoint。

自适应 Endpoint 扫描已加入逐候选指标采集、持久历史、按网段动态抽样及 Watchdog 历史候选比较。**启用该功能需要从当前分支重新编译 `warp-warpscout` r6**；旧 Release 中的辅助程序不支持指标接口，管理器会自动检测并回退到兼容扫描模式。实现细节和抽样规则见 [`docs/adaptive-endpoint-scan.md`](docs/adaptive-endpoint-scan.md)。

运行测试：

```sh
./tests/run.sh
```

编译生成的 APK 和 `SHA256SUMS` 文件位于 [GitHub 最新 Release](https://github.com/BAzeRlok/CFWARP-OPENWRT/releases/latest)。

此前的 Masque 实现保留在 [`archive/masque-v2.0.1` 分支](https://github.com/BAzeRlok/CFWARP-OPENWRT/tree/archive/masque-v2.0.1)。


## 中文界面

本仓库提供简体中文 LuCI 翻译，语言文件位于 `po/zh-cn/warp.po`。安装脚本会安装 `luci-i18n-warp-zh-cn` 软件包。请在 LuCI 的语言设置中选择简体中文，以显示中文界面。

旧版俄语翻译已从本仓库移除。
