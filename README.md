# 重装机兵3 ROM 补丁工具箱 / Metal Max 3 ROM ModKit

[中文](#中文) | [English](#english)

---

## 中文

给《重装机兵3》NDS 版用的**模块化补丁工具**：每个功能一个独立脚本（`features/*.json`），
从**未打补丁的 ROM** 生成属于自己的版本。支持中文汉化版与英文翻译版（见下表）。

> 本仓库不附带任何 ROM，请自备合法副本。

### 功能

| id | 名称 | 中文汉化版 | 英文翻译版 |
| --- | --- | --- | --- |
| `8dir_axis_collision` | 八方向移动 + 逐轴碰撞 | ✅ | ✅ |
| `low_encounter` | 低遇敌率曲线 | ✅ | ✅ |
| `guide_2r_catalog` | 图鉴 + 2R 调查框（匿名开发者提供） | ✅ | ❌（见下） |

前两项只改 ARM9 代码，对两种 ROM 都适用；第三项来自一个第三方补丁包，
其钩子、字体与图鉴资源都按中文底本制作，**只支持中文汉化版**。

### 用法

**可视化界面**（Windows，无需安装依赖）：

```
python gui.py        # 或双击 启动工具.bat
```

界面右上角可切换 **中文 / English**；勾选功能 → 选输出 → 开始执行。

**命令行**：

```bash
python -m modkit.cli --list
python -m modkit.cli --rom 原版.nds --out 输出.nds --features 8dir_axis_collision,low_encounter
python -m modkit.cli --rom 原版.nds --out 输出.nds --features 8dir_axis_collision,low_encounter,guide_2r_catalog
```

`--allow-guide-failure`：图鉴补丁不兼容时跳过它、继续安装其它功能。

### 底本要求（工具会自动规整）

| dump | 大小 | 处理 |
| --- | --- | --- |
| 中文汉化 · 联机修复版 | 66,103,592 | 补齐到 64MiB，保留原 RSA 块 |
| 中文汉化 · 泛游系原版 | 64 MiB | 把 RSA 块偏移重建到末尾空白区 |
| 英文翻译版（T-En by Metal Dreamers） | 64 MiB | 只支持前两项功能，图鉴会被拒绝 |

工具在调用图鉴补丁前会比对 ARM9 镜像指纹，不一致会直接给出原因，不会弄坏 ROM。

### 发布版本文件夹（约定）

每个版本一个文件夹：

```
重装机兵3(<版本>)-汉化-<功能标签>/
    重装机兵3(<版本>)-汉化-<功能标签>.nds
    金手指.txt                  ← 只放代码
    贡献者及功能说明.txt         ← 功能列表 + 贡献者 + 版本/哈希
```

用一条命令生成：

```bash
python tools/make_release.py --rom 原版.nds --version 1.2 \
  --features 8dir_axis_collision,low_encounter,guide_2r_catalog \
  --outdir C:\Games\MM3
```

同样的输入会得到同样的 SHA-256。

### 新增一个功能

1. 写 `features/新功能.json`：

```json
{
  "id": "my_feature",
  "label": "界面上的中文名",
  "label_en": "English label",
  "description": "一句话说明",
  "description_en": "One-line description",
  "order": 50,
  "base": 33554432,
  "runs": [ { "offset": 33915168, "old": "041cff20", "new": "4ff79ff8" } ]
}
```

* `offset`：ARM9 镜像内绝对地址（`0x02000000` 起）；
* `old`：应用前应有的字节，不匹配就报错（防止打到别的版本上）；
* `new`：替换后的字节；重复应用会自动跳过。

2. 也可用 `tools/make_feature.py` 从"纯净镜像 vs 改好的镜像"自动生成。

### 原理

NDS 的 ARM9 区是"明文引导桩 + 反向 LZ77 压缩块"。工具：解码 → 在镜像上按功能分段打补丁（校验旧字节）
→ 重新压缩回原区大小，并用 `decode(encode(image)) == image` 自检。不改 ROM 结构、不动存档。

### 目录

```
modkit/      核心：pack.py（LZ 编解码）、rom.py（解码/重打包/底本规整）、patch.py、guide.py、cli.py
features/    功能脚本（一个功能一个 JSON）
gui.py       Windows 可视化界面（中英切换）
tools/       make_feature.py（生成功能）、make_release.py（生成版本文件夹）
templates/   版本说明模板
data/        通用金手指（只含代码）
vendor/      第三方图鉴补丁（原样收录）
```

### 许可

* 本仓库代码：MIT。
* 图鉴与调查补丁：由匿名开发者提供，版权归其作者；本仓库原样收录于 `vendor/mm3_guide/`，不主张任何权利。

---

## English

A **modular patcher** for the NDS game *Metal Max 3*. Every feature is a small script
(`features/*.json`), applied on top of an **unpatched ROM** — pick what you want and build your own
version. Works with the Chinese fan-translation and the English translation (see table).

> No ROM is included. Bring your own legal copy.

### Features

| id | Feature | Chinese patch | English translation |
| --- | --- | --- | --- |
| `8dir_axis_collision` | 8-way movement + per-axis collision | ✅ | ✅ |
| `low_encounter` | Lower encounter rate (high-rate areas) | ✅ | ✅ |
| `guide_2r_catalog` | Bestiary + 2R investigation box (anonymous dev) | ✅ | ❌ (see below) |

The first two only patch ARM9 code, so they work on both ROMs. The third one is a third-party patch
package whose hooks, fonts and bestiary assets were built against the Chinese base ROM — it only
supports the Chinese version.

### Usage

**GUI** (Windows, no dependencies):

```
python gui.py        # or double-click 启动工具.bat
```

Switch **中文 / English** in the top-right corner, tick features, choose the output, press Run.

**CLI**:

```bash
python -m modkit.cli --list
python -m modkit.cli --rom clean.nds --out out.nds --features 8dir_axis_collision,low_encounter
python -m modkit.cli --rom clean.nds --out out.nds --features 8dir_axis_collision,low_encounter,guide_2r_catalog
```

`--allow-guide-failure` skips the bestiary patch when it is incompatible and installs the rest.

### Base ROMs (normalised automatically)

| Dump | Size | Handling |
| --- | --- | --- |
| Chinese, link-fix build | 66,103,592 | padded to 64 MiB, existing RSA block kept |
| Chinese, 泛游系 original | 64 MiB | RSA block offset rebuilt in the trailing free area |
| English (T-En by Metal Dreamers) | 64 MiB | first two features only; bestiary is refused |

Before calling the bestiary installer the tool compares the ARM9 fingerprint; on mismatch it stops
with a clear reason instead of corrupting the ROM.

### Release folder convention

One folder per version:

```
重装机兵3(<version>)-汉化-<tag>/
    重装机兵3(<version>)-汉化-<tag>.nds
    金手指.txt                  <- cheat codes only
    贡献者及功能说明.txt         <- feature list + credits + version/hash
```

Generate it with one command:

```bash
python tools/make_release.py --rom clean.nds --version 1.2 \
  --features 8dir_axis_collision,low_encounter,guide_2r_catalog \
  --outdir C:\Games\MM3
```

The same inputs always produce the same SHA-256.

### Adding a feature

Create `features/my_feature.json` (schema above). `offset` is an absolute ARM9 image address
(`0x02000000` based); `old` is verified before writing, so a patch can never silently land on the
wrong build. `tools/make_feature.py` generates the JSON from a clean image and a patched one.

### How it works

The ARM9 area of an NDS ROM is a plaintext boot stub followed by a backwards-LZ77 block. The tool
decodes it, applies each feature as a set of byte runs (verifying the old bytes), recompresses the
region at its original size, and self-checks with `decode(encode(image)) == image`. ROM structure and
save files are untouched.

### Layout

```
modkit/      core: pack.py (LZ codec), rom.py (decode/repack/normalise), patch.py, guide.py, cli.py
features/    one JSON per feature
gui.py       Windows GUI with Chinese/English switch
tools/       make_feature.py, make_release.py
templates/   release description template
data/        shared cheat codes (codes only)
vendor/      third-party bestiary patch (verbatim)
```

### License

* Code in this repository: MIT.
* Bestiary & investigation patch: provided by an anonymous developer, copyright belongs to its
  author; included verbatim under `vendor/mm3_guide/` without any claim of ownership.
