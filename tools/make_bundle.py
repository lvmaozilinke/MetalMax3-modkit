# -*- coding: utf-8 -*-
"""打一个「免安装整合包」：把本仓库的程序 + 一份 Python 运行时塞进一个 zip。

GitHub 上的仓库只放源码（不含 python.exe / Lib / DLLs / tcl），
给不想装 Python 的用户时用这个脚本生成：

    python tools/make_bundle.py --version 1.2 --outdir dist

产物：
    dist/MM3补丁工具箱_v1.2.zip
        解压后是一个同名文件夹，双击里面的 start.bat 即可运行。

运行时来自当前正在执行本脚本的 Python（或 --python-home 指定的安装目录），
必须是**带 tkinter 的 Windows 安装版**（官方 embeddable 包没有 tkinter，不能用）。
脚本会顺手裁掉标准库里用不到的部分（测试套件、idle、ensurepip、site-packages…），
裁完的体积大约是完整安装的一半。
"""
import argparse
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

APP_DIRS = ["modkit", "features", "vendor", "templates", "data"]
APP_FILES = ["gui.py", "README.md", "build_r7_installer_payload.py"]
# tools/ 是开发用的（生成 release / feature / bundle），整合包不带
SKIP_DIRS = {"__pycache__", ".git", ".github"}

# 标准库里用不到的大件（整合包只跑 gui.py 和 modkit，实测这些都不需要）
TRIM_LIB = [
    "site-packages", "test", "idlelib", "ensurepip", "distutils", "lib2to3",
    "pydoc_data", "turtledemo", "venv", "unittest", "msilib", "curses", "dbm",
    "asyncio", "concurrent", "multiprocessing", "email", "html", "http",
    "logging", "wsgiref", "xml", "xmlrpc", "sqlite3", "zoneinfo", "tomllib",
    "__pycache__",
]
# 只删安装器/测试/确实用不到的 .pyd 和 .cat；_hashlib 及其 libcrypto 留着，
# 保证 sha256 走 OpenSSL 实现（纯 Python 回退也能用，只是慢）
TRIM_DLLS = [
    "_msi.pyd", "python_lib.cat", "python_tools.cat",
    "_ssl.pyd", "libssl-3.dll", "_sqlite3.pyd", "sqlite3.dll",
    "_decimal.pyd", "_elementtree.pyd", "pyexpat.pyd", "_bz2.pyd",
    "_lzma.pyd", "_asyncio.pyd", "_multiprocessing.pyd", "_uuid.pyd",
    "_zoneinfo.pyd", "_socket.pyd", "_overlapped.pyd", "_queue.pyd",
    "py.ico", "pyc.ico", "pyd.ico",
]
TRIM_TCL = ["tix8.4.3", "nmake", "tcl8", "dde1.4", "reg1.3"]

# 注意：.bat 里绝不要用 chcp + 中文 —— cmd 按字节偏移重读批处理文件，
# 中途改代码页会让它把文件读歪，出现无限重复执行（实测会刷屏并递归 setlocal）。
# 所以批处理正文保持纯 ASCII（中文说明写在 使用说明.txt 里），也不使用 goto 标签。
START_BAT = """@echo off
setlocal
cd /d "%~dp0"

if not exist "pythonw.exe" (
    echo.
    echo  [ERROR] pythonw.exe not found.
    echo  Please extract the WHOLE archive first.
    echo  Running start.bat alone will not work.
    echo.
    pause
    exit /b 1
)
if not exist "gui.py" (
    echo.
    echo  [ERROR] gui.py not found. Please extract the whole archive again.
    echo.
    pause
    exit /b 1
)

start "" "pythonw.exe" "gui.py"
exit /b 0
"""

DIAG_BAT = """@echo off
setlocal
cd /d "%~dp0"

rem Runs the GUI in a console window so any error message stays visible.
if not exist "python.exe" (
    echo.
    echo  [ERROR] python.exe not found. Please extract the whole archive again.
    echo.
    pause
    exit /b 1
)

python.exe gui.py
echo.
echo  ---- the program has exited ----
echo  If an error is shown above, send a screenshot of it.
pause
"""

README_TMPL = """重装机兵3 优化工具箱 {VERSION}（汉化版 ROM 补丁工具）
================================================================

这是一个「免安装」整合包：自带 Python 运行时，**不需要另外安装 Python**。

打包日期：{DATE}


────────────────────────────────────────────────
怎么用（三步）
────────────────────────────────────────────────

1. 把整个压缩包**解压**到一个普通文件夹（例如 D:\\MM3补丁工具箱）。
   注意：要解压，不要在压缩包里直接双击；
        只把 start.bat 单独拖出来也是不能用的。

2. 双击文件夹里的  start.bat
   （杀毒软件如果拦截，选「允许」，或把整个文件夹加白名单）

3. 界面出来后：
   · 第 1 步：选你的原始 ROM（没打过本工具补丁的那份）
   · 第 2 步：勾选想装的功能
   · 第 3 步：选输出位置（建议换个文件名，比如 重装机兵3(1.2).nds）
   · 点「开始执行」
   界面右上角可以切 中文 / English。

4. 生成的 ROM 直接丢给模拟器或烧录卡即可。
   请读**游戏内存档**；不要用旧即时存档（即时存档会把旧代码一起读回来）。


────────────────────────────────────────────────
本版包含的功能
────────────────────────────────────────────────

1. 八方向移动 + 逐轴碰撞
   斜向可走、贴墙滑行不卡角；含追随者动画修复与传送后行走死机修复。

2. 低遇敌率曲线（高遇敌区域减半）
   判定值<=4 不变；>4 时 4+(原值-4)/8。

3. 按需图鉴 + 2R 调查框（第三方，匿名开发者提供，夜歌重构）
   双屏图鉴（怪物/战车装备/人类装备/说明）与二代式对话框调查。
   注意：只支持中文汉化底本。

   **本版图鉴改成按需加载**：常驻段从 176,352 字节压到 75,712 字节，
   回收约 100 KB 主内存。老版图鉴长期占着主内存，大模型会申请不到连续块
   （典型是诺亚幻影第三形态，需要连续 176,868 字节），分配器反复重试就卡死。

   · 打开「帮助」顶层不读图鉴正文；进入子页才读**当前那一页**，不保留跨页缓存。
   · 共享资料进出子页时读取/释放；单页读取失败可重试。
   · 模型预览先卸旧动画再加载新模型；解压工作区上限 8 KiB，不改战斗分配器。
   · 预览内存不足时**安全退回**：只显示条目文字和掉落资料，不会卡死。
   · 城镇或室内预览失败时，临时卸载地图重试一次，退出恢复原场景；
     野外和海上保留原地图。同一次查看最多卸一次。

   **R7 非驻留形态**：已验证的底包与 NEX 会自动走 R7 ——
   图鉴主体、文字、预览只在使用时载入，退出即释放，不在战斗主内存常驻。
   按 SHA-256 识别底本，不认文件名；其它底本和已装旧版的 ROM 继续走原流程。

   勾上后，工具会先把 ROM 兼容化再装图鉴 —— 改数值 / 换字体 / 换模型 /
   异版汉化 / ROM 容量不是 64MiB / 已经装过一次图鉴，这些本来会让第三方
   图鉴补丁直接拒绝的改动，都能自动适配。详见下面专门一节。

5. 跨车装备（共享货架）
   在乘/牵引车辆的装备界面里，把队列中其它车辆的同类未装备物品
   搬进空栏位；换下来的旧装备自动送回原来的车和栏位。

6. 战车相关掉落物选择货架位置
   战车装备/道具掉落时弹出该车的货仓界面，**指哪放哪**：
   空格位也能选中，按 A 放进你选中的那一格（不再默认塞最上面的空位）；
   满仓时选中已有装备按 A 替换，只改确认的那一格；
   L/R 可切换战车与页面。普通道具掉落照常进道具袋。

7. 战车菜单：Y 切换装备/道具视图、SELECT 改为整理
   在「强度」的战车菜单里，装备列表和道具列表之间按 Y 快捷切换视图；
   原版 Y 的整理道具顺序功能改由 SELECT 执行。
   只支持中文汉化版。


────────────────────────────────────────────────
支持的底本
────────────────────────────────────────────────

· 中文汉化 · 联机修复版        66,103,592 字节（会自动补齐到 64MiB）
· 中文汉化 · 泛游系原版        64 MiB
· MM3 初稿（乱数+锁血15000+超重 mod）  64 MiB
· MM3：终结（叶洛洛 2.0 版）           79,301,480 字节
· 英文翻译版（T-En）           64 MiB（图鉴功能不可用，会提示）

图鉴已内置 OAM 显示修复：图鉴标题栏那个孤立数字「1」来自下屏第 21 号 OAM 槽，
现在进入子页时保存并隐藏第 21–116 槽，回到顶层「帮助」时原样恢复，
顶层保留原有 HP／LV／SP 数字。副屏背景区（0x06210000–0x06213FFF）也纳入备份恢复。
底本不对时工具会说明原因并停下，不会把 ROM 改坏。


────────────────────────────────────────────────
命令行用法（可选）
────────────────────────────────────────────────

在解压出来的文件夹里开 cmd：

   python.exe -m modkit.cli --list
   python.exe -m modkit.cli --rom 原版.nds --out 输出.nds --features 8dir_axis_collision,low_encounter

功能 id：
   8dir_axis_collision    八方向移动 + 逐轴碰撞
   low_encounter          低遇敌率曲线
   guide_2r_catalog       图鉴 + 2R 调查框
   cross_vehicle_equip    跨车装备（共享货架）
   vehicle_drop_shelf     战车相关掉落物选择货架位置
   tank_menu_y_switch     战车菜单：Y 切换装备/道具视图、SELECT 改为整理

复原（撤销补丁）也可以用命令行：

   python.exe -m modkit.cli --rom 已打补丁.nds --out 复原.nds --restore all
   python.exe -m modkit.cli --rom 已打补丁.nds --out 复原.nds --restore vehicle_drop_shelf


────────────────────────────────────────────────
目录说明
────────────────────────────────────────────────

   start.bat        双击这个启动（无控制台窗口）
   诊断.bat         出错时双击这个：会显示报错信息，方便排查
   gui.py           图形界面
   python.exe       自带的 Python 运行时（不用另外安装）
   pythonw.exe      同上，无控制台窗口版本
   Lib/ DLLs/ tcl/  运行时组件（不要删）
   modkit/          核心代码（ROM 解码、重打包、补丁）
   features/        功能脚本（一个功能一个 JSON）
   vendor/          第三方图鉴补丁（原样收录）
   templates/       说明模板
   data/            通用金手指


────────────────────────────────────────────────
常见问题
────────────────────────────────────────────────

Q: 双击 start.bat 没反应？
A: 先双击 诊断.bat，它会显示具体报错。
   最常见的原因是没解压、只复制了部分文件。

Q: 提示「无法写入输出文件」或 Permission denied？
A: 输出位置不可写。换一个位置（比如桌面、D 盘根目录）再试。
   如果换位置就好了，说明原来的文件夹被系统限制写入，
   把整个工具箱复制到 C 盘普通目录（例如 C:\\MM3Tools）再运行即可。

Q: 杀毒软件报警？
A: 自带的 python.exe 是 Python 官方运行时，容易被误报。加白名单即可。

Q: 提示「不是图鉴补丁支持的底本」？
A: 你用的是英文翻译版或其它汉化版本。图鉴只支持中文汉化底本，
   其它功能不受影响。

Q: 能改存档吗？
A: 不能。这个工具只改 ROM，不动存档。


────────────────────────────────────────────────
致谢与许可
────────────────────────────────────────────────

· 八方向、逐轴碰撞、追随者动画、传送修复、遇敌曲线、跨车装备、
  战车掉落选货架、战车菜单 Y 切换/SELECT 整理：本仓库作者
· 另一位不愿具名的大佬：多个版本的功能与测试
· 图鉴与调查补丁：匿名大佬开发（版权归原作者，此处原样收录）
· 图鉴显示修复、副屏 OAM 快照方案、悬赏页恢复正常、一键兼容/底本兼容引擎、
  复原模块：叶洛洛完善

本工具代码：MIT。
本包不附带任何 ROM，请自备合法副本。


────────────────────────────────────────────────
底本兼容（一键兼容的一部分）
────────────────────────────────────────────────

图鉴功能内置底本兼容：装图鉴时会自动判断并适配，不需要额外勾选。
它会：

  · 若 ROM 被第三方 mod 改过（地图BGM、战斗BGM、改数值、换字体等），
    **保留这些改动**，只把当前主段与 ITCM 的指纹注册为新底本变体；
  · 若能被本工具箱的其它功能回滚到基准，则按归一化哈希反推回滚；
  · 资源校验从精确 SHA256 降为结构等价，不动任何 NitroFS 资源。

真正的引擎不兼容（图鉴钩子被改、Overlay/DTCM 不同、ITCM 移动站点不认识）
会明确报出卡点并停止，不会把 ROM 改坏。


────────────────────────────────────────────────
复原（撤销补丁）
────────────────────────────────────────────────

每个功能右侧都有「复原」按钮，底部另有「全部复原」。

用法：

  1. 在「1. 选择 ROM」里选已经打过补丁的 ROM；
  2. 在「3. 输出」里指定一个新文件名（不要覆盖原 ROM）；
  3. 点对应功能的「复原」，或点「全部复原」回到原始状态。

原理：每次成功安装后，工具会在输出 ROM 同目录保存隐藏备份文件夹
「.<文件名>.mm3restore」（original.nds + records/*.json）。复原时从这份
原始 ROM 重新构建、跳过指定功能，所以结果严格等于打补丁前的状态。

注意：

  · 「图鉴 + 2R 调查框」是同一个补丁包，复原时两者一起去掉。
  · 复原「八方向移动」时，依赖它的「低遇敌率曲线」会自动一起复原。
  · 不要删除 .mm3restore 文件夹。把 ROM 复制到模拟器目录后，
    工具仍能按字节 SHA256 找到原目录里的备份。
  · 旧版工具生成的 ROM 没有备份，无法安全复原，请用原版 ROM 重新制作。
    （部分底本本身自带八方向补丁，单看字节无法区分是谁装的，盲目逆向
      会误伤底本，所以宁可拒绝也不乱改。）


────────────────────────────────────────────────
战车掉落选货架：指哪放哪 + 不开战车不黑屏
────────────────────────────────────────────────

本版把掉落选货架改成「按你选中的格位写入」：

  · 空位也能选中，按 A 放进你选中的那一格，不再默认丢到最上面的空位。
  · 满仓时选中已有装备按 A 替换，只改确认的那一格，其它格子和其它车不动。
  · 写入前先校验格位在实际容量内（并且 < 18 格），越界直接返回，不会写坏。
  · 普通道具掉落照常进道具袋，不会被塞进货仓。
  · 保留游戏原有的退出条件：主角步行 / 不在车上时不再强制进货仓界面。
    旧版补丁（1.3 / 1.4）会把这条退出分支去掉，可能黑屏死机。

兼容性：

  · 原版 ROM：直接勾选本功能正常安装即可。
  · 已装 1.3 / 1.4 / 1.5 旧版补丁的 ROM：直接勾选本功能执行，工具会自动
    识别旧字节并原地升级，不需要先复原，也不需要换底本。
  · 重复安装是幂等的；图鉴补丁未改动，本修复只涉及本功能的 ARM9 字节。


────────────────────────────────────────────────
图鉴：模型预览内存检查
────────────────────────────────────────────────

打开多明戈斯等怪物的图鉴条目时，模型预览会先按资源解包大小检查连续内存。
空间不足时跳过模型、继续显示条目资料，避免加载器一直等待导致卡死。

  · 这段修复在 vendor/mm3_guide/install_mm3_patch.py 里，随图鉴一起安装；
    已装过图鉴的 ROM 重新装一次图鉴即可刷新驻留段。
"""


def log(msg):
    print(msg, flush=True)


def python_home(override=""):
    """返回要打包的 Python 安装目录（必须带 tkinter）。"""
    home = os.path.abspath(override) if override else sys.base_prefix
    exe = os.path.join(home, "python.exe")
    if not os.path.isfile(exe):
        raise SystemExit("找不到 python.exe：%s（用 --python-home 指定安装目录）" % home)
    for need in ("Lib", "DLLs", "tcl", "Lib\\tkinter"):
        if not os.path.isdir(os.path.join(home, need)):
            # DLLs 有的发行版叫别的名字，但 Windows 官方安装版一定有
            if need == "DLLs":
                raise SystemExit("找不到 DLLs：%s（这不是 Windows 官方安装版？）" % home)
            raise SystemExit("找不到 %s：%s（这个 Python 没带 tkinter，不能用来打包 GUI）"
                             % (need, home))
    return home


def copy_app(dest):
    """把仓库里的程序文件拷进整合包（跳过运行时和开发工具）。"""
    for name in APP_FILES:
        src = os.path.join(ROOT, name)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(dest, name))
    for name in APP_DIRS:
        src = os.path.join(ROOT, name)
        if not os.path.isdir(src):
            raise SystemExit("仓库缺少目录：%s" % src)
        shutil.copytree(src, os.path.join(dest, name),
                        ignore=shutil.ignore_patterns(*SKIP_DIRS))


def normalize_guide_assets(dest):
    """Keep checksummed guide assets byte-exact.

    Git on Windows may check text files out with CRLF while the guide's
    profile_manifest hashes the LF bytes.  Convert only when the LF form
    matches the manifest; otherwise stop instead of shipping a broken guide.
    """
    guide = os.path.join(dest, "vendor", "mm3_guide")
    with open(os.path.join(guide, "profile_manifest.json"),
              encoding="utf-8-sig") as fp:
        profile = json.load(fp)
    for _name, row in profile.get("assets", {}).items():
        path = os.path.join(guide, row["path"])
        with open(path, "rb") as fp:
            data = fp.read()
        if len(data) == row["bytes"] \
                and hashlib.sha256(data).hexdigest() == row["sha256"]:
            continue
        normalized = data.replace(b"\r\n", b"\n")
        if len(normalized) == row["bytes"] \
                and hashlib.sha256(normalized).hexdigest() == row["sha256"]:
            with open(path, "wb") as fp:
                fp.write(normalized)
            log("  已修正图鉴资产的换行：%s" % row["path"])
            continue
        raise SystemExit("图鉴资产校验失败：%s（与 profile_manifest.json 不一致）"
                         % row["path"])


def copy_runtime(home, dest):
    """拷贝并裁剪 Python 运行时。返回 (拷贝的文件数, 裁剪掉的目录数)。"""
    files = 0
    for name in os.listdir(home):
        src = os.path.join(home, name)
        if os.path.isfile(src):
            lower = name.lower()
            if lower == "python.exe" or lower == "pythonw.exe" \
               or lower.startswith("python3") and lower.endswith(".dll") \
               or lower.startswith("vcruntime140"):
                shutil.copy2(src, os.path.join(dest, name))
                files += 1
    if not os.path.isfile(os.path.join(dest, "python.exe")):
        raise SystemExit("没拷到 python.exe，Python 安装目录不对")

    # 标准库：整份拷过来，再删掉用不到的大件
    shutil.copytree(os.path.join(home, "Lib"), os.path.join(dest, "Lib"),
                    ignore=shutil.ignore_patterns(*SKIP_DIRS))
    trimmed = 0
    for name in TRIM_LIB:
        target = os.path.join(dest, "Lib", name)
        if os.path.isdir(target) or os.path.isfile(target):
            shutil.rmtree(target, ignore_errors=True) if os.path.isdir(target) else os.remove(target)
            trimmed += 1
    if not os.path.isdir(os.path.join(dest, "Lib", "tkinter")):
        raise SystemExit("裁剪时误删了 tkinter，检查 TRIM_LIB")

    shutil.copytree(os.path.join(home, "DLLs"), os.path.join(dest, "DLLs"),
                    ignore=shutil.ignore_patterns(*SKIP_DIRS))
    dll_dir = os.path.join(dest, "DLLs")
    for name in TRIM_DLLS:
        target = os.path.join(dll_dir, name)
        if os.path.exists(target):
            os.remove(target)
    for name in os.listdir(dll_dir):
        if name.startswith("_test"):
            try:
                os.remove(os.path.join(dll_dir, name))
            except OSError:
                pass

    shutil.copytree(os.path.join(home, "tcl"), os.path.join(dest, "tcl"),
                    ignore=shutil.ignore_patterns(*SKIP_DIRS))
    for name in TRIM_TCL:
        target = os.path.join(dest, "tcl", name)
        if os.path.isdir(target):
            shutil.rmtree(target, ignore_errors=True)
    for name in os.listdir(os.path.join(dest, "tcl")):
        if name.endswith((".lib", ".sh")):
            try:
                os.remove(os.path.join(dest, "tcl", name))
            except OSError:
                pass
    return files, trimmed


def write_launchers(dest, version):
    for name, body in (("start.bat", START_BAT), ("诊断.bat", DIAG_BAT)):
        # 批处理正文是纯 ASCII；文件名仍是中文（NTFS 支持，cmd 按路径查找没问题）
        with open(os.path.join(dest, name), "w", encoding="ascii", newline="\r\n") as fp:
            fp.write(body)


def write_readme(dest, version):
    text = README_TMPL.replace("{VERSION}", version) \
                      .replace("{DATE}", datetime.date.today().isoformat())
    # 带 BOM：中文 Windows 上用记事本打开不会变成乱码
    with open(os.path.join(dest, "使用说明.txt"), "w", encoding="utf-8-sig") as fp:
        fp.write(text)


def smoke_test(dest):
    """用整合包里的 python 跑一遍自检，确认真能启动 GUI 和列出功能。"""
    exe = os.path.join(dest, "python.exe")
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    checks = [
        ("import tkinter", ["-c", "import tkinter; tkinter.Tk().destroy(); print('tkinter ok')"]),
        ("sha256", ["-c",
                    "import hashlib; assert hashlib.sha256(b'x').hexdigest()[:8]=='2d711642'; "
                    "print('sha256 ok')"]),
        ("list features", ["-m", "modkit.cli", "--list"]),
        ("import gui", ["-c", "import gui; print('gui import ok')"]),
    ]
    for label, args in checks:
        proc = subprocess.run([exe] + args, cwd=dest, env=env,
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
        if proc.returncode != 0:
            raise SystemExit("自检失败（%s）：\n%s\n%s"
                             % (label, proc.stdout, proc.stderr))
        log("  自检 %-14s OK" % label)


def zip_dir(src_dir, zip_path, folder_name):
    count = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for base, dirs, files in os.walk(src_dir):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for name in files:
                full = os.path.join(base, name)
                rel = os.path.relpath(full, src_dir).replace(os.sep, "/")
                zf.write(full, folder_name + "/" + rel)
                count += 1
    return count


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成免安装整合包（自带 Python 运行时）")
    ap.add_argument("--version", default="1.2", help="版本号，写进包名和说明，默认 1.2")
    ap.add_argument("--outdir", default=os.path.join(ROOT, "dist"),
                    help="zip 放哪里，默认 dist/")
    ap.add_argument("--python-home", default="",
                    help="要打包的 Python 安装目录（默认用当前解释器的 base_prefix）")
    ap.add_argument("--name", default="MM3补丁工具箱",
                    help="包名（同时是解压后的文件夹名）")
    ap.add_argument("--no-test", action="store_true", help="跳过打包后的自检")
    ap.add_argument("--keep-temp", action="store_true", help="保留临时目录，方便检查")
    args = ap.parse_args(argv)

    home = python_home(args.python_home)
    log("源程序：%s" % ROOT)
    log("运行时：%s（Python %s）" % (home, sys.version.split()[0]))

    folder = "%s_v%s" % (args.name, args.version)
    os.makedirs(args.outdir, exist_ok=True)
    zip_path = os.path.join(args.outdir, folder + ".zip")

    tmp = tempfile.mkdtemp(prefix="mm3bundle_")
    work = os.path.join(tmp, folder)
    try:
        os.makedirs(work)
        log("拷贝程序…")
        copy_app(work)
        normalize_guide_assets(work)
        log("拷贝运行时（这一步稍慢）…")
        files, trimmed = copy_runtime(home, work)
        write_launchers(work, args.version)
        write_readme(work, args.version)

        if not args.no_test:
            log("自检…")
            smoke_test(work)

        if os.path.isfile(zip_path):
            os.remove(zip_path)
        log("压缩…")
        count = zip_dir(work, zip_path, folder)
    finally:
        if args.keep_temp:
            log("临时目录保留在：%s" % tmp)
        else:
            shutil.rmtree(tmp, ignore_errors=True)

    size = os.path.getsize(zip_path)
    log("")
    log("完成：%s" % zip_path)
    log("  %d 个文件，%.1f MB（zip）" % (count, size / 1024.0 / 1024.0))
    log("  解压后文件夹：%s\\，双击 start.bat 运行" % folder)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
