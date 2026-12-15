# eNSP MCP Windows 一键部署包 3.9

本包包含 ensp-mcp 1.3.0、Windows 安装入口和 ensp-lab-runner 教学技能。3.9 增加技能安装选项和离线 .paper 拓扑解析。MCP 源码和署名见 [ensp-mcp-1.3.0](ensp-mcp-1.3.0)，其许可证见 [LICENSE](ensp-mcp-1.3.0/LICENSE)。

## Windows 安装

获取此版本的完整仓库并解压。在已安装 eNSP 的 Windows 实验机上，双击 `一键部署.bat`，它调用同目录的 `deploy.ps1`。脚本安装 MCP、复制技能、配置客户端。安装后重新启动客户端，在 WorkBuddy 的连接器设置中信任 ensp-mcp。

从仓库根目录运行以下任一命令，可单独安装一项：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\deploy.ps1 -OnlySkill
powershell -NoProfile -ExecutionPolicy Bypass -File .\deploy.ps1 -SkipSkill
```

技能默认复制到用户目录的 `.workbuddy/skills/ensp-lab-runner`，已有 `.claude` 目录时也会安装到该客户端。安装会更新目标目录中的同名技能文件。

## 教学实验

[技能手册](skills/ensp-lab-runner/SKILL.md) 介绍如何从题目、已有拓扑或 .paper 开始，并附 VLAN、端口隔离、生成树、链路聚合和静态路由的配置与检查示例。

读取本地实验文件，或将摘要导出为 JSON：

```powershell
python skills/ensp-lab-runner/scripts/paper_parse.py example.paper --json summary.json
```

可以用 [合成练习](示例/拓扑核对练习.md) 演练配置与验收。

现有 MCP 的完整使用说明见 [库文档](ensp-mcp-1.3.0/README.md)。

## 三、使用流程
提示词示例：请根据实验要求和拓扑图核对交换机两端的 VLAN，记录验证结果并保存实验配置。

```
environment_check → list_models → topo_create → topo_add_devices
→ topo_connect → topo_layout → topo_validate
→ （在 eNSP 里打开拓扑、全选启动设备）
→ device_batch / device_push_config / device_exec / device_probe
→ lab_verify      ← 判定配置是否真的生效（PASS / FAIL）
→ command_trace   ← 生成命令留痕可视化报告
```

### `device_batch` 并发下发

```json
{"topo_path": "D:/work/lab.topo",
 "configs": {"FW1": "sysname FW1\n...", "FW2": "sysname FW2\n..."},
 "concurrency": 4}
```

`devices` 省略 = 拓扑里所有带 console 的设备，也可以写设备名、类别（`AR`/`LSW`/`FW`/`WLAN`/`CLIENT`）
或 `all`。`commands` 和 `configs` 二选一：前者给同一组命令，后者每台一份配置（`save` 默认开）。
返回每台的 `ok`、执行条数、错误数、失败命令和 `durationMs`，完整回显要 `include_results=true` 才带。

### `lab_verify` 自动验收

```json
{"topo_path": "D:/work/lab.topo", "suite": "fw_ha",
 "save_report": "D:/work/lab-verify.json"}
```

内置套件：`reachable`（逐台登录体检）、`fw_ha`（HRP 角色 + 心跳口 + VRRP 主备）、
`bfd`、`ospf`、`vrrp`、`vlan`。也可以给 `checks` 自定义检查项，
`expect` 支持 `contains` / `notContains` / `regex` / `notRegex` /
`minCount{"pattern","atLeast"}` / `reachable` / `maxLoss`。
`target` 用设备类别时自动展开到该类所有设备；拓扑里没有这类设备记 SKIP 而不是 FAIL。

`command_trace` 参数：

| 参数 | 说明 |
|---|---|
| `path` | `.topo` 路径；省略用最近一次用过的拓扑 |
| `device` | 只看某台设备，例如 `"FW1"` |
| `out_path` | 报告输出位置，默认是拓扑同目录的 `<拓扑名>-commands.html` |
| `limit` | 最多取最近多少条命令，默认 2000（1–20000） |
| `show_output` | 明细里是否带命令回显，默认带 |
| `open_browser` | 生成后自动用默认浏览器打开，默认不打开 |

留痕日志：`%USERPROFILE%\.ensp-mcp\commands.jsonl`（一条命令一行，超过 8 MB 自动轮转为 `.jsonl.1`；
可用环境变量 `ENSP_MCP_LOG_DIR` 改目录）。留痕是自动的，不需要额外开关。

---

## 四、配置结果

- MCP 名称：`ensp-mcp`（stdio）
- 启动命令：`%USERPROFILE%\.venvs\ensp-mcp\Scripts\python.exe -m ensp_mcp.server`
- 配置位置：Claude Code → `%USERPROFILE%\.claude.json`；WorkBuddy → `%USERPROFILE%\.workbuddy\mcp.json`
- 工具数量：**19 个**（拓扑 9 + 设备库 1 + 启动检查 1 + 设备配置 5 + 命令留痕 1 + 批量并发 1 + 自动验收 1）

---

## 五、手动部署（等价步骤）

```powershell
# 1. Python 3.10+（已装可跳过）
.\python-3.12.10-amd64.exe /quiet InstallAllUsers=0 PrependPath=0

# 2. 建虚拟环境
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m venv "$env:USERPROFILE\.venvs\ensp-mcp"

# 3. 离线安装（wheel 不匹配就改装源码目录）
& "$env:USERPROFILE\.venvs\ensp-mcp\Scripts\python.exe" -m pip install --no-index --find-links .\wheelhouse ensp-mcp==1.2.1

# 4. Host-Only 网卡（缺了 AR/WLAN 起不来；需管理员）
& "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe" hostonlyif create

# 5. 自检
& "$env:USERPROFILE\.venvs\ensp-mcp\Scripts\python.exe" -m ensp_mcp.doctor

# 6. 注册
claude mcp add --scope user ensp-mcp -- "$env:USERPROFILE\.venvs\ensp-mcp\Scripts\python.exe" -m ensp_mcp.server
```

---

## 六、运行前提与已知问题

- 需要 **eNSP 1.3.00**（默认 `C:\Program Files\Huawei\eNSP`）与 **VirtualBox 5.2.x**；
  AR / WLAN / 防火墙等虚拟机设备还依赖对应模板机和镜像。本包**不包含**这些厂商软件。
- **Host-Only 网卡缺失** → AR/WLAN 设备无法启动，脚本会自动创建。
- `USG6000V` 需要额外注册 `vfw_usg.vdi`，`NE40E/CE` 需要 SVRP 镜像；普通实验用 **USG5500** 即可。
- 拓扑类工具是离线文件操作，**不需要 eNSP 运行**；设备类工具要求 eNSP 已启动且设备已开机（图标变绿）。
- 覆盖安装报 **WinError 32 / safe-delete 失败**：说明还有 `ensp-mcp.exe` 在跑。新脚本会自动结束它；
  手动兜底：任务管理器结束 `ensp-mcp.exe`，或 `taskkill /f /im ensp-mcp.exe` 后重跑。
- MCP 服务不会热加载源码：改了 `ensp-mcp-1.3.0\` 里的代码要重新安装并重启客户端。

---

## 七、卸载

```powershell
claude mcp remove --scope user ensp-mcp
Remove-Item -Recurse -Force "$env:USERPROFILE\.venvs\ensp-mcp"
Remove-Item -Recurse -Force "$env:USERPROFILE\.ensp-mcp"   # 命令留痕日志（想留证据就别删）
```

WorkBuddy 侧：删掉 `%USERPROFILE%\.workbuddy\mcp.json` 里的 `ensp-mcp` 条目，或直接在连接器管理里移除。
Python 3.12 如不再需要，可在「设置 → 应用」中卸载。
