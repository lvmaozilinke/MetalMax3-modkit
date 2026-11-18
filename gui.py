# -*- coding: utf-8 -*-
"""MM3 汉化版 ROM 补丁工具箱 —— Windows 可视化界面。

用法：python gui.py（或双击 启动工具.bat）
"""
import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from modkit import guide as guide_mod
from modkit import patch as patch_mod
from modkit import rom as rom_mod

BASE_HINT = "汉化版底本（66,103,592 字节的联机修复版，或 64MiB 的泛游系原版）"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("重装机兵3 汉化版 ROM 补丁工具箱")
        self.geometry("780x600")
        self.minsize(720, 540)

        self.rom_path = tk.StringVar()
        self.out_path = tk.StringVar()
        self.status = tk.StringVar(value="请选择 ROM")
        self.features = patch_mod.load_features()
        self.feature_vars = {f["id"]: tk.BooleanVar(value=False) for f in self.features}
        self.log_queue = queue.Queue()
        self.busy = False

        self._build_ui()
        self.after(100, self._drain_log)

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        pad = {"padx": 8, "pady": 4}

        frm_rom = ttk.LabelFrame(self, text="1. 选择 ROM")
        frm_rom.pack(fill="x", **pad)
        ttk.Entry(frm_rom, textvariable=self.rom_path).pack(side="left", fill="x", expand=True, padx=(8, 4), pady=8)
        ttk.Button(frm_rom, text="浏览…", command=self._pick_rom).pack(side="left", padx=4, pady=8)

        frm_feat = ttk.LabelFrame(self, text="2. 勾选要安装的功能")
        frm_feat.pack(fill="x", **pad)
        for f in self.features:
            row = ttk.Frame(frm_feat)
            row.pack(fill="x", padx=8, pady=2)
            ttk.Checkbutton(row, text=f["label"], variable=self.feature_vars[f["id"]]).pack(side="left")
            if f.get("description"):
                ttk.Label(row, text=f["description"], foreground="#666",
                          wraplength=560, justify="left").pack(side="left", padx=(8, 0))
        ttk.Label(frm_feat, foreground="#888",
                  text="注：图鉴与 2R 调查框由同一个第三方补丁包提供，作为一项功能一起安装。"
                  ).pack(anchor="w", padx=8, pady=(4, 6))

        frm_out = ttk.LabelFrame(self, text="3. 输出")
        frm_out.pack(fill="x", **pad)
        ttk.Entry(frm_out, textvariable=self.out_path).pack(side="left", fill="x", expand=True, padx=(8, 4), pady=8)
        ttk.Button(frm_out, text="另存为…", command=self._pick_out).pack(side="left", padx=4, pady=8)

        frm_btn = ttk.Frame(self)
        frm_btn.pack(fill="x", **pad)
        self.btn_run = ttk.Button(frm_btn, text="开始执行", command=self._start)
        self.btn_run.pack(side="left")
        ttk.Label(frm_btn, textvariable=self.status, foreground="#0a6").pack(side="left", padx=12)

        frm_log = ttk.LabelFrame(self, text="日志")
        frm_log.pack(fill="both", expand=True, **pad)
        self.log = tk.Text(frm_log, height=12, wrap="word")
        self.log.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(frm_log, command=self.log.yview)
        sb.pack(side="right", fill="y")
        self.log.configure(yscrollcommand=sb.set)

    # --------------------------------------------------------------- pickers
    def _pick_rom(self):
        path = filedialog.askopenfilename(title="选择 ROM",
                                          filetypes=[("NDS ROM", "*.nds"), ("所有文件", "*.*")])
        if not path:
            return
        self.rom_path.set(path)
        if not self.out_path.get():
            stem, _ = os.path.splitext(path)
            self.out_path.set(stem + "_mod.nds")

    def _pick_out(self):
        path = filedialog.asksaveasfilename(title="输出 ROM", defaultextension=".nds",
                                            filetypes=[("NDS ROM", "*.nds")])
        if path:
            self.out_path.set(path)

    # ------------------------------------------------------------------ work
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

    def _start(self):
        if self.busy:
            return
        rom = self.rom_path.get().strip()
        out = self.out_path.get().strip()
        if not rom or not os.path.isfile(rom):
            messagebox.showwarning("提示", "请选择一个存在的 ROM 文件")
            return
        if not out:
            messagebox.showwarning("提示", "请选择输出文件")
            return
        if os.path.abspath(out) == os.path.abspath(rom):
            messagebox.showwarning("提示", "输出不能和输入相同")
            return
        selected = [fid for fid, var in self.feature_vars.items() if var.get()]
        if not selected:
            messagebox.showinfo("提示", "至少勾选一个功能")
            return
        if os.path.exists(out) and not messagebox.askyesno("确认", "输出文件已存在，覆盖吗？\n%s" % out):
            return

        self.busy = True
        self.btn_run.configure(state="disabled")
        self.status.set("执行中…")
        threading.Thread(target=self._run, args=(rom, out, selected), daemon=True).start()

    def _fail(self, title, message):
        self.status.set("失败")
        self.after(0, lambda: messagebox.showerror(title, message))

    def _run(self, rom, out, selected):
        try:
            base = rom_mod.read_rom(rom)
            self._log("输入：%s（%d 字节）" % (rom, len(base)))

            if patch_mod.bundles_of(self.features, selected):
                try:
                    base = guide_mod.install(base, self._log)
                except guide_mod.GuideIncompatible as exc:
                    self._log("图鉴与调查补丁安装失败：%s" % exc)
                    self._log("请改用 " + BASE_HINT + "，或取消勾选「图鉴 + 2R 调查框」。")
                    self._fail("底本不兼容",
                               "图鉴补丁不支持这份 ROM：\n" + str(exc) + "\n\n请改用 "
                               + BASE_HINT + "，或取消勾选「图鉴 + 2R 调查框」只安装其它功能。")
                    return

            image = rom_mod.decode_image(base)
            self._log("ARM9 镜像：%d 字节" % len(image))

            image, done = patch_mod.apply_features(image, self.features, selected)
            for item in done:
                if item.get("bundle"):
                    self._log("已安装：%s（第三方补丁包）" % item["label"])
                else:
                    self._log("已应用：%s（%d 字节）" % (item["label"], item["bytes"]))

            out_bytes, info = rom_mod.rebuild_rom(base, image)
            with open(out, "wb") as fp:
                fp.write(out_bytes)
            self._log("输出：%s（%d 字节）" % (out, len(out_bytes)))
            self._log("完成。请用模拟器打开新 ROM，并读取游戏内存档（不要用旧即时存档）。")
            self.status.set("完成")
        except SystemExit as exc:
            self._log("错误：%s" % exc)
            self._fail("执行失败", str(exc))
        except Exception as exc:  # noqa: BLE001
            import traceback
            self._log("错误：%s" % exc)
            self._log(traceback.format_exc())
            self._fail("执行失败", str(exc))
        finally:
            self.busy = False
            self.btn_run.configure(state="normal")


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
