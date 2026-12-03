# -*- coding: utf-8 -*-
"""MM3 ROM ModKit —— Windows GUI (Chinese / English).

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
        "title": "重装机兵3 汉化版 ROM 补丁工具箱 v1.5.1",
        "lang": "语言",
        "rom_frame": "1. 选择 ROM",
        "browse": "浏览…",
        "feat_frame": "2. 勾选要安装的功能",
        "guide_note": "注：图鉴与 2R 调查框由同一个第三方补丁包提供，作为一项功能一起安装（仅支持中文汉化底本）。",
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
        "guide_incompat_body": "图鉴补丁不支持这份 ROM：\n%s\n\n请改用 " + "%s" + "，或取消勾选「图鉴 + 2R 调查框」只安装其它功能。",
        "base_hint": "汉化版底本（66,103,592 字节的联机修复版，或 64MiB 的泛游系原版）",
        "log_input": "输入：%s（%d 字节）",
        "log_installed": "图鉴与调查补丁已安装（%d 字节）",
        "log_image": "ARM9 镜像：%d 字节",
        "log_applied": "已应用：%s（%d 字节）",
        "log_bundle": "已安装：%s（第三方补丁包）",
        "log_output": "输出：%s（%d 字节）",
        "log_done": "完成。请用模拟器打开新 ROM，并读取游戏内存档（不要用旧即时存档）。",
        "log_guide_fail": "图鉴与调查补丁安装失败：%s",
        "log_guide_hint": "请改用 " + "%s" + "，或取消勾选「图鉴 + 2R 调查框」。",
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
    },
    "en": {
        "title": "Metal Max 3 (Chinese patch) ROM ModKit v1.5.1",
        "lang": "Language",
        "rom_frame": "1. Choose ROM",
        "browse": "Browse…",
        "feat_frame": "2. Select features",
        "guide_note": "Note: the bestiary and the 2R investigation box come from one third-party package and are installed together (Chinese base ROM only).",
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
        "guide_incompat_body": "The bestiary patch does not support this ROM:\n%s\n\nPlease use " + "%s" + ", or untick “Bestiary + 2R investigation box” and install the other features only.",
        "base_hint": "a Chinese-patched base ROM (the 66,103,592-byte link-fix build, or the 64MiB 泛游系 dump)",
        "log_input": "Input: %s (%d bytes)",
        "log_installed": "Bestiary patch installed (%d bytes)",
        "log_image": "ARM9 image: %d bytes",
        "log_applied": "Applied: %s (%d bytes)",
        "log_bundle": "Installed: %s (third-party package)",
        "log_output": "Output: %s (%d bytes)",
        "log_done": "Done. Open the new ROM in an emulator and load the in-game save (do not use an old savestate).",
        "log_guide_fail": "Bestiary patch failed: %s",
        "log_guide_hint": "Please use " + "%s" + ", or untick “Bestiary + 2R investigation box”.",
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
    },
}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.geometry("820x620")
        self.minsize(760, 560)

        self.lang = "zh"
        self.rom_path = tk.StringVar()
        self.out_path = tk.StringVar()
        self.status = tk.StringVar()
        self.features = patch_mod.load_features()
        self.feature_vars = {f["id"]: tk.BooleanVar(value=False) for f in self.features}
        self.log_queue = queue.Queue()
        self.busy = False
        self.body = None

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
        if self.body is not None:
            self.body.destroy()
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True)
        pad = {"padx": 8, "pady": 4}

        top = ttk.Frame(self.body)
        top.pack(fill="x", **pad)
        ttk.Label(top, text=self.t("lang") + ":").pack(side="left")
        self.lang_var = tk.StringVar(value="中文" if self.lang == "zh" else "English")
        combo = ttk.Combobox(top, textvariable=self.lang_var, values=("中文", "English"),
                             state="readonly", width=10)
        combo.pack(side="left", padx=(6, 0))
        combo.bind("<<ComboboxSelected>>", self._on_lang)

        frm_rom = ttk.LabelFrame(self.body, text=self.t("rom_frame"))
        frm_rom.pack(fill="x", **pad)
        ttk.Entry(frm_rom, textvariable=self.rom_path).pack(side="left", fill="x", expand=True, padx=(8, 4), pady=8)
        ttk.Button(frm_rom, text=self.t("browse"), command=self._pick_rom).pack(side="left", padx=4, pady=8)

        frm_feat = ttk.LabelFrame(self.body, text=self.t("feat_frame"))
        frm_feat.pack(fill="x", **pad)
        for f in self.features:
            row = ttk.Frame(frm_feat)
            row.pack(fill="x", padx=8, pady=2)
            ttk.Button(row, text=self.t("restore"), width=7,
                       command=lambda fid=f["id"]: self._start_restore(fid)).pack(side="right", padx=(8, 0))
            ttk.Checkbutton(row, text=self.feature_label(f), variable=self.feature_vars[f["id"]]).pack(side="left")
            desc = self.feature_desc(f)
            if desc:
                ttk.Label(row, text=desc, foreground="#666", wraplength=560,
                          justify="left").pack(side="left", padx=(8, 0))
        ttk.Label(frm_feat, text=self.t("guide_note"), foreground="#888",
                  wraplength=760, justify="left").pack(anchor="w", padx=8, pady=(4, 0))
        ttk.Label(frm_feat, text=self.t("restore_tip"), foreground="#888",
                  wraplength=760, justify="left").pack(anchor="w", padx=8, pady=(0, 6))

        frm_out = ttk.LabelFrame(self.body, text=self.t("out_frame"))
        frm_out.pack(fill="x", **pad)
        ttk.Entry(frm_out, textvariable=self.out_path).pack(side="left", fill="x", expand=True, padx=(8, 4), pady=8)
        ttk.Button(frm_out, text=self.t("save_as"), command=self._pick_out).pack(side="left", padx=4, pady=8)

        frm_btn = ttk.Frame(self.body)
        frm_btn.pack(fill="x", **pad)
        self.btn_run = ttk.Button(frm_btn, text=self.t("run"), command=self._start)
        self.btn_run.pack(side="left")
        self.btn_restore_all = ttk.Button(frm_btn, text=self.t("restore_all"),
                                          command=lambda: self._start_restore(None))
        self.btn_restore_all.pack(side="left", padx=(8, 0))
        if not self.status.get():
            self.status.set(self.t("status_idle"))
        ttk.Label(frm_btn, textvariable=self.status, foreground="#0a6").pack(side="left", padx=12)

        frm_log = ttk.LabelFrame(self.body, text=self.t("log_frame"))
        frm_log.pack(fill="both", expand=True, **pad)
        self.log = tk.Text(frm_log, height=12, wrap="word")
        self.log.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(frm_log, command=self.log.yview)
        sb.pack(side="right", fill="y")
        self.log.configure(yscrollcommand=sb.set)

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
                                    "compatify" in selected, out_bytes, self._log)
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
