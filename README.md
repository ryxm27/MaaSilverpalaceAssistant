<!-- markdownlint-disable MD033 MD041 -->
<p align="center">
  <img alt="MaaFramework" src="https://cdn.jsdelivr.net/gh/MaaAssistantArknights/design@main/v1/icons/maa-logo_512x512.png" width="200" height="200" />
</p>

<div align="center">

# 白银之城小助手

《白银之城》红藤秘弈（Scarlet Gambit）自动化工具

[![MaaFramework](https://img.shields.io/badge/Powered%20by-MaaFramework-blue)](https://github.com/MaaXYZ/MaaFramework)
[![MPE](https://img.shields.io/badge/UI-MPE%20Desktop-5c6bc0)](https://github.com/kqcoxn/MaaPipelineEditor)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

</div>

本仓库是面向《白银之城》活动「红藤秘弈」的 [MaaFramework](https://github.com/MaaXYZ/MaaFramework) 项目。当前版本可以自动导航并完成整局对局、处理桌边服务、按配置领取竞秘奖励、连续执行多局，并适配难度 IV 及以上的「红藤尽头」选择。

> 本项目为玩家自制第三方工具，与游戏开发商无关。自动化操作可能违反游戏服务条款，请自行评估风险并遵守游戏规则。

## 功能

- 自动进入指定难度并开始红藤秘弈。
- 自动识别手牌、出牌/弃牌按钮、回合目标与分数。
- 自动选择出牌/弃牌，优先尝试达到当前回合目标；无法达到时保留潜在牌型并弃掉低价值牌。
- 计分器支持牌型等级、改牌型规则、加值/乘区及成长/计数类知情者（对齐 silveriawiki 计算器并补全 72 名白名单模型），自动记录本局购买的知情者与拉格并用于出牌估值。
- 出牌时在运行日志输出计分公式，列出基础值、计分牌、生效知情者、计数/成长、额外数值与最终结果。
- 自动完成桌边服务：优先购买知情者，其次购买拉格；知情者只从参考页面的 72 名已知效果白名单中购买，跳过无法匹配/效果未知的知情者。
- 商店不购买火漆印章、消耗品和未知道具。
- 买完当前商品后，若剩余秘密线索大于 16，会自动「更换」刷新商品并继续按同一规则购买。
- 刷新循环会执行到线索不高于 16、无法刷新或余额不足为止，单店最多刷新 30 次。
- 自动处理回合结算和整局结算。
- 难度 IV 及以上可选择在常规回合结束后「结算」或进入「红藤尽头」。
- 支持单局后停止，或连续执行 2/3/5/10 局。
- 整局成功后按配置自动领取竞秘奖励，领取前会识别 Free Time、数量与消耗；失败局不领取。
- 可识别并跳过领取时的空闲行程不足提示，不会购买补充资源。

## 环境要求

- Windows 桌面端
- 游戏《白银之城》，使用 **窗口化 1920×1080** 分辨率，游戏语言为简体中文
- 支持 Agent 的 MaaFramework 客户端，推荐 **MPE Desktop 2.2.2**
- Python 3.10 及以上（当前使用 `maafw==6.1.0rc1`，与 MPE Desktop 2.2.2 一致；Python 3.12/3.14 已验证）

使用前请将游戏停留在「红藤秘弈」界面，并确保 MPE 能识别并操作游戏窗口。

## 安装与运行

### 发布包

1. 从 [Releases](https://github.com/ryxm27/MaaSilverpalaceAssistant/releases) 下载对应版本并解压。
2. 确认系统的 `python` 命令指向 Python 3.10 及以上版本。
3. 安装 Agent 依赖：`python -m pip install -r agent/requirements.txt`。
4. 使用 MPE Desktop 打开解压目录中的 `interface.json`，选择桌面端控制器，运行「红藤秘弈」任务。

> 如果 Agent 启动时报 `No module named maa`，说明 MPE 实际使用的 `python` 没有安装 `maafw`。请用与 MPE 相同的 Python 解释器执行上述 `pip install`。

### 从源码运行

```bash
git clone https://github.com/ryxm27/MaaSilverpalaceAssistant.git
cd MaaSilverpalaceAssistant
git submodule update --init --recursive
python tools/configure.py
python -m pip install -r agent/requirements.txt
```

然后在 MPE Desktop 中打开源码目录的 `assets/interface.json`。

- 源码目录使用 `assets/agent/main.py` 作为入口转发到仓库根目录的 `agent/`。
- 首次拉取源码时必须初始化 `assets/MaaCommonAssets` 并运行 `tools/configure.py`，以准备 OCR 模型。
- OCR 模型不会提交到仓库，发布流程会自动配置。

## 任务选项

在 MPE 的「红藤秘弈」任务中可以配置：

| 选项     | 可选值                                                      | 默认           | 说明                                          |
| -------- | ----------------------------------------------------------- | -------------- | --------------------------------------------- |
| 难度     | 难度 I–VIII                                                 | 难度 II        | 目标关卡难度                                  |
| 红藤尽头 | 不游玩（结算） / 游玩红藤尽头                               | 不游玩（结算） | 仅难度 IV 及以上出现此选择                    |
| 局数     | 单局后停止 / 连续 2 局 / 连续 3 局 / 连续 5 局 / 连续 10 局 | 单局后停止     | 本次任务连续执行的整局数量                    |
| 竞秘奖励 | 不领取 / 每次领取 1 份 / 全部领取                           | 每次领取 1 份  | 仅整局成功时领取；全部领取会受 Free Time 限制 |

「每次领取 1 份」会在奖励界面把领取数量调整到 1 份；「全部领取」会在本次可领数量和 Free Time 允许的范围内尽量多领。

## 已知限制

- 出牌策略仍是启发式，不能保证所有难度都能稳定通关；计分器已覆盖白名单 72 名知情者，但火漆印章/牌上印记、知情者附加特质、任务开始前已持有的状态仍需手动/后续补充；独角之冠的随机印记未纳入确定性分数，幸运之冠按期望值近似，混沌牌本身尚未识别，从局中开始任务时此前购买的知情者/拉格也无法回溯，估值可能偏低。
- 桌边服务不购买火漆印章、消耗品和未知道具。
- 红藤尽头、竞秘奖励后续页面和部分动画路径还需要更多实机对局验证；遇到未知界面时运行会停止报告错误，而不是继续盲目点击。
- 目前仅面向 Windows 桌面端和简体中文 1920×1080 窗口。
- 连续多局时，未能通关的整局也会计入已执行局数。

## 开发

### 目录结构

```text
agent/
├── main.py                 # Agent 入口，注册自定义动作
└── gambit/
    ├── actions.py          # 自定义动作：出牌、商店、整局结算、领奖
    ├── recognizer.py       # 界面/OCR 识别
    ├── planner.py          # 出牌/弃牌策略
    ├── hand_eval.py        # 牌型与计分
    ├── informants.py       # 72 名知情者目录与计分/计数模型
    ├── run_state.py        # 本局商店购买记录与成长/事件计数
    ├── shop.py             # 商店购买与刷新策略
    └── reward.py           # 竞秘奖励领取策略
assets/
├── interface.json          # MPE 任务与选项
├── agent/main.py           # 源码运行时的 Agent 入口转发
└── resource/
    ├── pipeline/gambit.json
    └── image/gambit/
tests/gambit/               # 策略与规则单元测试
docs/zh_cn/develop/         # 规则、UI 与实现记录
```

### 测试

```bash
python -m unittest discover -s tests/gambit -p "test_*.py"
```

### 资源与 Schema 校验

```bash
python -m pip install jsonschema==4.26.0 referencing==0.37.0
python tools/validate_schema.py --schema-dir deps/tools --resource-dirs assets/resource --exclude-dirs assets/resource/announcement --interface-files assets/interface.json
```

可选运行资源检查器：

```bash
npm ci
npx @nekosu/maa-tools check
```

## 文档

- [红藤秘弈规则研究](./docs/zh_cn/develop/scarlet_gambit_rules.md)
- [红藤秘弈计分器实现说明](./docs/zh_cn/develop/scarlet_gambit_calculator.md)
- [界面识别记录](./docs/zh_cn/develop/scarlet_gambit_ui.md)
- [开发计划与实现记录](./docs/zh_cn/develop/scarlet_gambit_plan.md)
- [开发帮助与踩坑记录](./docs/zh_cn/develop/scarlet_gambit_dev_help.md)
- [MaaFramework 文档](https://maafw.com/docs/1.1-QuickStarted)

## 鸣谢

- [MaaFramework](https://github.com/MaaXYZ/MaaFramework)：项目的基础框架。
- [MaaPracticeBoilerplate](https://github.com/MaaXYZ/MaaPracticeBoilerplate)：项目模板。
- [MPE Desktop / MaaPipelineEditor](https://github.com/kqcoxn/MaaPipelineEditor)：界面与调试工具。

## 许可

本项目使用 [MIT License](./LICENSE)。
