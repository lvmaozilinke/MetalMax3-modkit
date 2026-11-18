# -*- coding: utf-8 -*-
"""MM3 汉化版 ROM 补丁工具箱 —— Windows 可视化界面。

用法：python gui.py
"""
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from modkit import patch as patch_mod
from modkit import rom as rom_mod


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("重装机兵3 汉化版 ROM 补丁工具箱")
        self.geometry("760x620")
        self.minsize(700, 560)

        self.rom_path = tk.StringVar()
        self.out_path = tk.StringVar()
        self.guide_dir = tk.StringVar()
        self.use_guide = tk.BooleanVar(value=False)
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
        ttk.Label(frm_rom, text="（建议使用未打过任何补丁的汉化版 ROM）", foreground="#666").pack(side="left", padx=(0, 8))

        frm_feat = ttk.LabelFrame(self, text="2. 勾选要安装的功能")
        frm_feat.pack(fill="both", expand=False, **pad)
        for f in self.features:
            row = ttk.Frame(frm_feat)
            row.pack(fill="x", padx=8, pady=2)
            ttk.Checkbutton(row, text=f["label"], variable=self.feature_vars[f["id"]]).pack(side="left")
            if f.get("description"):
                ttk.Label(row, text=f["description"], foreground="#666").pack(side="left", padx=(8, 0))

        frm_guide = ttk.LabelFrame(self, text="3. 可选：第三方「图鉴与调查」补丁")
        frm_guide.pack(fill="x", **pad)
        ttk.Checkbutton(frm_guide, text="安装图鉴与调查补丁（需要下方目录）",
                        variable=self.use_guide).pack(anchor="w", padx=8, pady=(6, 0))
        row = ttk.Frame(frm_guide)
        row.pack(fill="x", padx=8, pady=6)
        ttk.Entry(row, textvariable=self.guide_dir).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="浏览…", command=self._pick_guide).pack(side="left", padx=4)
        ttk.Label(frm_guide, text="指向含 install_mm3_patch.py 的目录；该补丁由第三方作者制作，本工具只负责调用。",
                  foreground="#666").pack(anchor="w", padx=8, pady=(0, 6))

        frm_out = ttk.LabelFrame(self, text="4. 输出")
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

    # ------------------------------------------------------------- pickers
    def _pick_rom(self):
        path = filedialog.askopenfilename(title="选择 ROM", filetypes=[("NDS ROM", "*.nds"), ("所有文件", "*.*")])
        if not path:
            return
        self.rom_path.set(path)
        if not self.out_path.get():
            stem, _ = os.path.splitext(path)
            self.out_path.set(stem + "_mod.nds")

    def _pick_guide(self):
        path = filedialog.askdirectory(title="选择第三方图鉴补丁目录")
        if path:
            self.guide_dir.set(path)
            self.use_guide.set(True)

    def _pick_out(self):
        path = filedialog.asksaveasfilename(title="输出 ROM", defaultextension=".nds",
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
        guide = self.guide_dir.get().strip() if self.use_guide.get() else ""
        if not selected and not guide:
            messagebox.showinfo("提示", "至少勾选一个功能，或启用图鉴补丁")
            return
        if guide and not os.path.isfile(os.path.join(guide, "install_mm3_patch.py")):
            messagebox.showwarning("提示", "所选目录里没有 install_mm3_patch.py")
            return
        if os.path.exists(out) and not messagebox.askyesno("确认", "输出文件已存在，覆盖吗？\n%s" % out):
            return

        self.busy = True
        self.btn_run.configure(state="disabled")
        self.status.set("执行中…")
        threading.Thread(target=self._run, args=(rom, out, selected, guide), daemon=True).start()

    def _run(self, rom, out, selected, guide):
        try:
            base = rom_mod.read_rom(rom)
            self._log("输入：%s（%d 字节）" % (rom, len(base)))

            if guide:
                base = self._install_guide(guide, base)

            image = rom_mod.decode_image(base)
            self._log("ARM9 镜像：%d 字节" % len(image))

            image, done = patch_mod.apply_features(image, self.features, selected)
            for item in done:
                self._log("已应用：%s（%d 字节）" % (item["label"], item["bytes"]))

            out_bytes, info = rom_mod.rebuild_rom(base, image)
            with open(out, "wb") as fp:
                fp.write(out_bytes)
            self._log("输出：%s（%d 字节）" % (out, len(out_bytes)))
            self._log("完成。请用模拟器打开新 ROM，并读取游戏内存档（不要用旧即时存档）。")
            self.status.set("完成")
        except SystemExit as exc:
            self._log("错误：%s" % exc)
            self.status.set("失败")
        except Exception as exc:  # noqa: BLE001
            import traceback
            self._log("错误：%s" % exc)
            self._log(traceback.format_exc())
            self.status.set("失败")
        finally:
            self.busy = False
            self.btn_run.configure(state="normal")

    def _install_guide(self, guide_dir, rom_bytes):
        import tempfile
        script = os.path.join(guide_dir, "install_mm3_patch.py")
        self._log("调用第三方图鉴安装器…")
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "in.nds")
            dst = os.path.join(tmp, "out.nds")
            with open(src, "wb") as fp:
                fp.write(rom_mod.pad_to_64m(rom_bytes))
            env = dict(os.environ, PYTHONIOENCODING="utf-8")
            proc = subprocess.run([sys.executable, "-B", script, src, "--output", dst],
                                  cwd=guide_dir, env=env, capture_output=True,
                                  text=True, encoding="utf-8", errors="replace")
            for line in (proc.stdout or "").strip().splitlines()[-4:]:
                self._log("  | " + line)
            if proc.returncode != 0 or not os.path.isfile(dst):
                raise SystemExit("图鉴安装失败（返回码 %d）" % proc.returncode)
            with open(dst, "rb") as fp:
                data = fp.read()
            self._log("图鉴补丁已安装（%d 字节）" % len(data))
            return data


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
