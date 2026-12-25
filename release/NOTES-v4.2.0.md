# WARP

## OpenWrt — 4.2.0-r3

- Cloudflare 注册地址已更新为 `api.devices.cloudflare.com`。
- 为 API 增加了兼容 TLS 1.2 且校验证书的支持，支持通过临时 AWG 隧道检查 HTTPS，
  并在发生网络错误时选择其他路径。
- 注册与节点搜索组件更新到 `0.16.0-r5`。首次使用或缓存失效时下载并校验，随后
  缓存到 `/etc/warp/warpscout` 和 `.meta`，后续重启和扫描直接复用。
- 快速扫描地址池改为 `8.35.211.0/24`、`8.39.125.0/24`、`8.47.69.0/24`；
  默认 colo 必需过滤为 `hkg,nrt,sin`。
- 修复状态报告把历史错误误报为当前故障的问题：`interface_up` 和 `disabled`
  不再因为残留的 `last_error` 被改成 `error`。
- 修复信号处理：管理器、运行器和 API 适配器收到 `HUP/INT/TERM` 后会清理并立即
  退出，避免管理器提前释放锁后继续修改配置。
- 修复连接失败回滚流程：旧隧道恢复后会重新启动 Watchdog；优化流程不受影响。
- 本版本仅保留 `aarch64` 与 `aarch64_cortex-a53` 的当前 APK。

安装或更新：

```sh
wget -qO- https://raw.githubusercontent.com/wingeva1986/CFWARP-OPENWRT/main/install.sh | sh
```

接口需要在 Forkop、PBR 或其他路由系统中自行选择。
现有的 VPN、DNS 和防火墙不会被自动重配置。
