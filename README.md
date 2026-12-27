<!-- markdownlint-disable MD033 MD041 -->
<p align="center">
  <img alt="MaaFramework" src="https://cdn.jsdelivr.net/gh/MaaAssistantArknights/design@main/v1/icons/maa-logo_512x512.png" width="200" height="200" />
</p>

<div align="center">

# 白银之城小助手

《白银之城》红藤秘弈（Scarlet Gambit）自动化工具

[![MaaFramework](https://img.shields.io/badge/Powered%20by-MaaFramework-blue)](https://github.com/MaaXYZ/MaaFramework)
[![UI](https://img.shields.io/badge/UI-MXU-5c6bc0)](https://github.com/MistEO/MXU)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

</div>

## 项目介绍

本仓库是面向《白银之城》活动「红藤秘弈」的 [MaaFramework](https://github.com/MaaXYZ/MaaFramework) 自动化工具。当前版本可以自动进入指定难度并完成整局对局、处理桌边服务、按配置领取竞秘奖励和连续执行多局，并支持难度 IV 及以上的「红藤尽头」选择。

- 自动识别手牌与界面状态，自动选择出牌/弃牌并处理回合结算。
- 计分器覆盖 70 名白名单知情者，支持牌型等级、知情者效果、自身成长和附加特质，并结合本局购买记录估值。
- 自动购买知情者与拉格、跳过印章/未知道具，按线索余额自动刷新商品。
- 支持难度、红藤尽头、局数与竞秘奖励配置；运行日志只保留必要记录。

详细功能、任务选项与已知限制见 [使用说明](./docs/zh_cn/usage.md)，开发、规则与实现记录见 [开发文档](./docs/zh_cn/develop/development.md)。

> 本项目为玩家自制第三方工具，与游戏开发商无关。自动化操作可能违反游戏服务条款，请自行评估风险并遵守游戏规则。

本项目使用 [MIT License](./LICENSE)。

## 环境要求

- Windows 桌面端（x86_64 或 ARM64）
- 游戏《白银之城》，使用**窗口化 1920×1080** 分辨率，游戏语言为简体中文
- Python 3.10 及以上，且系统 `python` 命令可用
- 发布包已包含 MXU 与 MaaFramework 运行库，无需安装 MPE Desktop

使用前请将游戏停留在「红藤秘弈」界面。

## 安装与运行

1. 从 [Releases](https://github.com/ryxm27/MaaSilverpalaceAssistant/releases) 下载 Windows 压缩包并解压到可写目录：
   - 多数电脑：`MaaSilverpalaceAssistant-win-x86_64-<版本>.zip`
   - Windows ARM64：`MaaSilverpalaceAssistant-win-aarch64-<版本>.zip`
2. 在解压目录安装 Agent 依赖：

   ```bash
   python -m pip install -r agent/requirements.txt
   ```

3. 双击运行 `mxu.exe`，选择桌面端控制器和「红藤秘弈」任务，在任务界面配置难度、红藤尽头、局数与竞秘奖励后开始运行。

> 若游戏以管理员权限运行，请同样以管理员权限启动 `mxu.exe`；若 Agent 启动时报 `No module named maa`，请确认系统 `python` 命令与第 2 步安装依赖使用的解释器一致。
