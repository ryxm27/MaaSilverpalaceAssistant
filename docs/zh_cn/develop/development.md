# 开发说明

本文档汇总仓库结构、源码开发、测试校验、相关文档与致谢；用户安装运行见 [README](../../../README.md)，功能与限制见 [使用说明](../usage.md)。

## 目录结构

```text
agent/
├── main.py                 # Agent 入口，注册自定义动作
└── gambit/
    ├── actions.py          # 自定义动作：出牌、商店、整局结算、领奖
    ├── recognizer.py       # 界面/OCR 识别
    ├── planner.py          # 出牌/弃牌策略
    ├── hand_eval.py        # 牌型与计分
    ├── informants.py       # 70 名知情者目录与计分/计数模型（另含混沌印记排除名单）
    ├── run_state.py        # 本局商店购买记录与成长/事件计数
    ├── shop.py             # 商店购买与刷新策略
    └── reward.py           # 竞秘奖励领取策略
assets/
├── interface.json          # ProjectInterface V2 任务与选项
├── agent/main.py           # 源码运行时的 Agent 入口转发
└── resource/
    ├── pipeline/gambit.json
    └── image/gambit/
tests/gambit/               # 策略与规则单元测试
docs/zh_cn/develop/         # 规则、UI 与实现记录
```

## 从源码准备

```bash
git clone --recurse-submodules https://github.com/ryxm27/MaaSilverpalaceAssistant.git
cd MaaSilverpalaceAssistant
git submodule update --init --recursive
python tools/configure.py
python -m pip install -r agent/requirements.txt
```

- `assets/interface.json` 是 ProjectInterface V2 项目入口，源码运行时通过 `assets/agent/main.py` 转发到仓库根目录的 `agent/`。
- 首次拉取源码必须初始化 `assets/MaaCommonAssets` 并运行 `tools/configure.py` 准备 OCR 模型；OCR 模型不提交到仓库，发布流程会自动配置。
- 调试时以 `assets/interface.json` 为客户端项目入口；发布包由 CI 打入 MaaFramework 运行库、资源、Agent 与 `mxu.exe`（推送 `v*` 标签触发 `.github/workflows/install.yml`）。

## 测试与校验

```bash
python -m unittest discover -s tests/gambit -p "test_*.py"
```

```bash
python -m pip install jsonschema==4.26.0 referencing==0.37.0
python tools/validate_schema.py --schema-dir deps/tools --resource-dirs assets/resource --exclude-dirs assets/resource/announcement --interface-files assets/interface.json
```

可选运行资源检查器：

```bash
npm ci
npx @nekosu/maa-tools check
```

## 相关文档

- [红藤秘弈规则研究](scarlet_gambit_rules.md)
- [红藤秘弈计分器实现说明](scarlet_gambit_calculator.md)
- [界面识别记录](scarlet_gambit_ui.md)
- [开发计划与实现记录](scarlet_gambit_plan.md)
- [开发帮助与踩坑记录](scarlet_gambit_dev_help.md)
- [MaaFramework 文档](https://maafw.com/docs/1.1-QuickStarted)

## 鸣谢

- [MaaFramework](https://github.com/MaaXYZ/MaaFramework)：项目的基础框架。
- [MaaPracticeBoilerplate](https://github.com/MaaXYZ/MaaPracticeBoilerplate)：项目模板。
- [MXU](https://github.com/MistEO/MXU)：发布包使用的通用 ProjectInterface 客户端。
- [MaaPipelineEditor](https://github.com/kqcoxn/MaaPipelineEditor)：开发调试工具。

## 许可

本项目使用 [MIT License](../../../LICENSE)。
