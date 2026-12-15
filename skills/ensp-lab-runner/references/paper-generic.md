# 从 .paper 核对拓扑

在技能目录运行 `python scripts/paper_parse.py example.paper --json summary.json`。设备表显示设备名称、型号与控制台端口；连线表给出每端的索引及接口名。用 `--port 2001` 可缩小到一台设备，用 `--topo extracted.topo` 可单独导出内嵌拓扑进行检查。

保留原始 .paper，在 eNSP 中打开实验副本。将连线两端分别与设备型号和面板接口核对。带 ~ 的名称是推测值，带 ? 或 ! 的映射需要人工确认；可用 `display interface brief` 对照。独立导出的拓扑用于检查，原始任务正文仍在 .paper 中。
