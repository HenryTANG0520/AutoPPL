# AutoPPL · Auto Petit Planet · 自动星布谷地

面向《星布谷地》的星球探索助手。通过基础玩法积累每日探索进度，以低层动作、中层项目、高层探索策略组织能力。

**v0.1.0：iPhone 镜像观察开发版，运行于 Mac，Python 3.10+。** 当前提供结构化离线验证和人工监督的镜像观察会话。程序输出语义操作请求，外部操作员通过 iPhone 镜像执行并提交新观察；当前源码尚未内置截图识别与自动点击驱动。

## 已实现能力

| 能力 | 当前范围 |
| --- | --- |
| 每日观察 M37 | 导航、圈数/百分比/奖励展示、五类状态与阿奇宝状态的结构化采集 |
| 物品观察 M24 | 指定物品详情，缺失数量和品质保持未知 |
| 返回探索 M39 | 从已识别页面有界关闭，核对场景空闲 |
| 动作核心 | 点击请求、手势参数校验、待核对动作去重、超时与动作上限 |
| 运行控制 | 会话隔离、暂停/恢复代次、停止请求和事件记录 |
| 报告 | 来源、运行模式、项目结果和返回状态，独立运行目录与回读检查 |

每日完成与奖励领取判据尚待核实，报告对应字段保持未知。钓鱼、赶海、取材、浇水和做饭的指南与局部观察见文档，完整玩法自动执行仍待实现。高层调度方向为就近探索与每日进度优先，明确材料需求优先满足，避免长期重复同类玩法。

## 快速开始

在仓库根目录使用 Python，无运行时第三方依赖：

```sh
python3 -m autoppl --version
python3 -m autoppl replay examples/daily.json
python3 -m autoppl replay examples/item.json
python3 -m unittest discover -s tests -v
```

可选安装命令行入口：

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
autoppl replay examples/daily.json
```

示例是依据游戏内指南与会话记录构造的结构化场景，并非截图识别结果。报告写入 `runs/<run-id>/report.json`，支持 `--output` 指定目录。返回码：0 完整观察闭环，2 部分完成，1 失败或阻塞，130 用户停止。

## iPhone 镜像监督会话

```sh
python3 -m autoppl mirror --project M37 --session coast-01
python3 -m autoppl mirror --project M24 --session coast-01 --item 奇异番茄
```

会话从标准输入逐行读取 JSON，输出下一条操作请求。`mirror` 命令自身不控制鼠标和触屏，操作员必须读取实际镜像画面，执行当前请求后回传新观察。操作说明与消息格式见 [镜像会话指南](docs/08-镜像会话使用.md)。

每个观察包含独立编号、会话、页面、可用控件、业务字段和证据引用。暂停后恢复必须提交新代次的观察。使用 Ctrl-C 停止；外部操作端负责释放自己持有的输入，本程序的停止事件不能证明外部按键已经释放。

## 架构与开发

- 低层：动作请求及有界手势表达，保留点击、长按、拖动和松开触发的区别。
- 中层：基于新观察逐步推进 M24/M37/M39，业务结果与输入回执分开。
- 高层：以共享星球状态调度探索，当前仍处于规格阶段。

[文件规划](docs/02-文件规划.md) · [功能规划](docs/03-功能规划.md) · [低层清单](docs/04-低层动作清单.md) · [中层清单](docs/05-中层基础项目清单.md)

[手机版指南映射](docs/06-iPhone生活指南与UI映射.md) · [局部实测](docs/07-iPhone局部验证记录.md) · [代码计划](planning/README.md) · [验证状态](VALIDATION.md)

v0.1 面向 iPhone 镜像；Windows 适配作为后续独立执行端，复用业务模型，输入与识别需在 Windows 实机验收。

## 来源与许可证

作者：HenryTANG0520。项目地址：[AutoPPL](https://github.com/HenryTANG0520/AutoPPL)。

参考 [AutoHSR](https://github.com/HenryTANG0520/AutoHSR) 与 [AutoZZZ](https://github.com/HenryTANG0520/AutoZZZ) 的观察—操作—核验方式、运行控制及交付文档组织。当前代码为本项目新实现。

源码使用 **GPL-3.0-only**，完整条款见 [LICENSE](LICENSE)。游戏名称、画面及相关资产归其权利人所有；第三方来源见 [LICENSE_NOTICE.md](LICENSE_NOTICE.md)。
