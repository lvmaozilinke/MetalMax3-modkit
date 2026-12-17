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
| `guide_2r_catalog` | 按需图鉴 + 2R 调查框 | ✅ | ❌（见下） |
| `cross_vehicle_equip` | 跨车装备（共享货架） | ✅ | ✅ |
| `vehicle_drop_shelf` | 战车相关掉落物选择货架位置 | ✅ | ✅ |
| `tank_menu_y_switch` | 战车菜单：Y 切换装备/道具视图、SELECT 改为整理 | ✅ | ❌ |
| `compatify` | 一键兼容（配合图鉴） | ✅ | ✅ |

`8dir_axis_collision`、`low_encounter`、`cross_vehicle_equip` 与 `vehicle_drop_shelf` 只改 ARM9 代码，
对两种 ROM 都适用；`guide_2r_catalog` 来自第三方补丁包，
其钩子、字体与图鉴资源都按中文底本制作，**只支持中文汉化版**；
`tank_menu_y_switch` 使用中文底本的菜单与提示资源，目前也只支持中文汉化版。

### 图鉴：按需加载，不再常驻主内存

老版图鉴把 176,352 字节的 ARM9 驻留段钉在主 RAM 里，**整场战斗不打开图鉴也不归还**。
这会让大模型申请不到连续块 —— 典型症状是诺亚幻影第三形态载入 `Battle/enemy/EZ371.MOG`
（需要连续 176,868 字节）时分配器反复重试、卡死。

现在改成按需加载，常驻段压到 75,712 字节，**回收约 100 KB 主内存**：

* 打开「帮助」顶层不读取图鉴正文；确认进入子页才载入共享资料与**当前那一页**文字。
  87 个正文页各 2 KiB，读进临时缓冲，**不保留跨页缓存**。
* 共享元数据进入子页时读取、退出时释放；单页读取失败可重试。
* 模型预览切换时先走原生动画清理再加载新模型；解压工作区上限 8 KiB，不改通用战斗分配器。
* 预览内存不足时**安全退回**：只显示条目文字和掉落资料，不强行加载、不卡死。
* 城镇或室内地图下首次预览失败，会临时卸载地图重试一次，退出时恢复原场景；
  野外和海上保留原地图。同一次查看最多卸载一次。

2R 调查框已并入同一功能，操作方式不变。

### 图鉴 R7（非驻留）

已验证的底包可用 **R7 非驻留形态**：图鉴主体、文字和预览只在使用时临时载入，退出即释放，
不在战斗主内存保留图鉴界面，保留原战历与存档记录兼容。

* 按 **SHA-256 识别底本**，不认文件名或标题；已装 R7 的后续重打包版也能识别。
* 已验证底包（原版 `490d2c5c…`）与 **NEX**（按引擎和图鉴依赖校验）自动走 R7。
* 其它底本、以及已装 V2 / LatePark 的 ROM 继续走原兼容流程，不强制升级。
* R7 安装数据随包放在 `data/guide_scene_r7.zip`，安装前校验 SHA-256。
  可用 `python build_r7_installer_payload.py <原底包.nds> <已验证R7版.nds> <输出.zip>` 重建。

### 底本兼容（已合并进图鉴）

第三方图鉴补丁用**精确 SHA256** 判定底本身份，凡是改动过资源字节的 ROM
都会被误判成「不兼容」—— 哪怕改的是与图鉴毫无关系的东西（乱数表、
换字体、异版汉化、ROM 容量不同、重复安装、资源只搬了一半等）。

**勾选「双屏图鉴」时，工具会自动先做兼容化，不需要额外勾选任何开关。**
（2R 调查框不依赖底本指纹，不走这一步。）

1. **容器归一** —— 容量、卡带ID、ARM9 入口地址、头部 CRC16、RSA 指针
2. **引擎还原 / 底本兼容** —— 先试「回滚到图鉴基准」（用**归一化哈希反推**
   该还原哪几项，不盲目回退）；回滚不了再走「底本变体注册」：
   **不改一个字节**，只把当前主段归一化哈希与 ITCM 哈希加进派生 profile 的
   白名单 —— 用于用户刻意保留的第三方改动（地图 BGM / 战斗 BGM / 改数值 / 换字体）。
3. **资源适配** —— 把「精确哈希」降级为「结构等价」：字体几何与字位空闲、
   文本表行数、模型成员齐全即可。

已经装过图鉴的 ROM 则走「刷新驻留段」，直接换成随包资产的最新版本
（含显示修复），不重装、不动任何资源。

★ 底本变体注册的准入条件（缺一不可，不满足就报出卡点并停止）：
  ARM9 三段布局 / 入口 / codeSettings、DTCM 哈希、Overlay 表哈希、
  16 个图鉴钩子全部处于未安装态、`arena_main` 指针处于未占用态、
  ITCM 移动站点匹配某个已知变体、ITCM 长度不超过 Help 模块起点。

★ 边界：图鉴驻留段内部是写死地址的引擎调用，所以**引擎层必须一致**。
  ARM9 主段被改坏时会明确报出卡在哪一项并停下，不会瞎改 ROM。

### 跨车装备（共享货架）

打开某辆**在乘 / 牵引**车辆的装备界面时，插件会：

1. 遍历队列里其它车辆的携带栏，把**类别匹配**的未装备物品搬进当前车的空栏位
   （主炮 / 副炮 / S-E / C装置 / 引擎 / 底盘等所有类型通用）；
2. 当前车没有空栏位时**不再搬**（不会覆盖任何东西）；
3. 站在队列外的车库时**整段跳过**（不会误动物品）；
4. 装上某件后，被替换下来的旧装备自动送回它**原来那辆车、那个栏位**；
5. 点「不装备」时，借来的东西**先原样退回来源车**，再让游戏做它自己的
   后备箱判定 —— 05 车真满时照常提示「后备箱已满」，不会留下卡住的物品。

**不修改任何车辆属性**（后备箱容量等一个字节都不动）。

记录表挂在 RAM 的固定位置，四个时机都会结算遗留记录：

| 钩子 | 时机 | 动作 |
| --- | --- | --- |
| `0x0207BD68` | 装备列表构建 | 借入 |
| `0x02082862` | 换装成功收尾 | 被换下的旧装备送回来源车 |
| `0x020827EA` | 「不装备」的容量判定之前 | 借来的原样退回 |
| `0x02083000` | 包裹菜单构建 | 借来的原样退回 |

所以来回换几十次也不会把表撑满。

### 战车相关掉落物选择货架位置

战车装备 / 道具掉落时，游戏原本会**按队列顺序逐辆车尝试自动放入**，
玩家无法选择放进哪一辆、哪一格。本功能改成**弹出该车的货仓界面，指哪放哪**：

1. 掉落的战车装备进入货仓界面后，**空格位也可以选中**，按 A 直接放入**你选中的那一格**
   （不是默认塞进最上面的空位）；
2. 满仓时也可以选中已有装备，按 A 替换 —— **只有确认的那一格会被改写**；
3. **L / R 可以切换战车与页面**，切完回来选中的格位仍然有效；
4. 普通道具掉落照常进入道具袋，不会被塞进货仓。

实现方式（5 个钩子）：

| 钩子 | 时机 | 动作 |
| --- | --- | --- |
| `0x02085B14` | 非掉落分支 | **保持原版 `b 0x02085D42` 不动**（1.3/1.4 曾把它换成 NOP，会让步行状态也进货仓，可能黑屏） |
| `0x02085CAA` | 写入前 | 校验目标格位 `< 容量` 且 `< 18`，越界直接返回；只初始化该格的 20 字节装备记录 |
| `0x02085CCA` | 放入后重建列表 | 保留原版重建调用，再按需抑制「货箱已满」提示 |
| `0x02100F50` | 单格初始化 | `memset(记录基址 + 0xC8 + idx*0x14, 0, 0x14)` |
| `0x0207A996` | 货仓绘制（两个入口共用） | 跳过对占位行的「空 0.00t」绘制 |

`0x02085CAA` 的新代码：

```
ldr  r0, [r0]        ; 车辆/货仓记录指针
ldrh r1, [r0, #0x20] ; 实际容量
cmp  r2, r1
bhs  exit            ; 越界 → 返回
cmp  r2, #0x12
bhs  exit            ; 硬上限 18 格
bl   0x02100F50      ; 只初始化这一格
```

**不修改车辆容量、不修改物品数据**，只改掉落流程的格位选择与单格初始化。

损坏兼容：`old` 里同时列了原版字节、1.3/1.4 的旧写法（`00bf7bf01bfa`）
和 1.5 中间态（`15e17bf041fa`），所以**任何历史版本的 ROM 都能直接原地升级**，
不需要先复原。重复安装是幂等的（`patch.py` 先算整功能最终形态再判定）。

### 战车菜单：Y 切换装备/道具视图、SELECT 改为整理

战车装备列表与道具列表之间按 **Y** 快捷切换视图；
原版 Y 键的整理道具顺序功能改由 **SELECT** 执行。
已经装过旧版战车菜单的 ROM 可以直接升级，重复应用是幂等的。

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

**复原（撤销补丁）**：

```bash
python -m modkit.cli --rom 已打补丁.nds --out 复原.nds --restore all
python -m modkit.cli --rom 已打补丁.nds --out 复原.nds --restore vehicle_drop_shelf
```

GUI 里每个功能行右侧有「复原」按钮，底部有「全部复原」。每次安装成功后，
工具会在**输出 ROM 同目录**建一个隐藏目录 `.<文件名>.mm3restore/`，存下
打补丁前的原始 ROM 与记录（`original.nds` + `records/<输出SHA>.json`）；
复原时从这份原始 ROM 重新构建、跳过指定功能，所以结果严格等于打补丁前。

* 备份按「输入 SHA256」分子目录，同一输出路径打不同组合也不会互相覆盖；
  工具箱根目录另有 `restore_index.json`，ROM 被拷到模拟器目录后仍能凭
  字节 SHA256 找回来。
* 「图鉴 + 2R 调查框」是同一个补丁包，复原时一起去掉。
* 复原「八方向移动」时，依赖它的「低遇敌率曲线」会自动一起复原。
* 旧版工具（1.4 及以前）生成的 ROM 没有备份，**无法复原** —— 部分底本
  自带八方向补丁，单看字节分不清是谁装的，所以宁可拒绝也不逆向乱改。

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

### 免安装整合包（给不想装 Python 的人）

仓库本身只放源码，**不含 `python.exe` / `Lib` / `DLLs` / `tcl`**。
要给普通玩家时，用这个脚本打一个自带运行时的 zip：

```bash
python tools/make_bundle.py --version 1.2 --outdir dist
```

产物 `dist/MM3补丁工具箱_v1.2.zip`（约 10 MB，解压后约 32 MB），解压后双击 `start.bat` 即可，
不需要用户装 Python。要点：

* 运行时取自**执行本脚本的那个 Python**（默认 `sys.base_prefix`），必须是 Windows 官方
  安装版且带 `tkinter`；官方 embeddable 包没有 tkinter，不能用来打包 GUI。
* 打包时自动裁掉标准库大件（`test`、`idlelib`、`ensurepip`、`site-packages`、`asyncio`…）
  和用不到的 `DLLs`，体积约为完整安装的一半。
* 打完会**自检**：用包里的 `python.exe` 导入 tkinter、校验 sha256、跑 `modkit.cli --list`、
  导入 `gui.py`，任何一项失败都会中止。
* 包里额外带 `诊断.bat`：出问题时双击它，会用带控制台的 `python.exe gui.py` 启动并显示报错。
* `dist/` 已在 `.gitignore` 里，不要提交；zip 放到网盘/Release 里给用户下载。

### 新增一个功能

1. 写 `features/新功能.json`：

```json
{
  "id": "my_feature",
  "label": "界面上的中文名",
  "label_en": "English label",
  "description": "一句话说明",
  "description_en": "One-line description",
  "requires": [],
  "kind": "bytes",
  "order": 50,
  "base": 33554432,
  "runs": [ { "offset": 33915168, "old": "041cff20", "new": "4ff79ff8" } ]
}
```

* `offset`：ARM9 镜像内绝对地址（`0x02000000` 起）；
* `old`：应用前应有的字节，不匹配就报错（防止打到别的版本上）；
* `new`：替换后的字节；重复应用会自动跳过。
* `requires`：依赖的功能 id 列表；`kind` 默认为 `bytes`，内置图鉴为 `bundle`，
  「一键兼容」为 `option`；`order` 决定界面顺序；
* `retired_runs`（可选）：旧版本占用过的字节区，格式与 `runs` 相同；第一个 `old`
  是规范原版，后续值是历史版本，`new` 是本功能自己的旧形态。迁移前会先把这些
  区域还原成原版；
* `reclaim_when_selected`（可选）：选中列表与这里任一 id 相交时，先执行上述还原，
  再重新应用本功能；默认只在本功能被选中时触发；
* `version`（可选）：功能修订号，仅作记录，不参与匹配。

2. 也可用 `tools/make_feature.py` 从"纯净镜像 vs 改好的镜像"自动生成。

### 开发工具与测试

运行时代码仍然只依赖 Python 标准库；下面两项只在开发时使用，依赖见
`requirements-dev.txt`：

```bash
pip install -r requirements-dev.txt
python tools/generate_tank_switch.py 原版.nds   # 重新生成战车菜单补丁 JSON
python -m tools.test_tank_switch 原版.nds      # 需要 unicorn
python -m unittest tools.test_core             # 不需要 ROM，也不需要第三方库
```

`tools/generate_tank_switch.py` 需要 `capstone` / `keystone-engine`，并且要从仓库根目录执行；
它会改写 `features/tank_menu_y_switch.json`。两个测试工具都不随整合包分发。

本地双击 `Start.bat` 时，可以用环境变量 `MM3_PYTHON` 指定解释器（例如虚拟环境里的
`python.exe`）；不设置时使用 PATH 里的 `python`。

### 原理

NDS 的 ARM9 区是"明文引导桩 + 反向 LZ77 压缩块"。工具：解码 → 在镜像上按功能分段打补丁（校验旧字节）
→ 重新压缩回原区大小，并用 `decode(encode(image)) == image` 自检。不改 ROM 结构、不动存档。

### 目录

```
modkit/      核心：pack.py（LZ 编解码）、rom.py（解码/重打包/底本规整）、patch.py、guide.py、restore.py、cli.py
features/    功能脚本（一个功能一个 JSON）
gui.py       Windows 可视化界面（中英切换）
tools/       开发工具：make_feature.py、make_release.py、make_bundle.py，以及战车菜单的生成/测试脚本
templates/   版本说明模板
data/        通用金手指（只含代码）
vendor/      第三方图鉴补丁（原样收录）
```

### 许可

* 本仓库代码：MIT。
* 图鉴与调查补丁：由**匿名大佬**开发，版权归其作者；本仓库原样收录于 `vendor/mm3_guide/`，不主张任何权利。
* 图鉴显示修复、副屏 OAM 快照方案、悬赏页恢复正常、一键兼容引擎、底本兼容：由 **叶洛洛** 完善。
* 图鉴按需加载重构、模型预览 V2、延迟卸载、R7 非驻留图鉴、NEX 支持、副屏 OAM 第 21–116 槽备份恢复、
  掉落选货架「指哪放哪」重写：由 **夜歌（Esmge）** 完成。
* 复原（backup/restore）模块：由 **叶洛洛** 提出并实现。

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
| `compatify` | One-click compatibility + base-ROM adaptation (by anonymous dev, improved by 叶洛洛) | ✅ | ❌ |
| `guide_2r_catalog` | Bestiary + 2R investigation box (by anonymous dev, improved by 叶洛洛) | ✅ | ❌ (see below) |
| `cross_vehicle_equip` | Cross-vehicle equipment (shared shelf) | ✅ | ✅ |
| `vehicle_drop_shelf` | Vehicle drop: choose the shelf slot | ✅ | ✅ |
| `tank_menu_y_switch` | Vehicle menu: Y toggles between equipment and item views; SELECT is reassigned to sort | ✅ | ❌ (Chinese prompts) |

`8dir_axis_collision`, `low_encounter`, `cross_vehicle_equip` and `vehicle_drop_shelf` only patch
ARM9 code, so they work on both ROMs. `guide_2r_catalog` is a third-party patch package whose hooks,
fonts and bestiary assets were built against the Chinese base ROM — it only supports the Chinese
version. `tank_menu_y_switch` uses the Chinese base ROM's menu and prompt assets and is currently
Chinese-only too.

### Cross-vehicle equipment (shared shelf)

Opening the equip screen of a **queued** vehicle (ridden or towed):

1. walks the carry slots of the other queued vehicles and moves **same-category** unequipped items
   into free carry slots of the current vehicle
   (main gun / sub gun / S-E / C-unit / engine / chassis — every category);
2. does nothing when the current vehicle has no free slot (never overwrites);
3. skips entirely when the current vehicle is not in the queue;
4. after you equip one, the displaced item is returned to **its original vehicle and slot**;
5. on "unequip", the borrowed item is returned to its source vehicle **before** the game runs its
   own trunk check — when the trunk is genuinely full you still get the normal
   "no free slot in trunk" message, with no item left stranded.

**No vehicle attribute is modified** — the trunk capacity is not touched at all.

The bookkeeping table lives at a fixed RAM address and is reconciled at four points:

| Hook | When | Action |
| --- | --- | --- |
| `0x0207BD68` | equip list build | borrow |
| `0x02082862` | equip success epilogue | return the displaced item to its source vehicle |
| `0x020827EA` | before the "unequip" trunk check | return the borrowed item as-is |
| `0x02083000` | parcel menu build | return the borrowed item as-is |

### Vehicle drop: choose the shelf slot

When a vehicle item drops, the game normally **tries each queued vehicle in order** and auto-places
the item — the player cannot pick the vehicle or the slot. This feature opens **the vehicle's own
shelf screen and places the item exactly where you point**:

1. empty slots are **selectable** — pressing A puts the item into **the slot you selected**
   (not blindly into the first free one);
2. when the shelf is full you can select an existing item and press A to replace it —
   **only that one slot is rewritten**;
3. **L / R** switches vehicle / page; the selection stays valid;
4. ordinary item drops still go to the item bag.

Hooks:

| hook | when | what |
| --- | --- | --- |
| `0x02085B14` | non-drop branch | **left as the original `b 0x02085D42`** (1.3/1.4 replaced it with a NOP, which forced the cargo screen even while walking — a possible black screen) |
| `0x02085CAA` | before writing | bounds-check the target slot (`< capacity` and `< 18`), then initialise only that slot's 20-byte record |
| `0x02085CCA` | rebuild after placing | keep the original rebuild call, suppress the bogus "trunk full" prompt |
| `0x02100F50` | per-slot init | `memset(base + 0xC8 + idx*0x14, 0, 0x14)` |
| `0x0207A996` | shelf drawing (both entries) | skip the "empty 0.00t" placeholder row |

**No vehicle capacity and no item data is modified** — only the slot selection and the
single-slot initialisation.

`old` lists the original bytes, the 1.3/1.4 layout (`00bf7bf01bfa`) and the intermediate 1.5
layout (`15e17bf041fa`), so **any historical ROM upgrades in place**; re-applying is idempotent.

### Vehicle menu: Y switches equipment/item views, SELECT sorts

In the Status vehicle menu, **Y** quickly switches between the vehicle equipment and item views.
The original Y item-sorting function is reassigned to **SELECT**. ROMs with older versions of the
menu patch upgrade in place; re-applying is idempotent.

Built for the Chinese base ROM and its menu/prompt assets; currently Chinese-only.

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

### Portable bundle (for users without Python)

The repository ships source only — **no `python.exe` / `Lib` / `DLLs` / `tcl`**. To hand the tool to
players who do not have Python installed, build a self-contained zip:

```bash
python tools/make_bundle.py --version 1.2 --outdir dist
```

Produces `dist/MM3补丁工具箱_v1.2.zip` (~10 MB, ~32 MB unpacked); after unzipping, double-click
`start.bat`. Notes:

* The runtime is taken from the Python that runs the script (`sys.base_prefix` by default). It must be
  the official Windows installer build **with tkinter** — the official embeddable package has no
  tkinter and cannot run the GUI.
* Stdlib test suites, `idlelib`, `ensurepip`, `site-packages`, `asyncio`, … and the unused `DLLs` are
  trimmed automatically, roughly halving the size.
* A self-test runs afterwards with the bundled `python.exe`: import tkinter, check sha256, run
  `modkit.cli --list`, import `gui.py`. Any failure aborts the build.
* The bundle also ships `诊断.bat`, which starts `python.exe gui.py` in a console so error messages
  stay visible.
* `dist/` is git-ignored; publish the zip as a release asset.

### Adding a feature

Create `features/my_feature.json` (schema above). `offset` is an absolute ARM9 image address
(`0x02000000` based); `old` is verified before writing, so a patch can never silently land on the
wrong build. `tools/make_feature.py` generates the JSON from a clean image and a patched one.

Optional fields: `requires` (dependency ids), `kind` (`bytes` by default, or `bundle`/`option`),
`retired_runs` (blocks occupied by older versions; the first `old` is the canonical original and
later values are retired variants), `reclaim_when_selected` (ids that trigger reverting
`retired_runs` and re-applying this feature; defaults to the feature itself) and `version`
(informational feature revision).

### Development tools and tests

Runtime code still uses only the Python standard library. The following tools are development-only;
install their dependencies with `requirements-dev.txt`:

```bash
pip install -r requirements-dev.txt
python tools/generate_tank_switch.py clean.nds   # regenerate the vehicle menu feature JSON
python -m tools.test_tank_switch clean.nds      # requires unicorn
python -m unittest tools.test_core              # no ROM or third-party packages
```

`tools/generate_tank_switch.py` needs `capstone` / `keystone-engine` and must be run from the
repository root; it rewrites `features/tank_menu_y_switch.json`. Neither test tool is shipped in
the portable bundle.

When launching `Start.bat` from a checkout, set `MM3_PYTHON` to an interpreter path (for example a
virtual environment's `python.exe`); otherwise the `python` on PATH is used.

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
tools/       dev tools: make_feature.py, make_release.py, make_bundle.py, vehicle-menu generator/tests
templates/   release description template
data/        shared cheat codes (codes only)
vendor/      third-party bestiary patch (verbatim)
```

### License

* Code in this repository: MIT.
* Bestiary & investigation patch: developed by an **anonymous developer**, copyright belongs to its
  author; included verbatim under `vendor/mm3_guide/` without any claim of ownership.
* Bestiary display fix, sub-screen OAM snapshot scheme, bounty-page restoration, the
  one-click compatibility engine and base-ROM adaptation: improved by **叶洛洛**.
* Restore (backup/restore) module: designed and implemented by **叶洛洛**.
