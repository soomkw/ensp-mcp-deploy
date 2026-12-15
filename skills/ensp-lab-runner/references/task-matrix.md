# 二层交换与静态路由实验

### VLAN / Trunk / Access

```
vlan batch 10 20 100
interface GigabitEthernet0/0/1              # 接终端
 port link-type access
 port default vlan 10
interface GigabitEthernet0/0/2              # 上行 Trunk
 port link-type trunk
 port trunk allow-pass vlan 10 20 100
 undo port trunk allow-pass vlan 1         # 只放行需要的，别留 VLAN1
```
- 验证：`display vlan`（各 VLAN 的 UT/TG 列表）、`display port vlan`
- 坑：接 AP 的口要 `port trunk pvid vlan <管理VLAN>`；Hybrid 才需要 `port hybrid untagged vlan`，别在 Trunk 口上用它。
- 坑：S5700 **没有** `Ethernet0/0/x`，写错口名报错但不明显。

### 2.2 端口隔离 / Hybrid

```
interface GigabitEthernet0/0/1
 port-isolate enable group 1                # 同组内二层隔离，上行口不入组
```
- 验证：`display port-isolate group all`
- 坑：隔离组只隔离**同组**流量，跨交换机不生效；要跨设备隔离得用 VLAN 或 ACL。

### 2.3 STP / RSTP / MSTP

```
stp mode rstp                                # 或 mstp
stp instance 1 root primary                  # MSTP：实例 1 的主根
stp instance 2 root secondary
interface GigabitEthernet0/0/3
 stp edged-port enable                       # 接终端
 stp bpdu-protection
```
- 验证：`display stp brief`（看 ROOT/DESIGNATED/ALTE 与端口状态）、`display stp instance 1`
- 坑：MSTP 要 `region-name` + `instance vlan` 两侧**完全一致**，否则各算各的域，负载分担失效。
- 坑：接 PC 的口忘了 `edged-port`，PC 开关机就触发拓扑震荡。

### 2.4 Eth-Trunk

```
interface Eth-Trunk 1
 mode lacp-static                            # 静态 LACP；手动 mode manual load-balance
interface GigabitEthernet0/0/1
 eth-trunk 1
interface GigabitEthernet0/0/2
 eth-trunk 1
```
- 验证：`display eth-trunk 1`（成员 `Selected`）、`display lacp peer`
- 坑：成员口不能先配 IP/VLAN，加了 eth-trunk 会清；两端模式必须一致。
- 坑：跨设备聚合（M-LAG/堆叠）在 S 系列 eNSP 里通常做不了，题目要就说明并降级。

### 2.5 静态路由

```
ip route-static 192.168.20.0 255.255.255.0 10.1.1.2
ip route-static 0.0.0.0 0.0.0.0 10.1.1.2
ip route-static 0.0.0.0 0.0.0.0 10.1.1.6 preference 70    # 浮动备份
```
- 验证：`display ip routing-table 192.168.20.0`（Proto=Static，下一跳对）
- 坑：`preference` 值越大越**不**优先；默认 60。
- 坑：只写一边不通——回程路由必须对端也配。
