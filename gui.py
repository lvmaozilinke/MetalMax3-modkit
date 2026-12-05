# -*- coding: utf-8 -*-
"""MM3 优化工具箱 —— Windows GUI (Chinese / English).

Usage: python gui.py
"""
import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from modkit import guide as guide_mod
from modkit import patch as patch_mod
from modkit import restore as restore_mod
from modkit import rom as rom_mod

STRINGS = {
    "zh": {
        "guide_2r_catalog": [
            ("匿名大佬",
             "初版 图鉴与 2R 调查补丁本体（双屏图鉴、2R 式对话框调查）；版权归原作者"),
            ("叶洛洛及其同好群友",
             "图鉴显示修复：OAM 副屏快照、悬赏页恢复正常、字块基址与文本 VRAM 修正"),
            ("夜歌（Esmge）",
             "图鉴数据布局完全重构版与按需加载：常驻空间回收 101,664 字节、"
             "87 个正文页两槽缓存、退出即释放、单页读取失败可重试、"
             "模型预览堆连续块预检（空间不足时保留条目资料）"),
        ],
        "8dir_axis_collision": [
            ("本仓库作者", "八方向移动与逐轴碰撞"),
        ],
        "low_encounter": [
            ("本仓库作者", "低遇敌率曲线（高遇敌区域减半）"),
        ],
        "cross_vehicle_equip": [
            ("本仓库作者", "跨车装备 / 共享货架"),
        ],
        "vehicle_drop_shelf": [
            ("本仓库作者", "战车掉落选货架的位置选择逻辑"),
            ("夜歌（Esmge）", "重写优化为「指哪放哪」：格位校验 + 单格初始化"),
        ],
        "compatify": [
            ("叶洛洛及其同好群友",
             "底本兼容：第三方 mod 保留 + 指纹白名单注册，资源校验降为结构等价"),
        ],
    },
    "en": {
        "title": "Metal Max 3 Optimizer Toolbox v1.5.1",
        "lang": "Language",
        "rom_frame": "1. Choose ROM",
        "browse": "Browse…",
        "feat_frame": "2. Select features",
        "guide_note": "Note: the bestiary and the 2R box come from one third-party package, now split in two: the bestiary reserves 176 KB of main RAM, the 2R box only 652 bytes. Tick either one.",
        "out_frame": "3. Output",
        "save_as": "Save as…",
        "run": "Run",
        "log_frame": "Log",
        "status_idle": "Choose a ROM",
        "status_running": "Working…",
        "status_done": "Done",
        "status_failed": "Failed",
        "status_guide_fail": "Failed: unsupported base ROM",
        "warn": "Notice",
        "need_rom": "Please choose an existing ROM file",
        "need_out": "Please choose an output file",
        "same_path": "Output must differ from input",
        "need_feature": "Select at least one feature",
        "overwrite_q": "Output already exists, overwrite?\n%s",
        "confirm": "Confirm",
        "err_title": "Failed",
        "guide_incompat": "Unsupported base ROM",
        "guide_incompat_body": "The bestiary patch does not support this ROM:\n%s\n\nPlease use " + "%s" + ", or untick “Dual-screen bestiary” and install the other features only.",
        "base_hint": "a Chinese-patched base ROM (the 66,103,592-byte link-fix build, or the 64MiB 泛游系 dump)",
        "log_input": "Input: %s (%d bytes)",
        "log_installed": "Bestiary patch installed (%d bytes)",
        "log_image": "ARM9 image: %d bytes",
        "log_applied": "Applied: %s (%d bytes)",
        "log_bundle": "Installed: %s (third-party package)",
        "log_output": "Output: %s (%d bytes)",
        "log_done": "Done. Open the new ROM in an emulator and load the in-game save (do not use an old savestate).",
        "log_guide_fail": "Bestiary patch failed: %s",
        "log_guide_hint": "Please use " + "%s" + ", or untick “Dual-screen bestiary”.",
        "log_error": "Error: %s",
        "out_denied": "Cannot write the output file:\n%s\n\nPossible causes: the location is not writable, the disk is full, or the toolbox was extracted into a Low-integrity folder (Windows blocks Low-integrity processes from writing to normal folders).\n\nWhat to do: choose a writable location (for example the Desktop or the root of drive D), or copy the whole toolbox folder to a normal folder on drive C (for example C:\\MM3Tools) and run it again.",
        "out_dir_denied": "The output folder is not writable:\n%s\n\nChoose a writable location (for example the Desktop or the root of drive D), or copy the whole toolbox folder to a normal folder on drive C (for example C:\\MM3Tools) and run it again.",
        "restore": "Restore",
        "restore_all": "Restore all",
        "restore_tip": "Restore to the state before this feature was installed; the bestiary needs the backup saved when patching",
        "restore_title": "Restore",
        "restore_confirm": "A new ROM with \"%s\" restored will be created. The original file is not modified.\nContinue?",
        "restore_all_confirm": "A fully restored ROM (back to the original unpatched state) will be created. The original file is not modified.\nContinue?",
        "status_restoring": "Restoring…",
        "log_restore_out": "Restored output: %s (%d bytes)",
        "log_restore_done": "Restore complete. Open the new ROM in an emulator and load the in-game save (do not use an old savestate).",
        "log_restore_note": "  | %s",
        "restore_failed": "Restore failed",
        "menu_help": "Help",
        "about": "About",
        "about_title": "About this toolbox",
        "detail": "Details",
        "detail_title": "Feature details",
        "detail_credits": "Credits",
        "about_dep": "NDS container I/O and LZ codec dependency, included verbatim under vendor/mm3_guide/vendor/ndspy/ as declared.",
        "about_no_dev": "(no specific credit)",
        "close": "Close",
        "detail": "Details",
        "detail_title": "Feature details",
        "detail_credits": "Credits",
        "about_no_dev": "(no specific credit)",
        "about_dep": "NDS container I/O and LZ codec dependency, included verbatim under vendor/mm3_guide/vendor/ndspy/ as declared.",
    },
}

# 贡献者（关于对话框里按语言显示）
STRINGS = {
    "zh": {
        "title": "重装机兵3 优化工具箱 v1.5.1",
        "lang": "语言",
        "rom_frame": "1. 选择 ROM",
        "browse": "浏览…",
        "feat_frame": "2. 勾选要安装的功能",
        "guide_note": "注：图鉴与 2R 调查框来自同一个第三方补丁包，现已拆成两项：图鉴占 176KB 主 RAM，2R 调查框只占 652 字节。可只勾选其中一项。",
        "out_frame": "3. 输出",
        "save_as": "另存为…",
        "run": "开始执行",
        "log_frame": "日志",
        "status_idle": "请选择 ROM",
        "status_running": "执行中…",
        "status_done": "完成",
        "status_failed": "失败",
        "status_guide_fail": "失败：底本不兼容",
        "warn": "提示",
        "need_rom": "请选择一个存在的 ROM 文件",
        "need_out": "请选择输出文件",
        "same_path": "输出不能和输入相同",
        "need_feature": "至少勾选一个功能",
        "overwrite_q": "输出文件已存在，覆盖吗？\n%s",
        "confirm": "确认",
        "err_title": "执行失败",
        "guide_incompat": "底本不兼容",
        "guide_incompat_body": "图鉴补丁不支持这份 ROM：\n%s\n\n请改用 " + "%s" + "，或取消勾选「双屏图鉴」只安装其它功能。",
        "base_hint": "汉化版底本（66,103,592 字节的联机修复版，或 64MiB 的泛游系原版）",
        "log_input": "输入：%s（%d 字节）",
        "log_installed": "图鉴与调查补丁已安装（%d 字节）",
        "log_image": "ARM9 镜像：%d 字节",
        "log_applied": "已应用：%s（%d 字节）",
        "log_bundle": "已安装：%s（第三方补丁包）",
        "log_output": "输出：%s（%d 字节）",
        "log_done": "完成。请用模拟器打开新 ROM，并读取游戏内存档（不要用旧即时存档）。",
        "log_guide_fail": "图鉴与调查补丁安装失败：%s",
        "log_guide_hint": "请改用 " + "%s" + "，或取消勾选「双屏图鉴」。",
        "log_error": "错误：%s",
        "out_denied": "无法写入输出文件：\n%s\n\n可能原因：该位置不可写、磁盘已满，或整个工具箱是从「低完整性」目录解压出来的（Windows 会拦截低完整性进程写普通目录）。\n\n处理办法：换一个可写位置（例如「桌面」或 D 盘根目录）再试；或把整个工具箱文件夹复制到 C 盘普通目录（例如 C:\\MM3Tools）后重新运行。",
        "out_dir_denied": "输出目录不可写：\n%s\n\n请换一个可写位置（例如「桌面」或 D 盘根目录），或把整个工具箱文件夹复制到 C 盘普通目录（例如 C:\\MM3Tools）后重新运行。",
        "restore": "复原",
        "restore_all": "全部复原",
        "restore_tip": "复原到未安装此功能前的状态；图鉴需要打补丁时保存的备份",
        "restore_title": "复原确认",
        "restore_confirm": "将生成一份已复原「%s」的新 ROM，原文件不会被修改。\n继续吗？",
        "restore_all_confirm": "将生成一份「全部复原」的新 ROM（回到打补丁前的原始状态），原文件不会被修改。\n继续吗？",
        "status_restoring": "复原中…",
        "log_restore_out": "复原输出：%s（%d 字节）",
        "log_restore_done": "复原完成。请用模拟器打开新 ROM，并读取游戏内存档（不要用旧即时存档）。",
        "log_restore_note": "  | %s",
        "restore_failed": "复原失败",
        "menu_help": "帮助",
        "about": "关于",
        "about_title": "关于本工具箱",
        "close": "关闭",
        "detail": "说明",
        "detail_title": "功能说明",
        "detail_credits": "开发者 / Credits",
        "about_no_dev": "（本功能无单独署名）",
        "about_dep": "NDS 容器读写与 LZ 编解码依赖，按依赖声明原样收录于 vendor/mm3_guide/vendor/ndspy/。",
    },
    "en": {
        "title": "Metal Max 3 Optimizer Toolbox v1.5.1",
        "lang": "Language",
        "rom_frame": "1. Choose ROM",
        "browse": "Browse…",
        "feat_frame": "2. Select features",
        "guide_note": "Note: the bestiary and the 2R box come from one third-party package, now split in two: the bestiary reserves 176 KB of main RAM, the 2R box only 652 bytes. Tick either one.",
        "out_frame": "3. Output",
        "save_as": "Save as…",
        "run": "Run",
        "log_frame": "Log",
        "status_idle": "Choose a ROM",
        "status_running": "Working…",
        "status_done": "Done",
        "status_failed": "Failed",
        "status_guide_fail": "Failed: unsupported base ROM",
        "warn": "Notice",
        "need_rom": "Please choose an existing ROM file",
        "need_out": "Please choose an output file",
        "same_path": "Output must differ from input",
        "need_feature": "Select at least one feature",
        "overwrite_q": "Output already exists, overwrite?\n%s",
        "confirm": "Confirm",
        "err_title": "Failed",
        "guide_incompat": "Unsupported base ROM",
        "guide_incompat_body": "The bestiary patch does not support this ROM:\n%s\n\nPlease use " + "%s" + ", or untick “Dual-screen bestiary” and install the other features only.",
        "base_hint": "a Chinese-patched base ROM (the 66,103,592-byte link-fix build, or the 64MiB 泛游系 dump)",
        "log_input": "Input: %s (%d bytes)",
        "log_installed": "Bestiary patch installed (%d bytes)",
        "log_image": "ARM9 image: %d bytes",
        "log_applied": "Applied: %s (%d bytes)",
        "log_bundle": "Installed: %s (third-party package)",
        "log_output": "Output: %s (%d bytes)",
        "log_done": "Done. Open the new ROM in an emulator and load the in-game save (do not use an old savestate).",
        "log_guide_fail": "Bestiary patch failed: %s",
        "log_guide_hint": "Please use " + "%s" + ", or untick “Dual-screen bestiary”.",
        "log_error": "Error: %s",
        "out_denied": "Cannot write the output file:\n%s\n\nPossible causes: the location is not writable, the disk is full, or the toolbox was extracted into a Low-integrity folder (Windows blocks Low-integrity processes from writing to normal folders).\n\nWhat to do: choose a writable location (for example the Desktop or the root of drive D), or copy the whole toolbox folder to a normal folder on drive C (for example C:\\MM3Tools) and run it again.",
        "out_dir_denied": "The output folder is not writable:\n%s\n\nChoose a writable location (for example the Desktop or the root of drive D), or copy the whole toolbox folder to a normal folder on drive C (for example C:\\MM3Tools) and run it again.",
        "restore": "Restore",
        "restore_all": "Restore all",
        "restore_tip": "Restore to the state before this feature was installed; the bestiary needs the backup saved when patching",
        "restore_title": "Restore",
        "restore_confirm": "A new ROM with \"%s\" restored will be created. The original file is not modified.\nContinue?",
        "restore_all_confirm": "A fully restored ROM (back to the original unpatched state) will be created. The original file is not modified.\nContinue?",
        "status_restoring": "Restoring…",
        "log_restore_out": "Restored output: %s (%d bytes)",
        "log_restore_done": "Restore complete. Open the new ROM in an emulator and load the in-game save (do not use an old savestate).",
        "log_restore_note": "  | %s",
        "restore_failed": "Restore failed",
        "menu_help": "Help",
        "about": "About",
        "about_title": "About this toolbox",
        "close": "Close",
    },
}

SEP_LINE = chr(0x2500) * 20
SEP1 = SEP_LINE + "  各功能开发者 / Feature credits  " + SEP_LINE
SEP2 = SEP_LINE + "  其他贡献 / Other credits  " + SEP_LINE

FEATURE_ORDER = [
    "guide_2r_catalog",
    "8dir_axis_collision",
    "low_encounter",
    "cross_vehicle_equip",
    "vehicle_drop_shelf",
    "compatify",
]

# 每个功能的开发者署名：{feature_id: [(开发者, 具体贡献), ...]}
FEATURE_CREDITS = {
    "zh": {
        "guide_2r_catalog": [
            ("匿名大佬",
             "初版 图鉴与 2R 调查补丁本体（双屏图鉴、2R 式对话框调查）；版权归原作者"),
            ("叶洛洛及其同好群友",
             "图鉴显示修复：OAM 副屏快照、悬赏页恢复正常、字块基址与文本 VRAM 修正"),
            ("夜歌（Esmge）",
             "图鉴数据布局完全重构版与按需加载：常驻空间回收 101,664 字节、"
             "87 个正文页两槽缓存、退出即释放、单页读取失败可重试、"
             "模型预览堆连续块预检（空间不足时保留条目资料）"),
        ],
        "8dir_axis_collision": [
            ("本仓库作者", "八方向移动与逐轴碰撞"),
        ],
        "low_encounter": [
            ("本仓库作者", "低遇敌率曲线（高遇敌区域减半）"),
        ],
        "cross_vehicle_equip": [
            ("本仓库作者", "跨车装备 / 共享货架"),
        ],
        "vehicle_drop_shelf": [
            ("本仓库作者", "战车掉落选货架的位置选择逻辑"),
            ("夜歌（Esmge）", "重写优化为「指哪放哪」：格位校验 + 单格初始化"),
        ],
        "compatify": [
            ("叶洛洛及其同好群友",
             "底本兼容：第三方 mod 保留 + 指纹白名单注册，资源校验降为结构等价"),
        ],
    },
    "en": {
        "guide_2r_catalog": [
            ("Anonymous developer",
             "the bestiary + 2R investigation patch itself; copyright belongs to "
             "the original author"),
            ("叶洛洛 and friends",
             "bestiary display fixes: sub-screen OAM snapshot, bounty page "
             "restoration, tile-base and text VRAM corrections"),
            ("夜歌 (Esmge)",
             "full bestiary data-layout refactor with on-demand loading: 101,664 "
             "bytes of resident memory reclaimed, 87 text pages in a two-slot "
             "cache, released on exit, single-page retry, and a model-preview "
             "free-block pre-scan"),
        ],
        "8dir_axis_collision": [
            ("Repository author",
             "8-way movement and per-axis collision, with follower animation fix "
             "and post-teleport walking freeze fix"),
        ],
        "low_encounter": [
            ("Repository author", "lower encounter curve (halved in high-rate areas)"),
        ],
        "cross_vehicle_equip": [
            ("Repository author", "cross-vehicle equipment / shared shelf"),
        ],
        "vehicle_drop_shelf": [
            ("Repository author", "slot selection for vehicle drops"),
            ("夜歌 (Esmge)", "rewritten to place items exactly in the selected slot"),
        ],
        "compatify": [
            ("叶洛洛 and friends",
             "base-ROM adaptation: keeps third-party mods, registers fingerprint "
             "allow-list, relaxes resource checks to structural equivalence"),
        ],
    },
}

CONTRIBUTORS = {
    "zh": [
        ("本仓库作者",
         "八方向移动 + 逐轴碰撞（含追随者动画修复、传送后行走死机修复）、"
         "低遇敌率曲线、跨车装备 / 共享货架、战车掉落选货架的位置选择逻辑、"
         "ROM 解码与重打包（反向 LZ77 压缩、ARM9 区重打包）、"
         "工具箱本体与图形界面。"),
        ("匿名大佬",
         "图鉴与调查补丁本体（双屏图鉴 resident815.bin、2R 调查框 help_itcm.bin）。"
         "版权归原作者，本工具箱按原样收录于 vendor/mm3_guide/，不主张任何权利。"),
        ("叶洛洛及其同好群友",
         "图鉴显示修复（OAM 副屏快照、悬赏页恢复正常、字块基址与文本 VRAM 修正）、"
         "底本兼容（第三方 mod 保留 + 指纹白名单注册，已合并进图鉴）、复原（backup/restore）模块。"),
        ("夜歌（Esmge）",
         "掉落选货架重写为「指哪放哪」（格位校验 + 单格初始化）、"
         "图鉴模型预览内存检查（堆连续块预检，空间不足时保留条目资料）。"),
        ("ndspy",
         "NDS 容器读写与 LZ 编解码依赖，按依赖声明原样收录于 vendor/mm3_guide/vendor/ndspy/。"),
    ],
    "en": [
        ("Repository author",
         "8-way movement + per-axis collision (with follower animation fix and post-teleport "
         "freeze fix), lower encounter curve, cross-vehicle equipment / shared shelf, "
         "slot selection for vehicle drops, ROM decode / repack (reverse LZ77 and ARM9 "
         "region repacking), the toolbox itself and this GUI."),
        ("Anonymous developer",
         "The bestiary + 2R investigation patch itself (dual-screen bestiary, 2R-style "
         "dialogue investigation). Copyright belongs to the original author; included "
         "verbatim under vendor/mm3_guide/ with no claim of ownership."),
        ("叶洛洛 and friends",
         "Bestiary display fixes (sub-screen OAM snapshot, bounty page restoration, tile base "
         "and text VRAM corrections), one-click compatibility, base-ROM adaptation "
         "(keeps third-party mods, registers fingerprint allow-list), and the restore "
         "(backup/restore) module."),
        ("夜歌 (Esmge)",
         "Rewrote the drop-shelf feature to place items exactly in the selected slot "
         "(bounds check + single-slot init), and the bestiary model-preview heap check "
         "(free-block pre-scan; entry details stay visible when memory is short)."),
        ("ndspy",
         "NDS container I/O and LZ codec dependency, included verbatim under "
         "vendor/mm3_guide/vendor/ndspy/ as declared."),
    ],
}

ABOUT_INTRO = {
    "zh": "重装机兵3 优化工具箱 v1.5.1\n"
          "Metal Max 3 (Chinese patch) ROM optimizer\n\n"
          "本工具代码：MIT。本包不附带任何 ROM，请自备合法副本。\n"
          "请配合游戏内存档测试，不要用旧即时存档。\n",
    "en": "Metal Max 3 Optimizer Toolbox v1.5.1\n"
          "Metal Max 3 (Chinese patch) ROM optimizer\n\n"
          "Toolbox code: MIT. No ROM is bundled; bring your own legal copy.\n"
          "Test with the in-game save, not an old savestate.\n",
}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.geometry("980x860")
        self.minsize(860, 640)

        self.lang = "zh"
        self.rom_path = tk.StringVar()
        self.out_path = tk.StringVar()
        self.status = tk.StringVar()
        self.features = patch_mod.load_features()
        self.feature_vars = {f["id"]: tk.BooleanVar(value=False) for f in self.features}
        self.log_queue = queue.Queue()
        self.busy = False
        self.body = None
        self._desc_labels = []
        self._feat_canvas = None
        self._feat_inner = None
        self._wrap_job = None

        self._build()
        self.after(100, self._drain_log)

    # ------------------------------------------------------------ helpers
    def t(self, key):
        return STRINGS[self.lang][key]

    def feature_label(self, f):
        return f.get("label_en") if self.lang == "en" and f.get("label_en") else f["label"]

    def feature_desc(self, f):
        return f.get("description_en") if self.lang == "en" and f.get("description_en") else f.get("description", "")

    # ---------------------------------------------------------------- UI
    def _build(self):
        self.title(self.t("title"))

        # 重建前先解掉全局滚轮绑定，避免旧 canvas 的回调残留
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            try:
                self.unbind_all(seq)
            except tk.TclError:
                pass

        if self.body is not None:
            self.body.destroy()
        self._desc_labels = []

        # 用 grid + 行权重：多余高度按 10:2 分给功能列表和日志。
        # 功能列表在前，权重高，窗口拉大后 6 个功能能一屏放下；日志保底 6 行。
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True)
        self.body.columnconfigure(0, weight=1)
        for row, weight in ((0, 0), (1, 0), (2, 10), (3, 0), (4, 0), (5, 2)):
            self.body.rowconfigure(row, weight=weight)
        pad = {"padx": 10, "pady": 5}

        top = ttk.Frame(self.body)
        top.grid(row=0, column=0, sticky="ew", **pad)
        ttk.Label(top, text=self.t("lang") + ":").pack(side="left")
        self.lang_var = tk.StringVar(value="中文" if self.lang == "zh" else "English")
        combo = ttk.Combobox(top, textvariable=self.lang_var, values=("中文", "English"),
                             state="readonly", width=10)
        combo.pack(side="left", padx=(6, 0))
        combo.bind("<<ComboboxSelected>>", self._on_lang)
        ttk.Button(top, text=self.t("about"), command=self._about).pack(side="right")

        frm_rom = ttk.LabelFrame(self.body, text=self.t("rom_frame"))
        frm_rom.grid(row=1, column=0, sticky="ew", **pad)
        ttk.Entry(frm_rom, textvariable=self.rom_path).pack(
            side="left", fill="x", expand=True, padx=(8, 4), pady=8)
        ttk.Button(frm_rom, text=self.t("browse"), command=self._pick_rom).pack(
            side="left", padx=4, pady=8)

        frm_feat = ttk.LabelFrame(self.body, text=self.t("feat_frame"))
        frm_feat.grid(row=2, column=0, sticky="nsew", **pad)
        self._build_feature_list(frm_feat)

        frm_out = ttk.LabelFrame(self.body, text=self.t("out_frame"))
        frm_out.grid(row=3, column=0, sticky="ew", **pad)
        ttk.Entry(frm_out, textvariable=self.out_path).pack(
            side="left", fill="x", expand=True, padx=(8, 4), pady=8)
        ttk.Button(frm_out, text=self.t("save_as"), command=self._pick_out).pack(
            side="left", padx=4, pady=8)

        frm_btn = ttk.Frame(self.body)
        frm_btn.grid(row=4, column=0, sticky="ew", **pad)
        self.btn_run = ttk.Button(frm_btn, text=self.t("run"), command=self._start)
        self.btn_run.pack(side="left")
        self.btn_restore_all = ttk.Button(frm_btn, text=self.t("restore_all"),
                                          command=lambda: self._start_restore(None))
        self.btn_restore_all.pack(side="left", padx=(8, 0))
        if not self.status.get():
            self.status.set(self.t("status_idle"))
        ttk.Label(frm_btn, textvariable=self.status, foreground="#0a6").pack(
            side="left", padx=12)

        frm_log = ttk.LabelFrame(self.body, text=self.t("log_frame"))
        frm_log.grid(row=5, column=0, sticky="nsew", **pad)
        self.log = tk.Text(frm_log, height=6, wrap="word")
        self.log.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(frm_log, command=self.log.yview)
        sb.pack(side="right", fill="y")
        self.log.configure(yscrollcommand=sb.set)

        self.after(50, self._sync_feature_wrap)


    def _build_feature_list(self, parent):
        """功能列表：勾选框 | 功能名 | 说明 | 复原，可滚动。"""
        outer = ttk.Frame(parent)
        outer.pack(fill="both", expand=True, padx=6, pady=(6, 2))

        canvas = tk.Canvas(outer, borderwidth=0, highlightthickness=0, height=150)
        sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)
        window = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        def on_inner(_event=None):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def on_canvas(event):
            canvas.itemconfigure(window, width=event.width)

        inner.bind("<Configure>", on_inner)
        canvas.bind("<Configure>", on_canvas)

        def on_wheel(event):
            if canvas.bbox("all") is None:
                return
            if canvas.winfo_height() >= canvas.bbox("all")[3]:
                return
            delta = -1 if getattr(event, "num", 0) == 4 else (
                1 if getattr(event, "num", 0) == 5 else (-event.delta // 120))
            canvas.yview_scroll(delta, "units")

        canvas.bind_all("<MouseWheel>", on_wheel)
        canvas.bind_all("<Button-4>", on_wheel)
        canvas.bind_all("<Button-5>", on_wheel)

        self._feat_canvas = canvas
        self._feat_inner = inner

        for f in self.features:
            row = ttk.Frame(inner)
            row.pack(fill="x", padx=4, pady=2)

            ttk.Checkbutton(row, text=self.feature_label(f),
                            variable=self.feature_vars[f["id"]]).pack(side="left")

            ttk.Button(row, text=self.t("restore"), width=7,
                       command=lambda fid=f["id"]: self._start_restore(fid)).pack(
                side="right", padx=(6, 4))
            ttk.Button(row, text=self.t("detail"), width=7,
                       command=lambda feat=f: self._feature_detail(feat)).pack(
                side="right", padx=(6, 0))

        self._desc_labels = []

    def _on_window_resize(self, event=None):
        """窗口尺寸变化后重算折行（拖动结束时 layout 才稳定，延迟一点再算）。"""
        if event is not None and event.widget is not self:
            return
        if getattr(self, "_wrap_job", None) is not None:
            try:
                self.after_cancel(self._wrap_job)
            except tk.TclError:
                pass
        self._wrap_job = self.after(120, self._sync_feature_wrap)

    def _sync_feature_wrap(self):
        """按功能区实际宽度调整说明文字的折行宽度。"""
        self._wrap_job = None
        if self._feat_inner is None:
            return
        width = self._feat_inner.winfo_width()
        if width <= 1:
            width = self._feat_canvas.winfo_width() if self._feat_canvas else 0
        if width <= 1:
            return
        wrap = max(320, width - 60)
        changed = False
        for lbl in self._desc_labels:
            try:
                if int(lbl.cget("wraplength")) != wrap:
                    lbl.configure(wraplength=wrap)
                    changed = True
            except tk.TclError:
                pass
        if changed and self._feat_canvas is not None:
            self._feat_canvas.configure(scrollregion=self._feat_canvas.bbox("all"))

    def _feature_detail(self, feat):
        """点击「说明」按钮：弹窗显示该功能的详细说明与开发者。"""
        win = tk.Toplevel(self)
        win.title(self.t("detail_title"))
        win.transient(self)
        win.geometry("620x420")
        win.minsize(480, 320)

        frame = ttk.Frame(win, padding=14)
        frame.pack(fill="both", expand=True)

        text = tk.Text(frame, wrap="word", height=16)
        sb = ttk.Scrollbar(frame, command=text.yview)
        text.configure(yscrollcommand=sb.set)
        text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        text.tag_configure("h", font=("", 12, "bold"), spacing3=8)
        text.tag_configure("sub", font=("", 10, "bold"), spacing1=10, spacing3=4)
        text.tag_configure("body", foreground="#333", lmargin1=12, lmargin2=12,
                           spacing3=4)
        text.tag_configure("muted", foreground="#777")

        text.insert("end", self.feature_label(feat) + chr(10), "h")

        desc = self.feature_desc(feat)
        if desc:
            text.insert("end", desc + chr(10), "body")

        devs = FEATURE_CREDITS[self.lang].get(feat["id"], [])
        if devs:
            text.insert("end", chr(10) + self.t("detail_credits") + chr(10), "sub")
            for dev, what in devs:
                text.insert("end", dev + " \u2014 " + what + chr(10), "body")
        else:
            text.insert("end", chr(10) + self.t("about_no_dev") + chr(10), "muted")

        text.configure(state="disabled")

        ttk.Button(win, text=self.t("close"), command=win.destroy).pack(pady=(0, 12))
        win.bind("<Escape>", lambda _e: win.destroy())
        win.focus_set()

    def _about(self):
        win = tk.Toplevel(self)
        win.title(self.t("about_title"))
        win.transient(self)
        win.geometry("700x600")
        win.minsize(520, 400)

        frame = ttk.Frame(win, padding=12)
        frame.pack(fill="both", expand=True)

        text = tk.Text(frame, wrap="word", height=20)
        sb = ttk.Scrollbar(frame, command=text.yview)
        text.configure(yscrollcommand=sb.set)
        text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        text.tag_configure("h1", font=("", 11, "bold"), spacing1=2, spacing3=6)
        text.tag_configure("name", font=("", 10, "bold"), spacing1=8)
        text.tag_configure("body", foreground="#444", lmargin1=14, lmargin2=14,
                           spacing3=4)
        text.tag_configure("muted", foreground="#777")
        text.tag_configure("feat", foreground="#0a6", font=("", 10, "bold"),
                           spacing1=10)

        text.insert("end", ABOUT_INTRO[self.lang], "muted")

        # 按功能列出开发者
        text.insert("end", chr(10) + SEP1 + chr(10), "h1")
        for fid in FEATURE_ORDER:
            feat = next((f for f in self.features if f["id"] == fid), None)
            if feat is None:
                continue
            text.insert("end", self.feature_label(feat) + chr(10), "feat")
            devs = FEATURE_CREDITS[self.lang].get(fid, [])
            if not devs:
                text.insert("end", self.t("about_no_dev") + chr(10), "body")
                continue
            for dev, what in devs:
                text.insert("end", dev + " \u2014 " + what + chr(10), "body")

        # 末尾补依赖声明（原「其他贡献」段已并入上方功能署名）
        text.insert("end", chr(10) + self.t("about_dep") + chr(10), "muted")

        text.configure(state="disabled")

        ttk.Button(win, text=self.t("close"), command=win.destroy).pack(
            pady=(0, 12))
        win.bind("<Escape>", lambda _e: win.destroy())
        win.focus_set()

    def _on_lang(self, _event=None):
        if self.busy:
            return
        self.lang = "zh" if self.lang_var.get() == "中文" else "en"
        self.status.set("")
        self._build()

    # ------------------------------------------------------------- pickers
    def _pick_rom(self):
        path = filedialog.askopenfilename(title=self.t("rom_frame"),
                                          filetypes=[("NDS ROM", "*.nds"), ("All files", "*.*")])
        if not path:
            return
        self.rom_path.set(path)
        if not self.out_path.get():
            stem, _ = os.path.splitext(path)
            self.out_path.set(stem + "_mod.nds")

    def _pick_out(self):
        path = filedialog.asksaveasfilename(title=self.t("out_frame"), defaultextension=".nds",
                                            filetypes=[("NDS ROM", "*.nds")])
        if path:
            self.out_path.set(path)

    # ---------------------------------------------------------------- work
    def _log(self, msg):
        self.log_queue.put(msg)

    def _drain_log(self):
        try:
            while True:
                self.log.insert("end", self.log_queue.get_nowait() + "\n")
                self.log.see("end")
        except queue.Empty:
            pass
        self.after(100, self._drain_log)

    def _fail(self, title, message):
        self.status.set(self.t("status_failed"))
        self.after(0, lambda: messagebox.showerror(title, message))

    @staticmethod
    def _output_dir(path):
        """输出文件所在的目录（绝对路径）。"""
        return os.path.dirname(os.path.abspath(path)) or os.curdir

    @staticmethod
    def _probe_writable(path):
        """不碰输出文件本身，只在目标目录试写一个临时文件，提前发现无权限。

        返回 (是否可写, 失败原因)。目录不存在时直接返回不可写。
        """
        folder = App._output_dir(path)
        if not os.path.isdir(folder):
            return False, "输出目录不存在：%s" % folder
        probe = os.path.join(folder, ".mm3_write_probe_%d.tmp" % os.getpid())
        try:
            with open(probe, "wb") as fp:
                fp.write(b"probe")
            return True, ""
        except OSError as exc:
            return False, str(exc)
        finally:
            try:
                os.remove(probe)
            except OSError:
                pass

    def _start(self):
        if self.busy:
            return
        rom = self.rom_path.get().strip()
        out = self.out_path.get().strip()
        if not rom or not os.path.isfile(rom):
            messagebox.showwarning(self.t("warn"), self.t("need_rom"))
            return
        if not out:
            messagebox.showwarning(self.t("warn"), self.t("need_out"))
            return
        if os.path.abspath(out) == os.path.abspath(rom):
            messagebox.showwarning(self.t("warn"), self.t("same_path"))
            return
        ok, why = self._probe_writable(out)
        if not ok:
            detail = self._output_dir(out) + "\n" + why
            self.status.set(self.t("status_failed"))
            self._log(self.t("out_dir_denied") % detail)
            messagebox.showerror(self.t("err_title"), self.t("out_dir_denied") % detail)
            return
        selected = [fid for fid, var in self.feature_vars.items() if var.get()]
        if not selected:
            messagebox.showinfo(self.t("warn"), self.t("need_feature"))
            return
        if os.path.exists(out) and not messagebox.askyesno(self.t("confirm"), self.t("overwrite_q") % out):
            return

        self.busy = True
        self.btn_run.configure(state="disabled")
        self.status.set(self.t("status_running"))
        threading.Thread(target=self._run, args=(rom, out, selected), daemon=True).start()

    def _run(self, rom, out, selected):
        try:
            base = rom_mod.read_rom(rom)
            source_bytes = bytes(base)
            self._log(self.t("log_input") % (rom, len(base)))

            if patch_mod.bundles_of(self.features, selected):
                # 「一键兼容」是独立的勾选项（重构版行为）：
                # 勾了就走底本兼容流程，没勾就直接按原底本装图鉴。
                try:
                    base = guide_mod.install(base, self._log,
                                             compat=("compatify" in selected))
                except guide_mod.GuideIncompatible as exc:
                    hint = self.t("base_hint")
                    self._log(self.t("log_guide_fail") % exc)
                    self._log(self.t("log_guide_hint") % hint)
                    self._log("如果只是改数值 / 换字体 / 异版汉化 / 容量不同这类改动，"
                              "勾选「一键兼容」再执行，工具会自动适配。")
                    self.status.set(self.t("status_guide_fail"))
                    title, body = self.t("guide_incompat"), self.t("guide_incompat_body") % (str(exc), hint)
                    self.after(0, lambda: messagebox.showerror(title, body))
                    return

            image = rom_mod.decode_image(base)
            self._log(self.t("log_image") % len(image))

            image, done = patch_mod.apply_features(image, self.features, selected)
            for item in done:
                if item.get("bundle"):
                    self._log(self.t("log_bundle") % item["label"])
                else:
                    self._log(self.t("log_applied") % (item["label"], item["bytes"]))

            out_bytes, info = rom_mod.rebuild_rom(base, image)
            try:
                with open(out, "wb") as fp:
                    fp.write(out_bytes)
            except OSError as exc:
                msg = self.t("out_denied") % (out + "\n" + str(exc))
                self._log(msg)
                self.status.set(self.t("status_failed"))
                self.after(0, lambda m=msg: messagebox.showerror(self.t("err_title"), m))
                return
            restore_mod.save_backup(rom, source_bytes, out, selected,
                                    bool(patch_mod.bundles_of(self.features, selected)),
                                    out_bytes, self._log)
            self._log(self.t("log_output") % (out, len(out_bytes)))
            self._log(self.t("log_done"))
            self.status.set(self.t("status_done"))
        except SystemExit as exc:
            self._log(self.t("log_error") % exc)
            self.after(0, lambda e=str(exc): messagebox.showerror(self.t("err_title"), e))
            self.status.set(self.t("status_failed"))
        except Exception as exc:  # noqa: BLE001
            import traceback
            self._log(self.t("log_error") % exc)
            self._log(traceback.format_exc())
            self.after(0, lambda e=str(exc): messagebox.showerror(self.t("err_title"), e))
            self.status.set(self.t("status_failed"))
        finally:
            self.busy = False
            self.btn_run.configure(state="normal")
            self.btn_restore_all.configure(state="normal")

    # ---------------------------------------------------------- restore
    def _start_restore(self, fid):
        if self.busy:
            return
        rom = self.rom_path.get().strip()
        out = self.out_path.get().strip()
        if not rom or not os.path.isfile(rom):
            messagebox.showwarning(self.t("warn"), self.t("need_rom"))
            return
        if not out:
            messagebox.showwarning(self.t("warn"), self.t("need_out"))
            return
        if os.path.abspath(out) == os.path.abspath(rom):
            messagebox.showwarning(self.t("warn"), self.t("same_path"))
            return
        ok, why = self._probe_writable(out)
        if not ok:
            detail = self._output_dir(out) + "\n" + why
            self.status.set(self.t("status_failed"))
            msg = self.t("out_dir_denied") % detail
            self._log(msg)
            messagebox.showerror(self.t("err_title"), msg)
            return
        if fid is None:
            body = self.t("restore_all_confirm")
        else:
            label = next((self.feature_label(f) for f in self.features if f["id"] == fid), fid)
            body = self.t("restore_confirm") % label
        if not messagebox.askyesno(self.t("restore_title"), body):
            return
        if os.path.exists(out) and not messagebox.askyesno(self.t("confirm"), self.t("overwrite_q") % out):
            return
        self.busy = True
        self.btn_run.configure(state="disabled")
        self.btn_restore_all.configure(state="disabled")
        self.status.set(self.t("status_restoring"))
        threading.Thread(target=self._run_restore, args=(fid, rom, out), daemon=True).start()

    def _run_restore(self, fid, rom, out):
        try:
            data = rom_mod.read_rom(rom)
            self._log(self.t("log_input") % (rom, len(data)))
            result, notes = restore_mod.restore(data, rom, fid, self.features, self._log)
            for note in notes:
                self._log(self.t("log_restore_note") % note)
            with open(out, "wb") as fp:
                fp.write(result)
            self._log(self.t("log_restore_out") % (out, len(result)))
            self._log(self.t("log_restore_done"))
            self.status.set(self.t("status_done"))
        except SystemExit as exc:
            self._log(self.t("log_error") % exc)
            self.after(0, lambda e=str(exc): messagebox.showerror(self.t("restore_failed"), e))
            self.status.set(self.t("status_failed"))
        except Exception as exc:  # noqa: BLE001
            import traceback
            self._log(self.t("log_error") % exc)
            self._log(traceback.format_exc())
            self.after(0, lambda e=str(exc): messagebox.showerror(self.t("restore_failed"), e))
            self.status.set(self.t("status_failed"))
        finally:
            self.busy = False
            self.btn_run.configure(state="normal")
            self.btn_restore_all.configure(state="normal")


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
