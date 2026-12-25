# 测试说明

`./tests/run.sh` 在构建机上执行。它会检查 shell 语法、JSON、PO 翻译、
ACL/RPC 白名单、未显式设置上游接口时不会自动添加路由、不会生成防火墙规则、
事务回滚、AWG UAPI 控制器，以及固定版本的上游源码。

需要 Python 3、C 编译器、Go 和 `patch`。扫描器参数的回归测试会根据包内补丁
构建真实代码，并在不访问 Cloudflare 的情况下验证带伪装与不带伪装的注册流程。
它还会验证 HTTPS 不可用时切换到其他路径、限制重试次数，以及在 API 拒绝、
证书错误或创建配置失败后停止。扫描器缓存测试使用假下载/解包工具，验证缓存
写入 `/etc/warp/warpscout`、重启复用、损坏后自动重新下载。状态测试验证运行中的
`interface_up` 不会被历史 `last_error` 误改为 `error`，而接口未运行时会保留错误状态。
信号测试验证管理器收到 `SIGTERM` 后会释放锁并立即退出，不会继续执行后续命令；
回滚测试验证连接失败恢复旧隧道后会重新启动 Watchdog，且优化流程不会误启动。

`tests/router-integration.sh` 用于一次性测试路由器（OpenWrt 25.12）。它会执行
真实注册，因此必须显式设置 `WARP_ACCEPT_CLOUDFLARE_TERMS=YES`。脚本会比较
注册前后的 IPv4/IPv6 路由、`firewall`、`dhcp` 和 resolv 文件，验证用户态
AWG TUN、真实 `warp=on`、文件权限、接口名冲突处理、停用、快速重新连接、
移除注册，以及 ubus/logread 中不出现密钥。

重启持久性测试分两个阶段执行：

```sh
WARP_ACCEPT_CLOUDFLARE_TERMS=YES ./router-integration.sh pre-reboot
reboot
WARP_ACCEPT_CLOUDFLARE_TERMS=YES ./router-integration.sh post-reboot
```

无 WAN 的场景只能在隔离测试环境中执行。
