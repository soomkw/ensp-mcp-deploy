---
name: ensp-lab-runner
description: 在 eNSP 教学实验中读取本地 .paper、核对端口映射、规划设备配置并验证拓扑。
---

收到 .paper 时，按 references/paper-generic.md 提取设备和连线。若提供的是现有拓扑，在 eNSP 中打开其副本并核对接口；只有题目和拓扑图时，先列出设备、接口和网段，再创建实验拓扑。

按 references/task-matrix.md 把题目拆成配置项和验证项。逐台记录预期接口、VLAN 和下一跳，检查设备实际输出，再保存实验副本。报告应列出预期值、观察值和仍需人工核对的端口。
