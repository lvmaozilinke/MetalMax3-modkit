# 重装机兵3 汉化版 ROM 补丁工具箱（MM3 ModKit）

给《重装机兵3》汉化版（512Mb / 64MiB，BM9J 底本）用的**模块化补丁工具**：
每个功能是一个独立的脚本（`features/*.json`），可以按需勾选，从**纯净 ROM** 生成属于自己的版本。

支持两种用法：

* **可视化界面**：`python gui.py`（Windows，无需安装依赖）
* **命令行**：`python -m modkit.cli --rom 原版.nds --out 输出.nds --features ...`

> 本工具不附带任何 ROM。请自备合法的汉化版 ROM。

## 功能一览

| id | 名称 | 说明 |
| --- | --- | --- |
| `8dir_axis_collision` | 八方向移动 + 逐轴碰撞 | 斜向可走、贴墙滑行不卡角；含追随者动画修复与传送后行走死机修复 |
| `low_encounter` | 低遇敌率曲线 | 判定值 ≤4 不变；>4 时 `4 + (原值-4)/8`。依赖 `8dir_axis_collision` |
| `guide_2r_catalog` | 图鉴 + 2R 调查框（匿名大佬开发） | 双屏图鉴 + 二代式对话框调查（A 空查气泡、X 详情、L/R 分类、A 键动作循环） |

最后一项是**同一个第三方补丁包**（作者：815），已内置在 `vendor/mm3_guide/`，
**不需要另外准备脚本或目录**；补丁本身不提供分项开关，因此图鉴与 2R 调查框作为一项功能一起安装。

## 可视化界面

```
python gui.py
```

1. 选择 ROM（建议用未打过任何补丁的汉化版）
2. 勾选功能
3. 如需图鉴，勾选并指定第三方补丁目录
4. 选择输出路径 → 开始执行

生成的 ROM 请用模拟器打开，并**读取游戏内存档**（不要用旧即时存档，否则跑的还是旧代码）。

## 命令行

```bash
# 列出功能
python -m modkit.cli --list

# 纯净 ROM + 八方向 + 低遇敌
python -m modkit.cli --rom 原版.nds --out 输出.nds --features 8dir_axis_collision,low_encounter

# 纯净 ROM + 图鉴 + 八方向 + 低遇敌
python -m modkit.cli --rom 原版.nds --out 输出.nds \
  --features 8dir_axis_collision,low_encounter \
  --guide "路径/三代图鉴与调查补丁工具815/三代图鉴与调查补丁工具815"
```

## 加一个新功能

1. 在 `features/` 下新建一个 JSON：

```json
{
  "id": "my_feature",
  "label": "界面上的名字",
  "description": "一句话说明",
  "requires": [],
  "base": 33554432,
  "runs": [
    { "offset": 33915168, "old": "041cff20", "new": "4ff79ff8" }
  ]
}
```

* `offset` 是 **ARM9 镜像内的绝对地址**（`0x02000000` 起）；
* `old` 是应用前应当存在的字节（不匹配就报错，防止打到不兼容的版本上）；
* `new` 是替换后的字节；
* 同一个功能可以重复应用（已是 `new` 时自动跳过）。

2. 重新打开 GUI 或 `--list`，新功能会自动出现。

生成 `runs` 的办法：拿"改好的 ARM9 镜像"和"纯净 ARM9 镜像"逐字节比较，
把连续的差异合并成若干段（本仓库的 `tools/make_feature.py` 可以直接做这件事）。

## 原理

NDS 的 ARM9 区是"明文引导桩 + 反向 LZ77 压缩块"。本工具：

1. 解码 ARM9 区 → 内存镜像（`0x02000000` 起）
2. 在镜像上按功能逐段打补丁（校验旧字节）
3. 重新压缩回原区大小，并用 `decode(encode(image)) == image` 自检

因此**不会改变 ROM 结构、不会动存档、也不依赖第三方工具的函数偏移**。

## 发布版本文件夹（约定）

每个版本一个文件夹，结构固定：

```
重装机兵3(<版本>)-汉化-<功能标签>/
    重装机兵3(<版本>)-汉化-<功能标签>.nds
    金手指.txt                  ← 只放代码
    贡献者及功能说明.txt         ← 功能列表 + 贡献者 + 版本/哈希
```

用 `tools/make_release.py` 一条命令生成，和手做的一模一样：

```bash
python tools/make_release.py --rom 纯净ROM.nds --version 1.2   --tag "斜向移动_遇敌优化_2R对话框_图鉴"   --features 8dir_axis_collision,low_encounter,guide_2r_catalog   --outdir C:\Games\MM3
```

后续版本号在 1.1 基础上递增（1.2、1.3 …）。同样的输入会得到同样的 SHA-256
（已验证：1.1 的输出哈希与手工版一致）。

## 目录

```
modkit/     核心：pack.py（LZ 编解码）、rom.py（解码/重打包）、patch.py（功能加载与应用）、cli.py
features/   功能脚本（一个功能一个 JSON）
gui.py      Windows 可视化界面
tools/      make_feature.py（由镜像生成功能 JSON）、make_release.py（生成版本文件夹）
templates/  版本说明模板
data/       通用金手指（只含代码）
```

## 许可与致谢

* 本仓库自己的代码：MIT。
* **图鉴与调查补丁**：由作者 **815** 制作，版权归作者。为了方便"一键安装"，
  本仓库把该补丁（含 `assets/`、`vendor/ndspy`）**原样收录**在 `vendor/mm3_guide/`，
  未做任何改动，也不主张任何权利。若作者希望改为"由用户自行下载"的方式，
  把该目录删掉、工具改成提示用户指定目录即可（代码里已保留 `--guide` 入口）。
* 如果你要二次分发本仓库，请一并保留 `vendor/mm3_guide/README.md` 里的作者署名。

## 底本要求（重要）

* 图鉴与 2R 调查框这一项，必须用 **66,103,592 字节的汉化底本**（与 1.1 版相同的那个 dump）。
* 64MiB 的「泛游系&游游星&α聯合漢化組」版本**容器布局不同**，第三方补丁会以
  `原RSA块位置不兼容` 拒绝；此时可以：
  * 换成 66,103,592 字节的底本；或
  * 取消勾选「图鉴 + 2R 调查框」，只安装本工具自己的功能；
  * 命令行加 `--allow-guide-failure` 自动跳过图鉴继续。
* 其它功能（八方向、低遇敌）只改 ARM9 镜像，对两种 dump 都适用。

## 已知限制

* 只支持"同一汉化底本"的汉化 ROM（BM9J）；异版汉化、改字库/改模型需自行适配。
* `old` 字节不匹配时会明确报错，不会静默跳过。
