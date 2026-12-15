from __future__ import annotations

import atexit
import json
import os
import queue
import random
import shutil
import sys
import threading
import time
import traceback
import tempfile
import uuid
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
import tkinter as tk

import matplotlib

matplotlib.use("TkAgg")
matplotlib.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Arial Unicode MS", "DejaVu Sans"]
matplotlib.rcParams["axes.unicode_minus"] = False
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
import numpy as np
from PIL import Image, ImageTk

import analysis_core as core
import roi_adaptation as roi_fit
import ui_background
import workflow_core
from task_queue import TaskCancelled, TaskController, TaskState
from ui_text_zh import MODEL_NAMES, PREPROCESS_PANEL_SPECS, ROI_STAT_COLUMN_LABELS


THEME = {
    "bg": "#07111f",
    "panel": "#0d1b2e",
    "panel_2": "#12233a",
    "panel_3": "#172b46",
    "text": "#dbeafe",
    "muted": "#8ea7c7",
    "accent": "#38bdf8",
    "accent_2": "#a78bfa",
    "success": "#5eead4",
    "warning": "#fbbf24",
    "border": "#25405f",
    "entry": "#081525",
}

CHANNEL_COLOR_HEX = {
    "green": "#22c55e",
    "red": "#ef4444",
    "yellow": "#facc15",
    "blue": "#3b82f6",
    "purple": "#a855f7",
    "gray": "#9ca3af",
}
CHANNEL_COLOR_LABELS = {
    "green": "绿色",
    "red": "红色",
    "yellow": "黄色",
    "blue": "蓝色",
    "purple": "紫色",
    "gray": "灰色",
}
CHANNEL_COLOR_ORDER = ("green", "red", "yellow", "blue", "purple", "gray")
MAX_CHANNELS = 5
SIDEBAR_WIDTH = 300
PARAM_PANEL_WIDTH = 290
PARAMETER_TEXT_WIDTH = PARAM_PANEL_WIDTH - 56

APP_DIR = Path(__file__).resolve().parent
NEUROALIGN_DIR = core.NEUROALIGN_DIR
NEUROALIGN_ENV = "caiman_latest"
NEUROALIGN_HELP_PATH = core.APP_RESOURCE_DIR / "NeuroAlign_atlas_registration_help.txt"
NEUROALIGN_SUMMARY_PATH = core.APP_RESOURCE_DIR / "NeuroAlign_atlas_registration_summary.json"
NEUROALIGN_RUNS_DIR = APP_DIR / "NeuroAlign_runs"
USER_SETTINGS_PATH = APP_DIR / "NewLight_user_settings.json"


def load_user_settings() -> dict:
    if not USER_SETTINGS_PATH.exists():
        return {}
    try:
        with open(USER_SETTINGS_PATH, "r", encoding="utf-8") as f:
            obj = json.load(f)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def save_user_settings(settings: dict) -> None:
    try:
        with open(USER_SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(settings, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def load_neuroalign_summary() -> dict:
    if not NEUROALIGN_SUMMARY_PATH.exists():
        return {}
    try:
        with open(NEUROALIGN_SUMMARY_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def atlas_builder_defaults() -> dict:
    fallback = {
        "line_threshold": 180,
        "auto_gap_bridge_dist": 8,
        "barrier_radius": 1,
        "min_region_area": 300,
        "detect_dark_lines": False,
    }
    summary = load_neuroalign_summary()
    cfg = summary.get("build_atlas_from_lines_autocomplete", {}).get("cli_defaults", {})
    out = dict(fallback)
    out.update({k: cfg[k] for k in out if k in cfg})
    return out


def neuroalign_recommended_cfg() -> dict:
    fallback = {
        "brain_mask_percentile": 72,
        "mask_min_area_frac": 0.06,
        "mask_max_area_frac": 0.78,
        "mask_max_center_fill_frac": 0.45,
        "outer_resample_n": 128,
        "outer_anchor_count": 16,
        "midline_anchor_count": 14,
        "midline_anchor_weight": 8,
        "outer_anchor_weight": 0.5,
        "functional_unit_mm": 1.20,
        "compactness": 9.0,
        "resolution": 0.38,
        "min_n_segments": 320,
        "max_n_segments": 3600,
        "min_cluster_size_superpixels": 12,
        "sparsity_percentile": 94.0,
        "symmetry_reward": 0.30,
        "distance_decay_scale": 0.50,
        "inner_max_pairs_per_hemi": 180,
        "tps_smooth": 3,
        "tps_smooth_candidates": "12,8,5,3,1",
        "min_inner_ctrl_for_tps": 4,
        "max_ctrl_shift_px": 24,
        "auto_rerun_max_attempts": 8,
        "auto_rerun_force_min_inner": 5,
        "adaptive_search_dist_min": 6.0,
        "adaptive_search_dist_max": 40.0,
        "adaptive_search_quantile_min": 0.60,
        "adaptive_search_quantile_max": 0.95,
        "final_score_inner_weight": 0.55,
        "final_score_iou_weight": 0.10,
        "final_score_outer_weight": 0.08,
    }
    summary = load_neuroalign_summary()
    cfg = summary.get("atlas_registration_merged_bilateral_midline", {}).get("readme_recommended_trial_cfg", {})
    out = dict(fallback)
    out.update({k: cfg[k] for k in out if k in cfg})
    return out


NEUROALIGN_INTEGER_CFG_KEYS = {
    "outer_resample_n",
    "outer_anchor_count",
    "midline_anchor_count",
    "min_inner_ctrl_for_tps",
    "auto_rerun_max_attempts",
    "min_n_segments",
    "max_n_segments",
    "min_cluster_size_superpixels",
    "inner_max_pairs_per_hemi",
}
NEUROALIGN_FLOAT_LIST_CFG_KEYS = {"tps_smooth_candidates"}


def parse_neuroalign_cfg_values(values: dict) -> dict:
    cfg = neuroalign_recommended_cfg()
    for key, raw_value in values.items():
        raw = str(raw_value).strip()
        if raw == "":
            continue
        if key in NEUROALIGN_FLOAT_LIST_CFG_KEYS:
            parts = [part.strip() for part in raw.split(",") if part.strip()]
            if not parts:
                raise ValueError(f"{key} 至少需要一个数值。")
            try:
                numbers = [float(part) for part in parts]
            except ValueError as exc:
                raise ValueError(f"{key} 必须是用英文逗号分隔的数值列表。") from exc
            cfg[key] = ",".join(f"{number:g}" for number in numbers)
        elif key in NEUROALIGN_INTEGER_CFG_KEYS:
            cfg[key] = int(float(raw))
        else:
            cfg[key] = float(raw)
    return cfg


def default_neuroalign_outdir(prefix: str) -> str:
    stamp = time.strftime("%Y%m%d_%H%M%S")
    return str(NEUROALIGN_RUNS_DIR / f"{prefix}_{stamp}")


def load_neuroalign_help_text() -> str:
    if NEUROALIGN_HELP_PATH.exists():
        try:
            return NEUROALIGN_HELP_PATH.read_text(encoding="utf-8")
        except Exception:
            pass
    return (
        "NeuroAlign 帮助文件不可用。\n\n"
        "请检查 NewLight_Analysis 目录中的 NeuroAlign_atlas_registration_summary.json。"
    )


def clean_backend_log(text: str) -> str:
    cleaned = []
    skip_next = False
    for line in str(text).splitlines():
        stripped = line.strip()
        if skip_next:
            skip_next = False
            continue
        if "FutureWarning:" in line:
            skip_next = True
            continue
        if "OpenCL" in line and "vendors" in line and "temp.txt" in line:
            continue
        if stripped in {"Access is denied.", "The system cannot find the file specified."}:
            continue
        cleaned.append(line)
    return "\n".join(cleaned).strip()


def run_backend_script(script_path: Path, args: list[str], cwd: Path | None = None, timeout: int | None = None) -> str:
    proc = core.run_conda_worker(
        NEUROALIGN_ENV,
        str(script_path),
        [str(arg) for arg in args],
        cwd=str(cwd) if cwd else None,
        timeout=timeout,
    )
    log = clean_backend_log((proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else ""))
    if proc.returncode != 0:
        if (
            "No module named 'igraph'" in log
            or "No module named 'leidenalg'" in log
            or "igraph is required" in log
            or "leidenalg is required" in log
        ):
            log = (
                log.strip()
                + "\n\nNeuroAlign 后端缺少图聚类依赖。"
                + f"请在 `{NEUROALIGN_ENV}` 环境中安装后重试。"
            )
        raise RuntimeError(log.strip() or f"{script_path.name} 运行失败，退出码 {proc.returncode}")
    return log.strip()


def check_neuroalign_registration_backend() -> None:
    proc = core.run_conda_worker(
        NEUROALIGN_ENV,
        "-c",
        ["import cv2, numpy, scipy, skimage, matplotlib, sklearn, igraph, leidenalg; print('NeuroAlign backend OK')"],
        cwd=str(NEUROALIGN_DIR) if NEUROALIGN_DIR.exists() else None,
        timeout=60,
    )
    if proc.returncode != 0:
        log = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        raise RuntimeError(
            log.strip()
            + f"\n\nNeuroAlign 配准需要 `{NEUROALIGN_ENV}` 环境中的 `python-igraph` 和 `leidenalg`。"
        )


def translated_toolbar_items():
    translations = {
        "Home": ("主页", "重置到原始视图"),
        "Back": ("后退", "返回上一视图"),
        "Forward": ("前进", "前往下一视图"),
        "Pan": ("平移", "按住左键平移，按住右键缩放"),
        "Zoom": ("缩放", "框选区域进行缩放"),
        "Save": ("保存", "保存图像"),
    }
    items = []
    for text, tooltip, image_file, callback in NavigationToolbar2Tk.toolitems:
        if text == "Subplots":
            continue
        shown_text, shown_tooltip = translations.get(text, (text, tooltip))
        items.append((shown_text, shown_tooltip, image_file, callback))
    return tuple(items)


class ImageToolbar(NavigationToolbar2Tk):
    toolitems = translated_toolbar_items()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_message_label()

    def _style_message_label(self):
        label = getattr(self, "_message_label", None)
        if label is None:
            return
        try:
            label.configure(background=THEME["panel"], foreground="#ffffff", fg="#ffffff", bg=THEME["panel"])
        except tk.TclError:
            pass

    def set_message(self, s):
        super().set_message(s)
        self._style_message_label()


def wrapped_view_index(current, count, delta):
    count = int(count)
    if count <= 0:
        raise ValueError("ROI 数量必须大于 0。")
    current = int(current)
    if current < 0 or current >= count:
        current = 0
    return (current + int(delta)) % count


def peak_scroll_delta(event):
    button = getattr(event, "button", None)
    step = getattr(event, "step", 0)
    if button == "up" or step > 0:
        return -1
    if button == "down" or step < 0:
        return 1
    return 0


class PeakPlotToolbar(ImageToolbar):
    toolitems = tuple(
        (
            item[0],
            "上一个 ROI" if item[3] == "back" else "下一个 ROI" if item[3] == "forward" else item[1],
            item[2],
            item[3],
        )
        if item is not None
        else None
        for item in ImageToolbar.toolitems
    )

    def __init__(self, *args, **kwargs):
        self._view_step_callback = None
        super().__init__(*args, **kwargs)

    def set_view_step_callback(self, callback):
        self._view_step_callback = callback

    def back(self, *args):
        if self._view_step_callback is not None:
            self._view_step_callback(-1)
            return
        super().back(*args)

    def forward(self, *args):
        if self._view_step_callback is not None:
            self._view_step_callback(1)
            return
        super().forward(*args)


def apply_dark_theme(root):
    root.configure(bg=THEME["bg"])
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    style.configure(".", background=THEME["bg"], foreground=THEME["text"], fieldbackground=THEME["entry"], bordercolor=THEME["border"], lightcolor=THEME["panel_2"], darkcolor=THEME["bg"], font=("Segoe UI", 10))
    style.configure("TFrame", background=THEME["bg"])
    style.configure("Sidebar.TFrame", background=THEME["panel"])
    style.configure("Work.TFrame", background=THEME["bg"])
    style.configure("Toolbar.TFrame", background=THEME["panel"])
    style.configure("TLabel", background=THEME["bg"], foreground=THEME["text"])
    style.configure("Muted.TLabel", background=THEME["panel"], foreground=THEME["muted"])
    style.configure("Status.TLabel", background=THEME["panel"], foreground=THEME["success"])
    style.configure("Accent.TLabel", background=THEME["bg"], foreground=THEME["accent"], font=("Segoe UI Semibold", 11))
    style.configure("TLabelframe", background=THEME["panel"], foreground=THEME["text"], bordercolor=THEME["border"], relief="solid")
    style.configure("TLabelframe.Label", background=THEME["panel"], foreground=THEME["accent"], font=("Segoe UI Semibold", 10))
    style.configure("TButton", background=THEME["panel_2"], foreground=THEME["text"], bordercolor=THEME["border"], focusthickness=1, focuscolor=THEME["accent"], padding=(10, 5))
    style.configure("Sidebar.TButton", anchor="center", padding=(8, 5))
    style.map("TButton", background=[("active", THEME["panel_3"]), ("pressed", "#0f2742")], foreground=[("active", "#ffffff")])
    style.configure("Accent.TButton", background="#0e7490", foreground="#ecfeff", bordercolor=THEME["accent"], padding=(10, 5))
    style.map("Accent.TButton", background=[("active", "#0891b2"), ("pressed", "#155e75")])
    style.configure("TRadiobutton", background=THEME["panel"], foreground=THEME["text"], indicatorcolor=THEME["entry"], padding=2)
    style.map("TRadiobutton", background=[("active", THEME["panel_2"])], foreground=[("active", "#ffffff")])
    style.configure("TCheckbutton", background=THEME["panel"], foreground=THEME["text"], indicatorcolor=THEME["entry"], padding=2)
    style.map("TCheckbutton", background=[("active", THEME["panel_2"])])
    style.configure("TEntry", fieldbackground=THEME["entry"], foreground=THEME["text"], insertcolor=THEME["accent"], bordercolor=THEME["border"])
    # Tk does not support true per-pixel transparency for ttk comboboxes;
    # matching the parent panel makes every combobox blend into the UI.
    style.configure(
        "TCombobox",
        fieldbackground=THEME["panel"],
        background=THEME["panel"],
        foreground=THEME["text"],
        arrowcolor=THEME["accent"],
        bordercolor=THEME["border"],
        lightcolor=THEME["panel"],
        darkcolor=THEME["panel"],
        selectbackground=THEME["panel_2"],
        selectforeground=THEME["text"],
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", THEME["panel"]), ("disabled", THEME["panel"])],
        background=[("active", THEME["panel_2"]), ("readonly", THEME["panel"])],
        foreground=[("readonly", THEME["text"]), ("disabled", THEME["muted"])],
    )
    root.option_add("*TCombobox*Listbox.background", THEME["panel"])
    root.option_add("*TCombobox*Listbox.foreground", THEME["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", THEME["panel_2"])
    root.option_add("*TCombobox*Listbox.selectForeground", THEME["text"])
    style.configure("TNotebook", background=THEME["panel"], borderwidth=0)
    style.configure("TNotebook.Tab", background=THEME["panel_2"], foreground=THEME["muted"], padding=(10, 6))
    style.map("TNotebook.Tab", background=[("selected", "#102a44"), ("active", THEME["panel_3"])], foreground=[("selected", THEME["accent"]), ("active", THEME["text"])])
    style.configure("Horizontal.TScale", background=THEME["panel"], troughcolor=THEME["entry"], bordercolor=THEME["border"], lightcolor=THEME["accent"], darkcolor=THEME["accent_2"])
    style.configure("Horizontal.TProgressbar", background=THEME["accent"], troughcolor=THEME["entry"], bordercolor=THEME["border"], lightcolor=THEME["accent"], darkcolor=THEME["accent"])
    style.configure("Treeview", background=THEME["entry"], foreground=THEME["text"], fieldbackground=THEME["entry"], bordercolor=THEME["border"], rowheight=24)
    style.configure("Treeview.Heading", background=THEME["panel_2"], foreground=THEME["accent"], font=("Segoe UI Semibold", 10))
    return style


class StarfieldCanvas(tk.Canvas):
    def __init__(self, master, width=270, height=104):
        super().__init__(master, width=width, height=height, highlightthickness=0, bd=0, bg=THEME["panel"])
        rng = random.Random(202505)
        self.stars = []
        for _ in range(24):
            self.stars.append({
                "x": rng.randint(4, width - 4),
                "y": rng.randint(4, height - 4),
                "r": rng.choice([0.45, 0.55, 0.65]),
                "phase": rng.random() * 6.28,
                "speed": rng.uniform(0.012, 0.038),
                "tone": rng.choice([THEME["accent"], THEME["accent_2"], "#93c5fd", "#67e8f9"]),
            })
        self.t = 0.0
        self.bind("<Configure>", self._resize)
        self.after(120, self.animate)

    def _resize(self, event):
        self.render()

    def render(self):
        self.delete("all")
        w = max(1, self.winfo_width())
        h = max(1, self.winfo_height())
        bands = ["#07111f", "#0a1630", "#10133a", "#17113a"]
        band_h = max(1, h // len(bands))
        for i, color in enumerate(bands):
            self.create_rectangle(0, i * band_h, w, (i + 1) * band_h + 2, fill=color, outline="")
        for idx, s in enumerate(self.stars):
            x = int((s["x"] / 270) * w)
            y = int((s["y"] / 112) * h)
            pulse = 0.5 + 0.5 * np.sin(self.t * s["speed"] + s["phase"])
            color = s["tone"] if pulse > 0.70 else "#24415f"
            r = s["r"]
            self.create_oval(x - r, y - r, x + r, y + r, fill=color, outline="")
            if pulse > 0.992 and idx % 13 == 0:
                self.create_line(x - 2, y, x + 2, y, fill=color)
                self.create_line(x, y - 2, x, y + 2, fill=color)
        self.create_text(16, 26, anchor="w", text="NewLight_Analysis", fill="#f8fafc", font=("Segoe UI Semibold", 17))
        self.create_text(16, 54, anchor="w", text="神经影像分析工作站", fill=THEME["accent"], font=("Segoe UI", 9))
        self.create_text(16, 80, anchor="w", text="ROI | 运动矫正 | dF/F | 热图", fill=THEME["muted"], font=("Segoe UI", 9))

    def animate(self):
        self.t += 1.0
        self.render()
        self.after(260, self.animate)


class ParameterDialog(tk.Toplevel):
    def __init__(self, parent, title, fields):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=THEME["bg"])
        self.resizable(False, False)
        self.values = None
        self.entries = {}
        body = ttk.Frame(self, padding=12)
        body.grid(row=0, column=0, sticky="nsew")
        for r, (key, label, default) in enumerate(fields):
            ttk.Label(body, text=label).grid(row=r, column=0, sticky="w", pady=4)
            entry = ttk.Entry(body, width=18)
            entry.insert(0, str(default))
            entry.grid(row=r, column=1, sticky="ew", pady=4, padx=(8, 0))
            self.entries[key] = entry
        buttons = ttk.Frame(body)
        buttons.grid(row=len(fields), column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="取消", command=self.destroy).grid(row=0, column=0, padx=(0, 8))
        ttk.Button(buttons, text="应用", command=self._apply).grid(row=0, column=1)
        self.transient(parent)
        self.grab_set()
        self.wait_window(self)

    def _apply(self):
        self.values = {k: e.get() for k, e in self.entries.items()}
        self.destroy()


class SourcePickerDialog(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("打开数据")
        self.configure(bg=THEME["bg"])
        self.resizable(False, False)
        self.choice = None
        body = ttk.Frame(self, padding=14)
        body.grid(row=0, column=0, sticky="nsew")
        ttk.Label(body, text="请选择视频文件或双光子原始数据文件夹。").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 12))
        ttk.Button(body, text="选择文件", command=lambda: self._choose("file")).grid(row=1, column=0, sticky="ew", padx=(0, 8))
        ttk.Button(body, text="选择文件夹", command=lambda: self._choose("folder")).grid(row=1, column=1, sticky="ew", padx=(0, 8))
        ttk.Button(body, text="取消", command=self.destroy).grid(row=1, column=2, sticky="ew")
        self.transient(parent)
        self.grab_set()
        self.bind("<Escape>", lambda _event: self.destroy())
        self.wait_window(self)

    def _choose(self, choice):
        self.choice = choice
        self.destroy()


class TextDisplayDialog(tk.Toplevel):
    def __init__(self, parent, title, text, width=92, height=34):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=THEME["bg"])
        self.geometry("880x680")
        self.minsize(680, 480)
        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)

        text_widget = tk.Text(body, width=width, height=height, wrap="word")
        text_widget.configure(
            bg=THEME["entry"],
            fg=THEME["text"],
            insertbackground=THEME["accent"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=THEME["border"],
            padx=10,
            pady=8,
        )
        scrollbar = ttk.Scrollbar(body, orient="vertical", command=text_widget.yview)
        text_widget.configure(yscrollcommand=scrollbar.set)
        text_widget.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        text_widget.insert("1.0", text)
        text_widget.configure(state="disabled")

        buttons = ttk.Frame(body)
        buttons.grid(row=1, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(buttons, text="关闭", command=self.destroy).grid(row=0, column=0)
        self.transient(parent)


class AtlasReferenceBuilderDialog(tk.Toplevel):
    def __init__(self, parent, app, default_image="", default_outdir=""):
        super().__init__(parent)
        self.title("标准图谱构建")
        self.configure(bg=THEME["bg"])
        self.resizable(False, False)
        self.app = app
        self.values = None
        defaults = atlas_builder_defaults()
        saved = getattr(app, "user_settings", {}).get("atlas_reference_builder", {})
        self.image_var = tk.StringVar(value=saved.get("image") or default_image)
        self.outdir_var = tk.StringVar(value=saved.get("outdir") or default_outdir or default_neuroalign_outdir("atlas_reference"))
        self.line_threshold_var = tk.StringVar(value=str(saved.get("line_threshold", defaults["line_threshold"])))
        self.bridge_dist_var = tk.StringVar(value=str(saved.get("auto_gap_bridge_dist", defaults["auto_gap_bridge_dist"])))
        self.barrier_radius_var = tk.StringVar(value=str(saved.get("barrier_radius", defaults["barrier_radius"])))
        self.min_region_area_var = tk.StringVar(value=str(saved.get("min_region_area", defaults["min_region_area"])))
        self.detect_dark_lines_var = tk.BooleanVar(value=bool(saved.get("detect_dark_lines", defaults["detect_dark_lines"])))

        body = ttk.Frame(self, padding=12)
        body.grid(row=0, column=0, sticky="nsew")
        body.columnconfigure(1, weight=1)

        image_entry = self._path_row(body, 0, "图谱线稿图像", self.image_var, self.browse_image)
        self._path_row(body, 1, "输出文件夹", self.outdir_var, self.browse_outdir)

        fields = [
            ("线条阈值", self.line_threshold_var),
            ("断点连接距离 (px)", self.bridge_dist_var),
            ("边界扩张半径", self.barrier_radius_var),
            ("最小区域面积", self.min_region_area_var),
        ]
        for idx, (label, var) in enumerate(fields, start=2):
            ttk.Label(body, text=label).grid(row=idx, column=0, sticky="w", pady=4)
            ttk.Entry(body, textvariable=var, width=16).grid(row=idx, column=1, sticky="ew", pady=4, padx=(8, 0))

        ttk.Checkbutton(body, text="检测深色线条", variable=self.detect_dark_lines_var).grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(8, 2)
        )

        buttons = ttk.Frame(body)
        buttons.grid(row=7, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="帮助", command=self.show_help).grid(row=0, column=0, padx=(0, 8))
        ttk.Button(buttons, text="取消", command=self.destroy).grid(row=0, column=1, padx=(0, 8))
        ttk.Button(buttons, text="运行", command=self._apply).grid(row=0, column=2)

        self.transient(parent)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda _event: self.destroy())
        self.bind("<Return>", lambda _event: self._apply())
        self.after(0, image_entry.focus_set)
        self.wait_window(self)

    def _path_row(self, body, row, label, var, browse_command):
        ttk.Label(body, text=label).grid(row=row, column=0, sticky="w", pady=4)
        path_row = ttk.Frame(body)
        path_row.grid(row=row, column=1, sticky="ew", pady=4, padx=(8, 0))
        path_row.columnconfigure(0, weight=1)
        entry = ttk.Entry(path_row, textvariable=var, width=46)
        entry.grid(row=0, column=0, sticky="ew")
        ttk.Button(path_row, text="浏览", command=browse_command).grid(row=0, column=1, padx=(8, 0))
        return entry

    def browse_image(self):
        path = filedialog.askopenfilename(
            title="选择图谱线稿图像",
            filetypes=[("图像文件", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff"), ("所有文件", "*.*")],
        )
        if path:
            self.image_var.set(path)

    def browse_outdir(self):
        path = filedialog.askdirectory(title="选择输出文件夹")
        if path:
            self.outdir_var.set(path)

    def show_help(self):
        TextDisplayDialog(self, "NeuroAlign 帮助", load_neuroalign_help_text())

    def _apply(self):
        try:
            image = Path(self.image_var.get().strip())
            outdir = Path(self.outdir_var.get().strip())
            if not image.exists():
                raise ValueError("图谱线稿图像不存在。")
            if not str(outdir):
                raise ValueError("必须选择输出文件夹。")
            self.values = {
                "image": str(image),
                "outdir": str(outdir),
                "line_threshold": int(float(self.line_threshold_var.get())),
                "auto_gap_bridge_dist": int(float(self.bridge_dist_var.get())),
                "barrier_radius": int(float(self.barrier_radius_var.get())),
                "min_region_area": int(float(self.min_region_area_var.get())),
                "detect_dark_lines": bool(self.detect_dark_lines_var.get()),
            }
        except Exception as exc:
            messagebox.showerror("标准图谱构建", str(exc))
            return
        self.destroy()

    def destroy(self):
        try:
            self.app.user_settings["atlas_reference_builder"] = {
                "image": self.image_var.get().strip(),
                "outdir": self.outdir_var.get().strip(),
                "line_threshold": self.line_threshold_var.get().strip(),
                "auto_gap_bridge_dist": self.bridge_dist_var.get().strip(),
                "barrier_radius": self.barrier_radius_var.get().strip(),
                "min_region_area": self.min_region_area_var.get().strip(),
                "detect_dark_lines": bool(self.detect_dark_lines_var.get()),
            }
            save_user_settings(self.app.user_settings)
        except Exception:
            pass
        super().destroy()


class NeuroAlignDialog(tk.Toplevel):
    def __init__(self, parent, app, default_video="", default_atlas_json="", default_outdir=""):
        super().__init__(parent)
        self.title("NeuroAlign 脑图谱配准")
        self.configure(bg=THEME["bg"])
        self.resizable(False, False)
        self.app = app
        self.values = None
        cfg = neuroalign_recommended_cfg()
        self.video_var = tk.StringVar(value=default_video)
        self.atlas_json_var = tk.StringVar(value=default_atlas_json)
        self.outdir_var = tk.StringVar(value=default_outdir or default_neuroalign_outdir("neuroalign"))
        self.cfg_vars = {
            "brain_mask_percentile": tk.StringVar(value=str(cfg["brain_mask_percentile"])),
            "midline_anchor_count": tk.StringVar(value=str(cfg["midline_anchor_count"])),
            "midline_anchor_weight": tk.StringVar(value=str(cfg["midline_anchor_weight"])),
            "outer_anchor_weight": tk.StringVar(value=str(cfg["outer_anchor_weight"])),
            "tps_smooth": tk.StringVar(value=str(cfg["tps_smooth"])),
            "max_ctrl_shift_px": tk.StringVar(value=str(cfg["max_ctrl_shift_px"])),
            "min_inner_ctrl_for_tps": tk.StringVar(value=str(cfg["min_inner_ctrl_for_tps"])),
            "auto_rerun_max_attempts": tk.StringVar(value=str(cfg["auto_rerun_max_attempts"])),
        }

        body = ttk.Frame(self, padding=12)
        body.grid(row=0, column=0, sticky="nsew")
        body.columnconfigure(1, weight=1)

        video_entry = self._path_row(body, 0, "待配准视频", self.video_var, self.browse_video)
        self._path_row(body, 1, "Atlas JSON", self.atlas_json_var, self.browse_atlas_json)
        self._path_row(body, 2, "输出文件夹", self.outdir_var, self.browse_outdir)

        labels = [
            ("brain_mask_percentile", "脑区蒙版百分位"),
            ("midline_anchor_count", "中线锚点数量"),
            ("midline_anchor_weight", "中线权重"),
            ("outer_anchor_weight", "外轮廓权重"),
            ("tps_smooth", "TPS 平滑度"),
            ("max_ctrl_shift_px", "最大控制点位移 (px)"),
            ("min_inner_ctrl_for_tps", "最少内部控制点"),
            ("auto_rerun_max_attempts", "自动重试次数"),
        ]
        for idx, (key, label) in enumerate(labels, start=3):
            ttk.Label(body, text=label).grid(row=idx, column=0, sticky="w", pady=3)
            ttk.Entry(body, textvariable=self.cfg_vars[key], width=16).grid(
                row=idx, column=1, sticky="ew", padx=(8, 0), pady=3
            )

        buttons = ttk.Frame(body)
        buttons.grid(row=11, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="帮助", command=self.show_help).grid(row=0, column=0, padx=(0, 8))
        ttk.Button(buttons, text="取消", command=self.destroy).grid(row=0, column=1, padx=(0, 8))
        ttk.Button(buttons, text="运行", command=self._apply).grid(row=0, column=2)

        self.transient(parent)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda _event: self.destroy())
        self.bind("<Return>", lambda _event: self._apply())
        self.after(0, video_entry.focus_set)
        self.wait_window(self)

    def _path_row(self, body, row, label, var, browse_command):
        ttk.Label(body, text=label).grid(row=row, column=0, sticky="w", pady=4)
        path_row = ttk.Frame(body)
        path_row.grid(row=row, column=1, sticky="ew", pady=4, padx=(8, 0))
        path_row.columnconfigure(0, weight=1)
        entry = ttk.Entry(path_row, textvariable=var, width=46)
        entry.grid(row=0, column=0, sticky="ew")
        ttk.Button(path_row, text="浏览", command=browse_command).grid(row=0, column=1, padx=(8, 0))
        return entry

    def browse_video(self):
        path = filedialog.askopenfilename(
            title="选择待配准视频",
            filetypes=[("视频文件", "*.avi *.mp4"), ("所有文件", "*.*")],
        )
        if path:
            self.video_var.set(path)

    def browse_atlas_json(self):
        path = filedialog.askopenfilename(
            title="选择 Atlas JSON",
            filetypes=[("Atlas JSON", "*.json"), ("所有文件", "*.*")],
        )
        if path:
            self.atlas_json_var.set(path)

    def browse_outdir(self):
        path = filedialog.askdirectory(title="选择输出文件夹")
        if path:
            self.outdir_var.set(path)

    def show_help(self):
        TextDisplayDialog(self, "NeuroAlign 帮助", load_neuroalign_help_text())

    def _apply(self):
        try:
            video = Path(self.video_var.get().strip())
            atlas_json = Path(self.atlas_json_var.get().strip())
            outdir = Path(self.outdir_var.get().strip())
            if not video.exists():
                raise ValueError("待配准视频不存在。")
            if not atlas_json.exists():
                raise ValueError("Atlas JSON 不存在。")
            cfg = neuroalign_recommended_cfg()
            for key, var in self.cfg_vars.items():
                value = float(var.get())
                if key in {"midline_anchor_count", "min_inner_ctrl_for_tps", "auto_rerun_max_attempts"}:
                    value = int(value)
                cfg[key] = value
            self.values = {
                "video": str(video),
                "atlas_json": str(atlas_json),
                "outdir": str(outdir),
                "cfg": cfg,
            }
        except Exception as exc:
            messagebox.showerror("NeuroAlign 脑图谱配准", str(exc))
            return
        self.destroy()


class NeuroAlignWizard(tk.Toplevel):
    STAGES = ("outer", "cluster", "final")

    def __init__(self, parent, app, defaults: dict):
        super().__init__(parent)
        self.app = app
        self.values = None
        self.title("NeuroAlign 脑图谱配准")
        self.configure(bg=THEME["bg"])
        self.geometry("1180x820")
        self.minsize(960, 680)
        self.current_stage = "outer"
        self.current_result = None
        self.preview_image_ref = None
        self.last_run_log = ""
        self.running = False

        cfg = dict(defaults.get("cfg") or neuroalign_recommended_cfg())
        self.video_var = tk.StringVar(value=defaults.get("video", ""))
        self.atlas_json_var = tk.StringVar(value=defaults.get("atlas_json", ""))
        self.outdir_var = tk.StringVar(value=defaults.get("outdir", default_neuroalign_outdir("neuroalign")))
        recommended_cfg = neuroalign_recommended_cfg()
        cfg_keys = [
            "brain_mask_percentile",
            "mask_min_area_frac",
            "mask_max_area_frac",
            "mask_max_center_fill_frac",
            "outer_resample_n",
            "outer_anchor_count",
            "midline_anchor_count",
            "midline_anchor_weight",
            "outer_anchor_weight",
            "functional_unit_mm",
            "resolution",
            "compactness",
            "min_n_segments",
            "max_n_segments",
            "min_cluster_size_superpixels",
            "sparsity_percentile",
            "symmetry_reward",
            "distance_decay_scale",
            "inner_max_pairs_per_hemi",
            "tps_smooth",
            "max_ctrl_shift_px",
            "min_inner_ctrl_for_tps",
            "auto_rerun_max_attempts",
            "adaptive_search_dist_min",
            "adaptive_search_dist_max",
            "adaptive_search_quantile_min",
            "adaptive_search_quantile_max",
        ]
        self.cfg_vars = {}
        for key in cfg_keys:
            value = cfg.get(key, recommended_cfg.get(key, ""))
            if value is None or str(value).strip() == "":
                value = recommended_cfg.get(key, "")
            self.cfg_vars[key] = tk.StringVar(value=str(value))

        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, minsize=330)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        left.columnconfigure(0, weight=1)
        self.stage_var = tk.StringVar()
        ttk.Label(left, textvariable=self.stage_var, style="Accent.TLabel").grid(row=0, column=0, sticky="ew", pady=(0, 8))

        self.input_frame = ttk.LabelFrame(left, text="输入", padding=8)
        self.input_frame.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.input_frame.columnconfigure(1, weight=1)
        self._path_row(self.input_frame, 0, "待配准视频", self.video_var, self.browse_video)
        self._path_row(self.input_frame, 1, "Atlas JSON", self.atlas_json_var, self.browse_atlas_json)
        self._path_row(self.input_frame, 2, "输出文件夹", self.outdir_var, self.browse_outdir)

        self.param_frame = ttk.LabelFrame(left, text="参数", padding=8)
        self.param_frame.grid(row=2, column=0, sticky="nsew")
        self.param_frame.columnconfigure(1, weight=1)
        left.rowconfigure(2, weight=1)

        buttons = ttk.Frame(left)
        buttons.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        buttons.columnconfigure((0, 1, 2, 3), weight=1)
        ttk.Button(buttons, text="帮助", command=self.show_help).grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.back_button = ttk.Button(buttons, text="上一步", command=self.prev_stage)
        self.back_button.grid(row=0, column=1, sticky="ew", padx=4)
        self.rebuild_button = ttk.Button(buttons, text="重新构建", command=self.rebuild)
        self.rebuild_button.grid(row=0, column=2, sticky="ew", padx=4)
        self.next_button = ttk.Button(buttons, text="下一步", command=self.next_stage)
        self.next_button.grid(row=0, column=3, sticky="ew", padx=(4, 0))
        ttk.Button(buttons, text="取消", command=self.destroy).grid(row=1, column=0, sticky="ew", pady=(6, 0), padx=(0, 4))
        ttk.Button(buttons, text="使用结果", command=self.accept).grid(row=1, column=1, columnspan=3, sticky="ew", pady=(6, 0), padx=(4, 0))

        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(0, weight=1)
        right.columnconfigure(0, weight=1)
        self.preview_canvas = tk.Canvas(right, bg="#020617", highlightthickness=1, highlightbackground=THEME["border"])
        self.preview_canvas.grid(row=0, column=0, sticky="nsew")
        self.preview_caption = tk.StringVar(value="点击“重新构建”生成预览。")
        ttk.Label(right, textvariable=self.preview_caption, style="Muted.TLabel").grid(row=1, column=0, sticky="ew", pady=(8, 0))
        self.log_text = tk.Text(right, height=6, wrap="word")
        self.log_text.configure(bg=THEME["entry"], fg=THEME["text"], insertbackground=THEME["accent"], relief="flat", highlightthickness=1, highlightbackground=THEME["border"])
        self.log_text.grid(row=2, column=0, sticky="ew", pady=(8, 0))

        self.preview_canvas.bind("<Configure>", lambda _event: self.refresh_preview())
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda _event: self.destroy())
        self.render_stage()

    def _path_row(self, parent, row, label, var, command):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=3)
        holder = ttk.Frame(parent)
        holder.grid(row=row, column=1, sticky="ew", pady=3, padx=(6, 0))
        holder.columnconfigure(0, weight=1)
        ttk.Entry(holder, textvariable=var, width=32).grid(row=0, column=0, sticky="ew")
        ttk.Button(holder, text="浏览", command=command).grid(row=0, column=1, padx=(6, 0))

    def browse_video(self):
        path = filedialog.askopenfilename(title="选择待配准视频", filetypes=[("视频文件", "*.avi *.mp4 *.mov *.mkv"), ("所有文件", "*.*")])
        if path:
            self.video_var.set(path)

    def browse_atlas_json(self):
        path = filedialog.askopenfilename(title="选择 Atlas JSON", filetypes=[("Atlas JSON", "*.json"), ("所有文件", "*.*")])
        if path:
            self.atlas_json_var.set(path)

    def browse_outdir(self):
        path = filedialog.askdirectory(title="选择输出文件夹")
        if path:
            self.outdir_var.set(path)

    def show_help(self):
        TextDisplayDialog(self, "NeuroAlign 帮助", load_neuroalign_help_text())

    def stage_fields(self):
        if self.current_stage == "outer":
            return [
                ("brain_mask_percentile", "脑区蒙版百分位"),
                ("mask_min_area_frac", "蒙版最小面积比例"),
                ("mask_max_area_frac", "蒙版最大面积比例"),
                ("mask_max_center_fill_frac", "中心最大填充比例"),
                ("outer_resample_n", "外轮廓重采样点数"),
                ("outer_anchor_count", "外轮廓锚点数量"),
                ("outer_anchor_weight", "外轮廓权重"),
            ]
        if self.current_stage == "cluster":
            return [
                ("functional_unit_mm", "功能单元尺寸 (mm)"),
                ("resolution", "聚类分辨率"),
                ("compactness", "SLIC 紧凑度"),
                ("min_n_segments", "最少分割数"),
                ("max_n_segments", "最多分割数"),
                ("min_cluster_size_superpixels", "最小聚类大小"),
                ("sparsity_percentile", "稀疏度百分位"),
                ("symmetry_reward", "对称性奖励"),
                ("distance_decay_scale", "距离衰减尺度"),
                ("inner_max_pairs_per_hemi", "单侧最大内部配对"),
            ]
        return [
            ("midline_anchor_count", "中线锚点数量"),
            ("midline_anchor_weight", "中线权重"),
            ("max_ctrl_shift_px", "最大控制点位移 (px)"),
            ("tps_smooth", "TPS 平滑度"),
            ("min_inner_ctrl_for_tps", "最少内部控制点"),
            ("adaptive_search_dist_min", "最小搜索距离"),
            ("adaptive_search_dist_max", "最大搜索距离"),
            ("adaptive_search_quantile_min", "最小搜索分位"),
            ("adaptive_search_quantile_max", "最大搜索分位"),
            ("auto_rerun_max_attempts", "自动重试次数"),
        ]

    def render_stage(self):
        for child in self.param_frame.winfo_children():
            child.destroy()
        stage_name = {"outer": "第 1/3 步：外轮廓拟合", "cluster": "第 2/3 步：聚类预览", "final": "第 3/3 步：最终图谱预览"}[self.current_stage]
        self.stage_var.set(stage_name)
        for row, (key, label) in enumerate(self.stage_fields()):
            ttk.Label(self.param_frame, text=label).grid(row=row, column=0, sticky="w", pady=3)
            ttk.Entry(self.param_frame, textvariable=self.cfg_vars[key], width=14).grid(row=row, column=1, sticky="ew", padx=(8, 0), pady=3)
        self.back_button.configure(state="disabled" if self.current_stage == "outer" else "normal")
        self.next_button.configure(text="完成" if self.current_stage == "final" else "下一步")
        self.refresh_preview()

    def current_config(self):
        cfg = neuroalign_recommended_cfg()
        for key, var in self.cfg_vars.items():
            raw = var.get().strip()
            if raw == "":
                continue
            if key in {
                "outer_resample_n",
                "outer_anchor_count",
                "midline_anchor_count",
                "min_inner_ctrl_for_tps",
                "auto_rerun_max_attempts",
                "min_n_segments",
                "max_n_segments",
                "min_cluster_size_superpixels",
                "inner_max_pairs_per_hemi",
            }:
                cfg[key] = int(float(raw))
            else:
                cfg[key] = float(raw)
        return cfg

    def collect_values(self):
        video = Path(self.video_var.get().strip())
        atlas_json = Path(self.atlas_json_var.get().strip())
        outdir = Path(self.outdir_var.get().strip())
        if not video.exists():
            raise ValueError("待配准视频不存在。")
        if not atlas_json.exists():
            raise ValueError("Atlas JSON 不存在。")
        return {"video": str(video), "atlas_json": str(atlas_json), "outdir": str(outdir), "cfg": self.current_config()}

    def save_settings_snapshot(self):
        vals = self.collect_values()
        self.app.user_settings["neuroalign"] = vals
        save_user_settings(self.app.user_settings)

    def log(self, text):
        stamp = time.strftime("%H:%M:%S")
        self.log_text.insert("end", f"[{stamp}] {text}\n")
        self.log_text.see("end")

    def rebuild(self):
        if self.running:
            return
        try:
            vals = self.collect_values()
        except Exception as exc:
            messagebox.showerror("NeuroAlign 脑图谱配准", str(exc))
            return
        self.app.user_settings["neuroalign"] = vals
        save_user_settings(self.app.user_settings)
        stage = self.current_stage
        self.running = True
        self.rebuild_button.configure(state="disabled")
        stage_name = {"outer": "外轮廓", "cluster": "聚类", "final": "最终图谱"}[stage]
        self.preview_caption.set(f"正在运行 NeuroAlign {stage_name}阶段...")
        self.log(f"开始重新构建：{stage_name}阶段。")

        self.app.run_worker(
            f"NeuroAlign {stage_name}阶段",
            lambda: self.app.run_neuroalign_backend(vals, stage=stage),
            lambda result: self.rebuild_done(result, None),
            on_error=lambda exc: self.rebuild_done(None, exc),
            on_cancel=self.rebuild_cancelled,
        )

    def rebuild_cancelled(self):
        self.running = False
        self.rebuild_button.configure(state="normal")
        self.preview_caption.set("已取消重新构建，可调整参数后再次运行。")
        self.log("NeuroAlign 重新构建已取消。")

    def rebuild_done(self, result, exc):
        self.running = False
        self.rebuild_button.configure(state="normal")
        if exc:
            self.log(f"后台处理失败：{exc}")
            messagebox.showerror("NeuroAlign 脑图谱配准", self.app.worker_error_summary(str(exc)))
            self.preview_caption.set("重新构建失败，请查看日志。")
            return
        self.current_result = result
        self.last_run_log = str(result.get("log", "")).strip()
        outdir = Path(result["outdir"])
        result_stage = result.get("stage", self.current_stage)
        if result_stage == "outer":
            self.create_outer_preview(outdir)
        elif result_stage == "cluster":
            self.create_cluster_preview(outdir)
        self.log(f"重新构建完成：{result.get('outdir')}")
        if self.last_run_log:
            self.log(self.last_run_log[-1200:])
        self.refresh_preview()

    def preview_path(self):
        if not self.current_result:
            return None
        outdir = Path(self.current_result["outdir"])
        if self.current_stage == "outer":
            for name in ("outer_fit_preview.png", "outer_registration_overlay.png", "subject_outer_mask.png", "midline_profile_overlay.png"):
                path = outdir / name
                if path.exists():
                    return path
        if self.current_stage == "cluster":
            path = outdir / "cluster_on_affine_preview.png"
            if not path.exists():
                self.create_cluster_preview(outdir)
            if path.exists():
                return path
            if self.current_result.get("stage") == "outer":
                for name in ("outer_fit_preview.png", "outer_registration_overlay.png", "subject_outer_mask.png"):
                    fallback = outdir / name
                    if fallback.exists():
                        return fallback
            return None
        final_path = outdir / "final_warp_overlay.png"
        if final_path.exists():
            return final_path
        cluster_path = outdir / "cluster_on_affine_preview.png"
        if not cluster_path.exists():
            self.create_cluster_preview(outdir)
        if cluster_path.exists():
            return cluster_path
        for name in ("outer_fit_preview.png", "outer_registration_overlay.png", "subject_outer_mask.png"):
            fallback = outdir / name
            if fallback.exists():
                return fallback
        return None

    def preview_mean_image(self, shape_hw):
        img = self.app.state.display_image if self.app.state.display_image is not None else self.app.state.baseline_image
        if img is None and self.app.state.movie is not None:
            img = np.mean(self.app.state.movie, axis=0)
        if img is None:
            return None
        img = np.asarray(img, dtype=np.float32)
        if img.ndim == 3:
            img = np.mean(img, axis=2)
        if tuple(img.shape[:2]) != tuple(shape_hw):
            img = core.cv2.resize(img, (int(shape_hw[1]), int(shape_hw[0])), interpolation=core.cv2.INTER_AREA)
        return img

    def create_outer_preview(self, outdir: Path):
        mask_path = outdir / "subject_mask.npy"
        affine_json_path = outdir / "affine_atlas_regions.json"
        if not mask_path.exists() or not affine_json_path.exists():
            return
        subject_mask = np.load(mask_path).astype(np.uint8)
        with open(affine_json_path, "r", encoding="utf-8") as f:
            atlas = json.load(f)
        mean_img = self.preview_mean_image(subject_mask.shape)
        fig = Figure(figsize=(8, 8), dpi=160)
        ax = fig.add_subplot(111)
        ax.set_facecolor("#020617")
        ax.set_axis_off()
        if mean_img is not None:
            vmin, vmax = np.percentile(mean_img, [2, 98])
            ax.imshow(mean_img, cmap="gray", vmin=vmin, vmax=vmax, alpha=0.30, interpolation="bilinear")
        contours, _ = core.cv2.findContours(subject_mask, core.cv2.RETR_EXTERNAL, core.cv2.CHAIN_APPROX_NONE)
        for contour in contours:
            pts = contour[:, 0, :]
            ax.plot(pts[:, 0], pts[:, 1], color="#38bdf8", linewidth=1.0)
        outer = np.asarray(atlas.get("brain_outer_polygon", []), dtype=np.float32)
        if outer.ndim == 2 and len(outer) >= 3:
            ax.plot(np.r_[outer[:, 0], outer[0, 0]], np.r_[outer[:, 1], outer[0, 1]], color="#fb7185", linewidth=1.4)
        midline = np.asarray(atlas.get("midline_polyline", []), dtype=np.float32)
        if midline.ndim == 2 and len(midline) >= 2:
            ax.plot(midline[:, 0], midline[:, 1], color="#a3e635", linewidth=1.2)
        ax.set_xlim(-0.5, subject_mask.shape[1] - 0.5)
        ax.set_ylim(subject_mask.shape[0] - 0.5, -0.5)
        fig.tight_layout(pad=0)
        fig.savefig(outdir / "outer_fit_preview.png", bbox_inches="tight", pad_inches=0)
        fig.clear()

    def create_cluster_preview(self, outdir: Path):
        label_map_path = outdir / "leiden_label_map.npy"
        affine_path = outdir / "affine_atlas_label_map.npy"
        if not label_map_path.exists():
            return
        label_map = np.load(label_map_path)
        affine = np.load(affine_path) if affine_path.exists() else None
        fig = Figure(figsize=(8, 8), dpi=160)
        ax = fig.add_subplot(111)
        ax.set_axis_off()
        ax.imshow(np.ma.masked_where(label_map == 0, label_map), cmap="tab20b", interpolation="nearest")
        if affine is not None:
            from skimage.segmentation import find_boundaries
            boundary = find_boundaries(affine, mode="outer") & (affine > 0)
            ax.contour(boundary.astype(np.uint8), levels=[0.5], colors="white", linewidths=0.35)
        fig.tight_layout(pad=0)
        fig.savefig(outdir / "cluster_on_affine_preview.png", bbox_inches="tight", pad_inches=0)
        fig.clear()

    def raw_settings_snapshot(self):
        self.app.user_settings["neuroalign"] = {
            "video": self.video_var.get().strip(),
            "atlas_json": self.atlas_json_var.get().strip(),
            "outdir": self.outdir_var.get().strip(),
            "cfg": {key: var.get().strip() for key, var in self.cfg_vars.items()},
        }
        save_user_settings(self.app.user_settings)

    def destroy(self):
        try:
            self.raw_settings_snapshot()
        except Exception:
            pass
        super().destroy()

    def refresh_preview(self):
        self.preview_canvas.delete("all")
        path = self.preview_path()
        if path is None:
            self.preview_canvas.create_text(20, 20, anchor="nw", text="点击“重新构建”生成此预览。", fill=THEME["text"], font=("Segoe UI", 12))
            if self.current_stage == "cluster":
                self.preview_caption.set("尚未生成第 2 步预览，请点击“重新构建”生成聚类结果。")
            elif self.current_stage == "final":
                self.preview_caption.set("尚未生成第 3 步预览，请点击“重新构建”生成最终图谱。")
            return
        if not Path(path).exists():
            self.preview_canvas.create_text(20, 20, anchor="nw", text=f"未找到预览文件：\n{path}", fill=THEME["text"], font=("Segoe UI", 12))
            return
        cw = max(1, self.preview_canvas.winfo_width())
        ch = max(1, self.preview_canvas.winfo_height())
        img = Image.open(path).convert("RGB")
        scale = min(cw / img.width, ch / img.height, 1.0)
        size = (max(1, int(img.width * scale)), max(1, int(img.height * scale)))
        img = img.resize(size, Image.Resampling.LANCZOS)
        self.preview_image_ref = ImageTk.PhotoImage(img)
        self.preview_canvas.create_image(cw // 2, ch // 2, image=self.preview_image_ref, anchor="center")
        captions = {
            "outer": "外轮廓预览：仿射图谱轮廓叠加在均值图像上。",
            "cluster": "聚类预览：Leiden 聚类叠加仿射图谱边界，不显示均值图像。",
            "final": "最终图谱预览：变形后的图谱叠加在目标图像上。",
        }
        if self.current_stage == "cluster" and self.current_result and self.current_result.get("stage") == "outer" and path.name.startswith("outer_"):
            captions["cluster"] = "当前显示第 1 步外轮廓结果；重新构建后显示聚类预览。"
        if self.current_stage == "final" and path.name == "cluster_on_affine_preview.png":
            captions["final"] = "当前显示第 2 步聚类结果；重新构建后显示最终图谱。"
        elif self.current_stage == "final" and path.name.startswith("outer_"):
            captions["final"] = "当前显示前一阶段结果；重新构建后显示最终图谱。"
        self.preview_caption.set(captions[self.current_stage])

    def prev_stage(self):
        if self.current_stage == "final":
            self.current_stage = "cluster"
        elif self.current_stage == "cluster":
            self.current_stage = "outer"
        else:
            return
        self.render_stage()

    def next_stage(self):
        if self.current_stage == "outer":
            self.current_stage = "cluster"
        elif self.current_stage == "cluster":
            self.current_stage = "final"
        else:
            self.accept()
            return
        self.render_stage()

    def accept(self):
        if not self.current_result or not self.current_result.get("warped_json"):
            messagebox.showwarning("NeuroAlign 脑图谱配准", "请先运行最终步骤，再使用配准结果。")
            return
        self.values = self.current_result
        self.destroy()


class BuiltInAutoROIDialog(tk.Toplevel):
    def __init__(self, parent, app, title, default_min_area=20, default_max_area=4000):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=THEME["bg"])
        self.resizable(False, False)
        self.app = app
        self.values = None
        self._default_min_area = max(3, int(default_min_area))
        self._default_max_area = max(self._default_min_area + 1, int(default_max_area))
        self.min_area_var = tk.StringVar(value=str(self._default_min_area))
        self.max_area_var = tk.StringVar(value=str(self._default_max_area))
        self.status_var = tk.StringVar(value="")

        body = ttk.Frame(self, padding=12)
        body.grid(row=0, column=0, sticky="nsew")
        body.columnconfigure(1, weight=1)

        ttk.Label(body, text="最小面积 (px^2)").grid(row=0, column=0, sticky="w", pady=4)
        min_entry = ttk.Entry(body, textvariable=self.min_area_var, width=18)
        min_entry.grid(row=0, column=1, sticky="ew", pady=4, padx=(8, 0))

        ttk.Label(body, text="最大面积 (px^2)").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Entry(body, textvariable=self.max_area_var, width=18).grid(row=1, column=1, sticky="ew", pady=4, padx=(8, 0))

        sample_row = ttk.Frame(body)
        sample_row.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(8, 2))
        sample_row.columnconfigure(0, weight=1)
        ttk.Button(sample_row, text="使用最后 2 个 ROI", command=self.use_current_rois).grid(row=0, column=0, sticky="ew")
        ttk.Button(sample_row, text="恢复默认", command=self.reset_defaults).grid(row=0, column=1, sticky="ew", padx=(8, 0))

        ttk.Label(body, textvariable=self.status_var, style="Muted.TLabel", wraplength=300).grid(
            row=3, column=0, columnspan=2, sticky="ew", pady=(4, 0)
        )

        buttons = ttk.Frame(body)
        buttons.grid(row=4, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="取消", command=self.destroy).grid(row=0, column=0, padx=(0, 8))
        ttk.Button(buttons, text="应用", command=self._apply).grid(row=0, column=1)

        self.transient(parent)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda _event: self.destroy())
        self.bind("<Return>", lambda _event: self._apply())
        self.after(0, min_entry.focus_set)
        self.wait_window(self)

    def reset_defaults(self):
        self.min_area_var.set(str(self._default_min_area))
        self.max_area_var.set(str(self._default_max_area))
        self.status_var.set("已恢复基于种子点估算的默认值。")

    def use_current_rois(self):
        masks = list(getattr(self.app.state, "roi_masks", []))
        if len(masks) < 2:
            messagebox.showwarning("内置自动 ROI", "请先绘制至少两个示例 ROI。")
            return
        areas = [int(np.count_nonzero(np.asarray(mask, dtype=bool))) for mask in masks[-2:]]
        areas = [area for area in areas if area > 0]
        if len(areas) < 2:
            messagebox.showwarning("内置自动 ROI", "最后两个 ROI 的面积必须大于 0。")
            return
        sample_min = max(3, int(round(min(areas) * 0.9)))
        sample_max = max(sample_min + 1, int(round(max(areas) * 1.1)))
        self.min_area_var.set(str(sample_min))
        self.max_area_var.set(str(sample_max))
        self.status_var.set(f"已根据最后两个 ROI 填入：{areas[0]} 和 {areas[1]} px^2。")
        self.app.log(f"内置自动 ROI 已根据最后两个 ROI 填入面积范围：{areas[0]}、{areas[1]} px^2 -> {sample_min}-{sample_max} px^2。")

    def _apply(self):
        try:
            min_area = max(3, int(float(self.min_area_var.get())))
            max_area = max(min_area + 1, int(float(self.max_area_var.get())))
        except Exception:
            messagebox.showerror("内置自动 ROI", "请输入有效的数字面积范围。")
            return
        self.values = {"min_area": min_area, "max_area": max_area}
        self.destroy()


class NeuroSeg3Dialog(tk.Toplevel):
    def __init__(self, parent, title, weights, default_weight="", default_conf=0.002, mask_threshold=0.5, fallback_default=True):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=THEME["bg"])
        self.resizable(False, False)
        self.values = None
        self.conf_var = tk.StringVar(value=f"{float(default_conf):.4f}".rstrip("0").rstrip("."))
        self.weights_var = tk.StringVar(value=default_weight)
        self.fallback_var = tk.BooleanVar(value=bool(fallback_default))
        self._mask_threshold = float(mask_threshold)

        body = ttk.Frame(self, padding=12)
        body.grid(row=0, column=0, sticky="nsew")
        body.columnconfigure(1, weight=1)

        ttk.Label(body, text="检测置信度").grid(row=0, column=0, sticky="w", pady=4)
        conf_row = ttk.Frame(body)
        conf_row.grid(row=0, column=1, sticky="ew", pady=4)
        conf_row.columnconfigure(0, weight=1)
        self.conf_entry = ttk.Entry(conf_row, textvariable=self.conf_var, width=14)
        self.conf_entry.grid(row=0, column=0, sticky="ew")
        ttk.Label(conf_row, text="例如 0.002", style="Muted.TLabel").grid(row=0, column=1, padx=(8, 0))

        ttk.Label(body, text="蒙版像素阈值").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Label(body, text=f"固定为 {self._mask_threshold:.2f}", style="Muted.TLabel").grid(row=1, column=1, sticky="w", pady=4)

        ttk.Label(body, text="模型权重 (.pt)").grid(row=2, column=0, sticky="w", pady=4)
        weight_row = ttk.Frame(body)
        weight_row.grid(row=2, column=1, sticky="ew", pady=4)
        weight_row.columnconfigure(0, weight=1)
        if weights:
            combo = ttk.Combobox(weight_row, textvariable=self.weights_var, values=weights)
            combo.grid(row=0, column=0, sticky="ew")
            combo.bind("<<ComboboxSelected>>", self._sync_weight_var)
            self.weights_combo = combo
        else:
            entry = ttk.Entry(weight_row, textvariable=self.weights_var)
            entry.grid(row=0, column=0, sticky="ew")
            self.weights_entry = entry
        ttk.Button(weight_row, text="浏览", command=self.browse_weights).grid(row=0, column=1, padx=(8, 0))

        ttk.Checkbutton(
            body,
            text="未检测到蒙版时使用内置方法",
            variable=self.fallback_var,
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(8, 4))

        buttons = ttk.Frame(body)
        buttons.grid(row=4, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="取消", command=self.destroy).grid(row=0, column=0, padx=(0, 8))
        ttk.Button(buttons, text="应用", command=self._apply).grid(row=0, column=1)

        self.transient(parent)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda _event: self.destroy())
        self.bind("<Return>", lambda _event: self._apply())
        self.after(0, self._focus_default)
        self.wait_window(self)

    def _focus_default(self):
        self.conf_entry.focus_set()
        self.conf_entry.selection_range(0, "end")

    def _sync_weight_var(self, _event=None):
        self.weights_var.set(self.weights_var.get().strip())

    def browse_weights(self):
        initialdir = None
        current = self.weights_var.get().strip()
        if current:
            current_path = Path(current).expanduser()
            if current_path.parent.exists():
                initialdir = str(current_path.parent)
        if initialdir is None:
            weights_dir = core.NEUROSEG3_DIR / "weights"
            if weights_dir.exists():
                initialdir = str(weights_dir)
        options = {
            "parent": self,
            "title": "选择 NeuroSeg3 模型权重",
            "filetypes": [("PyTorch 权重", "*.pt"), ("所有文件", "*.*")],
        }
        if initialdir:
            options["initialdir"] = initialdir
        path = filedialog.askopenfilename(**options)
        if path:
            self.weights_var.set(path)

    def _apply(self):
        try:
            conf = float(self.conf_var.get())
        except Exception:
            messagebox.showerror("NeuroSeg3 自动 ROI 分割", "检测置信度必须是数字。")
            return
        if not (0.0 <= conf <= 1.0):
            messagebox.showerror("NeuroSeg3 自动 ROI 分割", "检测置信度必须位于 0 到 1 之间。")
            return
        self.values = {
            "conf": round(conf, 6),
            "weights": self.weights_var.get(),
            "fallback": bool(self.fallback_var.get()),
            "mask_threshold": self._mask_threshold,
        }
        self.destroy()


class HeatmapVideoDialog(tk.Toplevel):
    def __init__(self, app, dff):
        super().__init__(app.root)
        self.app = app
        self.title("生成热图 AVI")
        self.geometry("920x680")
        self.configure(bg=THEME["bg"])
        self.task = None
        self.alpha = tk.StringVar(value="0.55")
        self.sigma = tk.StringVar(value="1.2")
        self.low = tk.StringVar(value="1")
        self.high = tk.StringVar(value="99")
        self.max_display = tk.StringVar(value="auto")
        self.roi_only = tk.BooleanVar(value=True)
        self.show_colorbar = tk.BooleanVar(value=True)
        self.heatmap_only = tk.BooleanVar(value=False)
        self.frame = tk.IntVar(value=app.current_frame.get())
        self.progress = tk.DoubleVar(value=0)
        self.status = tk.StringVar(value="就绪")
        self.dff = np.asarray(dff, dtype=np.float32)
        self.mask = None
        self._after_id = None
        self._build_ui()
        self.update_preview()

    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        fig = Figure(figsize=(7, 5), dpi=100)
        fig.patch.set_facecolor(THEME["bg"])
        fig.subplots_adjust(left=0, right=1, top=1, bottom=0)
        self.fig = fig
        self.ax = fig.add_subplot(111)
        self.ax.set_facecolor("#020617")
        self.ax.set_axis_off()
        self.canvas = FigureCanvasTkAgg(fig, master=self)
        self.canvas.get_tk_widget().configure(bg=THEME["bg"], highlightthickness=1, highlightbackground=THEME["border"])
        self.canvas.get_tk_widget().grid(row=0, column=0, sticky="nsew", padx=8, pady=8)

        panel = ttk.Frame(self, padding=8)
        panel.grid(row=0, column=1, sticky="ns")
        panel.columnconfigure(1, weight=1)
        rows = [
            ("叠加透明度", self.alpha),
            ("平滑 sigma", self.sigma),
            ("低百分位", self.low),
            ("高百分位", self.high),
            ("最大显示强度", self.max_display),
        ]
        for r, (label, var) in enumerate(rows):
            ttk.Label(panel, text=label).grid(row=r, column=0, sticky="w", pady=3)
            entry = ttk.Entry(panel, textvariable=var, width=12)
            entry.grid(row=r, column=1, sticky="ew", pady=3, padx=(6, 0))
            entry.bind("<KeyRelease>", self.schedule_preview)
        ttk.Checkbutton(panel, text="显示色条", variable=self.show_colorbar, command=self.update_preview).grid(row=5, column=0, columnspan=2, sticky="w", pady=(6, 2))
        ttk.Checkbutton(panel, text="仅显示热图", variable=self.heatmap_only, command=self.update_preview).grid(row=6, column=0, columnspan=2, sticky="w", pady=2)
        ttk.Checkbutton(panel, text="仅显示 ROI", variable=self.roi_only, command=self.update_preview).grid(row=7, column=0, columnspan=2, sticky="w", pady=2)
        ttk.Label(panel, text="预览帧").grid(row=8, column=0, columnspan=2, sticky="w", pady=(10, 2))
        self.frame_scale = ttk.Scale(panel, from_=0, to=self.app.state.movie.shape[0] - 1, orient="horizontal", command=self.on_frame_change)
        self.frame_scale.set(self.frame.get())
        self.frame_scale.grid(row=9, column=0, columnspan=2, sticky="ew")
        self.frame_label = ttk.Label(panel, text="")
        self.frame_label.grid(row=10, column=0, columnspan=2, sticky="w")
        ttk.Button(panel, text="刷新预览", command=self.update_preview).grid(row=11, column=0, columnspan=2, sticky="ew", pady=(12, 3))
        ttk.Button(panel, text="保存 AVI", command=self.start_save).grid(row=12, column=0, columnspan=2, sticky="ew", pady=3)
        ttk.Button(panel, text="取消生成", command=self.cancel_generation).grid(row=13, column=0, columnspan=2, sticky="ew", pady=3)
        ttk.Progressbar(panel, variable=self.progress, maximum=100).grid(row=14, column=0, columnspan=2, sticky="ew", pady=(12, 3))
        ttk.Label(panel, textvariable=self.status, wraplength=210).grid(row=15, column=0, columnspan=2, sticky="ew")

    def schedule_preview(self, event=None):
        if self._after_id is not None:
            self.after_cancel(self._after_id)
        self._after_id = self.after(250, self.update_preview)

    def params(self):
        low = float(self.low.get())
        high = float(self.high.get())
        if high <= low:
            high = low + 1
        max_display = core.parse_optional_float(self.max_display.get())
        return float(self.alpha.get()), float(self.sigma.get()), low, high, max_display

    def current_mask(self):
        return self.app.heatmap_mask(use_roi=self.roi_only.get())

    def on_frame_change(self, value):
        frame = int(round(float(value)))
        self.frame.set(frame)
        self.app.current_frame.set(frame)
        self.app.show_frame(frame)
        self.update_preview()

    def update_preview(self):
        self._after_id = None
        try:
            frame = min(max(0, self.frame.get()), self.app.state.movie.shape[0] - 1)
            self.frame_label.configure(text=f"帧 {frame + 1}/{self.app.state.movie.shape[0]}")
            alpha, sigma, low, high, max_display = self.params()
            mask = self.current_mask()
            vmin, vmax = core.heatmap_limits(self.dff, low, high, max_display=max_display)
            preview = core.render_heatmap_frame_rgb(
                self.dff[frame],
                self.app.state.movie[frame],
                mask,
                vmin,
                vmax,
                alpha,
                sigma,
                show_colorbar=self.show_colorbar.get(),
                heatmap_only=self.heatmap_only.get(),
            )
            self.ax.clear()
            self.ax.set_axis_off()
            self.ax.set_facecolor("#020617")
            self.ax.imshow(preview, interpolation="nearest", origin="upper")
            self.ax.set_aspect("equal", adjustable="box")
            self.canvas.draw_idle()
            self.status.set("预览已更新")
        except Exception as exc:
            self.status.set(f"预览失败：{exc}")

    def start_save(self):
        if self.task is not None and self.task.state in {TaskState.QUEUED, TaskState.RUNNING, TaskState.CANCELLING}:
            return
        path = filedialog.asksaveasfilename(defaultextension=".avi", filetypes=[("AVI 视频", "*.avi")])
        if not path:
            return
        try:
            alpha, sigma, low, high, max_display = self.params()
        except Exception as exc:
            messagebox.showerror("热图 AVI", f"热图参数无效：{exc}")
            return
        mask = self.current_mask()
        movie = self.app.state.movie
        dff = self.dff
        fs = float(self.app.state.fs)
        show_colorbar = bool(self.show_colorbar.get())
        heatmap_only = bool(self.heatmap_only.get())
        self.progress.set(0)
        self.status.set("已加入任务流，等待生成 AVI...")

        def progress(done, total):
            self.app.post_ui_callback(self.on_progress, done, total)

        def worker(cancel_event):
            completed = core.save_heatmap_video(
                path,
                dff,
                movie,
                mask,
                fs,
                alpha=alpha,
                sigma=sigma,
                low_percentile=low,
                high_percentile=high,
                max_display=max_display,
                show_colorbar=show_colorbar,
                heatmap_only=heatmap_only,
                cancel_event=cancel_event,
                progress_callback=progress,
            )
            if cancel_event.is_set():
                raise TaskCancelled()
            return path, completed

        self.task = self.app.enqueue_task(
            "生成热图 AVI",
            worker,
            lambda result: self.on_done(*result),
            on_cancel=self.on_cancelled,
        )

    def on_progress(self, done, total):
        self.progress.set(100 * done / max(1, total))
        self.status.set(f"正在生成 {done}/{total}")

    def on_done(self, path, completed):
        if completed:
            self.progress.set(100)
            self.status.set(f"已保存：{path}")
            self.app.log(f"热图 AVI 已保存：{path}")
        else:
            self.status.set("已取消生成")
            self.app.log("已取消生成热图 AVI。")

    def cancel_generation(self):
        if self.task is None:
            return
        self.task.cancel_event.set()
        if self.task is self.app.task_controller.current_task:
            self.app.cancel_current_task()
        self.status.set("正在取消热图 AVI 生成...")

    def on_cancelled(self):
        self.status.set("已取消生成")
        self.app.log("已取消生成热图 AVI。")


class NewLightApp:
    # Defaults so a worker can touch the step cache before the first dataset is loaded.
    step_cache_dir = None
    step_cache = None
    step_cache_current = None
    step_cache_selected = None
    step_cache_error = ""

    def __init__(self, root):
        self.root = root
        self.root.title("NewLight_Analysis")
        icon_path = Path(__file__).resolve().parent / "xhr.ico"
        if icon_path.exists():
            try:
                self.root.iconbitmap(str(icon_path))
            except tk.TclError:
                pass
        self.root.geometry("1440x920")
        self.root.after_idle(self._maximize_main_window)
        self.state = core.AnalysisState()
        self.session_temp_dir = Path(tempfile.mkdtemp(prefix="newlight_session_"))
        self._session_temp_cleaned = False
        atexit.register(self.cleanup_session_temp)
        self.mode = tk.StringVar(value="inspect")
        self.projection_mode = tk.StringVar(value="mean")
        self.status = tk.StringVar(value="就绪")
        self.task_controller = TaskController()
        self.workflow_runs = {}
        self.ui_callback_queue = queue.Queue()
        self._task_flow_signature = None
        self.current_polygon = []
        self.freehand_drawing = False
        self.circle_start = None
        self.roi_view_refresh_pending = False
        self.inspect_pan_start = None
        self.last_cursor_image_xy = None
        self.preview_overlay = None
        self.current_frame = tk.IntVar(value=0)
        self.frame_label_var = tk.StringVar(value="帧 1/1")
        self.fs_var = tk.StringVar(value="10")
        self.stim_fs_var = tk.StringVar(value="2000")
        self.invalid_start_frames_var = tk.StringVar(value="0")
        self.invalid_end_frames_var = tk.StringVar(value="0")
        self.baseline_start_var = tk.StringVar(value="0")
        self.baseline_duration_var = tk.StringVar(value="0")
        self.trigger_threshold_var = tk.StringVar(value="0")
        self.trigger_start_var = tk.StringVar(value="0")
        self.trigger_interval_var = tk.StringVar(value="0")
        self.pre_trigger_var = tk.StringVar(value="0")
        self.post_trigger_var = tk.StringVar(value="0")
        self.trace_baseline_correct_var = tk.BooleanVar(value=True)
        self.trace_baseline_window_var = tk.StringVar(value="30")
        self.trace_smooth_window_var = tk.StringVar(value="1")
        self.trace_filter_mode_var = tk.StringVar(value="adaptive")
        self.trace_filter_low_var = tk.StringVar(value="0.1")
        self.trace_filter_high_var = tk.StringVar(value="5.0")
        self.trace_filter_band_var = tk.StringVar(value="自适应频带：尚未计算")
        self.acceleration_var = tk.StringVar(value="auto")
        self.deepcad_enabled_var = tk.BooleanVar(value=False)
        self.deepcad_weight_var = tk.StringVar(value="0.5")
        self.display_shadows_var = tk.StringVar(value="1")
        self.display_highlights_var = tk.StringVar(value="99")
        self.display_brightness_var = tk.StringVar(value="0")
        self.display_contrast_var = tk.StringVar(value="100")
        self.movie_import_depth_var = tk.StringVar(value="自动")
        self.deepcad_denoised_movie = None
        self.deepcad_denoised_channels = ()
        self.deepcad_cache_movie_id = None
        self.deepcad_cache_invalid_start_frames = None
        self.deepcad_projection_cache = {}
        self.deepcad_last_preview_weight = None
        self.deepcad_running = False
        self.deepcad_running_token = None
        self.deepcad_last_error = ""
        self.deepcad_request_token = 0
        self._display_limits_cache = {}
        self.display_source = ("projection", "mean")
        self._converted_frame_cache = (None, None, None)
        self._converted_projection_cache = {}
        self.step_cache_dir = None
        self.step_cache = None
        self.step_cache_current = None
        self.step_cache_selected = None
        self.step_cache_error = ""
        self.channel_color_buttons = []
        self.channel_palette_popup = None
        self.parameter_panel = None
        self.parameter_scroll_canvas = None
        self.parameter_scrollbar = None
        self.parameter_scroll_window = None
        self.parameter_content = None
        self.task_flow_panel = None
        self.parameter_entries = {}
        self.parameter_vars = {}
        self.parameter_defaults = {}
        self.parameter_choice_values = {}
        self.parameter_choice_displays = {}
        self.parameter_apply_command = None
        self.parameter_cancel_command = None
        self.active_parameter_panel_id = None
        self.auto_crop_bounds = None
        self.auto_crop_drag_mode = None
        self.auto_crop_drag_start = None
        self.auto_crop_drag_origin_bounds = None
        self.auto_crop_confirmation_pending = False
        self.auto_crop_confirmation_token = 0
        self.auto_crop_fit_token = 0
        self.roi_table_images = []
        self.highlighted_roi_index = None
        self._view_limits = None
        self._view_is_fit = True
        self._view_lock = False
        self._setting_frame_scale = False
        self.user_settings = load_user_settings()
        self.last_roi_backend_result = None
        self.roi_candidate_banks = {"fast": None, "caiman": None}
        self.movie_generation = 0
        self.last_atlas_reference_json = ""
        self.last_neuroalign_output_dir = ""
        self.window_background = None
        # main() sets this: only the GUI entry point may end the process it owns.
        self.exits_process_on_close = False
        self._build_ui()
        self.redraw(preserve_view=False)
        self._poll_worker()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(600, self.check_cuda_status_quick)

    def _build_ui(self):
        self.window_background = ui_background.WindowBackground(self.root, APP_DIR / "background.png")
        self.root.configure(bg=THEME["bg"])
        self.root.columnconfigure(1, weight=1)
        self.root.rowconfigure(0, weight=1)

        side = ui_background.BackgroundPane(
            self.root,
            APP_DIR / "background.png",
            fallback_bg=THEME["panel"],
            overlay_color=THEME["panel"],
            overlay_alpha=0.45,
        )
        side.grid(row=0, column=0, sticky="ns")
        side.configure(width=SIDEBAR_WIDTH)
        side.grid_propagate(False)
        side.columnconfigure(0, weight=1)

        StarfieldCanvas(side).grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 12))

        tabs = ttk.Notebook(side)
        tabs.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        flow_tab = ttk.Frame(tabs, padding=4)
        pre_tab = ttk.Frame(tabs, padding=4)
        roi_tab = ttk.Frame(tabs, padding=4)
        analysis_tab = ttk.Frame(tabs, padding=4)
        tabs.add(flow_tab, text="数据")
        tabs.add(pre_tab, text="预处理")
        tabs.add(roi_tab, text="ROI")
        tabs.add(analysis_tab, text="分析")
        for tab in (flow_tab, pre_tab, roi_tab, analysis_tab):
            tab.columnconfigure(0, weight=1)

        file_box = ttk.LabelFrame(flow_tab, text="数据", padding=8)
        file_box.grid(row=0, column=0, sticky="ew", pady=6)
        file_box.columnconfigure(1, weight=1)
        ttk.Button(file_box, text="打开数据", style="Sidebar.TButton", command=self.open_movie).grid(row=0, column=0, columnspan=2, sticky="ew", pady=2)
        ttk.Button(file_box, text="添加通道", style="Sidebar.TButton", command=self.add_channel_data).grid(row=1, column=0, columnspan=2, sticky="ew", pady=2)
        ttk.Label(file_box, text="导入位深").grid(row=2, column=0, sticky="w", pady=2)
        ttk.Combobox(
            file_box,
            textvariable=self.movie_import_depth_var,
            values=("自动", "16-bit", "8-bit"),
            state="readonly",
            width=8,
        ).grid(row=2, column=1, sticky="ew", pady=2, padx=(6, 0))
        ttk.Button(file_box, text="打开刺激数据", style="Sidebar.TButton", command=self.open_stimulus).grid(row=3, column=0, columnspan=2, sticky="ew", pady=2)
        ttk.Button(file_box, text="保存当前视频", style="Sidebar.TButton", command=self.save_current_movie).grid(row=4, column=0, columnspan=2, sticky="ew", pady=2)

        view_box = ttk.LabelFrame(flow_tab, text="视图", padding=8)
        view_box.grid(row=1, column=0, sticky="ew", pady=6)
        view_box.columnconfigure(1, weight=1)
        for i, (text, value) in enumerate([("均值", "mean"), ("最大值", "max"), ("标准差", "std"), ("25% 分位", "p25")]):
            ttk.Radiobutton(view_box, text=text, variable=self.projection_mode, value=value, command=self.refresh_projection).grid(row=i // 2, column=i % 2, sticky="w")
        ttk.Checkbutton(view_box, text=MODEL_NAMES["deepcad_rt"], variable=self.deepcad_enabled_var, command=self.on_deepcad_toggle).grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))
        weight_box = ttk.Frame(view_box)
        weight_box.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        weight_box.columnconfigure(1, weight=1)
        ttk.Label(weight_box, text="混合权重").grid(row=0, column=0, sticky="w", padx=(0, 4))
        weight_entry = ttk.Entry(weight_box, textvariable=self.deepcad_weight_var, width=6)
        weight_entry.grid(row=0, column=1, sticky="ew")
        weight_entry.bind("<KeyRelease>", lambda _event: self.on_deepcad_weight_edited())
        weight_entry.bind("<Return>", lambda _event: self.on_deepcad_weight_changed())
        weight_entry.bind("<FocusOut>", lambda _event: self.on_deepcad_weight_changed())
        ttk.Label(view_box, text="通道伪彩").grid(row=4, column=0, sticky="w", pady=(8, 0))
        channel_row = ttk.Frame(view_box)
        channel_row.grid(row=4, column=1, sticky="w", pady=(8, 0))
        self.channel_color_buttons = []
        for idx in range(MAX_CHANNELS):
            btn = tk.Button(
                channel_row,
                text=str(idx + 1),
                width=2,
                height=1,
                relief="solid",
                bd=1,
                command=lambda i=idx: self.choose_channel_color(i),
            )
            btn.grid(row=0, column=idx, padx=2)
            self.channel_color_buttons.append(btn)
        self.update_channel_color_buttons()

        protocol_box = ttk.LabelFrame(flow_tab, text="实验协议", padding=8)
        protocol_box.grid(row=2, column=0, sticky="ew", pady=6)
        protocol_box.columnconfigure(1, weight=1)
        protocol_rows = [
            ("视频帧率 (Hz)", self.fs_var),
            ("刺激采样率 (Hz)", self.stim_fs_var),
            ("无效起始帧数", self.invalid_start_frames_var),
            ("无效尾帧数", self.invalid_end_frames_var),
            ("基线起始帧", self.baseline_start_var),
            ("基线持续帧数", self.baseline_duration_var),
            ("触发阈值", self.trigger_threshold_var),
            ("触发起始 (s)", self.trigger_start_var),
            ("触发间隔 (s)", self.trigger_interval_var),
            ("刺激前 (s)", self.pre_trigger_var),
            ("刺激后 (s)", self.post_trigger_var),
        ]
        for r, (label, var) in enumerate(protocol_rows):
            ttk.Label(protocol_box, text=label).grid(row=r, column=0, sticky="w", pady=1)
            ttk.Entry(protocol_box, textvariable=var, width=10).grid(row=r, column=1, sticky="ew", pady=1, padx=(6, 0))
        ttk.Button(protocol_box, text="应用协议", style="Sidebar.TButton", command=self.apply_protocol).grid(row=len(protocol_rows), column=0, columnspan=2, sticky="ew", pady=(6, 2))
        ttk.Button(protocol_box, text="检测刺激触发", style="Sidebar.TButton", command=self.detect_triggers).grid(row=len(protocol_rows) + 1, column=0, columnspan=2, sticky="ew", pady=2)

        pre_box = ttk.LabelFrame(pre_tab, text="预处理", padding=8)
        pre_box.grid(row=0, column=0, sticky="ew", pady=6)
        accel_box = ttk.LabelFrame(pre_tab, text="计算加速", padding=8)
        accel_box.grid(row=1, column=0, sticky="ew", pady=6)
        ttk.Radiobutton(accel_box, text="自动", variable=self.acceleration_var, value="auto").grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(accel_box, text="CPU", variable=self.acceleration_var, value="cpu").grid(row=0, column=1, sticky="w")
        ttk.Radiobutton(accel_box, text="GPU", variable=self.acceleration_var, value="gpu").grid(row=0, column=2, sticky="w")
        ttk.Button(accel_box, text="检查 CUDA", style="Sidebar.TButton", command=self.check_cuda_status).grid(row=1, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        ttk.Button(accel_box, text="安装 GPU 扩展", style="Sidebar.TButton", command=self.install_gpu_addon).grid(row=2, column=0, columnspan=3, sticky="ew", pady=(2, 0))
        for action_id, spec in PREPROCESS_PANEL_SPECS.items():
            row = len(pre_box.grid_slaves())
            ttk.Button(
                pre_box,
                text=spec["label"],
                style="Sidebar.TButton",
                command=lambda key=action_id: self.show_preprocess_parameters(key),
            ).grid(row=row, column=0, sticky="ew", pady=2)

        roi_box = ttk.LabelFrame(roi_tab, text="ROI 工具", padding=8)
        roi_box.grid(row=0, column=0, sticky="ew", pady=6)
        ttk.Button(roi_box, text=MODEL_NAMES["caiman_roi"], style="Sidebar.TButton", command=self.caiman_roi).grid(row=0, column=0, sticky="ew", pady=2)
        ttk.Button(roi_box, text=MODEL_NAMES["fast_roi"], style="Sidebar.TButton", command=self.fast_roi).grid(row=1, column=0, sticky="ew", pady=2)
        ttk.Button(roi_box, text=MODEL_NAMES["atlas_builder"], style="Sidebar.TButton", command=self.atlas_reference_builder).grid(row=2, column=0, sticky="ew", pady=2)
        ttk.Button(roi_box, text=MODEL_NAMES["neuroalign"], style="Sidebar.TButton", command=self.neuroalign).grid(row=3, column=0, sticky="ew", pady=2)
        ttk.Button(roi_box, text="图谱图像转 ROI", style="Sidebar.TButton", command=self.atlas_roi).grid(row=4, column=0, sticky="ew", pady=2)
        ttk.Button(roi_box, text="载入 ROI/图谱", style="Sidebar.TButton", command=self.load_roi).grid(row=5, column=0, sticky="ew", pady=2)
        ttk.Button(roi_box, text="保存 ROI (.npz)", style="Sidebar.TButton", command=self.save_roi).grid(row=6, column=0, sticky="ew", pady=2)
        ttk.Button(roi_box, text="清空 ROI", style="Sidebar.TButton", command=self.clear_rois).grid(row=7, column=0, sticky="ew", pady=2)

        analysis_box = ttk.LabelFrame(analysis_tab, text="分析", padding=8)
        analysis_box.grid(row=0, column=0, sticky="ew", pady=6)
        ttk.Button(analysis_box, text="提取 dF/F 曲线", style="Sidebar.TButton", command=self.extract_traces).grid(row=0, column=0, sticky="ew", pady=2)
        ttk.Button(analysis_box, text="峰值检测", style="Sidebar.TButton", command=self.peak_detection).grid(row=1, column=0, sticky="ew", pady=2)
        ttk.Button(analysis_box, text="ROI 相关性", style="Sidebar.TButton", command=self.roi_correlation).grid(row=2, column=0, sticky="ew", pady=2)
        ttk.Button(analysis_box, text="ROI 统计", style="Sidebar.TButton", command=self.show_roi_statistics).grid(row=3, column=0, sticky="ew", pady=2)
        ttk.Button(analysis_box, text="刺激事件对齐平均", style="Sidebar.TButton", command=self.stimulus_event_average).grid(row=4, column=0, sticky="ew", pady=2)
        ttk.Button(analysis_box, text="生成热图 AVI", style="Sidebar.TButton", command=self.generate_heatmap_avi).grid(row=5, column=0, sticky="ew", pady=2)
        trace_box = ttk.LabelFrame(analysis_tab, text="dF/F 选项", padding=8)
        trace_box.grid(row=1, column=0, sticky="ew", pady=6)
        trace_box.columnconfigure(1, weight=1)
        ttk.Checkbutton(trace_box, text="基线校正", variable=self.trace_baseline_correct_var).grid(row=0, column=0, columnspan=2, sticky="w", pady=2)
        ttk.Label(trace_box, text="基线窗口").grid(row=1, column=0, sticky="w", pady=2)
        ttk.Entry(trace_box, textvariable=self.trace_baseline_window_var, width=10).grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=2)
        ttk.Label(trace_box, text="移动平均窗口").grid(row=2, column=0, sticky="w", pady=2)
        ttk.Entry(trace_box, textvariable=self.trace_smooth_window_var, width=10).grid(row=2, column=1, sticky="ew", padx=(6, 0), pady=2)
        ttk.Label(trace_box, text="dF/F 滤波模式").grid(row=3, column=0, sticky="w", pady=2)
        filter_mode = ttk.Combobox(
            trace_box,
            textvariable=self.trace_filter_mode_var,
            values=("自适应 FFT 带通", "手动带通", "关闭"),
            state="readonly",
            width=16,
        )
        filter_mode.grid(row=3, column=1, sticky="ew", padx=(6, 0), pady=2)
        filter_mode.bind("<<ComboboxSelected>>", lambda _event: self._update_trace_filter_controls())
        ttk.Label(trace_box, text="带通下限 (Hz)").grid(row=4, column=0, sticky="w", pady=2)
        ttk.Entry(trace_box, textvariable=self.trace_filter_low_var, width=10).grid(row=4, column=1, sticky="ew", padx=(6, 0), pady=2)
        ttk.Label(trace_box, text="带通上限 (Hz)").grid(row=5, column=0, sticky="w", pady=2)
        ttk.Entry(trace_box, textvariable=self.trace_filter_high_var, width=10).grid(row=5, column=1, sticky="ew", padx=(6, 0), pady=2)
        ttk.Label(trace_box, textvariable=self.trace_filter_band_var, style="Muted.TLabel", wraplength=220).grid(row=6, column=0, columnspan=2, sticky="w", pady=(2, 4))
        ttk.Button(trace_box, text="生成 FFT 频谱热图", style="Sidebar.TButton", command=self.show_trace_spectrum).grid(row=7, column=0, columnspan=2, sticky="ew", pady=2)
        self._update_trace_filter_controls()

        export_box = ttk.LabelFrame(analysis_tab, text="导出", padding=8)
        export_box.grid(row=2, column=0, sticky="ew", pady=6)
        ttk.Button(export_box, text="导出曲线 CSV", style="Sidebar.TButton", command=self.export_traces_csv).grid(row=0, column=0, sticky="ew", pady=2)
        ttk.Button(export_box, text="导出曲线图 PNG", style="Sidebar.TButton", command=self.export_trace_plot_png).grid(row=1, column=0, sticky="ew", pady=2)
        ttk.Button(export_box, text="导出 ROI 统计", style="Sidebar.TButton", command=self.export_roi_statistics_table).grid(row=2, column=0, sticky="ew", pady=2)
        ttk.Button(export_box, text="导出相关性", style="Sidebar.TButton", command=self.export_correlation_outputs).grid(row=3, column=0, sticky="ew", pady=2)
        ttk.Button(export_box, text="导出 dF/F 热图", style="Sidebar.TButton", command=self.export_heatmap_png).grid(row=4, column=0, sticky="ew", pady=2)
        ttk.Button(export_box, text="导出 ROI 快照", style="Sidebar.TButton", command=self.export_roi_snapshot).grid(row=5, column=0, sticky="ew", pady=2)
        ttk.Button(export_box, text="导出摘要 JSON", style="Sidebar.TButton", command=self.export_summary_json).grid(row=6, column=0, sticky="ew", pady=2)

        main = ui_background.BackgroundPane(
            self.root,
            APP_DIR / "background.png",
            fallback_bg=THEME["bg"],
            overlay_color=THEME["bg"],
            overlay_alpha=0.32,
        )
        main.grid(row=0, column=1, sticky="nsew")
        main.columnconfigure(0, minsize=PARAM_PANEL_WIDTH)
        main.columnconfigure(1, weight=1)
        main.rowconfigure(0, weight=1)
        self.parameter_panel = ttk.LabelFrame(main, text="参数", padding=8)
        self.parameter_panel.grid(row=0, column=0, rowspan=5, sticky="nsew", padx=(0, 10), pady=(10, 10))
        self.parameter_panel.configure(width=PARAM_PANEL_WIDTH)
        self.parameter_panel.grid_propagate(False)
        self.parameter_panel.columnconfigure(0, weight=1)
        self.parameter_panel.rowconfigure(0, weight=1)
        parameter_scroll_area = ttk.Frame(self.parameter_panel)
        parameter_scroll_area.grid(row=0, column=0, sticky="nsew")
        parameter_scroll_area.columnconfigure(0, weight=1)
        parameter_scroll_area.rowconfigure(0, weight=1)
        self.parameter_scroll_canvas = tk.Canvas(
            parameter_scroll_area,
            bg=THEME["panel"],
            highlightthickness=0,
            bd=0,
        )
        self.parameter_scroll_canvas.grid(row=0, column=0, sticky="nsew")
        self.parameter_scrollbar = ttk.Scrollbar(
            parameter_scroll_area,
            orient="vertical",
            command=self.parameter_scroll_canvas.yview,
        )
        self.parameter_scrollbar.grid(row=0, column=1, sticky="ns", padx=(5, 0))
        self.parameter_scroll_canvas.configure(yscrollcommand=self.parameter_scrollbar.set)
        self.parameter_content = ttk.Frame(self.parameter_scroll_canvas)
        self.parameter_scroll_window = self.parameter_scroll_canvas.create_window(
            (0, 0),
            window=self.parameter_content,
            anchor="nw",
        )
        self.parameter_content.bind("<Configure>", self._on_parameter_content_configure)
        self.parameter_scroll_canvas.bind("<Configure>", self._on_parameter_scroll_canvas_configure)
        self.root.bind_all("<MouseWheel>", self._on_parameter_mousewheel, add="+")
        self.root.bind_all("<Button-4>", self._on_parameter_mousewheel, add="+")
        self.root.bind_all("<Button-5>", self._on_parameter_mousewheel, add="+")
        self.parameter_content.columnconfigure(0, weight=1)
        self._build_task_flow_panel()
        self.clear_parameter_panel()
        self.fig = Figure(figsize=(8, 6), dpi=100)
        self.fig.patch.set_facecolor("#020617")
        self.fig.subplots_adjust(left=0, right=1, top=1, bottom=0)
        self.ax = self.fig.add_subplot(111)
        self.ax.set_facecolor("#020617")
        self.ax.set_position([0, 0, 1, 1])
        self.ax.set_anchor("C")
        self.ax.set_axis_off()
        self.ax.callbacks.connect("xlim_changed", self._on_axes_limits_changed)
        self.ax.callbacks.connect("ylim_changed", self._on_axes_limits_changed)
        self.canvas = FigureCanvasTkAgg(self.fig, master=main)
        self.canvas.get_tk_widget().configure(bg="#020617", highlightthickness=1, highlightbackground=THEME["border"])
        self.canvas.get_tk_widget().grid(row=0, column=1, sticky="nsew", padx=(0, 10), pady=(10, 0))
        self.canvas.mpl_connect("resize_event", self.on_canvas_resize)
        self.nav_toolbar = ImageToolbar(self.canvas, main, pack_toolbar=False)
        self.nav_toolbar.configure(background=THEME["panel"])
        for child in self.nav_toolbar.winfo_children():
            try:
                child.configure(background=THEME["panel"])
            except tk.TclError:
                pass
        self.nav_toolbar.update()
        try:
            self.nav_toolbar._message_label.configure(background=THEME["panel"], foreground="#ffffff")
        except tk.TclError:
            pass
        self.nav_toolbar.grid(row=1, column=1, sticky="ew", padx=(0, 10))

        bottom = ttk.Frame(main, style="Toolbar.TFrame")
        bottom.grid(row=2, column=1, sticky="ew", padx=(0, 10), pady=(6, 0))
        bottom.columnconfigure(9, weight=1)
        ttk.Button(bottom, text="撤销", command=self.undo).grid(row=0, column=0, padx=3)
        ttk.Radiobutton(bottom, text="查看", variable=self.mode, value="inspect", command=self.on_mode_changed).grid(row=0, column=1, padx=3)
        ttk.Radiobutton(bottom, text="圆形 ROI", variable=self.mode, value="circle", command=self.on_mode_changed).grid(row=0, column=2, padx=3)
        ttk.Radiobutton(bottom, text="自由绘制 ROI", variable=self.mode, value="freehand", command=self.on_mode_changed).grid(row=0, column=3, padx=3)
        ttk.Radiobutton(bottom, text="点击删除 ROI", variable=self.mode, value="delete_roi", command=self.on_mode_changed).grid(row=0, column=4, padx=3)
        ttk.Button(bottom, text="取消绘制", command=self.cancel_freehand).grid(row=0, column=5, padx=3)
        ttk.Button(bottom, text="删除最后 ROI", command=self.delete_last_roi).grid(row=0, column=6, padx=3)
        ttk.Button(bottom, text="显示 ROI 列表", command=self.show_roi_list).grid(row=0, column=7, padx=3)
        ttk.Button(bottom, text="缓存步骤", command=self.show_step_cache_panel).grid(row=0, column=8, padx=3)
        ttk.Label(bottom, textvariable=self.status).grid(row=0, column=9, sticky="e")

        frame_bar = ttk.Frame(main, style="Toolbar.TFrame")
        frame_bar.grid(row=3, column=1, sticky="ew", padx=(0, 10), pady=(6, 0))
        frame_bar.columnconfigure(1, weight=1)
        ttk.Label(frame_bar, text="帧").grid(row=0, column=0, padx=(0, 6))
        self.frame_scale = ttk.Scale(frame_bar, from_=0, to=0, orient="horizontal", command=self.on_frame_slider)
        self.frame_scale.grid(row=0, column=1, sticky="ew")
        ttk.Label(frame_bar, textvariable=self.frame_label_var, width=14).grid(row=0, column=2, padx=(6, 0))

        log_box = ttk.LabelFrame(main, text="运行日志", padding=4)
        log_box.grid(row=4, column=1, sticky="ew", padx=(0, 10), pady=(8, 10))
        self.log_text = tk.Text(log_box, height=7, wrap="word")
        self.log_text.configure(bg=THEME["entry"], fg=THEME["text"], insertbackground=THEME["accent"], relief="flat", highlightthickness=1, highlightbackground=THEME["border"])
        self.log_text.pack(fill="both", expand=True)

        self.canvas.mpl_connect("button_press_event", self.on_press)
        self.canvas.mpl_connect("motion_notify_event", self.on_motion)
        self.canvas.mpl_connect("button_release_event", self.on_release)
        self.canvas.mpl_connect("scroll_event", self.on_scroll)

    def _maximize_main_window(self):
        """Maximize the visible main window after Tk finishes its first layout."""
        try:
            if self.root.state() == "withdrawn":
                return
            self.root.state("zoomed")
        except tk.TclError:
            try:
                self.root.attributes("-zoomed", True)
            except tk.TclError:
                pass

    def _build_task_flow_panel(self):
        self.task_flow_panel = ttk.LabelFrame(self.parameter_panel, text="当前数据任务流", padding=5)
        self.task_flow_panel.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        self.task_flow_panel.columnconfigure(0, weight=1)

        controls = ttk.Frame(self.task_flow_panel)
        controls.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        controls.columnconfigure(0, weight=1)
        self.task_flow_status_var = tk.StringVar(value="当前没有任务")
        ttk.Label(controls, textvariable=self.task_flow_status_var, style="Muted.TLabel").grid(row=0, column=0, sticky="w")
        self.cancel_task_button = ttk.Button(controls, text="取消当前任务", command=self.cancel_current_task)
        self.cancel_task_button.grid(row=0, column=1, sticky="e")

        body = tk.Frame(self.task_flow_panel, bg=THEME["panel"])
        body.grid(row=1, column=0, sticky="ew")
        body.columnconfigure(0, weight=1)
        self.task_flow_canvas = tk.Canvas(
            body,
            height=250,
            bg=THEME["panel"],
            highlightthickness=1,
            highlightbackground=THEME["border"],
            bd=0,
        )
        self.task_flow_canvas.grid(row=0, column=0, sticky="ew")
        self.task_flow_scrollbar = ttk.Scrollbar(body, orient="vertical", command=self.task_flow_canvas.yview)
        self.task_flow_scrollbar.grid(row=0, column=1, sticky="ns")
        self.task_flow_canvas.configure(yscrollcommand=self.task_flow_scrollbar.set)
        self.task_flow_inner = tk.Frame(self.task_flow_canvas, bg=THEME["panel"])
        self.task_flow_window = self.task_flow_canvas.create_window((0, 0), window=self.task_flow_inner, anchor="nw")
        self.task_flow_inner.bind("<Configure>", self._on_task_flow_inner_configure)
        self.task_flow_canvas.bind("<Configure>", self._on_task_flow_canvas_configure)

        workflow_actions = ttk.Frame(self.task_flow_panel)
        workflow_actions.grid(row=2, column=0, sticky="ew", pady=(6, 0))
        workflow_actions.columnconfigure(0, weight=1)
        workflow_actions.columnconfigure(1, weight=1)
        ttk.Button(
            workflow_actions,
            text="保存当前工作流",
            command=self.save_current_workflow,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 3))
        ttk.Button(
            workflow_actions,
            text="执行工作流",
            command=self.execute_workflow,
            style="Accent.TButton",
        ).grid(row=0, column=1, sticky="ew", padx=(3, 0))
        self.render_task_flow(force=True)

    def _on_task_flow_inner_configure(self, _event=None):
        if self.task_flow_canvas is not None:
            self.task_flow_canvas.configure(scrollregion=self.task_flow_canvas.bbox("all"))

    def _on_task_flow_canvas_configure(self, event):
        if self.task_flow_canvas is not None:
            self.task_flow_canvas.itemconfigure(self.task_flow_window, width=event.width)

    def _on_parameter_content_configure(self, _event=None):
        if self.parameter_scroll_canvas is not None:
            self.parameter_scroll_canvas.configure(scrollregion=self.parameter_scroll_canvas.bbox("all"))

    def _on_parameter_scroll_canvas_configure(self, event):
        if self.parameter_scroll_canvas is not None:
            self.parameter_scroll_canvas.itemconfigure(self.parameter_scroll_window, width=event.width)
            self._on_parameter_content_configure()

    def _reset_parameter_scroll_position(self):
        if self.parameter_scroll_canvas is None:
            return
        self.root.after_idle(lambda: self.parameter_scroll_canvas.yview_moveto(0.0))

    def _on_parameter_mousewheel(self, event):
        canvas = self.parameter_scroll_canvas
        if canvas is None or not canvas.winfo_exists():
            return None
        pointer_x = self.root.winfo_pointerx()
        pointer_y = self.root.winfo_pointery()
        left = canvas.winfo_rootx()
        top = canvas.winfo_rooty()
        if not (left <= pointer_x <= left + canvas.winfo_width() and top <= pointer_y <= top + canvas.winfo_height()):
            return None
        if getattr(event, "num", None) == 4:
            amount = -1
        elif getattr(event, "num", None) == 5:
            amount = 1
        else:
            delta = getattr(event, "delta", 0)
            if not delta:
                return None
            amount = -max(1, abs(delta) // 120) if delta > 0 else max(1, abs(delta) // 120)
        canvas.yview_scroll(amount, "units")
        return "break"

    def _task_flow_entry_style(self, task, is_last_completed):
        if task.state in {TaskState.RUNNING, TaskState.CANCELLING}:
            return "#ffffff", THEME["success"] if task.state == TaskState.RUNNING else THEME["warning"]
        if task.state == TaskState.QUEUED:
            return "#ffffff", THEME["border"]
        if task.state == TaskState.COMPLETED:
            return "#94a3b8", THEME["accent"] if is_last_completed else THEME["border"]
        if task.state == TaskState.FAILED:
            return THEME["warning"], THEME["warning"]
        return "#94a3b8", THEME["border"]

    def render_task_flow(self, force=False):
        if self.task_flow_panel is None:
            return
        history = self.task_controller.history
        current = self.task_controller.current_task
        pending = self.task_controller.pending_tasks
        signature = tuple((task.identifier, task.state.value, task.error or "") for task in history)
        if not force and signature == self._task_flow_signature:
            return
        self._task_flow_signature = signature
        for child in self.task_flow_inner.winfo_children():
            child.destroy()

        if current is not None:
            self.task_flow_status_var.set(f"正在执行：{current.label}")
            self.cancel_task_button.configure(state="normal" if current.cancellable else "disabled")
        elif pending:
            self.task_flow_status_var.set(f"等待执行：{len(pending)} 项")
            self.cancel_task_button.configure(state="disabled")
        else:
            self.task_flow_status_var.set("当前没有执行中的任务")
            self.cancel_task_button.configure(state="disabled")

        last_completed = history[-1] if history and current is None and not pending else None
        labels = {
            TaskState.QUEUED: "待执行",
            TaskState.RUNNING: "正在执行",
            TaskState.CANCELLING: "正在取消",
            TaskState.COMPLETED: "已完成",
            TaskState.CANCELLED: "已取消",
            TaskState.FAILED: "失败",
        }
        if not history:
            tk.Label(
                self.task_flow_inner,
                text="尚未提交任务",
                bg=THEME["panel"],
                fg=THEME["muted"],
                anchor="w",
            ).pack(fill="x", padx=5, pady=5)
        for task in history:
            fg, border = self._task_flow_entry_style(task, task is last_completed)
            item = tk.Frame(
                self.task_flow_inner,
                bg=THEME["panel_2"],
                highlightthickness=2 if task is current or task is last_completed else 1,
                highlightbackground=border,
                highlightcolor=border,
            )
            item.pack(fill="x", padx=3, pady=3)
            suffix = labels[task.state]
            if task.error:
                suffix = f"{suffix}: {self.status_summary(task.error, max_chars=70)}"
            tk.Label(item, text=task.label, bg=THEME["panel_2"], fg=fg, anchor="w").pack(fill="x", padx=6, pady=(4, 0))
            tk.Label(item, text=suffix, bg=THEME["panel_2"], fg=fg, anchor="w").pack(fill="x", padx=6, pady=(0, 4))
        self._on_task_flow_inner_configure()

    def cancel_current_task(self):
        if self.task_controller.cancel_current_task():
            # 取消是协作式的：任务线程可能正阻塞在 worker 子进程里，只置事件不会
            # 让它退出，GPU 会被继续占用到进程自然结束。这里直接终止已注册的 worker
            # 进程树（conda/GPU worker 会派生子进程），阻塞的 communicate() 随即返回，
            # 任务才会以“已取消”结束。
            terminated = core.terminate_active_workers()
            if terminated:
                self.log(f"已请求取消当前任务，并终止 {terminated} 个后台 worker 进程以释放 GPU。")
            else:
                self.log("已请求取消当前任务；后续已排队任务会继续保留。")
            self.render_task_flow(force=True)
        else:
            self.log("当前任务不支持立即取消，或没有正在执行的任务。")

    def current_reusable_workflow_steps(self):
        """Return supported descriptors from the current dataset task history."""
        reusable_states = {TaskState.COMPLETED, TaskState.RUNNING, TaskState.QUEUED}
        steps = []
        skipped = 0
        for task_index, task in enumerate(self.task_controller.history, 1):
            if task.state not in reusable_states or task.workflow_step is None:
                skipped += 1
                continue
            try:
                steps.append(workflow_core.normalize_step(task.workflow_step, task_index))
            except workflow_core.WorkflowValidationError:
                skipped += 1
        return steps, skipped

    def workflow_default_dir(self):
        source_path = getattr(self.state, "source_path", None)
        if source_path:
            source = Path(source_path)
            if source.is_dir():
                return source
            return source.parent
        return APP_DIR

    def save_current_workflow(self):
        steps, skipped = self.current_reusable_workflow_steps()
        if not steps:
            message = "当前任务流没有可保存的工作流步骤。"
            self.set_parameter_feedback(message, error=True)
            self.log(message)
            return None
        path = filedialog.asksaveasfilename(
            title="保存当前工作流",
            initialdir=str(self.workflow_default_dir()),
            initialfile="NewLight_workflow.nlworkflow.json",
            defaultextension=".nlworkflow.json",
            filetypes=[("NewLight 工作流", "*.nlworkflow.json"), ("JSON 文件", "*.json")],
            confirmoverwrite=True,
        )
        if not path:
            self.log("已取消保存工作流。")
            return None
        try:
            workflow_core.save_workflow(path, steps)
        except (OSError, workflow_core.WorkflowValidationError) as exc:
            message = f"工作流保存失败：{exc}"
            self.set_parameter_feedback(message, error=True)
            self.log(message)
            return None
        message = f"工作流已保存：{path}（保存 {len(steps)} 项，跳过 {skipped} 项）"
        self.set_parameter_feedback(message)
        self.log(message)
        return Path(path)

    def execute_workflow(self):
        if getattr(self.state, "movie", None) is None:
            message = "请先载入视频数据，再执行工作流。"
            self.set_parameter_feedback(message, error=True)
            self.log(message)
            return None
        path = filedialog.askopenfilename(
            title="执行工作流",
            initialdir=str(self.workflow_default_dir()),
            filetypes=[("NewLight 工作流", "*.nlworkflow.json"), ("JSON 文件", "*.json")],
        )
        if not path:
            self.log("已取消执行工作流。")
            return None
        try:
            document = workflow_core.load_workflow(path)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            message = f"工作流读取失败：{exc}"
            self.set_parameter_feedback(message, error=True)
            self.log(message)
            return None

        run_id = uuid.uuid4().hex
        self.workflow_runs[run_id] = "running"
        steps = document["steps"]
        for step_index, step in enumerate(steps):
            try:
                task = self.run_preprocess_action(
                    step["function"],
                    dict(step["parameters"]),
                    workflow_run_id=run_id,
                    workflow_is_last=step_index == len(steps) - 1,
                )
                if task is None:
                    raise RuntimeError(f"第 {step_index + 1} 步未能加入任务流")
            except BaseException as exc:
                if self.workflow_runs.get(run_id) == "running":
                    self.workflow_runs[run_id] = "failed"
                message = f"工作流第 {step_index + 1} 步提交失败：{exc}"
                self.set_parameter_feedback(message, error=True)
                self.log(message)
                break
        else:
            self.set_parameter_feedback(f"已提交工作流：{len(steps)} 项")
            self.log(f"已提交工作流：{Path(path).name}（{len(steps)} 项，运行 ID={run_id[:8]}）")
        self.render_task_flow(force=True)
        return run_id

    def post_ui_callback(self, callback, *args):
        """Allow a worker to request a small Tk-only progress update."""
        self.ui_callback_queue.put((callback, args))

    def clear_parameter_panel(self):
        leaving_roi_list = self.active_parameter_panel_id == "roi_list"
        leaving_auto_crop = self.active_parameter_panel_id == "auto_crop_edges"
        self.active_parameter_panel_id = None
        self.roi_table_images = []
        if leaving_roi_list:
            self.clear_roi_highlight()
        if leaving_auto_crop:
            self.clear_auto_crop_preview(redraw=True)
        if self.parameter_content is None:
            return
        for child in self.parameter_content.winfo_children():
            child.destroy()
        self.parameter_entries = {}
        self.parameter_vars = {}
        self.parameter_defaults = {}
        self.parameter_choice_values = {}
        self.parameter_choice_displays = {}
        self.parameter_apply_command = None
        self.parameter_cancel_command = None
        self.parameter_feedback_var = None
        self.parameter_feedback_label = None
        placeholder = ttk.Label(
            self.parameter_content,
            text="请从左侧选择功能，并在此调整参数。",
            style="Muted.TLabel",
            wraplength=PARAMETER_TEXT_WIDTH,
            justify="left",
        )
        placeholder.grid(row=0, column=0, sticky="new", pady=(0, 8))
        self._reset_parameter_scroll_position()

    @staticmethod
    def _parameter_field_spec(field):
        """Normalize compact legacy tuples and richer panel field dictionaries."""
        if isinstance(field, dict):
            spec = dict(field)
            spec.setdefault("type", "entry")
            return spec
        key, label, default = field[:3]
        return {
            "key": key,
            "label": label,
            "default": default,
            "choices": tuple(field[3]) if len(field) > 3 else (),
            "type": "entry",
        }

    def set_parameter_feedback(self, text="", error=False):
        if self.parameter_feedback_var is None:
            if text:
                self.log(text)
            return
        self.parameter_feedback_var.set(str(text))
        if self.parameter_feedback_label is not None:
            self.parameter_feedback_label.configure(fg=THEME["warning"] if error else THEME["muted"])

    def _browse_parameter_path(self, key, options):
        options = dict(options or {})
        directory = bool(options.pop("directory", False))
        if directory:
            path = filedialog.askdirectory(**options)
        else:
            path = filedialog.askopenfilename(**options)
        if path and key in self.parameter_vars:
            self.parameter_vars[key].set(path)

    def show_parameter_panel(
        self,
        title,
        fields,
        apply_command=None,
        description="",
        apply_text="运行",
        cancel_command=None,
        help_text="",
        panel_id=None,
    ):
        if self.parameter_content is None:
            return
        if self.active_parameter_panel_id == "roi_list" and panel_id != "roi_list":
            self.clear_roi_highlight()
        if self.active_parameter_panel_id == "auto_crop_edges" and panel_id != "auto_crop_edges":
            self.clear_auto_crop_preview(redraw=True)
        self.active_parameter_panel_id = panel_id
        self.roi_table_images = []
        for child in self.parameter_content.winfo_children():
            child.destroy()
        specs = [self._parameter_field_spec(field) for field in fields]
        self.parameter_entries = {}
        self.parameter_vars = {}
        self.parameter_defaults = {
            spec["key"]: spec.get("default")
            for spec in specs
            if spec.get("type", "entry") in {"entry", "checkbox", "path", "readonly"} and spec.get("key")
        }
        self.parameter_choice_values = {}
        self.parameter_choice_displays = {}
        self.parameter_apply_command = apply_command
        self.parameter_cancel_command = cancel_command
        self.parameter_feedback_var = tk.StringVar(value="")
        self.parameter_feedback_label = None
        self.parameter_panel.configure(text="参数")
        self.parameter_content.columnconfigure(0, weight=1)

        ttk.Label(self.parameter_content, text=title, style="Accent.TLabel", wraplength=PARAMETER_TEXT_WIDTH).grid(row=0, column=0, sticky="ew")
        row = 1
        if description:
            ttk.Label(
                self.parameter_content,
                text=description,
                style="Muted.TLabel",
                wraplength=PARAMETER_TEXT_WIDTH,
                justify="left",
            ).grid(row=row, column=0, sticky="ew", pady=(6, 10))
            row += 1
        if help_text:
            help_holder = ttk.Frame(self.parameter_content)
            help_holder.grid(row=row, column=0, sticky="ew", pady=(0, 6))
            help_holder.columnconfigure(0, weight=1)
            help_body = ttk.Label(
                help_holder,
                text=help_text,
                style="Muted.TLabel",
                wraplength=PARAMETER_TEXT_WIDTH,
                justify="left",
            )
            help_visible = tk.BooleanVar(value=False)

            def toggle_help():
                visible = not help_visible.get()
                help_visible.set(visible)
                if visible:
                    help_body.grid(row=1, column=0, sticky="ew", pady=(6, 0))
                    help_button.configure(text="收起参数说明")
                else:
                    help_body.grid_remove()
                    help_button.configure(text="查看参数说明")

            help_button = ttk.Button(help_holder, text="查看参数说明", command=toggle_help)
            help_button.grid(row=0, column=0, sticky="ew")
            row += 1
        for spec in specs:
            field_type = spec.get("type", "entry")
            key = spec.get("key")
            label = spec.get("label", "")
            default = spec.get("default", "")
            if field_type == "note":
                ttk.Label(
                    self.parameter_content,
                    text=spec.get("text", label),
                    style="Muted.TLabel",
                    wraplength=PARAMETER_TEXT_WIDTH,
                    justify="left",
                ).grid(row=row, column=0, sticky="ew", pady=4)
                row += 1
                continue
            if field_type == "action":
                ttk.Button(
                    self.parameter_content,
                    text=spec.get("text", label),
                    style=spec.get("style", "TButton"),
                    command=spec["command"],
                ).grid(row=row, column=0, sticky="ew", pady=4)
                row += 1
                continue
            if field_type == "color_palette":
                if label:
                    ttk.Label(self.parameter_content, text=label).grid(row=row, column=0, sticky="w", pady=(4, 2))
                    row += 1
                palette = tk.Frame(self.parameter_content, bg=THEME["panel"])
                palette.grid(row=row, column=0, sticky="ew", pady=2)
                for column in range(3):
                    palette.columnconfigure(column, weight=1)
                command = spec["command"]
                for index, color_name in enumerate(spec.get("colors", CHANNEL_COLOR_ORDER)):
                    color = CHANNEL_COLOR_HEX[color_name]
                    tk.Button(
                        palette,
                        text="",
                        height=2,
                        bg=color,
                        activebackground=color,
                        relief="solid",
                        bd=1,
                        command=lambda name=color_name: command(name),
                    ).grid(row=index // 3, column=index % 3, sticky="ew", padx=3, pady=3)
                delete_command = spec.get("delete_command")
                if delete_command is not None:
                    tk.Button(
                        palette,
                        text="删除通道",
                        bg=THEME["panel_2"],
                        activebackground=THEME["panel_3"],
                        fg=THEME["text"],
                        activeforeground="#ffffff",
                        relief="solid",
                        bd=1,
                        command=delete_command,
                    ).grid(row=2, column=0, columnspan=3, sticky="ew", padx=3, pady=(7, 3))
                row += 1
                continue
            if field_type == "buttons":
                item = ttk.Frame(self.parameter_content)
                item.grid(row=row, column=0, sticky="ew", pady=4)
                actions = tuple(spec.get("actions", ()))
                columns = max(1, int(spec.get("columns", 2)))
                for column in range(columns):
                    item.columnconfigure(column, weight=1)
                for index, action in enumerate(actions):
                    action_text, action_command = action[:2]
                    action_style = action[2] if len(action) > 2 else "TButton"
                    ttk.Button(item, text=action_text, style=action_style, command=action_command).grid(
                        row=index // columns,
                        column=index % columns,
                        sticky="ew",
                        padx=(0 if index % columns == 0 else 3, 3 if index % columns < columns - 1 else 0),
                        pady=2,
                    )
                row += 1
                continue
            if field_type == "roi_table":
                rows = tuple(spec.get("rows", ()))
                if not rows:
                    ttk.Label(
                        self.parameter_content,
                        text="当前没有 ROI。",
                        style="Muted.TLabel",
                    ).grid(row=row, column=0, sticky="ew", pady=4)
                    row += 1
                    continue
                table_holder = ttk.Frame(self.parameter_content)
                table_holder.grid(row=row, column=0, sticky="ew", pady=4)
                table_holder.columnconfigure(0, weight=1)
                table = ttk.Treeview(
                    table_holder,
                    columns=("roi", "area", "quality"),
                    show="tree headings",
                    height=min(14, len(rows)),
                )
                table.heading("#0", text="颜色")
                table.heading("roi", text="ROI")
                table.heading("area", text="面积 (px^2)")
                table.heading("quality", text="质量")
                table.column("#0", width=42, minwidth=42, stretch=False, anchor="center")
                table.column("roi", width=96, minwidth=72, anchor="w")
                table.column("area", width=72, minwidth=62, anchor="e")
                table.column("quality", width=70, minwidth=62, anchor="center")
                scrollbar = ttk.Scrollbar(table_holder, orient="vertical", command=table.yview)
                table.configure(yscrollcommand=scrollbar.set)
                table.grid(row=0, column=0, sticky="ew")
                scrollbar.grid(row=0, column=1, sticky="ns")
                roi_indices = {}
                for roi_row in rows:
                    swatch = tk.PhotoImage(width=14, height=14)
                    swatch.put(roi_row["color"], to=(0, 0, 14, 14))
                    self.roi_table_images.append(swatch)
                    item_id = f"roi_{roi_row['index']}"
                    roi_indices[item_id] = int(roi_row["index"])
                    table.insert(
                        "",
                        "end",
                        iid=f"roi_{roi_row['index']}",
                        image=swatch,
                        values=(roi_row["name"], roi_row["area"], roi_row["quality"]),
                    )
                on_select = spec.get("on_select")
                if callable(on_select):
                    def handle_roi_selection(_event, tree=table, mapping=roi_indices, callback=on_select):
                        selection = tree.selection()
                        if selection and selection[0] in mapping:
                            callback(mapping[selection[0]])

                    table.bind("<<TreeviewSelect>>", handle_roi_selection)
                selected_index = spec.get("selected_index")
                selected_item = f"roi_{selected_index}"
                if selected_index is not None and selected_item in roi_indices:
                    table.selection_set(selected_item)
                    table.see(selected_item)
                row += 1
                continue
            if field_type == "step_table":
                step_rows = tuple(spec.get("rows", ()))
                if not step_rows:
                    ttk.Label(
                        self.parameter_content,
                        text="当前没有缓存步骤。",
                        style="Muted.TLabel",
                    ).grid(row=row, column=0, sticky="ew", pady=4)
                    row += 1
                    continue
                step_holder = ttk.Frame(self.parameter_content)
                step_holder.grid(row=row, column=0, sticky="ew", pady=4)
                step_holder.columnconfigure(0, weight=1)
                step_table = ttk.Treeview(
                    step_holder,
                    columns=("label", "frames", "size"),
                    show="tree headings",
                    height=min(12, len(step_rows)),
                )
                step_table.heading("#0", text="步")
                step_table.heading("label", text="操作")
                step_table.heading("frames", text="帧")
                step_table.heading("size", text="MB")
                step_table.column("#0", width=36, minwidth=36, stretch=False, anchor="e")
                step_table.column("label", width=150, minwidth=96, anchor="w")
                step_table.column("frames", width=44, minwidth=40, anchor="e")
                step_table.column("size", width=48, minwidth=44, anchor="e")
                step_scrollbar = ttk.Scrollbar(step_holder, orient="vertical", command=step_table.yview)
                step_table.configure(yscrollcommand=step_scrollbar.set)
                step_table.grid(row=0, column=0, sticky="ew")
                step_scrollbar.grid(row=0, column=1, sticky="ns")
                step_indices = {}
                for step_row in step_rows:
                    item_id = f"step_{step_row['step']}"
                    step_indices[item_id] = int(step_row["step"])
                    step_table.insert(
                        "",
                        "end",
                        iid=item_id,
                        text=f"{int(step_row['step']):03d}",
                        values=(step_row["label"], step_row["frames"], step_row["megabytes"]),
                    )
                on_step_select = spec.get("on_select")
                if callable(on_step_select):
                    def handle_step_selection(
                        _event, tree=step_table, mapping=step_indices, callback=on_step_select
                    ):
                        selection = tree.selection()
                        if selection and selection[0] in mapping:
                            callback(mapping[selection[0]])

                    step_table.bind("<<TreeviewSelect>>", handle_step_selection)
                selected_step = spec.get("selected_index")
                selected_step_item = f"step_{selected_step}"
                if selected_step is not None and selected_step_item in step_indices:
                    step_table.selection_set(selected_step_item)
                    step_table.see(selected_step_item)
                row += 1
                continue
            item = ttk.Frame(self.parameter_content)
            item.grid(row=row, column=0, sticky="ew", pady=4)
            item.columnconfigure(0, weight=1)
            if field_type == "checkbox":
                value_var = tk.BooleanVar(value=bool(default))
                entry = ttk.Checkbutton(item, text=label, variable=value_var)
                entry.grid(row=0, column=0, sticky="w")
                self.parameter_entries[key] = entry
                self.parameter_vars[key] = value_var
                row += 1
                continue
            ttk.Label(item, text=label).grid(row=0, column=0, sticky="w")
            if field_type == "readonly":
                value_var = tk.StringVar(value=str(default))
                entry = ttk.Label(item, textvariable=value_var, style="Muted.TLabel", wraplength=PARAMETER_TEXT_WIDTH)
                entry.grid(row=1, column=0, sticky="ew", pady=(2, 0))
                self.parameter_entries[key] = entry
                self.parameter_vars[key] = value_var
                row += 1
                continue
            choices = tuple(spec.get("choices", ()))
            input_row = ttk.Frame(item)
            input_row.grid(row=1, column=0, sticky="ew", pady=(2, 0))
            input_row.columnconfigure(0, weight=1)
            if choices:
                value_to_display = {str(value): display for value, display in choices}
                display_to_value = {display: str(value) for value, display in choices}
                value_var = tk.StringVar(value=value_to_display.get(str(default), str(default)))
                entry = ttk.Combobox(
                    input_row,
                    textvariable=value_var,
                    values=tuple(display_to_value),
                    state="readonly",
                )
                self.parameter_choice_values[key] = display_to_value
                self.parameter_choice_displays[key] = value_to_display
                on_change = spec.get("on_change")
                if callable(on_change):
                    entry.bind("<<ComboboxSelected>>", lambda _event, callback=on_change: callback())
            else:
                value_var = tk.StringVar(value=str(default))
                entry = ttk.Entry(input_row, textvariable=value_var)
            entry.grid(row=0, column=0, sticky="ew")
            browse_options = spec.get("browse")
            if browse_options is not None:
                if callable(browse_options):
                    browse_command = browse_options
                else:
                    browse_command = lambda field_key=key, dialog_options=browse_options: self._browse_parameter_path(
                        field_key,
                        dialog_options,
                    )
                ttk.Button(input_row, text="浏览", command=browse_command).grid(row=0, column=1, padx=(6, 0))
            self.parameter_entries[key] = entry
            self.parameter_vars[key] = value_var
            row += 1
        feedback_label = tk.Label(
            self.parameter_content,
            textvariable=self.parameter_feedback_var,
            bg=THEME["panel"],
            fg=THEME["muted"],
            anchor="w",
            justify="left",
            wraplength=PARAMETER_TEXT_WIDTH,
        )
        feedback_label.grid(row=row, column=0, sticky="ew", pady=(4, 0))
        self.parameter_feedback_label = feedback_label
        row += 1
        if apply_command is not None:
            button_row = ttk.Frame(self.parameter_content)
            button_row.grid(row=row, column=0, sticky="ew", pady=(12, 0))
            button_row.columnconfigure(0, weight=1)
            button_row.columnconfigure(1, weight=1)
            ttk.Button(button_row, text="恢复默认", command=self.reset_parameter_panel).grid(row=0, column=0, sticky="ew", padx=(0, 4))
            ttk.Button(button_row, text=apply_text, style="Accent.TButton", command=self.run_parameter_action).grid(row=0, column=1, sticky="ew", padx=(4, 0))
            row += 1
        if cancel_command is not None:
            ttk.Button(self.parameter_content, text="取消", command=cancel_command).grid(
                row=row,
                column=0,
                sticky="ew",
                pady=(8, 0),
            )
        self._reset_parameter_scroll_position()

    def show_roi_list(self):
        rows = []
        for index, mask in enumerate(self.state.roi_masks):
            name = self.state.roi_names[index] if index < len(self.state.roi_names) else f"ROI{index + 1}"
            metadata = self.state.roi_metadata[index] if index < len(self.state.roi_metadata) else {}
            rows.append(
                {
                    "index": index,
                    "color": core.roi_color_hex(index),
                    "name": name,
                    "area": int(np.count_nonzero(mask)),
                    "quality": "低质量*" if metadata.get("low_quality") else "正常",
                }
            )
        description = (
            f"当前共 {len(rows)} 个 ROI。名称末尾的 * 表示该 ROI 按用户意图保留，但未达到当前质量预设。"
            if rows
            else "当前尚未绘制或载入 ROI。"
        )
        self.show_parameter_panel(
            "当前 ROI 列表",
            [
                {
                    "type": "roi_table",
                    "rows": rows,
                    "on_select": self.select_roi_from_list,
                    "selected_index": self.highlighted_roi_index,
                },
                {
                    "type": "action",
                    "text": "清空全部 ROI",
                    "command": self.clear_rois,
                },
            ],
            description=description,
            panel_id="roi_list",
        )

    def clear_roi_highlight(self, redraw=True):
        self.highlighted_roi_index = None
        if redraw:
            self.redraw(preserve_view=True)

    def select_roi_from_list(self, index):
        index = int(index)
        if index < 0 or index >= len(self.state.roi_masks):
            self.clear_roi_highlight()
            return
        self.highlighted_roi_index = index
        self.redraw(preserve_view=True)

    def refresh_roi_list_if_visible(self):
        if self.active_parameter_panel_id == "roi_list":
            self.clear_roi_highlight(redraw=False)
            self.show_roi_list()
            self.redraw(preserve_view=True)

    def reset_parameter_panel(self):
        for key, default in self.parameter_defaults.items():
            value_var = self.parameter_vars.get(key)
            if value_var is not None:
                shown = bool(default) if isinstance(value_var, tk.BooleanVar) else self.parameter_choice_displays.get(key, {}).get(str(default), str(default))
                value_var.set(shown)
        self.set_parameter_feedback("")

    def panel_parameter_values(self):
        values = {}
        for key, value_var in self.parameter_vars.items():
            display_value = value_var.get()
            values[key] = self.parameter_choice_values.get(key, {}).get(display_value, display_value)
        return values

    def run_parameter_action(self):
        if self.parameter_apply_command is None:
            return
        try:
            self.parameter_apply_command(self.panel_parameter_values())
        except Exception as exc:
            message = f"参数任务提交失败：{exc}"
            self.set_parameter_feedback(message, error=True)
            self.log(message)
            self.log(traceback.format_exc()[-2000:])

    def on_canvas_resize(self, event):
        if self.state.display_image is not None or self.state.baseline_image is not None:
            self.redraw(preserve_view=True)
        else:
            self.redraw(preserve_view=False)

    def update_frame_controls(self):
        if self.state.movie is None:
            self.frame_scale.configure(from_=0, to=0)
            self.current_frame.set(0)
            self.frame_label_var.set("帧 1/1")
            return
        last = max(0, self.state.movie.shape[0] - 1)
        self.frame_scale.configure(from_=0, to=last)
        frame = min(max(0, int(self.current_frame.get())), last)
        self._setting_frame_scale = True
        try:
            self.current_frame.set(frame)
            self.frame_scale.set(frame)
            self.frame_label_var.set(f"帧 {frame + 1}/{last + 1}")
        finally:
            self._setting_frame_scale = False

    def on_frame_slider(self, value):
        if self._setting_frame_scale:
            return
        if self.state.movie is None:
            return
        frame = int(round(float(value)))
        frame = min(max(0, frame), self.state.movie.shape[0] - 1)
        if frame == self.current_frame.get():
            self.frame_label_var.set(f"帧 {frame + 1}/{self.state.movie.shape[0]}")
            return
        self.current_frame.set(frame)
        self.frame_label_var.set(f"帧 {frame + 1}/{self.state.movie.shape[0]}")
        self.show_frame(frame)

    def show_frame(self, frame=None):
        if not self.require_movie():
            return
        if frame is None:
            frame = self.current_frame.get()
        frame = min(max(0, int(frame)), self.state.movie.shape[0] - 1)
        self.current_frame.set(frame)
        self.frame_label_var.set(f"帧 {frame + 1}/{self.state.movie.shape[0]}")
        self.state.display_image = self.state.movie[frame]
        self.display_source = ("frame", frame)
        self.redraw()

    def _restore_movie_display_source(self, source):
        if self.state.movie is None:
            return
        source = source or ("frame", int(self.current_frame.get()))
        if source[0] == "frame":
            self.show_frame(source[1])
        elif source[0] == "projection":
            self.queue_movie_view_refresh("恢复视频预览", preserve_view=False)
        else:
            self.show_frame(self.current_frame.get())

    def on_mode_changed(self):
        """Keep ROI interaction on the user-selected projection rather than a frame."""
        mode = self.mode.get()
        if mode not in {"circle", "freehand", "delete_roi"} or self.state.movie is None:
            self.roi_view_refresh_pending = False
            return
        self.roi_view_refresh_pending = True
        selected_view = self.projection_mode.get()

        def ready():
            if self.mode.get() in {"circle", "freehand", "delete_roi"}:
                self.roi_view_refresh_pending = False
                self.log(f"ROI 交互视图已切换为{self.view_label(selected_view)}。")

        self.queue_movie_view_refresh("切换 ROI 交互视图", preserve_view=True, on_complete=ready)

    @staticmethod
    def view_label(mode):
        return {"mean": "均值", "max": "最大值", "std": "标准差", "p25": "25% 分位"}.get(mode, str(mode))

    def fit_view(self):
        if self.state.display_image is None and self.state.baseline_image is None:
            return
        self._view_limits = None
        self._view_is_fit = True
        self.redraw(preserve_view=False)
        self.log("图像已适配并居中显示。")

    def apply_view_limits(self, view_limits):
        img = self.state.display_image if self.state.display_image is not None else self.state.baseline_image
        view_limits = self._sanitize_view_limits(view_limits, img.shape if img is not None else None)
        if view_limits is None:
            return
        self._view_limits = view_limits
        self._view_is_fit = False
        self._view_lock = True
        try:
            self.ax.set_xlim(*view_limits[0])
            self.ax.set_ylim(*view_limits[1])
        finally:
            self._view_lock = False
        self.canvas.draw_idle()

    def zoom_view(self, scale):
        if self.state.display_image is None:
            return
        xlim = self.ax.get_xlim()
        ylim = self.ax.get_ylim()
        x = (xlim[0] + xlim[1]) / 2.0
        y = (ylim[0] + ylim[1]) / 2.0
        new_xlim = (x - (x - xlim[0]) * scale, x + (xlim[1] - x) * scale)
        new_ylim = (y - (y - ylim[0]) * scale, y + (ylim[1] - y) * scale)
        self.apply_view_limits((new_xlim, new_ylim))

    def log(self, text):
        stamp = time.strftime("%H:%M:%S")
        self.log_text.insert("end", f"[{stamp}] {text}\n")
        self.log_text.see("end")
        self.status.set(self.status_summary(text))
        self.root.update_idletasks()

    def status_summary(self, text, max_chars=140):
        line = str(text).strip().splitlines()[0] if str(text).strip() else ""
        if len(line) > max_chars:
            return line[: max_chars - 3].rstrip() + "..."
        return line

    def worker_error_summary(self, text):
        lines = [line.strip() for line in str(text).splitlines() if line.strip()]
        if not lines:
            return "后台处理失败，请查看运行日志。"
        for line in reversed(lines):
            if line.startswith(("FileNotFoundError", "ValueError", "RuntimeError", "PermissionError")):
                return self.status_summary(line, max_chars=420) + "\n\n完整信息请查看运行日志。"
        return self.status_summary(lines[-1], max_chars=420) + "\n\n完整信息请查看运行日志。"

    def cleanup_session_temp(self):
        if self._session_temp_cleaned:
            return
        self._session_temp_cleaned = True
        self.release_movie_resources()
        try:
            shutil.rmtree(self.session_temp_dir, ignore_errors=True)
        except Exception:
            pass


    def on_close(self):
        self.cleanup_session_temp()
        try:
            self.root.destroy()
        except tk.TclError:
            # Tk can tear the window down before this handler runs; exiting still matters.
            pass
        finally:
            if self.exits_process_on_close:
                finish_application(self)

    def temp_work_dir(self, name):
        path = self.session_temp_dir / name
        path.mkdir(parents=True, exist_ok=True)
        return path

    def release_movie_resources(self):
        movies = [getattr(self.state, "movie", None)]
        movies.extend(getattr(self.state, "converted_channel_movies", ()) or ())
        for movie in movies:
            mmap_obj = getattr(movie, "_mmap", None)
            if mmap_obj is not None:
                try:
                    mmap_obj.close()
                except Exception:
                    pass
        self._converted_frame_cache = (None, None, None)
        self._converted_projection_cache = {}

    def mark_movie_changed(self):
        self.movie_generation += 1
        self.roi_candidate_banks = {"fast": None, "caiman": None}

    def clear_converted_color_source(self):
        self.state.converted_color_avi_path = ""
        self.state.converted_source_folder = ""
        self.state.converted_channel_avi_paths = ()
        self.state.converted_channel_movies = ()
        self.state.channel_colors = ()
        self._converted_frame_cache = (None, None, None)
        self._converted_projection_cache = {}
        self.update_channel_color_buttons()

    def channel_movies(self):
        return tuple(movie for movie in self.state.converted_channel_movies if movie is not None)

    def channel_colors(self):
        return core.channel_colors_for_count(self.state.channel_colors, len(self.channel_movies()))

    def channel_pseudocolor_enabled(self):
        return bool(self.channel_movies()) and core.has_pseudocolor(self.channel_colors())

    def clear_channel_render_cache(self):
        self._converted_frame_cache = (None, None, None)
        self._converted_projection_cache = {}

    def update_channel_color_buttons(self):
        if not getattr(self, "channel_color_buttons", None):
            return
        colors = self.channel_colors()
        count = len(self.channel_movies())
        for idx, button in enumerate(self.channel_color_buttons):
            if idx < count:
                color_name = colors[idx]
                bg = CHANNEL_COLOR_HEX.get(color_name, CHANNEL_COLOR_HEX["gray"])
                fg = "#020617" if color_name in {"yellow", "gray"} else "#ffffff"
                button.configure(
                    bg=bg,
                    activebackground=bg,
                    fg=fg,
                    activeforeground=fg,
                    state="normal",
                    text=str(idx + 1),
                )
            else:
                button.configure(
                    bg="#000000",
                    activebackground="#000000",
                    fg="#64748b",
                    activeforeground="#64748b",
                    state="normal",
                    text=str(idx + 1),
                )

    def choose_channel_color(self, channel_index):
        if channel_index >= len(self.channel_movies()):
            return
        self.show_parameter_panel(
            f"通道 {channel_index + 1} 伪彩",
            [
                {
                    "type": "color_palette",
                    "label": "选择显示与保存伪彩",
                    "command": lambda color_name: self.set_channel_color(channel_index, color_name),
                    "delete_command": lambda: self.delete_channel(channel_index),
                },
            ],
            cancel_command=self.clear_parameter_panel,
        )

    def set_channel_color(self, channel_index, color_name):
        movies = self.channel_movies()
        if channel_index >= len(movies):
            return
        colors = list(self.channel_colors())
        colors[channel_index] = core.normalized_channel_color(color_name)
        self.state.channel_colors = tuple(colors)
        self.clear_channel_render_cache()
        self.update_channel_color_buttons()
        self.redraw(preserve_view=True)
        self.log(f"通道 {channel_index + 1} 伪彩：{CHANNEL_COLOR_LABELS[colors[channel_index]]}")
        self.set_parameter_feedback(f"通道 {channel_index + 1} 已更新伪彩。")

    def delete_channel(self, channel_index):
        movies = list(self.channel_movies())
        if channel_index >= len(movies):
            return
        colors = list(self.channel_colors())
        removed_label = f"Ch{channel_index + 1}"
        movies.pop(channel_index)
        colors.pop(channel_index)
        self.clear_channel_render_cache()
        self.clear_deepcad_cache()
        if not movies:
            self.release_movie_resources()
            self.state = core.AnalysisState(fs=float(self.fs_var.get() or 10.0))
            self.state.display_image = None
            self.state.baseline_image = None
            self.mark_movie_changed()
            self.display_source = ("projection", self.projection_mode.get())
            self.update_frame_controls()
            self.update_channel_color_buttons()
            self.redraw(preserve_view=False)
            self.log(f"已删除 {removed_label}；当前没有剩余通道。")
            return
        self.state.converted_channel_movies = tuple(movies)
        self.state.channel_colors = tuple(colors)
        self.state.movie = core.two_photon_analysis_movie(self.state.converted_channel_movies)
        self.mark_movie_changed()
        self.state.baseline_image = None
        self.state.dff_movie = None
        self.update_frame_controls()
        self.update_channel_color_buttons()
        self.queue_movie_view_refresh("刷新删除通道后的预览", preserve_view=False)
        self.log(f"已删除 {removed_label}；当前通道数={len(movies)}。")

    def acceleration(self):
        return self.acceleration_var.get()

    def import_bit_depth(self):
        try:
            display_value = self.movie_import_depth_var.get()
            return core.normalized_movie_bit_depth("auto" if display_value == "自动" else display_value)
        except ValueError:
            self.movie_import_depth_var.set("自动")
            return "auto"

    def deepcad_weight(self):
        try:
            weight = float(self.deepcad_weight_var.get())
        except ValueError:
            weight = 0.5
        weight = max(0.0, min(1.0, weight))
        self.deepcad_weight_var.set(f"{weight:.3g}")
        return weight

    def display_controls(self):
        try:
            values = core.normalized_display_controls(
                self.display_shadows_var.get(),
                self.display_highlights_var.get(),
                self.display_brightness_var.get(),
                self.display_contrast_var.get(),
            )
        except (TypeError, ValueError):
            values = (1.0, 99.0, 0.0, 100.0)
        return values

    def display_limits_for_current_movie(self):
        if self.state.movie is None:
            return 0.0, 1.0
        shadows, highlights, _brightness, _contrast = self.display_controls()
        denoised = self.deepcad_denoised_movie if self.deepcad_enabled_var.get() and self.deepcad_cache_is_current() else None
        weight = self.deepcad_weight() if denoised is not None else 0.0
        cache_key = (id(self.state.movie), id(denoised) if denoised is not None else None, weight, shadows, highlights)
        if cache_key not in self._display_limits_cache:
            self._display_limits_cache[cache_key] = core.movie_display_limits(
                self.state.movie,
                shadows=shadows,
                highlights=highlights,
                overlay_movie=denoised,
                overlay_weight=weight,
            )
        return self._display_limits_cache[cache_key]

    def render_image_for_display(self, image):
        if image is None:
            return image
        shadows, highlights, brightness, contrast = self.display_controls()
        arr = np.asarray(image)
        if arr.ndim == 3 and arr.shape[-1] == 3:
            return core.render_rgb_display(arr, shadows, highlights, brightness, contrast)
        return core.render_grayscale_display(
            arr,
            self.display_limits_for_current_movie(),
            brightness=brightness,
            contrast=contrast,
        )

    def deepcad_cache_is_current(self):
        movie_current = (
            getattr(self, "deepcad_denoised_movie", None) is not None
            and self.state.movie is not None
            and self.deepcad_cache_movie_id == id(self.state.movie)
            and self.deepcad_cache_invalid_start_frames == self.state.invalid_start_frames
            and self.deepcad_denoised_movie.shape == self.state.movie.shape
        )
        if not movie_current:
            return False
        channels = self.channel_movies()
        if not channels:
            return True
        denoised_channels = tuple(getattr(self, "deepcad_denoised_channels", ()) or ())
        return (
            len(denoised_channels) == len(channels)
            and all(denoised.shape == raw.shape for raw, denoised in zip(channels, denoised_channels))
        )

    def deepcad_blend_is_active(self):
        """True when the preview currently shows DeepCAD-RT blended pixels."""
        enabled_var = getattr(self, "deepcad_enabled_var", None)
        if enabled_var is None or not enabled_var.get():
            return False
        return bool(self.deepcad_cache_is_current() and self.deepcad_weight() > 0.0)

    def deepcad_blend_snapshot(self):
        """Read the Tk-backed denoise toggle once on the UI thread so a worker can blend without Tk.

        Every movie-replacing step takes this snapshot on the UI thread and blends its own
        inputs with `blended_movie_inputs`/`blended_channel_inputs`, because DeepCAD-RT used
        to be a render-layer overlay only: 时间 bin、滑动平均、自动裁剪、行偏移校正 re-read the
        raw movie and silently dropped the denoising the user was looking at.
        """
        if not self.deepcad_blend_is_active():
            return None
        return {
            "weight": float(self.deepcad_weight() or 0.0),
            "movie": getattr(self, "deepcad_denoised_movie", None),
            "channels": tuple(getattr(self, "deepcad_denoised_channels", ()) or ()),
        }

    def blended_movie_inputs(self, movie, snapshot):
        """Merge-view pixels for a worker, using a snapshot taken by deepcad_blend_snapshot."""
        if snapshot is None or movie is None:
            return movie
        denoised = snapshot.get("movie")
        if denoised is None or np.asarray(denoised).shape != np.asarray(movie).shape:
            return movie
        return core.blend_movies(movie, denoised, snapshot["weight"])

    def blended_channel_inputs(self, channels, snapshot):
        """Per-channel pixels for a worker, using a snapshot taken by deepcad_blend_snapshot."""
        channels = tuple(channels)
        if snapshot is None or not channels:
            return channels
        denoised = snapshot.get("channels") or ()
        if len(denoised) != len(channels):
            return channels
        return core.blend_channel_movies(channels, denoised, snapshot["weight"])

    def clear_deepcad_cache(self):
        self.deepcad_denoised_movie = None
        self.deepcad_denoised_channels = ()
        self.deepcad_cache_movie_id = None
        self.deepcad_cache_invalid_start_frames = None
        self.deepcad_projection_cache = {}
        self.deepcad_last_preview_weight = None
        self.deepcad_running = False
        self.deepcad_running_token = None
        self.deepcad_last_error = ""
        self.deepcad_request_token += 1
        self._display_limits_cache = {}

    def on_deepcad_toggle(self):
        if self.deepcad_enabled_var.get():
            self.deepcad_last_error = ""
            self.ensure_deepcad_cache_async()
        else:
            self.deepcad_request_token += 1
            self.deepcad_running = False
            self.deepcad_running_token = None
        self.redraw(preserve_view=True)

    def on_deepcad_weight_edited(self):
        try:
            weight = float(self.deepcad_weight_var.get())
        except ValueError:
            return
        weight = max(0.0, min(1.0, weight))
        if self.deepcad_last_preview_weight is None or abs(weight - self.deepcad_last_preview_weight) > 1e-6:
            self.deepcad_last_preview_weight = weight
            self.redraw(preserve_view=True)

    def on_deepcad_weight_changed(self):
        self.deepcad_weight()
        self.redraw(preserve_view=True)

    def deepcad_temp_dir(self):
        return self.temp_work_dir("DeepCAD-RT")

    def run_deepcad_sources(
        self,
        channel_sources,
        movie,
        out_dir,
        invalid_start_frames,
        cancel_event,
    ):
        sources = tuple(channel_sources) or (movie,)
        denoised_channels = []
        logs = []
        for channel_index, source_movie in enumerate(sources, start=1):
            if cancel_event.is_set():
                raise TaskCancelled()
            denoised, log = core.run_deepcadrt_denoise(
                source_movie,
                str(out_dir),
                invalid_start_frames=invalid_start_frames,
            )
            denoised_channels.append(denoised)
            if log:
                logs.append(f"Ch{channel_index}:\n{log}")
        denoised_movie = core.two_photon_analysis_movie(tuple(denoised_channels))
        return (
            denoised_movie,
            tuple(denoised_channels) if channel_sources else (),
            "\n".join(logs),
        )

    def ensure_deepcad_cache_async(self):
        if not self.deepcad_enabled_var.get() or not self.require_movie():
            return
        if self.deepcad_cache_is_current() or self.deepcad_running or self.deepcad_last_error:
            return
        channel_sources = tuple(np.asarray(channel, dtype=np.float32).copy() for channel in self.channel_movies())
        movie = np.asarray(self.state.movie, dtype=np.float32).copy()
        movie_id = id(self.state.movie)
        invalid_start_frames = int(self.state.invalid_start_frames)
        self.deepcad_request_token += 1
        token = self.deepcad_request_token
        out_dir = self.deepcad_temp_dir()
        self.deepcad_running = True
        self.deepcad_running_token = token
        self.log("已加入任务流：DeepCAD-RT 深度学习降噪预览。")

        def worker(cancel_event):
            payload = {
                "token": token,
                "movie_id": movie_id,
                "invalid_start_frames": invalid_start_frames,
                "movie": None,
                "channels": (),
                "log": "",
                "error": "",
            }
            try:
                denoised_movie, denoised_channels, log = self.run_deepcad_sources(
                    channel_sources,
                    movie,
                    out_dir,
                    invalid_start_frames,
                    cancel_event,
                )
                payload.update({
                    "movie": denoised_movie,
                    "channels": denoised_channels,
                    "log": log,
                })
            except Exception as exc:
                payload["error"] = str(exc)
            if cancel_event.is_set():
                raise TaskCancelled()
            return payload

        def cancelled():
            if self.deepcad_running_token == token:
                self.deepcad_running = False
                self.deepcad_running_token = None
            self.log("已取消 DeepCAD-RT 降噪预览。")

        self.enqueue_task("DeepCAD-RT 降噪预览", worker, self._finish_deepcad_cache, on_cancel=cancelled)

    def _finish_deepcad_cache(self, payload):
        token = payload.get("token")
        current = (
            token == self.deepcad_request_token
            and payload.get("movie_id") == id(self.state.movie)
            and payload.get("invalid_start_frames") == self.state.invalid_start_frames
        )
        if self.deepcad_running_token == token:
            self.deepcad_running = False
            self.deepcad_running_token = None
        if not current:
            self.log("视频已经变化，已忽略过期的 DeepCAD-RT 预览结果。")
            return
        if payload.get("error"):
            self.deepcad_last_error = payload["error"]
            self.log(f"DeepCAD-RT 预览失败：{payload['error']}")
            return
        self.deepcad_denoised_movie = payload["movie"]
        self.deepcad_denoised_channels = tuple(payload.get("channels", ()) or ())
        self.deepcad_cache_movie_id = id(self.state.movie)
        self.deepcad_cache_invalid_start_frames = int(self.state.invalid_start_frames)
        self.deepcad_projection_cache = {}
        self.deepcad_last_preview_weight = self.deepcad_weight()
        self.log("DeepCAD-RT 预览缓存已就绪。")
        log = str(payload.get("log", "")).strip()
        if log:
            self.log(log[-800:])
        self.redraw(preserve_view=True)

    def display_image_for_render(self):
        img = self.state.display_image if self.state.display_image is not None else self.state.baseline_image
        if img is None:
            return img
        source = getattr(self, "display_source", ("custom", None))
        color = self.converted_color_image(source) if self.channel_pseudocolor_enabled() else None
        if color is not None:
            return self.render_image_for_display(color)
        if not self.deepcad_enabled_var.get():
            return self.render_image_for_display(img)
        if not self.deepcad_cache_is_current():
            return self.render_image_for_display(img)
        weight = self.deepcad_weight()
        if source[0] == "frame":
            frame = min(max(0, int(source[1])), self.deepcad_denoised_movie.shape[0] - 1)
            return self.render_image_for_display(core.blend_images(img, self.deepcad_denoised_movie[frame], weight))
        if source[0] == "projection":
            mode = source[1]
            mean_start = int(self.state.baseline_start_frame)
            mean_duration = int(self.state.baseline_duration_frames)
            cache_key = (
                mode,
                mean_start if mode == "mean" else 0,
                mean_duration if mode == "mean" else 0,
                int(self.state.invalid_start_frames),
                int(getattr(self.state, "invalid_end_frames", 0)),
            )
            if cache_key not in self.deepcad_projection_cache:
                self.deepcad_projection_cache[cache_key] = core.compute_projection(
                    self.deepcad_denoised_movie,
                    mode,
                    acceleration=self.acceleration(),
                    mean_start_frame=mean_start,
                    mean_duration_frames=mean_duration,
                    invalid_start_frames=self.state.invalid_start_frames,
                    invalid_end_frames=getattr(self.state, "invalid_end_frames", 0),
                )
            return self.render_image_for_display(core.blend_images(img, self.deepcad_projection_cache[cache_key], weight))
        return self.render_image_for_display(img)

    def converted_color_image(self, source):
        if not source:
            return None
        channel_movies = self.channel_movies()
        if channel_movies:
            colors = self.channel_colors()
            use_deepcad = self.deepcad_enabled_var.get() and self.deepcad_cache_is_current()
            denoised_channels = self.deepcad_denoised_channels if use_deepcad else ()
            weight = self.deepcad_weight() if use_deepcad else 0.0
            if source[0] == "frame":
                frame = min(max(0, int(source[1])), channel_movies[0].shape[0] - 1)
                cached_path, cached_frame, cached_image = self._converted_frame_cache
                cache_key = (
                    "channels",
                    tuple(id(movie) for movie in channel_movies),
                    tuple(id(movie) for movie in denoised_channels),
                    colors,
                    weight,
                )
                if cached_path == cache_key and cached_frame == frame:
                    return cached_image
                images = [movie[frame] for movie in channel_movies]
                if use_deepcad:
                    images = [
                        core.blend_images(raw, denoised[frame], weight)
                        for raw, denoised in zip(images, denoised_channels)
                    ]
                image = core.compose_channel_pseudocolor_rgb(images, colors)
                self._converted_frame_cache = (cache_key, frame, image)
                return image
            if source[0] == "projection":
                mode = source[1]
                mean_start = int(self.state.baseline_start_frame)
                mean_duration = int(self.state.baseline_duration_frames)
                cache_key = (
                    tuple(id(movie) for movie in channel_movies),
                    tuple(id(movie) for movie in denoised_channels),
                    colors,
                    weight,
                    mode,
                    mean_start if mode == "mean" else 0,
                    mean_duration if mode == "mean" else 0,
                    int(self.state.invalid_start_frames),
                    self.acceleration(),
                )
                if cache_key not in self._converted_projection_cache:
                    raw_projections = tuple(
                        core.compute_projection(
                            movie,
                            mode,
                            acceleration=self.acceleration(),
                            mean_start_frame=mean_start,
                            mean_duration_frames=mean_duration,
                            invalid_start_frames=self.state.invalid_start_frames,
                        )
                        for movie in channel_movies
                    )
                    projections = raw_projections
                    if use_deepcad:
                        denoised_projections = tuple(
                            core.compute_projection(
                                movie,
                                mode,
                                acceleration=self.acceleration(),
                                mean_start_frame=mean_start,
                                mean_duration_frames=mean_duration,
                                invalid_start_frames=self.state.invalid_start_frames,
                            )
                            for movie in denoised_channels
                        )
                        projections = tuple(
                            core.blend_images(raw, denoised, weight)
                            for raw, denoised in zip(raw_projections, denoised_projections)
                        )
                    self._converted_projection_cache[cache_key] = core.compose_channel_pseudocolor_rgb(projections, colors)
                return self._converted_projection_cache[cache_key]
            return None
        if source[0] != "frame" or not self.state.converted_color_avi_path:
            return None
        path = self.state.converted_color_avi_path
        frame = int(source[1])
        cached_path, cached_frame, cached_image = self._converted_frame_cache
        if cached_path == path and cached_frame == frame:
            return cached_image
        image = core.read_video_frame_rgb(path, frame)
        if image is not None:
            self._converted_frame_cache = (path, frame, image)
        return image

    def check_cuda_status_quick(self):
        self.log(f"计算加速后端：{core.acceleration_label(self.acceleration())}")

    def check_cuda_status(self):
        try:
            status = core.cuda_status(check_neuroseg3=True)
            lines = [
                f"主 dF/F GPU (CuPy)：{'可用' if status['cupy_available'] else '不可用'} {status['cupy_device']}",
                f"主 Python torch CUDA：{'可用' if status['torch_cuda_available'] else '不可用'} {status['torch_device']}",
                f"OpenCV CUDA 设备数：{status['opencv_cuda_devices']}",
                f"NeuroSeg3 CUDA：{'可用' if status['neuroseg3_cuda_available'] else '不可用'} {status['neuroseg3_device']}",
                f"快速 ROI：{self.fast_roi_backend_summary()}",
            ]
            message = "\n".join(lines)
            self.log(message.replace("\n", " | "))
            messagebox.showinfo("CUDA 状态", message)
        except Exception as exc:
            messagebox.showerror("CUDA 状态", str(exc))

    def fast_roi_backend_summary(self) -> str:
        """Describe the backend fast ROI would actually use, without raising."""
        try:
            backend = core.fast_roi_backend("auto")
            return f"{backend['label']}｜{backend['reason']}"
        except Exception as exc:  # noqa: BLE001 - a status line must never break the dialog
            return f"当前不可用：{exc}"

    def install_gpu_addon(self):
        """One-click install of the optional unified GPU extension, with live progress."""
        if core.GPU_WORKER_EXE.is_file():
            message = (
                f"统一 GPU 扩展已安装：\n{core.GPU_ADDON_DIR}\n\n"
                "快速 ROI 会在检测到可用 CUDA 设备时自动使用它；"
                "如需更新到新版本，请先删除该目录再重新安装。"
            )
            self.log("统一 GPU 扩展已安装。")
            messagebox.showinfo("GPU 扩展", message)
            return
        application_dir = (
            Path(sys.executable).resolve().parent if core.IS_FROZEN else Path(core.PROJECT_DIR)
        )
        started = messagebox.askyesno(
            "安装 GPU 扩展",
            "统一 GPU 扩展为 DeepCAD-RT 降噪与快速 ROI 的 CUDA 加速提供 GPU 后端，"
            "压缩包约 2.5 GB，安装后占用约 3.7 GB 磁盘空间。\n\n"
            f"目标目录：{core.GPU_ADDON_DIR}\n"
            "下载地址会缓存在 ProgramData，重复安装不再重新下载。\n\n"
            "是否现在下载并安装？（不安装也可以，快速 ROI 仍能以 CPU 运行）",
        )
        if not started:
            self.log("已取消 GPU 扩展安装；快速 ROI 继续使用 CPU。")
            return

        def report(message):
            self.post_ui_callback(self.log, f"[GPU 扩展] {message}")

        def worker(_cancel_event):
            import machine_setup

            report(f"开始安装，目标目录：{application_dir}")
            return machine_setup.ensure_gpu_addon(application_dir, progress=report)

        def finish(result):
            ok, message = result
            if ok:
                self.log(f"GPU 扩展安装完成：{message}")
                self.log(f"快速 ROI 后端：{self.fast_roi_backend_summary()}")
                messagebox.showinfo(
                    "GPU 扩展",
                    f"{message}\n\nDeepCAD-RT 降噪与快速 ROI 的 CUDA 加速现已可用。",
                )
            else:
                self.log(f"GPU 扩展安装未完成：{message}")
                messagebox.showerror(
                    "GPU 扩展",
                    f"{message}\n\n快速 ROI 仍可使用 CPU 推理；"
                    "也可在命令行运行 check_backends.bat /update-gpu 查看详细错误输出。",
                )

        self.enqueue_task("安装 GPU 扩展", worker, finish, cancellable=False)

    def require_movie(self):
        if self.state.movie is None:
            messagebox.showwarning("尚未打开视频", "请先打开视频。")
            return False
        return True

    # ---- 有序操作缓存：跑完一步就落盘一步，界面与后续操作都以"当前步"为准 ----
    def cache_log(self, message):
        """Step-cache notes can be emitted from a worker thread, so route them through the UI queue."""
        self.post_ui_callback(self.log, message)

    def step_cache_root(self):
        settings = load_user_settings() or {}
        root = str(settings.get("step_cache_dir", "") or "").strip()
        return Path(root) if root else None

    def step_cache_entries(self):
        return core.step_cache_entries(self.step_cache)

    def current_step_entry(self):
        entries = self.step_cache_entries()
        if not entries:
            return None
        if self.step_cache_current is not None:
            for entry in entries:
                if int(entry.get("step", -1)) == int(self.step_cache_current):
                    return entry
        return entries[-1]

    def setup_step_cache(self, *, source_path, channels, colors, fs, kind="载入原始数据"):
        """Create or reuse this dataset's cache folder and record the imported data as step 0."""
        channels = tuple(movie for movie in channels if movie is not None)
        self.step_cache = None
        self.step_cache_current = None
        self.step_cache_selected = None
        self.step_cache_error = ""
        if not channels:
            return None
        cache_dir = core.step_cache_dir_for_source(source_path, root=self.step_cache_root())
        writable, reason = core.ensure_step_cache_writable(cache_dir)
        self.step_cache_dir = cache_dir
        if not writable:
            self.step_cache_error = reason
            self.cache_log(f"操作缓存文件夹不可写，本次只在内存里处理：{cache_dir}（{reason}）")
            return None
        existing = core.read_step_cache(cache_dir)
        if existing is not None and core.step_cache_entries(existing):
            self.step_cache = existing
            entries = core.step_cache_entries(existing)
            self.step_cache_current = int(entries[-1].get("step", 0))
            self.cache_log(f"沿用已有操作缓存：{cache_dir.name}，已记录 {len(entries)} 步，新步骤继续追加编号。")
            orphans = core.prune_orphan_step_files(cache_dir, existing)
            if orphans:
                self.cache_log(f"已清理 {len(orphans)} 个未入库的缓存文件（中断或被丢弃的写入）：{', '.join(orphans)}")
            return existing
        manifest = core.init_step_cache(
            cache_dir, source_path=source_path, fs=fs, channel_colors=colors
        )
        entry = core.record_step_cache(
            cache_dir,
            manifest,
            step_id=core.next_step_id(manifest),
            label=kind,
            kind="load",
            channels=channels,
            colors=colors,
            fs=fs,
        )
        self.step_cache = manifest
        self.step_cache_current = int(entry["step"])
        self.cache_log(f"操作缓存已建立：{cache_dir}")
        self.cache_log(
            f"第{int(entry['step']):03d}步＝{kind}：{entry['channel_count']} 通道 × "
            f"{'x'.join(str(int(v)) for v in entry['shape'])}，{int(entry['bytes']):,} B（无损 float32 BigTIFF）"
        )
        return manifest

    def next_cache_step_id(self):
        """Step number and parent a cache write would claim right now, or None with no cache."""
        if self.step_cache is None or self.step_cache_dir is None:
            return None
        parent = self.current_step_entry()
        return {
            "cache_step": core.next_step_id(self.step_cache),
            "cache_parent": int(parent["step"]) if parent and parent.get("step") is not None else None,
        }

    def prepare_cache_step(self, label, channels, source_id=None):
        """Reserve a step number and stream its data out. Call from the worker thread only.

        Returns {} when there is no cache folder, when there is nothing to write, or when
        `source_id` no longer identifies the displayed movie — a result that is already
        stale must not be numbered or written.
        """
        if self.step_cache is None or self.step_cache_dir is None:
            return {}
        movies = tuple(movie for movie in channels if movie is not None)
        if not movies:
            return {}
        if source_id is not None and source_id != id(self.state.movie):
            self.cache_log(f"当前视频已在处理期间改变，本步不写入缓存：{label}")
            return {}
        preview = self.next_cache_step_id()
        try:
            files = core.save_step_channels(self.step_cache_dir, preview["cache_step"], label, movies)
        except Exception as exc:
            self.step_cache = None
            self.step_cache_error = f"{type(exc).__name__}: {exc}"
            self.cache_log(f"操作缓存写入失败，本次结果只保留在内存：{self.step_cache_error}")
            return {}
        return {**preview, "cache_files": files}

    def queue_cache_step(self, label, channels, kind="处理", parameters=None):
        """Persist a step whose data is already in memory (a mutation done on the UI thread).

        The TIFF write is queued as its own task so it runs between the neighbouring steps
        and never blocks Tk.
        """
        if self.step_cache is None or self.step_cache_dir is None:
            return
        movies = tuple(np.asarray(movie, dtype=np.float32) for movie in channels if movie is not None)
        if not movies:
            return

        def worker(_cancel_event):
            return self.prepare_cache_step(label, movies)

        def finish(result):
            self.commit_cache_step(label, result, channels=movies, kind=kind, parameters=parameters)

        self.enqueue_task(f"缓存：{label}", worker, finish)

    def discard_cache_step(self, result):
        """Drop files a worker wrote for a step whose in-memory result turned out to be stale."""
        files = tuple(result.get("cache_files", ()) or ())
        if not files or self.step_cache_dir is None:
            return
        for name in files:
            try:
                (self.step_cache_dir / name).unlink(missing_ok=True)
            except OSError:
                pass

    def commit_cache_step(self, label, result, *, channels, kind="处理", parameters=None, workflow_step=None):
        """Append the step record once the data files are already on disk."""
        step_id = result.get("cache_step")
        files = tuple(result.get("cache_files", ()) or ())
        if self.step_cache is None or step_id is None or not files:
            return None
        if parameters is None:
            parameters = result.get("cache_parameters")
        if workflow_step is None:
            workflow_step = result.get("cache_workflow_step")
        try:
            entry = core.record_step_cache(
                self.step_cache_dir,
                self.step_cache,
                step_id=step_id,
                label=label,
                kind=kind,
                channels=channels,
                colors=self.channel_colors(),
                parent=result.get("cache_parent"),
                parameters=parameters,
                workflow_step=workflow_step,
                deepcad_weight=float(result.get("deepcad_weight", 0.0) or 0.0),
                fs=float(self.state.fs or 0.0),
                has_channels=bool(len(channels) > 1 or self.channel_movies()),
                files=files,
            )
        except Exception as exc:
            self.step_cache = None
            self.step_cache_error = f"{type(exc).__name__}: {exc}"
            self.log(f"操作缓存记录失败，后续步骤只保留在内存：{self.step_cache_error}")
            return None
        self.step_cache_current = int(entry["step"])
        self.log(f"已缓存第{int(entry['step']):03d}步：{label} → {', '.join(entry['files'])}")
        return entry

    def step_cache_rows(self):
        rows = []
        current = self.step_cache_current
        for entry in self.step_cache_entries():
            shape = list(entry.get("shape") or ())
            step_id = int(entry.get("step", -1))
            weight = float(entry.get("deepcad_weight", 0.0) or 0.0)
            label = str(entry.get("label", ""))
            if weight > 0.0:
                label = f"{label}（含降噪 {weight:g}）"
            if current is not None and step_id == int(current):
                label = f"{label} ←当前"
            rows.append(
                {
                    "step": step_id,
                    "label": label,
                    "frames": int(entry.get("frame_count") or (shape[0] if shape else 0)),
                    "megabytes": f"{int(entry.get('bytes', 0) or 0) / (1024 * 1024):.1f}",
                }
            )
        return rows

    def show_step_cache_panel(self):
        if self.step_cache is None:
            reason = f"（{self.step_cache_error}）" if self.step_cache_error else ""
            self.log(f"当前没有操作缓存记录{reason}。打开视频后，每个处理步骤都会按顺序存成缓存。")
            return
        rows = self.step_cache_rows()
        total = core.step_cache_total_bytes(self.step_cache_dir, self.step_cache)
        description = (
            f"缓存文件夹：{self.step_cache_dir}\n"
            f"共 {len(rows)} 步，占 {total / (1024 * 1024):.1f} MB。"
            "列表按执行顺序编号，选中某一步后可把它设为当前视频，之后的操作就从这一步接着跑。"
        )
        self.show_parameter_panel(
            "操作缓存步骤",
            [
                {
                    "type": "step_table",
                    "rows": rows,
                    "on_select": self.select_step_cache_row,
                    "selected_index": self.step_cache_selected,
                },
                {"type": "action", "text": "设为当前视频", "command": self.apply_selected_step_cache},
                {"type": "action", "text": "打开缓存文件夹", "command": self.open_step_cache_folder},
            ],
            description=description,
            panel_id="step_cache",
        )

    def select_step_cache_row(self, step_id):
        self.step_cache_selected = int(step_id)

    def open_step_cache_folder(self):
        folder = Path(self.step_cache_dir) if self.step_cache_dir else None
        if folder is None or not folder.exists():
            self.log("缓存文件夹还不存在。")
            return
        try:
            os.startfile(str(folder))
        except Exception as exc:
            self.log(f"无法打开缓存文件夹：{type(exc).__name__}: {exc}")

    def apply_selected_step_cache(self):
        if self.step_cache_selected is None:
            self.log("请先在缓存步骤列表里选中一步。")
            return
        self.make_step_cache_current(self.step_cache_selected)

    def make_step_cache_current(self, step_id):
        entry = next(
            (item for item in self.step_cache_entries() if int(item.get("step", -1)) == int(step_id)),
            None,
        )
        if entry is None:
            self.log(f"找不到缓存步骤 {step_id}。")
            return
        has_channels = bool(entry.get("has_channels", True))
        colors = tuple(entry.get("channel_colors") or ())
        fs = float(entry.get("fs") or self.state.fs or 0.0)
        projection_mode = self.projection_mode.get()
        acceleration = self.acceleration()
        baseline_start = int(self.state.baseline_start_frame)
        baseline_duration = int(self.state.baseline_duration_frames)
        invalid_start = int(self.state.invalid_start_frames)
        invalid_end = int(getattr(self.state, "invalid_end_frames", 0))
        label = f"切换到缓存步骤 {int(step_id):03d}：{entry.get('label', '')}"

        def worker(cancel_event):
            channels = core.load_step_channels(self.step_cache_dir, entry)
            movie = core.two_photon_analysis_movie(channels) if has_channels else channels[0]
            if cancel_event.is_set():
                raise TaskCancelled()
            baseline = core.baseline_from_frames(
                movie, baseline_start, baseline_duration, invalid_start_frames=invalid_start
            )
            projection = core.compute_projection(
                movie,
                projection_mode,
                acceleration=acceleration,
                mean_start_frame=baseline_start,
                mean_duration_frames=baseline_duration,
                invalid_start_frames=invalid_start,
                invalid_end_frames=invalid_end,
            )
            return {
                "channels": channels if has_channels else (movie,),
                "movie": movie,
                "baseline": baseline,
                "projection": projection,
                "has_channels": has_channels,
                "colors": colors,
                "fs": fs,
            }

        def finish(result):
            self.push_history(label)
            self.state.movie = result["movie"]
            self.state.converted_channel_movies = tuple(result["channels"]) if result["has_channels"] else ()
            self.state.channel_colors = tuple(result["colors"]) if result["has_channels"] else ()
            self.state.fs = result["fs"]
            self.state.baseline_image = result["baseline"]
            self.state.display_image = result["projection"]
            self.state.dff_movie = None
            self.state.traces = None
            self.display_source = ("projection", projection_mode)
            self._converted_frame_cache = (None, None, None)
            self._converted_projection_cache = {}
            self.clear_deepcad_cache()
            self.mark_movie_changed()
            self.step_cache_current = int(step_id)
            self.step_cache_selected = int(step_id)
            self.update_frame_controls()
            self.update_channel_color_buttons()
            self.redraw(preserve_view=False)
            self.log(
                f"{label} 完成：当前数据 {result['movie'].shape}，"
                f"后续操作将接着这一步（缓存共 {len(self.step_cache_entries())} 步）。"
            )

        self.enqueue_task(label, worker, finish)

    def push_history(self, label, include_rois=False):
        if self.state.movie is not None:
            channel_snapshot = tuple(np.asarray(movie).copy() for movie in self.state.converted_channel_movies)
            entry = (label, self.state.movie.copy(), channel_snapshot, tuple(self.state.channel_colors))
            if include_rois:
                roi_snapshot = tuple(np.asarray(mask, dtype=bool).copy() for mask in self.state.roi_masks)
                name_snapshot = tuple(self.state.roi_names)
                metadata_snapshot = tuple(dict(item) for item in self.state.roi_metadata)
                entry += (roi_snapshot, name_snapshot, metadata_snapshot)
            self.state.history.append(entry)
            if len(self.state.history) > 12:
                self.state.history.pop(0)

    @staticmethod
    def roi_source_kind(source):
        text = str(source).lower()
        if "caiman" in text:
            return "caiman"
        if "快速" in text or "fast" in text or "neuroseg" in text:
            return "fast"
        if "atlas" in text or "图谱" in text or "neuroalign" in text:
            return "atlas"
        if "文件" in text or "load" in text:
            return "loaded"
        return "loaded"

    def next_roi_base_name(self, metadata=None):
        values = self.state.roi_metadata if metadata is None else metadata
        maximum = 0
        for item in values:
            name = str(item.get("base_name", "")).rstrip("*")
            if name.startswith("ROI") and name[3:].isdigit():
                maximum = max(maximum, int(name[3:]))
        return f"ROI{maximum + 1}"

    @staticmethod
    def roi_sequence_name_parts(name):
        text = str(name).rstrip("*")
        for prefix in ("CaImAn_ROI", "Fast_ROI", "NS3_ROI", "AtlasROI", "ROI"):
            suffix = text[len(prefix):] if text.startswith(prefix) else ""
            if suffix.isdigit() and int(suffix) > 0:
                return prefix, int(suffix)
        return None

    def shift_roi_sequence_after_deletion(self, deleted_index, deleted_name):
        deleted_parts = self.roi_sequence_name_parts(deleted_name)
        if deleted_parts is None:
            return
        deleted_prefix, _deleted_number = deleted_parts
        for item in self.state.roi_metadata[int(deleted_index):]:
            parts = self.roi_sequence_name_parts(item.get("base_name", ""))
            if parts is None or parts[0] != deleted_prefix:
                continue
            prefix, number = parts
            item["base_name"] = f"{prefix}{max(1, number - 1)}"

    def sync_roi_names(self):
        existing = list(self.state.roi_metadata)
        metadata = []
        for index in range(len(self.state.roi_masks)):
            fallback_name = self.next_roi_base_name(metadata)
            item = roi_fit.normalized_roi_metadata(
                existing[index] if index < len(existing) else None,
                "loaded",
                fallback_name,
            )
            metadata.append(item)
        self.state.roi_metadata = metadata
        self.state.roi_names = [roi_fit.display_roi_name(item) for item in metadata]

    def ensure_global_roi(self):
        if self.state.roi_masks:
            return False
        full_roi = np.ones(self.state.movie.shape[1:], dtype=bool)
        metadata = [{"source": "loaded", "base_name": "Global_ROI"}]
        self.set_rois([full_roi], source="全局 ROI", names=["Global_ROI"], metadata=metadata)
        self.log("未选择 ROI，已自动使用全画面全局 ROI。")
        return True

    def set_rois(self, masks, source="ROI", names=None, metadata=None):
        source_kind = self.roi_source_kind(source)
        masks, display_names, metadata_values = roi_fit.normalize_roi_collection(
            masks,
            names=names,
            metadata=metadata,
            source=source_kind,
        )
        self.state.roi_masks = list(masks)
        self.state.roi_names = list(display_names)
        self.state.roi_metadata = [dict(item) for item in metadata_values]
        self.state.roi_revision += 1
        self.state.traces = None
        self.redraw()
        if self.state.roi_masks:
            if names is not None and len(names) == len(self.state.roi_masks):
                self.log(f"{source}：已载入 {len(self.state.roi_masks)} 个 ROI，并保留原名称。")
            else:
                self.log(f"{source}：已载入 {len(self.state.roi_masks)} 个 ROI，并重新编号为 ROI1-ROI{len(self.state.roi_masks)}。")
        else:
            self.log(f"{source}：未载入 ROI。")
        self.refresh_roi_list_if_visible()

    def mark_rois_changed(self):
        self.sync_roi_names()
        self.state.roi_revision += 1
        self.state.traces = None
        self.refresh_roi_list_if_visible()

    def recompute_baseline_image(self):
        if self.state.movie is None:
            return None
        self.state.baseline_image = core.baseline_from_frames(
            self.state.movie,
            self.state.baseline_start_frame,
            self.state.baseline_duration_frames,
            invalid_start_frames=self.state.invalid_start_frames,
        )
        self.state.dff_movie = None
        return self.state.baseline_image

    def queue_movie_view_refresh(self, label="刷新视频预览", preserve_view=False, on_complete=None):
        if self.state.movie is None:
            return None
        baseline_start = int(self.state.baseline_start_frame)
        baseline_duration = int(self.state.baseline_duration_frames)
        invalid_start_frames = int(self.state.invalid_start_frames)
        invalid_end_frames = int(getattr(self.state, "invalid_end_frames", 0))
        projection_mode = self.projection_mode.get()
        acceleration = self.acceleration()

        def worker(cancel_event):
            source_id = id(self.state.movie)
            movie = np.asarray(self.state.movie, dtype=np.float32)
            baseline = core.baseline_from_frames(
                movie,
                baseline_start,
                baseline_duration,
                invalid_start_frames=invalid_start_frames,
                invalid_end_frames=invalid_end_frames,
            )
            if cancel_event.is_set():
                raise TaskCancelled()
            projection = core.compute_projection(
                movie,
                projection_mode,
                acceleration=acceleration,
                mean_start_frame=baseline_start,
                mean_duration_frames=baseline_duration,
                invalid_start_frames=invalid_start_frames,
                invalid_end_frames=invalid_end_frames,
            )
            if cancel_event.is_set():
                raise TaskCancelled()
            return source_id, baseline, projection

        def finish(result):
            source_id, baseline, projection = result
            if source_id != id(self.state.movie):
                self.log(f"已忽略过期的预览结果：{label}")
                return
            self.state.baseline_image = baseline
            self.state.dff_movie = None
            self.state.display_image = projection
            self.display_source = ("projection", projection_mode)
            if not preserve_view:
                self._view_limits = None
                self._view_is_fit = True
            if self.deepcad_enabled_var.get():
                self.ensure_deepcad_cache_async()
            self.redraw(preserve_view=preserve_view)
            if on_complete is not None:
                on_complete()

        return self.enqueue_task(label, worker, finish)

    def undo(self):
        if not self.state.history:
            self.log("没有可撤销的操作。")
            return
        entry = self.state.history.pop()
        label, movie = entry[0], entry[1]
        self.state.movie = movie
        self.mark_movie_changed()
        if len(entry) > 2:
            self.state.converted_channel_movies = tuple(entry[2])
        if len(entry) > 3:
            self.state.channel_colors = tuple(entry[3])
        if len(entry) > 6:
            self.state.roi_masks = [np.asarray(mask, dtype=bool).copy() for mask in entry[4]]
            self.state.roi_names = list(entry[5])
            self.state.roi_metadata = [dict(item) for item in entry[6]]
            self.state.roi_revision += 1
            self.state.traces = None
            self.highlighted_roi_index = None
        self._converted_frame_cache = (None, None, None)
        self._converted_projection_cache = {}
        self.clear_deepcad_cache()
        self.update_frame_controls()
        self.update_channel_color_buttons()
        self.queue_movie_view_refresh("刷新撤销后预览")
        self.refresh_roi_list_if_visible()
        self.log(f"已撤销：{label}")
        if self.step_cache is not None:
            self.log("撤销只回到内存快照；缓存文件夹仍保留全部步骤，可在“缓存步骤”里选中任意一步设为当前。")

    def reset_loaded_movie_view(self, fs, preserve_view=False):
        self.clear_channel_render_cache()
        self.clear_deepcad_cache()
        self.fs_var.set(f"{float(fs):.6g}")
        self.apply_protocol(update_baseline=False)
        self.state.baseline_image = None
        self.state.dff_movie = None
        self.update_frame_controls()
        self.update_channel_color_buttons()
        self.queue_movie_view_refresh("生成视频预览", preserve_view=preserve_view)

    def append_channel_movies(self, new_movies, fs, source_label, import_bit_depth=None):
        new_movies = tuple(np.asarray(movie, dtype=np.float32) for movie in new_movies if movie is not None)
        if not new_movies:
            raise ValueError("没有载入任何通道视频。")
        existing_channels = self.channel_movies()
        existing_colors = list(self.channel_colors())
        import_bit_depth = import_bit_depth or getattr(self.state, "import_bit_depth", "auto")
        if not existing_channels and self.state.movie is not None:
            existing_channels = (np.asarray(self.state.movie, dtype=np.float32),)
            existing_colors = ["gray"]
        if len(existing_channels) + len(new_movies) > MAX_CHANNELS:
            raise ValueError(f"最多支持 {MAX_CHANNELS} 个通道。")
        if existing_channels:
            expected_shape = existing_channels[0].shape
            for movie in new_movies:
                if movie.shape != expected_shape:
                    raise ValueError(f"通道尺寸不一致：需要 {expected_shape}，实际为 {movie.shape}")
            combined = existing_channels + new_movies
            self.state.converted_channel_movies = combined
            self.state.channel_colors = tuple(existing_colors + ["gray"] * len(new_movies))
            self.state.movie = core.two_photon_analysis_movie(combined)
            self.mark_movie_changed()
            self.state.import_bit_depth = import_bit_depth
            self.state.converted_color_avi_path = ""
            self.state.converted_channel_avi_paths = ()
            self.state.converted_source_folder = source_label
            if abs(float(fs) - float(self.state.fs)) > 1e-6:
                self.log(f"新增通道帧率为 {float(fs):.3g} Hz；当前视频帧率仍为 {self.state.fs:.3g} Hz。")
            self.reset_loaded_movie_view(self.state.fs, preserve_view=False)
            self.log(f"已从 {source_label} 添加 {len(new_movies)} 个通道；当前通道数={len(combined)}。")
            self.queue_cache_step(
                f"新增{len(new_movies)}个通道", combined, kind="通道",
                parameters={"source": str(source_label), "channel_count": len(combined)},
            )
            return
        self.release_movie_resources()
        self.state = core.AnalysisState(
            movie=core.two_photon_analysis_movie(new_movies),
            converted_channel_movies=new_movies,
            channel_colors=tuple("gray" for _ in new_movies),
            fs=float(fs),
            source_path=source_label,
            import_bit_depth=import_bit_depth,
            converted_source_folder=source_label,
        )
        self.mark_movie_changed()
        self.reset_loaded_movie_view(fs, preserve_view=False)
        self.log(f"已从 {source_label} 载入 {len(new_movies)} 个通道：{self.state.movie.shape}，帧率={float(fs):.3g} Hz")

    def _show_source_picker_panel(self, append=False):
        title = "添加通道数据" if append else "打开数据"
        file_label = "选择通道视频/成像文件" if append else "选择视频/成像文件"
        folder_label = "选择通道双光子文件夹" if append else "选择双光子数据文件夹"
        self.show_parameter_panel(
            title,
            [
                {
                    "type": "note",
                    "text": "从文件载入视频、TIFF 或 TDMS；从文件夹载入双光子原始数据。",
                },
                {
                    "type": "buttons",
                    "columns": 1,
                    "actions": (
                        (file_label, lambda: self._pick_movie_source("file", append)),
                        (folder_label, lambda: self._pick_movie_source("folder", append)),
                    ),
                },
            ],
            cancel_command=self.clear_parameter_panel,
        )

    def _pick_movie_source(self, selection, append=False):
        if selection == "folder":
            path = filedialog.askdirectory(title="选择通道数据文件夹" if append else "选择双光子数据文件夹")
        else:
            path = filedialog.askopenfilename(
                title="选择通道视频文件" if append else "选择视频文件",
                filetypes=[("视频/成像数据", "*.tif *.tiff *.avi *.mp4 *.mov *.mkv *.tdms"), ("所有文件", "*.*")],
            )
        if not path:
            return
        path_obj = Path(path)
        if path_obj.is_dir() or path_obj.suffix.lower() == ".tdms":
            folder = path_obj if path_obj.is_dir() else path_obj.parent
            self.open_two_photon_folder(folder, append=append)
            return
        import_depth = self.import_bit_depth()
        if append:
            def finish(result):
                movie, fs = result
                self.append_channel_movies((movie,), fs, str(path_obj), import_bit_depth=import_depth)

            self.run_worker("载入附加通道", lambda: core.load_movie(path, bit_depth=import_depth), finish)
            return

        def finish(result):
            movie, fs = result
            self.release_movie_resources()
            self.state = core.AnalysisState(
                movie=movie,
                converted_channel_movies=(movie,),
                channel_colors=("gray",),
                fs=fs,
                source_path=path,
                import_bit_depth=import_depth,
            )
            self.mark_movie_changed()
            self.reset_loaded_movie_view(fs, preserve_view=False)
            self.log(f"已载入 {Path(path).name}：{movie.shape}，帧率={fs:.3g} Hz，导入位深={import_depth}")
            self.run_worker(
                "建立操作缓存",
                lambda: self.setup_step_cache(
                    source_path=path,
                    channels=tuple(self.channel_movies()) or (movie,),
                    colors=self.channel_colors(),
                    fs=fs,
                ),
                None,
            )
            self.task_controller.reset_history_for_new_dataset()
            self.render_task_flow(force=True)

        self.run_worker("载入视频数据", lambda: core.load_movie(path, bit_depth=import_depth), finish)

    def open_movie(self):
        self._show_source_picker_panel(append=False)

    def add_channel_data(self):
        self._show_source_picker_panel(append=True)

    def open_two_photon_folder(self, folder, append=False):
        folder = Path(folder)
        if not core.is_two_photon_folder(folder):
            messagebox.showerror("打开文件夹失败", f"无法识别为双光子数据文件夹：\n{folder}")
            return
        out_dir = self.temp_work_dir("TwoPhotonConverter") / f"{folder.name}_{int(time.time())}_{random.randint(1000, 9999)}"
        action = "正在从文件夹添加通道" if append else "正在转换双光子数据文件夹"
        self.log(f"{action}：{folder}")

        def target():
            return core.convert_two_photon_folder_to_movie(folder, out_dir)

        self.run_worker("双光子数据转换", target, lambda result: self._finish_two_photon_folder(result, append=append))

    def _finish_two_photon_folder(self, result, append=False):
        if append:
            try:
                self.append_channel_movies(result.channel_movies, result.fs, str(result.source_folder), import_bit_depth="16-bit")
            except Exception as exc:
                messagebox.showerror("添加通道失败", str(exc))
            return
        self.release_movie_resources()
        self.state = core.AnalysisState(
            movie=result.movie,
            converted_channel_movies=result.channel_movies,
            channel_colors=tuple("gray" for _ in result.channel_movies),
            fs=result.fs,
            source_path=str(result.source_folder),
            import_bit_depth="16-bit",
            converted_color_avi_path=str(result.color_avi_path) if result.color_avi_path else "",
            converted_channel_avi_paths=tuple(str(path) for path in result.channel_avi_paths),
            converted_source_folder=str(result.source_folder),
        )
        self.mark_movie_changed()
        self.reset_loaded_movie_view(result.fs, preserve_view=False)
        self.show_frame(0)
        self.task_controller.reset_history_for_new_dataset()
        self.render_task_flow(force=True)
        channels = ", ".join(result.protocol.channels)
        self.log(
            f"已转换 {result.source_folder.name}：{result.frames} 帧，"
            f"{result.protocol.width}x{result.protocol.height}，{result.fs:.3g} Hz，通道={channels}。"
            "默认以灰度显示和保存；可在“视图”的通道色块中选择伪彩。"
        )
        self.run_worker(
            "建立操作缓存",
            lambda: self.setup_step_cache(
                source_path=str(result.source_folder),
                channels=tuple(self.channel_movies()),
                colors=self.channel_colors(),
                fs=result.fs,
            ),
            None,
        )
        if getattr(result, "interlacing_search_range", 0):
            self.log(
                f"双光子图像行偏移校正：估计偏移={int(result.interlacing_shift_px)} px "
                f"（搜索范围 +/-{int(result.interlacing_search_range)} px），已应用于全部通道。"
            )

    def open_stimulus(self):
        path = filedialog.askopenfilename(title="选择刺激数据", filetypes=[("刺激数据", "*.txt *.csv *.dat"), ("所有文件", "*.*")])
        if not path:
            return

        def finish(info):
            self.state.stimulus = info.signal
            if info.fs is not None and info.fs > 0:
                self.state.stimulus_fs = float(info.fs)
                self.stim_fs_var.set(f"{info.fs:.6g}")
            column = f"，列={info.column_name}" if info.column_name else ""
            fs_note = f"，刺激采样率={self.state.stimulus_fs:.6g} Hz" if self.state.stimulus_fs > 0 else ""
            self.log(f"已载入刺激数据 {Path(path).name}：{self.state.stimulus.size} 个采样点{column}{fs_note}")

        self.run_worker("载入刺激数据", lambda: core.read_stimulus_file_info(path), finish)

    def apply_protocol(self, update_baseline=True):
        try:
            old_baseline = (
                self.state.invalid_start_frames,
                self.state.invalid_end_frames,
                self.state.baseline_start_frame,
                self.state.baseline_duration_frames,
            )
            self.state.fs = float(self.fs_var.get())
            self.state.stimulus_fs = float(self.stim_fs_var.get())
            invalid_start_frames = int(round(float(self.invalid_start_frames_var.get())))
            invalid_end_frames = int(round(float(self.invalid_end_frames_var.get())))
            baseline_start_frame = int(round(float(self.baseline_start_var.get())))
            baseline_duration_frames = int(round(float(self.baseline_duration_var.get())))
            if invalid_start_frames < 0 or invalid_end_frames < 0 or baseline_start_frame < 0 or baseline_duration_frames < 0:
                raise ValueError("无效起始帧数、无效尾帧数、基线起始帧和持续帧数必须大于或等于 0")
            if self.state.movie is not None and invalid_start_frames + invalid_end_frames >= self.state.movie.shape[0]:
                raise ValueError(
                    f"无效帧范围 {invalid_start_frames}+{invalid_end_frames} 必须小于视频总帧数 {self.state.movie.shape[0]}"
                )
            self.state.invalid_start_frames = invalid_start_frames
            self.state.invalid_end_frames = invalid_end_frames
            self.state.baseline_start_frame = baseline_start_frame
            self.state.baseline_duration_frames = baseline_duration_frames
            self.state.pre_trigger_s = float(self.pre_trigger_var.get())
            self.state.post_trigger_s = float(self.post_trigger_var.get())
            baseline_changed = old_baseline != (
                self.state.invalid_start_frames,
                self.state.invalid_end_frames,
                self.state.baseline_start_frame,
                self.state.baseline_duration_frames,
            )
            if baseline_changed:
                self.state.baseline_image = None
                self.state.dff_movie = None
                self.state.traces = None
                self._converted_projection_cache = {}
            if old_baseline[:2] != (self.state.invalid_start_frames, self.state.invalid_end_frames):
                self.clear_deepcad_cache()
            if update_baseline and self.state.movie is not None:
                self.queue_movie_view_refresh("应用实验协议", preserve_view=False)
            if self.state.baseline_duration_frames > 0:
                end_frame = None
                effective_baseline_start = max(
                    self.state.invalid_start_frames,
                    self.state.baseline_start_frame,
                )
                if self.state.movie is not None:
                    valid_end = self.state.movie.shape[0] - self.state.invalid_end_frames
                    end_frame = min(valid_end, effective_baseline_start + self.state.baseline_duration_frames) - 1
                if end_frame is None:
                    self.log("实验协议已应用；dF/F 基线使用所选帧窗口的均值。")
                else:
                    self.log(
                        "实验协议已应用；"
                        f"dF/F 基线使用第 {effective_baseline_start}-{end_frame} 帧的均值。"
                    )
            else:
                notes = []
                if self.state.invalid_start_frames:
                    notes.append(f"前 {self.state.invalid_start_frames} 个")
                if self.state.invalid_end_frames:
                    notes.append(f"后 {self.state.invalid_end_frames} 个")
                valid_note = f"（已排除{'和'.join(notes)}无效帧）" if notes else ""
                self.log(f"实验协议已应用；dF/F 基线使用有效视频的第 25 百分位{valid_note}。")
        except Exception as exc:
            messagebox.showerror("应用实验协议失败", str(exc))

    def apply_protocol_values(self, protocol):
        """Write remapped frame-based protocol entries back to the panel and state.

        Time-axis operations such as the temporal Bin mean change the frame
        numbering, so the protocol variables have to follow the new movie or the
        next manual analysis would read stale frame indices.
        """
        self.fs_var.set(f"{float(protocol['fs']):.6g}")
        self.invalid_start_frames_var.set(str(int(protocol["invalid_start_frames"])))
        self.invalid_end_frames_var.set(str(int(protocol["invalid_end_frames"])))
        self.baseline_start_var.set(str(int(protocol["baseline_start_frame"])))
        self.baseline_duration_var.set(str(int(protocol["baseline_duration_frames"])))
        self.state.fs = float(protocol["fs"])
        self.state.invalid_start_frames = int(protocol["invalid_start_frames"])
        self.state.invalid_end_frames = int(protocol["invalid_end_frames"])
        self.state.baseline_start_frame = int(protocol["baseline_start_frame"])
        self.state.baseline_duration_frames = int(protocol["baseline_duration_frames"])
        self.state.trigger_frames = np.asarray(protocol.get("trigger_frames", []), dtype=int).reshape(-1)
        if protocol.get("current_frame") is not None:
            self.current_frame.set(int(protocol["current_frame"]))

    def detect_triggers(self):
        if not self.require_movie():
            return
        self.apply_protocol(update_baseline=False)
        try:
            interval = float(self.trigger_interval_var.get())
            start = float(self.trigger_start_var.get())
            stimulus = None if self.state.stimulus is None else np.asarray(self.state.stimulus, dtype=np.float32).copy()
            if interval <= 0 and stimulus is None:
                self.log("未载入刺激数据，且触发间隔为 0。")
                return
            fs = float(self.state.fs)
            stimulus_fs = float(self.state.stimulus_fs)
            movie_frames = int(self.state.movie.shape[0])
            pre_trigger_s = float(self.state.pre_trigger_s)
            post_trigger_s = float(self.state.post_trigger_s)
            threshold = float(self.trigger_threshold_var.get())

            def worker(cancel_event):
                source_id = id(self.state.movie)
                if interval > 0:
                    frames = core.generate_interval_triggers(start, interval, fs, movie_frames, pre_trigger_s, post_trigger_s)
                else:
                    samples = core.detect_stimulus_triggers(stimulus, stimulus_fs, threshold=threshold)
                    frames = core.map_stimulus_triggers_to_frames(
                        samples, stimulus_fs, fs, movie_frames, pre_trigger_s, post_trigger_s
                    )
                if cancel_event.is_set():
                    raise TaskCancelled()
                return source_id, np.asarray(frames, dtype=int)

            def finish(result):
                source_id, frames = result
                if source_id != id(self.state.movie):
                    self.log("已忽略过期的刺激触发检测结果。")
                    return
                self.state.trigger_frames = frames
                self.redraw()
                self.log(f"检测到 {len(frames)} 个有效刺激触发。")

            self.enqueue_task("检测刺激触发", worker, finish)
        except Exception as exc:
            messagebox.showerror("刺激触发检测失败", str(exc))

    def refresh_projection(self, preserve_view=False):
        if not self.require_movie():
            return
        self.queue_movie_view_refresh("刷新投影视图", preserve_view=preserve_view)

    def _on_axes_limits_changed(self, axes):
        if self._view_lock or self.state.display_image is None:
            return
        try:
            self._view_limits = (tuple(self.ax.get_xlim()), tuple(self.ax.get_ylim()))
            self._view_is_fit = False
        except Exception:
            pass

    def _full_image_limits(self, image_shape):
        h, w = image_shape[:2]
        return (-0.5, w - 0.5), (h - 0.5, -0.5)

    def _image_axes_position(self, image_shape):
        if self.canvas is None or image_shape is None:
            return [0, 0, 1, 1]
        h, w = image_shape[:2]
        canvas_widget = self.canvas.get_tk_widget()
        cw = max(1, int(canvas_widget.winfo_width()))
        ch = max(1, int(canvas_widget.winfo_height()))
        if cw <= 1 or ch <= 1 or h <= 0 or w <= 0:
            return [0, 0, 1, 1]
        canvas_ratio = cw / ch
        image_ratio = w / h
        if canvas_ratio >= image_ratio:
            width = image_ratio / canvas_ratio
            return [(1.0 - width) / 2.0, 0, width, 1]
        height = canvas_ratio / image_ratio
        return [0, (1.0 - height) / 2.0, 1, height]

    def _view_axes_shape(self, image_shape, view_limits=None):
        if view_limits is None:
            return image_shape
        xlim, ylim = view_limits
        width = abs(float(xlim[1]) - float(xlim[0]))
        height = abs(float(ylim[1]) - float(ylim[0]))
        if width <= 0 or height <= 0:
            return image_shape
        return (height, width)

    def _sanitize_view_limits(self, view_limits, image_shape):
        if view_limits is None or image_shape is None:
            return None
        xlim, ylim = view_limits
        h, w = image_shape[:2]

        def clamp_span(a, b, low, high):
            if a > b:
                lo, hi = b, a
                flipped = True
            else:
                lo, hi = a, b
                flipped = False
            span = hi - lo
            full = high - low
            if span >= full:
                lo, hi = low, high
            else:
                if lo < low:
                    hi += low - lo
                    lo = low
                if hi > high:
                    lo -= hi - high
                    hi = high
                lo = max(low, lo)
                hi = min(high, hi)
            if hi <= lo:
                lo, hi = low, high
            return (hi, lo) if flipped else (lo, hi)

        xlim = clamp_span(float(xlim[0]), float(xlim[1]), -0.5, w - 0.5)
        ylim = clamp_span(float(ylim[0]), float(ylim[1]), -0.5, h - 0.5)
        return xlim, ylim

    def _restore_view_limits(self, view_limits, image_shape):
        view_limits = self._sanitize_view_limits(view_limits, image_shape)
        if view_limits is None:
            return
        self.ax.set_xlim(*view_limits[0])
        self.ax.set_ylim(*view_limits[1])

    def _apply_image_axes(self, image_shape, view_limits=None):
        self.fig.subplots_adjust(left=0, right=1, top=1, bottom=0, wspace=0, hspace=0)
        self.ax.set_position(self._image_axes_position(self._view_axes_shape(image_shape, view_limits)), which="both")
        self.ax.set_anchor("C")

    def redraw(self, extra=None, preserve_view=True):
        if preserve_view and self._view_limits is not None and not self._view_is_fit:
            view_limits = self._sanitize_view_limits(self._view_limits, self.state.display_image.shape if self.state.display_image is not None else None)
        else:
            view_limits = None
        self.ax.clear()
        self.ax.set_axis_off()
        self.ax.set_facecolor("#020617")
        self.fig.subplots_adjust(left=0, right=1, top=1, bottom=0, wspace=0, hspace=0)
        raw_img = self.state.display_image if self.state.display_image is not None else self.state.baseline_image
        img = self.display_image_for_render()
        if img is not None:
            h, w = img.shape[:2]
            if view_limits is None:
                view_limits = self._full_image_limits(img.shape)
                self._view_limits = view_limits
                self._view_is_fit = True
            overlay_source = raw_img if raw_img is not None else img
            if np.asarray(overlay_source).ndim == 3:
                overlay_source = np.mean(np.asarray(overlay_source), axis=2)
            show_roi_overlay = getattr(self, "display_source", (None,))[0] != "neuroalign_preview"
            roi_masks = self.state.roi_masks if show_roi_overlay else []
            overlay = core.draw_roi_overlay(
                overlay_source,
                roi_masks,
                self.state.roi_names if show_roi_overlay else [],
                highlighted_index=self.highlighted_roi_index,
            )
            self._view_lock = True
            try:
                self._apply_image_axes(img.shape, view_limits)
                self.ax.imshow(img, cmap="gray", interpolation="nearest", origin="upper", aspect="auto")
                if roi_masks:
                    self.ax.imshow(overlay, alpha=0.55, interpolation="nearest", origin="upper", aspect="auto")
                self.ax.set_aspect("auto")
                self.ax.set_xlim(*view_limits[0])
                self.ax.set_ylim(*view_limits[1])
            finally:
                self._view_lock = False
        else:
            self.draw_empty_preview_background()
        if extra is not None:
            self.ax.imshow(extra, alpha=0.55, interpolation="nearest", origin="upper", aspect="auto")
        if self.current_polygon:
            xs, ys = zip(*self.current_polygon)
            self.ax.plot(xs, ys, color="cyan", linewidth=1.5)
            if len(self.current_polygon) >= 3 and not self.freehand_drawing:
                self.ax.plot([xs[-1], xs[0]], [ys[-1], ys[0]], color="cyan", linewidth=1.0, linestyle="--")
        self.draw_auto_crop_overlay()
        self.canvas.draw_idle()

    def draw_auto_crop_overlay(self):
        if self.active_parameter_panel_id != "auto_crop_edges" or self.auto_crop_bounds is None:
            return
        image = self.state.display_image
        if image is None:
            return
        height, width = np.asarray(image).shape[:2]
        x0, y0, x1, y1 = self.auto_crop_bounds
        left, top = x0 - 0.5, y0 - 0.5
        right, bottom = x1 - 0.5, y1 - 0.5
        shade = {"facecolor": "#020617", "edgecolor": "none", "alpha": 0.30, "zorder": 8}
        if x0 > 0:
            self.ax.add_patch(Rectangle((-0.5, -0.5), x0, height, **shade))
        if x1 < width:
            self.ax.add_patch(Rectangle((right, -0.5), width - x1, height, **shade))
        if y0 > 0:
            self.ax.add_patch(Rectangle((left, -0.5), x1 - x0, y0, **shade))
        if y1 < height:
            self.ax.add_patch(Rectangle((left, bottom), x1 - x0, height - y1, **shade))
        self.ax.add_patch(
            Rectangle(
                (left, top),
                x1 - x0,
                y1 - y0,
                fill=False,
                edgecolor=THEME["accent"],
                linewidth=2.0,
                zorder=10,
            )
        )
        middle_x = (left + right) / 2.0
        middle_y = (top + bottom) / 2.0
        self.ax.scatter(
            [left, middle_x, right, left, right, left, middle_x, right],
            [top, top, top, middle_y, middle_y, bottom, bottom, bottom],
            s=28,
            marker="s",
            facecolors="#e0f2fe",
            edgecolors=THEME["accent"],
            linewidths=1.0,
            zorder=11,
        )

    def draw_empty_preview_background(self):
        path = ui_background.default_background_path()
        if path is None:
            return
        try:
            widget = self.canvas.get_tk_widget()
            width = max(2, int(widget.winfo_width()))
            height = max(2, int(widget.winfo_height()))
            if width <= 2 or height <= 2:
                width, height = 900, 650
            with Image.open(path) as src:
                fitted = ui_background.cover_crop_image(src, (width, height))
            fitted = ui_background.tint_image(fitted, THEME["bg"], 0.18)
            self.ax.set_position([0, 0, 1, 1])
            self.ax.imshow(np.asarray(fitted), origin="upper", aspect="auto")
            self.ax.set_xlim(-0.5, width - 0.5)
            self.ax.set_ylim(height - 0.5, -0.5)
        except Exception:
            pass

    def on_press(self, event):
        if event.inaxes == self.ax and event.xdata is not None and event.ydata is not None:
            self.last_cursor_image_xy = (float(event.xdata), float(event.ydata))
        if event.inaxes != self.ax or self.state.display_image is None:
            return
        if self.active_parameter_panel_id == "auto_crop_edges":
            self._start_auto_crop_drag(event)
            return
        if self.roi_view_refresh_pending and self.mode.get() in {"circle", "freehand", "delete_roi"}:
            self.log("正在切换 ROI 交互视图，请在预览刷新后绘制。")
            return
        if self.mode.get() == "inspect" and event.xdata is not None and event.ydata is not None and event.button == 1:
            self.inspect_pan_start = (event.xdata, event.ydata, tuple(self.ax.get_xlim()), tuple(self.ax.get_ylim()))
        elif self.mode.get() == "circle":
            self.circle_start = (event.xdata, event.ydata)
        elif self.mode.get() == "freehand":
            if self.freehand_drawing:
                if event.xdata is not None and event.ydata is not None:
                    self.current_polygon.append((event.xdata, event.ydata))
                self.finish_freehand()
            else:
                self.current_polygon = [(event.xdata, event.ydata)]
                self.freehand_drawing = True
                self.log("已开始自由绘制；移动鼠标绘制，再次点击确认。")
        elif self.mode.get() == "delete_roi":
            self.delete_roi_at(event.xdata, event.ydata)

    def on_motion(self, event):
        if event.inaxes == self.ax and event.xdata is not None and event.ydata is not None:
            self.last_cursor_image_xy = (float(event.xdata), float(event.ydata))
        if self.active_parameter_panel_id == "auto_crop_edges":
            self._update_auto_crop_drag(event)
            return
        if event.inaxes != self.ax:
            return
        if self.mode.get() == "inspect" and self.inspect_pan_start and event.xdata is not None and event.ydata is not None:
            start_x, start_y, xlim, ylim = self.inspect_pan_start
            dx = event.xdata - start_x
            dy = event.ydata - start_y
            self.apply_view_limits(((xlim[0] - dx, xlim[1] - dx), (ylim[0] - dy, ylim[1] - dy)))
        elif self.mode.get() == "freehand" and self.freehand_drawing and self.current_polygon and event.xdata is not None and event.ydata is not None:
            self.current_polygon.append((event.xdata, event.ydata))
            self.redraw()

    def on_release(self, event):
        if self.active_parameter_panel_id == "auto_crop_edges":
            self.auto_crop_drag_mode = None
            self.auto_crop_drag_start = None
            self.auto_crop_drag_origin_bounds = None
            return
        if self.inspect_pan_start is not None:
            self.inspect_pan_start = None
            return
        if event.inaxes != self.ax or self.state.display_image is None:
            return
        if self.mode.get() == "circle" and self.circle_start:
            cx, cy = self.circle_start
            radius = ((event.xdata - cx) ** 2 + (event.ydata - cy) ** 2) ** 0.5
            if radius > 1:
                mask = core.circle_mask(self.state.display_image.shape, (cx, cy), radius)
                self.add_roi(mask, "圆形")
            self.circle_start = None

    def on_scroll(self, event):
        if event.inaxes != self.ax or self.state.display_image is None or event.xdata is None or event.ydata is None:
            return
        scale = 0.8 if event.button == "up" else 1.25
        xlim = self.ax.get_xlim()
        ylim = self.ax.get_ylim()
        x = event.xdata
        y = event.ydata
        new_xlim = (x - (x - xlim[0]) * scale, x + (xlim[1] - x) * scale)
        new_ylim = (y - (y - ylim[0]) * scale, y + (ylim[1] - y) * scale)
        self.apply_view_limits((new_xlim, new_ylim))

    def finish_freehand(self):
        if self.state.display_image is None or len(self.current_polygon) < 3:
            self.log("自由绘制 ROI 至少需要 3 个点。")
            return
        mask = core.polygon_mask(self.state.display_image.shape, self.current_polygon)
        self.current_polygon = []
        self.freehand_drawing = False
        self.add_roi(mask, "自由绘制")

    def cancel_freehand(self):
        self.current_polygon = []
        self.freehand_drawing = False
        self.redraw()
        self.log("已取消自由绘制 ROI。")

    def add_roi(self, mask, prefix):
        if mask is None or not np.any(mask):
            self.log("已忽略空 ROI。")
            return
        base_name = self.next_roi_base_name()
        self.state.roi_masks.append(mask.astype(bool))
        self.state.roi_metadata.append(
            {"source": "manual", "base_name": base_name}
        )
        self.mark_rois_changed()
        self.redraw()
        self.log(f"已添加 {base_name}；总数={len(self.state.roi_masks)}。")

    def delete_last_roi(self):
        if self.state.roi_masks:
            idx = len(self.state.roi_masks)
            self.state.roi_masks.pop()
            if self.state.roi_metadata:
                self.state.roi_metadata.pop()
            self.mark_rois_changed()
            self.redraw()
            self.log(f"已删除列表中的第 {idx} 个 ROI。")

    def delete_roi_at(self, x, y):
        if x is None or y is None or not self.state.roi_masks:
            self.log("点击位置没有 ROI。")
            return
        row = int(round(y))
        col = int(round(x))
        hit = None
        for i in range(len(self.state.roi_masks) - 1, -1, -1):
            mask = self.state.roi_masks[i]
            if 0 <= row < mask.shape[0] and 0 <= col < mask.shape[1] and mask[row, col]:
                hit = i
                break
        if hit is None:
            self.log("点击位置没有 ROI。")
            return
        deleted_name = (
            self.state.roi_metadata[hit].get("base_name", "")
            if hit < len(self.state.roi_metadata)
            else self.state.roi_names[hit] if hit < len(self.state.roi_names) else ""
        )
        self.state.roi_masks.pop(hit)
        if hit < len(self.state.roi_metadata):
            self.state.roi_metadata.pop(hit)
        self.shift_roi_sequence_after_deletion(hit, deleted_name)
        deleted = hit + 1
        self.mark_rois_changed()
        self.redraw()
        self.log(f"已点击删除列表中的第 {deleted} 个 ROI。")

    def clear_rois(self):
        self.state.roi_masks = []
        self.state.roi_names = []
        self.state.roi_metadata = []
        self.state.roi_revision += 1
        self.state.traces = None
        self.redraw()
        self.log("已清空全部 ROI。")
        self.refresh_roi_list_if_visible()

    def load_roi(self):
        if not self.require_movie():
            return
        path = filedialog.askopenfilename(
            filetypes=[
                ("ROI 或图谱", "*.npz *.json *.png *.jpg *.jpeg *.bmp *.tif *.tiff"),
                ("ROI npz", "*.npz"),
                ("Atlas JSON", "*.json"),
                ("图谱图像", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff"),
                ("所有文件", "*.*"),
            ]
        )
        if not path:
            return
        ext = Path(path).suffix.lower()
        values = {"path": str(Path(path).expanduser().resolve()), "format": ext.lstrip(".")}
        if ext == ".npz":
            self.run_load_roi_from_values(values)
            return
        if ext == ".json":
            vals = self.param_dialog("Atlas JSON 转 ROI", [("min_area", "最小面积", 50)])
            if not vals:
                return
            values.update(vals)
            self.run_load_roi_from_values(values)
            return
        if ext in {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}:
            vals = self.param_dialog("图谱图像转 ROI", [("min_area", "最小面积", 50)])
            if not vals:
                return
            values.update(vals)
            self.run_load_roi_from_values(values)
            return
        messagebox.showerror("载入 ROI 失败", f"不支持的 ROI 文件类型：{ext}")

    def run_load_roi_from_values(
        self,
        values,
        *,
        workflow_step=None,
        workflow_run_id=None,
        workflow_is_last=False,
    ):
        values = dict(values or {})
        path = str(values.get("path", "")).strip()
        if not path:
            raise ValueError("ROI 文件路径不能为空。")
        path_obj = Path(path).expanduser()
        ext = path_obj.suffix.lower()
        format_hint = str(values.get("format", "")).strip().lower().lstrip(".")
        if not ext and format_hint:
            ext = f".{format_hint}"
        supported_image_exts = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}
        if ext not in {".npz", ".json", *supported_image_exts}:
            raise ValueError(f"不支持的 ROI 文件类型：{ext or format_hint or '未知'}")

        descriptor_values = {
            "path": str(path_obj.resolve()),
            "format": ext.lstrip("."),
        }
        min_area = None
        if ext != ".npz":
            min_area = self._param_int(values, "min_area", 50, min_value=0)
            descriptor_values["min_area"] = str(values.get("min_area", min_area))
        if workflow_step is None:
            workflow_step = {
                "function": "load_roi",
                "name": "载入 ROI",
                "parameters": descriptor_values,
            }

        def load_npz():
            with np.load(path_obj, allow_pickle=True) as data:
                masks = [np.asarray(mask).astype(bool) for mask in data["masks"]]
                names = list(data["names"]) if "names" in data else None
                metadata_json = data["metadata_json"] if "metadata_json" in data else None
            expected_shape = tuple(np.asarray(self.state.movie).shape[1:])
            if any(tuple(mask.shape) != expected_shape for mask in masks):
                raise ValueError(f"ROI 尺寸与当前视频不一致：需要 {expected_shape}。")
            metadata = roi_fit.deserialize_roi_metadata(
                metadata_json,
                count=len(masks),
                names=names,
                source="loaded",
            )
            return masks, names, metadata, "ROI 文件"

        if ext == ".npz":
            worker = load_npz
        elif ext == ".json":
            shape = tuple(np.asarray(self.state.movie).shape[1:])
            worker = lambda: (*core.process_atlas_json(str(path_obj), shape, min_area), None, "Atlas JSON")
        else:
            shape = tuple(np.asarray(self.state.movie).shape[1:])
            worker = lambda: (*core.process_atlas_image(str(path_obj), shape, min_area), None, "图谱图像")

        def finish(result):
            masks, names, metadata, source = result
            self.set_rois(masks, source, names=names, metadata=metadata)

        return self.run_worker(
            "载入 ROI",
            worker,
            finish,
            workflow_step=workflow_step,
            workflow_run_id=workflow_run_id,
            workflow_is_last=workflow_is_last,
        )

    def atlas_roi(self):
        if not self.require_movie():
            return
        path = filedialog.askopenfilename(
            title="选择图谱图像",
            filetypes=[("图谱图像", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff"), ("所有文件", "*.*")]
        )
        if not path:
            return
        vals = self.param_dialog("图谱图像转 ROI", [("min_area", "最小面积", 50)])
        if not vals:
            return
        try:
            shape = self.state.movie.shape[1:]
            self.run_worker(
                "图谱图像转 ROI",
                lambda: core.process_atlas_image(path, shape, int(vals["min_area"])),
                lambda result: self.set_rois(result[0], "图谱 ROI", names=result[1]),
            )
        except Exception as exc:
            messagebox.showerror("图谱 ROI 生成失败", str(exc))

    def atlas_reference_builder(self):
        if not NEUROALIGN_DIR.exists():
            self.show_parameter_panel(
                "标准图谱构建",
                [{"type": "note", "text": f"未找到 NeuroAlign 文件夹：{NEUROALIGN_DIR}"}],
                cancel_command=self.clear_parameter_panel,
            )
            self.set_parameter_feedback("无法启动标准图谱构建。", error=True)
            return
        defaults = atlas_builder_defaults()
        saved = self.user_settings.get("atlas_reference_builder", {})
        self.show_parameter_panel(
            "Atlas Reference Builder",
            [
                {
                    "key": "image",
                    "label": "图谱线稿图像",
                    "default": saved.get("image", ""),
                    "type": "path",
                    "browse": {
                        "title": "选择图谱线稿图像",
                        "filetypes": [("图像文件", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff"), ("所有文件", "*.*")],
                    },
                },
                {
                    "key": "outdir",
                    "label": "输出文件夹",
                    "default": saved.get("outdir") or default_neuroalign_outdir("atlas_reference"),
                    "type": "path",
                    "browse": {"title": "选择输出文件夹", "directory": True},
                },
                ("line_threshold", "线条阈值", saved.get("line_threshold", defaults["line_threshold"])),
                ("auto_gap_bridge_dist", "断点连接距离 (px)", saved.get("auto_gap_bridge_dist", defaults["auto_gap_bridge_dist"])),
                ("barrier_radius", "边界扩张半径", saved.get("barrier_radius", defaults["barrier_radius"])),
                ("min_region_area", "最小区域面积", saved.get("min_region_area", defaults["min_region_area"])),
                {"key": "detect_dark_lines", "label": "检测深色线条", "default": bool(saved.get("detect_dark_lines", defaults["detect_dark_lines"])), "type": "checkbox"},
            ],
            self._run_atlas_reference_builder_from_panel,
            description="从图谱线稿自动补全边界并生成可导入的 Atlas JSON。",
            apply_text="构建标准图谱",
            help_text=load_neuroalign_help_text(),
        )

    def _run_atlas_reference_builder_from_panel(self, values):
        try:
            image_text = str(values["image"]).strip()
            outdir_text = str(values["outdir"]).strip()
            if not image_text:
                raise ValueError("必须选择图谱线稿图像。")
            if not outdir_text:
                raise ValueError("必须选择输出文件夹。")
            image = Path(image_text)
            outdir = Path(outdir_text)
            if not image.is_file():
                raise ValueError("图谱线稿图像不存在。")
            vals = {
                "image": str(image),
                "outdir": str(outdir),
                "line_threshold": int(float(values["line_threshold"])),
                "auto_gap_bridge_dist": int(float(values["auto_gap_bridge_dist"])),
                "barrier_radius": int(float(values["barrier_radius"])),
                "min_region_area": int(float(values["min_region_area"])),
                "detect_dark_lines": bool(values.get("detect_dark_lines", True)),
            }
        except (KeyError, TypeError, ValueError) as exc:
            self.set_parameter_feedback(str(exc), error=True)
            return
        self.user_settings["atlas_reference_builder"] = vals
        save_user_settings(self.user_settings)
        script = NEUROALIGN_DIR / "build_atlas_from_lines_autocomplete.py"

        def run():
            outdir = Path(vals["outdir"])
            args = [
                "--image", vals["image"],
                "--outdir", str(outdir),
                "--line_threshold", str(vals["line_threshold"]),
                "--auto_gap_bridge_dist", str(vals["auto_gap_bridge_dist"]),
                "--barrier_radius", str(vals["barrier_radius"]),
                "--min_region_area", str(vals["min_region_area"]),
            ]
            if vals["detect_dark_lines"]:
                args.append("--detect_dark_lines")
            log = run_backend_script(script, args, cwd=NEUROALIGN_DIR, timeout=600)
            atlas_json = outdir / "atlas_regions_raw.json"
            if not atlas_json.exists():
                raise RuntimeError("标准图谱构建已结束，但未生成 atlas_regions_raw.json")
            return {"atlas_json": str(atlas_json), "outdir": str(outdir), "log": log}

        self.run_worker("标准图谱构建", run, self._finish_atlas_reference_builder)
        self.set_parameter_feedback("已加入任务流，正在构建标准图谱。")

    def _finish_atlas_reference_builder(self, result):
        self.last_atlas_reference_json = result["atlas_json"]
        self.log(f"标准图谱已保存：{result['atlas_json']}")
        if self.state.movie is not None:
            shape = self.state.movie.shape[1:]
            self.run_worker(
                "载入标准图谱 ROI",
                lambda: core.process_atlas_json(result["atlas_json"], shape, 50),
                lambda value: self.set_rois(value[0], "标准图谱预览", names=value[1]),
                on_error=lambda exc: self.log(f"标准图谱已构建，但预览导入失败：{exc}"),
            )
        log = str(result.get("log", "")).strip()
        if log:
            self.log(log[-800:])

    def neuroalign(self):
        if not self.require_movie():
            return
        if not NEUROALIGN_DIR.exists():
            self.show_parameter_panel(
                "NeuroAlign 脑图谱配准",
                [{"type": "note", "text": f"未找到 NeuroAlign 文件夹：{NEUROALIGN_DIR}"}],
                cancel_command=self.clear_parameter_panel,
            )
            self.set_parameter_feedback("无法启动 NeuroAlign。", error=True)
            return
        default_atlas = self.last_atlas_reference_json
        if not default_atlas:
            candidate = NEUROALIGN_DIR / "atlas_regions_raw.json"
            default_atlas = str(candidate) if candidate.exists() else ""
        saved = self.user_settings.get("neuroalign", {})
        cfg = neuroalign_recommended_cfg()
        cfg.update(saved.get("cfg") or {})
        self._neuroalign_panel_state = {
            "stage": "outer",
            "result": None,
            "original_source": self.display_source,
            "input_snapshot": None,
            "values": {
                "atlas_json": saved.get("atlas_json") or default_atlas,
                "outdir": saved.get("outdir") or default_neuroalign_outdir("neuroalign"),
                "cfg": {key: str(value) for key, value in cfg.items()},
            },
        }
        self._show_neuroalign_panel()

    @staticmethod
    def _neuroalign_stage_fields(stage):
        if stage == "outer":
            return (
                ("brain_mask_percentile", "脑区蒙版百分位"),
                ("mask_min_area_frac", "蒙版最小面积比例"),
                ("mask_max_area_frac", "蒙版最大面积比例"),
                ("mask_max_center_fill_frac", "中心最大填充比例"),
                ("outer_resample_n", "外轮廓重采样点数"),
                ("outer_anchor_count", "外轮廓锚点数量"),
                ("outer_anchor_weight", "外轮廓权重"),
            )
        if stage == "cluster":
            return (
                ("functional_unit_mm", "功能单元尺寸 (mm)"),
                ("resolution", "聚类分辨率"),
                ("compactness", "SLIC 紧凑度"),
                ("min_n_segments", "最少分割数"),
                ("max_n_segments", "最多分割数"),
                ("min_cluster_size_superpixels", "最小聚类大小"),
                ("sparsity_percentile", "稀疏度百分位"),
                ("symmetry_reward", "对称性奖励"),
                ("distance_decay_scale", "距离衰减尺度"),
                ("inner_max_pairs_per_hemi", "单侧最大内部配对"),
            )
        return (
            ("midline_anchor_count", "中线锚点数量"),
            ("midline_anchor_weight", "中线权重"),
            ("max_ctrl_shift_px", "最大控制点位移 (px)"),
            ("tps_smooth", "TPS 平滑度"),
            ("min_inner_ctrl_for_tps", "最少内部控制点"),
            ("adaptive_search_dist_min", "最小搜索距离"),
            ("adaptive_search_dist_max", "最大搜索距离"),
            ("adaptive_search_quantile_min", "最小搜索分位"),
            ("adaptive_search_quantile_max", "最大搜索分位"),
            ("auto_rerun_max_attempts", "自动重试次数"),
        )

    def _capture_neuroalign_panel_values(self):
        state = getattr(self, "_neuroalign_panel_state", None)
        if not state:
            return
        values = self.panel_parameter_values()
        saved = state["values"]
        for key in ("atlas_json", "outdir"):
            if key in values:
                saved[key] = str(values[key]).strip()
        for key, _label in self._neuroalign_stage_fields(state["stage"]):
            if key in values:
                saved["cfg"][key] = str(values[key]).strip()

    def _show_neuroalign_panel(self):
        state = getattr(self, "_neuroalign_panel_state", None)
        if not state:
            return
        stage = state["stage"]
        values = state["values"]
        stage_title = {
            "outer": "第 1/3 步：外轮廓拟合",
            "cluster": "第 2/3 步：聚类预览",
            "final": "第 3/3 步：最终图谱预览",
        }[stage]
        fields = [
            {
                "key": "atlas_json",
                "label": "Atlas JSON",
                "default": values["atlas_json"],
                "type": "path",
                "browse": {"title": "选择 Atlas JSON", "filetypes": [("Atlas JSON", "*.json"), ("所有文件", "*.*")]},
            },
            {
                "key": "outdir",
                "label": "输出文件夹",
                "default": values["outdir"],
                "type": "path",
                "browse": {"title": "选择输出文件夹", "directory": True},
            },
            {"type": "note", "text": "配准输入：当前视频流（包含已应用的预处理），无需另选视频。"},
            {"type": "note", "text": stage_title},
        ]
        fields.extend((key, label, values["cfg"].get(key, "")) for key, label in self._neuroalign_stage_fields(stage))
        previous_action = ("上一步", self._neuroalign_previous_stage)
        next_action = ("使用最终结果", self._accept_neuroalign_result, "Accent.TButton") if stage == "final" else ("下一步", self._neuroalign_next_stage, "Accent.TButton")
        fields.append(
            {
                "type": "buttons",
                "columns": 2,
                "actions": (
                    ("重新构建", self._rebuild_neuroalign_from_panel, "Accent.TButton"),
                    next_action,
                    previous_action,
                ),
            }
        )
        self.show_parameter_panel(
            "NeuroAlign 脑图谱配准",
            fields,
            description="当前阶段的预览会显示在主图像区域。",
            cancel_command=self._close_neuroalign_panel,
            help_text=load_neuroalign_help_text(),
        )
        result = state.get("result")
        if result:
            self._display_neuroalign_preview(result, stage)

    def _close_neuroalign_panel(self):
        self._capture_neuroalign_panel_values()
        state = self._neuroalign_panel_state
        self._neuroalign_panel_state = None
        self.clear_parameter_panel()
        if state and getattr(self, "display_source", (None,))[0] == "neuroalign_preview":
            self._restore_movie_display_source(state.get("original_source"))

    def _collect_neuroalign_panel_values(self):
        self._capture_neuroalign_panel_values()
        state = self._neuroalign_panel_state
        saved = state["values"]
        atlas_text = str(saved["atlas_json"]).strip()
        outdir_text = str(saved["outdir"]).strip()
        if not atlas_text or not Path(atlas_text).exists():
            raise ValueError("Atlas JSON 不存在。")
        if not outdir_text:
            raise ValueError("必须选择输出文件夹。")
        cfg = parse_neuroalign_cfg_values(saved["cfg"])
        vals = {"atlas_json": atlas_text, "outdir": outdir_text, "cfg": cfg}
        self.user_settings["neuroalign"] = dict(vals)
        save_user_settings(self.user_settings)
        return vals

    def _neuroalign_current_movie_snapshot(self):
        state = self._neuroalign_panel_state
        movie = self.state.movie
        source_id = id(movie)
        source_generation = int(self.movie_generation)
        existing = state.get("input_snapshot")
        if existing is not None:
            if (
                existing["source_id"] != source_id
                or existing["source_generation"] != source_generation
            ):
                raise ValueError("当前视频流已变化。为避免三个阶段混用不同视频，请关闭 NeuroAlign 后重新打开。")
            return existing

        input_dir = self.session_temp_dir / "neuroalign_inputs"
        input_dir.mkdir(parents=True, exist_ok=True)
        snapshot = {
            "movie": movie,
            "source_id": source_id,
            "source_generation": source_generation,
            "fps": float(self.state.fs),
            "path": str(input_dir / f"current_stream_{uuid.uuid4().hex[:10]}.avi"),
        }
        state["input_snapshot"] = snapshot
        return snapshot

    def _neuroalign_previous_stage(self):
        self._capture_neuroalign_panel_values()
        state = self._neuroalign_panel_state
        if state["stage"] == "final":
            state["stage"] = "cluster"
        elif state["stage"] == "cluster":
            state["stage"] = "outer"
        else:
            self.set_parameter_feedback("当前已是第 1 步。")
            return
        self._show_neuroalign_panel()

    def _neuroalign_next_stage(self):
        self._capture_neuroalign_panel_values()
        state = self._neuroalign_panel_state
        if state["stage"] == "outer":
            state["stage"] = "cluster"
        elif state["stage"] == "cluster":
            state["stage"] = "final"
        self._show_neuroalign_panel()

    def _rebuild_neuroalign_from_panel(self):
        try:
            vals = self._collect_neuroalign_panel_values()
            snapshot = self._neuroalign_current_movie_snapshot()
        except (TypeError, ValueError) as exc:
            self.set_parameter_feedback(str(exc), error=True)
            return
        stage = self._neuroalign_panel_state["stage"]
        stage_name = {"outer": "外轮廓", "cluster": "聚类", "final": "最终图谱"}[stage]
        self.set_parameter_feedback(f"已加入任务流，正在运行 NeuroAlign {stage_name}阶段。")

        panel_state = self._neuroalign_panel_state

        def worker(cancel_event):
            snapshot_path = Path(snapshot["path"])
            if not snapshot_path.exists():
                core.save_neuroalign_input_avi(snapshot["movie"], str(snapshot_path), fs=snapshot["fps"])
            if cancel_event.is_set():
                raise TaskCancelled()
            backend_values = dict(vals)
            backend_values["video"] = str(snapshot_path)
            result = self.run_neuroalign_backend(backend_values, stage=stage)
            return {
                "result": result,
                "source_id": snapshot["source_id"],
                "source_generation": snapshot["source_generation"],
            }

        def finish(payload):
            state = self._neuroalign_panel_state
            if state is not panel_state:
                return
            if (
                payload["source_id"] != id(self.state.movie)
                or payload["source_generation"] != self.movie_generation
            ):
                self.log("当前视频流已变化，已忽略过期的 NeuroAlign 结果。")
                self.set_parameter_feedback("视频已变化，请关闭 NeuroAlign 后重新打开。", error=True)
                return
            result = payload["result"]
            state["result"] = result
            self._display_neuroalign_preview(result, stage)
            self.set_parameter_feedback(f"{stage_name}阶段完成，可调整参数后重新构建。")
            log = str(result.get("log", "")).strip()
            if log:
                self.log(log[-1200:])

        def fail(exc):
            self.set_parameter_feedback(self.worker_error_summary(str(exc)), error=True)

        self.enqueue_task(
            f"NeuroAlign {stage_name}阶段",
            worker,
            finish,
            on_error=fail,
        )

    def _neuroalign_preview_path(self, result, stage):
        outdir = Path(result["outdir"])
        if stage == "outer":
            self._create_neuroalign_outer_preview(outdir)
            names = ("outer_fit_preview.png", "outer_registration_overlay.png", "subject_outer_mask.png", "midline_profile_overlay.png")
        elif stage == "cluster":
            self._create_neuroalign_cluster_preview(outdir)
            names = ("cluster_on_affine_preview.png", "outer_fit_preview.png", "outer_registration_overlay.png", "subject_outer_mask.png")
        else:
            self._create_neuroalign_cluster_preview(outdir)
            names = ("final_warp_overlay.png", "cluster_on_affine_preview.png", "outer_fit_preview.png", "outer_registration_overlay.png", "subject_outer_mask.png")
        return next((outdir / name for name in names if (outdir / name).exists()), None)

    def _display_neuroalign_preview(self, result, stage):
        path = self._neuroalign_preview_path(result, stage)
        if path is None:
            self.set_parameter_feedback("本阶段没有生成可用预览图，请查看运行日志。", error=True)
            return
        try:
            with Image.open(path) as image:
                preview = np.asarray(image.convert("RGB"))
            self.state.display_image = preview
            self.display_source = ("neuroalign_preview", stage)
            self.redraw(preserve_view=False)
            self.log(f"NeuroAlign {stage}阶段预览：{path}")
        except Exception as exc:
            self.set_parameter_feedback(f"预览加载失败：{exc}", error=True)

    def _neuroalign_preview_mean_image(self, shape_hw):
        image = self.state.baseline_image
        if image is None and self.state.movie is not None:
            image = np.mean(self.state.movie, axis=0)
        if image is None:
            return None
        image = np.asarray(image, dtype=np.float32)
        if image.ndim == 3:
            image = np.mean(image, axis=2)
        if tuple(image.shape[:2]) != tuple(shape_hw):
            image = core.cv2.resize(image, (int(shape_hw[1]), int(shape_hw[0])), interpolation=core.cv2.INTER_AREA)
        return image

    def _create_neuroalign_outer_preview(self, outdir):
        mask_path = outdir / "subject_mask.npy"
        affine_json_path = outdir / "affine_atlas_regions.json"
        if not mask_path.exists() or not affine_json_path.exists():
            return
        subject_mask = np.load(mask_path).astype(np.uint8)
        with open(affine_json_path, "r", encoding="utf-8") as handle:
            atlas = json.load(handle)
        mean_image = self._neuroalign_preview_mean_image(subject_mask.shape)
        fig = Figure(figsize=(8, 8), dpi=160)
        ax = fig.add_subplot(111)
        ax.set_facecolor("#020617")
        ax.set_axis_off()
        if mean_image is not None:
            vmin, vmax = np.percentile(mean_image, [2, 98])
            ax.imshow(mean_image, cmap="gray", vmin=vmin, vmax=vmax, alpha=0.30, interpolation="bilinear")
        contours, _ = core.cv2.findContours(subject_mask, core.cv2.RETR_EXTERNAL, core.cv2.CHAIN_APPROX_NONE)
        for contour in contours:
            points = contour[:, 0, :]
            ax.plot(points[:, 0], points[:, 1], color="#38bdf8", linewidth=1.0)
        outer = np.asarray(atlas.get("brain_outer_polygon", []), dtype=np.float32)
        if outer.ndim == 2 and len(outer) >= 3:
            ax.plot(np.r_[outer[:, 0], outer[0, 0]], np.r_[outer[:, 1], outer[0, 1]], color="#fb7185", linewidth=1.4)
        midline = np.asarray(atlas.get("midline_polyline", []), dtype=np.float32)
        if midline.ndim == 2 and len(midline) >= 2:
            ax.plot(midline[:, 0], midline[:, 1], color="#a3e635", linewidth=1.2)
        ax.set_xlim(-0.5, subject_mask.shape[1] - 0.5)
        ax.set_ylim(subject_mask.shape[0] - 0.5, -0.5)
        fig.tight_layout(pad=0)
        fig.savefig(outdir / "outer_fit_preview.png", bbox_inches="tight", pad_inches=0)
        fig.clear()

    @staticmethod
    def _create_neuroalign_cluster_preview(outdir):
        label_map_path = outdir / "leiden_label_map.npy"
        affine_path = outdir / "affine_atlas_label_map.npy"
        if not label_map_path.exists():
            return
        label_map = np.load(label_map_path)
        affine = np.load(affine_path) if affine_path.exists() else None
        fig = Figure(figsize=(8, 8), dpi=160)
        ax = fig.add_subplot(111)
        ax.set_axis_off()
        ax.imshow(np.ma.masked_where(label_map == 0, label_map), cmap="tab20b", interpolation="nearest")
        if affine is not None:
            from skimage.segmentation import find_boundaries
            boundary = find_boundaries(affine, mode="outer") & (affine > 0)
            ax.contour(boundary.astype(np.uint8), levels=[0.5], colors="white", linewidths=0.35)
        fig.tight_layout(pad=0)
        fig.savefig(outdir / "cluster_on_affine_preview.png", bbox_inches="tight", pad_inches=0)
        fig.clear()

    def _accept_neuroalign_result(self):
        state = getattr(self, "_neuroalign_panel_state", None)
        result = None if state is None else state.get("result")
        if not result or not result.get("warped_json"):
            self.set_parameter_feedback("请先在第 3 步完成重新构建，再使用配准结果。", error=True)
            return
        self._restore_movie_display_source(state.get("original_source"))
        state["original_source"] = None
        self._finish_neuroalign(result)
        self._close_neuroalign_panel()

    def run_neuroalign_backend(self, vals, stage="final"):
        script = APP_DIR / "neuroalign_step_worker.py"
        outdir = Path(vals["outdir"])
        cfg_path = outdir / "neuroalign_config.json"
        outdir.mkdir(parents=True, exist_ok=True)
        check_neuroalign_registration_backend()
        bundle = {
            "preset": "balanced",
            "video": vals["video"],
            "atlas_json": vals["atlas_json"],
            "outdir": str(outdir),
            "cfg": vals["cfg"],
        }
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(bundle, f, ensure_ascii=False, indent=2)
        log = run_backend_script(
            script,
            ["--stage", stage, "--config", str(cfg_path)],
            cwd=APP_DIR,
            timeout=None,
        )
        result = {"outdir": str(outdir), "config": str(cfg_path), "stage": stage, "log": log}
        warped_json = outdir / "warped_atlas_regions.json"
        if stage == "final" and not warped_json.exists():
            raise RuntimeError("NeuroAlign 已结束，但未生成 warped_atlas_regions.json")
        if warped_json.exists():
            result["warped_json"] = str(warped_json)
        return result

    def _finish_neuroalign(self, result):
        self.last_neuroalign_output_dir = result["outdir"]
        self.log(f"NeuroAlign 已载入变形图谱 ROI：{result['warped_json']}")
        shape = self.state.movie.shape[1:]
        self.run_worker(
            "载入 NeuroAlign 图谱 ROI",
            lambda: core.process_atlas_json(result["warped_json"], shape, 50),
            lambda value: self.set_rois(value[0], "NeuroAlign", names=value[1]),
        )
        log = str(result.get("log", "")).strip()
        if log:
            self.log(log[-800:])

    def save_roi(self):
        if not self.state.roi_masks:
            self.log("没有可保存的 ROI。")
            return
        if len(self.state.roi_names) != len(self.state.roi_masks):
            self.sync_roi_names()
        path = filedialog.asksaveasfilename(defaultextension=".npz", filetypes=[("ROI npz", "*.npz")])
        if not path:
            return
        masks = np.stack(self.state.roi_masks).astype(bool)
        names = np.array(self.state.roi_names)
        metadata_json = roi_fit.serialize_roi_metadata(self.state.roi_metadata)

        def save(cancel_event):
            np.savez_compressed(path, masks=masks, names=names, metadata_json=metadata_json)
            if cancel_event.is_set():
                raise TaskCancelled()
            return path

        self.enqueue_task("保存 ROI", save, lambda result: self.log(f"ROI 已保存：{result}"))

    def current_movie_result_defaults(self):
        if self.state.source_path:
            src = Path(self.state.source_path)
            initial_dir = src if src.is_dir() else src.parent
            return initial_dir, "result.avi", ".avi"
        return APP_DIR, "result.avi", ".avi"

    def ask_current_movie_save_path(self):
        initial_dir, initial_file, ext = self.current_movie_result_defaults()
        path = filedialog.asksaveasfilename(
            title="保存当前视频",
            initialdir=str(initial_dir),
            initialfile=initial_file,
            defaultextension=ext,
            filetypes=[("AVI 视频（显示效果）", "*.avi"), ("TIFF 堆栈（定量数据）", "*.tif *.tiff"), ("所有文件", "*.*")],
            confirmoverwrite=True,
        )
        if not path:
            return None
        path = Path(path)
        return path if path.suffix.lower() in {".avi", ".tif", ".tiff"} else path.with_suffix(".avi")

    def movie_output_bit_depth(self, path):
        if Path(path).suffix.lower() not in {".tif", ".tiff"}:
            return "auto"
        try:
            return core.normalized_movie_bit_depth(getattr(self.state, "import_bit_depth", "auto"))
        except ValueError:
            return "auto"

    def save_movie_to_path(self, movie, path, fs=None, bit_depth=None, display_settings=None):
        path = Path(path)
        fs = float(self.state.fs) if fs is None else float(fs)
        bit_depth = self.movie_output_bit_depth(path) if bit_depth is None else bit_depth
        if path.suffix.lower() == ".avi":
            if display_settings is None:
                display_settings = self.display_controls()
            shadows, highlights, brightness, contrast = display_settings
            limits = core.movie_display_limits(movie, shadows=shadows, highlights=highlights)
            core.save_movie(
                movie,
                str(path),
                fs=fs,
                bit_depth=bit_depth,
                display_limits=limits,
                brightness=brightness,
                contrast=contrast,
            )
            return
        core.save_movie(movie, str(path), fs=fs, bit_depth=bit_depth)

    def save_converted_channels_to_path(self, path):
        channel_movies = tuple(movie for movie in self.state.converted_channel_movies if movie is not None)
        if len(channel_movies) >= 2:
            saved = []
            for idx, movie in enumerate(channel_movies, start=1):
                channel_path = path.with_name(f"{path.stem}_ch{idx}{path.suffix}")
                self.save_movie_to_path(movie, channel_path)
                saved.append(channel_path)
            self.log("已分别保存各通道视频：" + ", ".join(str(p) for p in saved))
            return True
        if len(self.state.converted_channel_avi_paths) >= 2:
            saved = []
            for idx, raw_path in enumerate(self.state.converted_channel_avi_paths, start=1):
                src = Path(raw_path)
                if not src.exists():
                    return False
                channel_path = path.with_name(f"{path.stem}_ch{idx}{path.suffix}")
                shutil.copy2(src, channel_path)
                saved.append(channel_path)
            self.log("已分别保存各通道视频：" + ", ".join(str(p) for p in saved))
            return True
        return False

    def save_current_movie(self):
        if not self.require_movie():
            return
        path = self.ask_current_movie_save_path()
        if path is None:
            return
        movie = self.state.movie
        fs = float(self.state.fs)
        channel_movies = self.channel_movies()
        channel_colors = self.channel_colors()
        save_bit_depth = self.movie_output_bit_depth(path)
        deepcad_enabled = bool(self.deepcad_enabled_var.get())
        shadows, highlights, brightness, contrast = self.display_controls()

        if self.channel_pseudocolor_enabled():
            weight = self.deepcad_weight() if deepcad_enabled else 0.0
            cached_denoised_channels = (
                tuple(self.deepcad_denoised_channels)
                if deepcad_enabled and self.deepcad_cache_is_current()
                else ()
            )
            invalid_start_frames = int(self.state.invalid_start_frames)
            invalid_end_frames = int(getattr(self.state, "invalid_end_frames", 0))
            out_dir = self.deepcad_temp_dir()

            def save_pseudocolor(cancel_event):
                denoised_movie = None
                denoised_channels = cached_denoised_channels
                deepcad_log = ""
                if deepcad_enabled and not denoised_channels:
                    denoised_movie, denoised_channels, deepcad_log = self.run_deepcad_sources(
                        channel_movies,
                        movie,
                        out_dir,
                        invalid_start_frames,
                        cancel_event,
                    )
                path.parent.mkdir(parents=True, exist_ok=True)
                display_kwargs = {
                    "shadows": shadows,
                    "highlights": highlights,
                    "brightness": brightness,
                    "contrast": contrast,
                }
                overlays = tuple(denoised_channels)
                if path.suffix.lower() in {".tif", ".tiff"}:
                    core.save_channel_pseudocolor_tiff(
                        channel_movies,
                        channel_colors,
                        str(path),
                        overlay_movies=overlays,
                        overlay_weight=weight,
                        **display_kwargs,
                    )
                else:
                    core.save_channel_pseudocolor_avi(
                        channel_movies,
                        channel_colors,
                        str(path),
                        fs=fs,
                        overlay_movies=overlays,
                        overlay_weight=weight,
                        **display_kwargs,
                    )
                # 合成那一份把各通道的彩色压在同一个像素上，存完就再也分不开取数了。
                # 所以用同一套显示设置再按通道各写一份，文件名尾缀用界面上的颜色名。
                channel_paths = []
                if len(channel_movies) >= 2:
                    color_names = core.channel_colors_for_count(channel_colors, len(channel_movies))
                    single_overlays = overlays if len(overlays) == len(channel_movies) else ()
                    for idx, (channel_movie, color_name) in enumerate(zip(channel_movies, color_names), start=1):
                        if cancel_event.is_set():
                            raise TaskCancelled()
                        label = CHANNEL_COLOR_LABELS.get(color_name, color_name)
                        stem = f"{path.stem}_{label}"
                        if any(existing.stem == stem for existing in channel_paths):
                            stem = f"{stem}_ch{idx}"
                        channel_path = path.with_name(f"{stem}{path.suffix}")
                        channel_overlay = (single_overlays[idx - 1],) if single_overlays else ()
                        if path.suffix.lower() in {".tif", ".tiff"}:
                            core.save_channel_pseudocolor_tiff(
                                [channel_movie],
                                [color_name],
                                str(channel_path),
                                overlay_movies=channel_overlay,
                                overlay_weight=weight,
                                **display_kwargs,
                            )
                        else:
                            core.save_channel_pseudocolor_avi(
                                [channel_movie],
                                [color_name],
                                str(channel_path),
                                fs=fs,
                                overlay_movies=channel_overlay,
                                overlay_weight=weight,
                                **display_kwargs,
                            )
                        channel_paths.append(channel_path)
                if cancel_event.is_set():
                    raise TaskCancelled()
                return {
                    "path": path,
                    "channel_paths": channel_paths,
                    "movie": denoised_movie,
                    "channels": tuple(denoised_channels),
                    "invalid_start_frames": invalid_start_frames,
                    "log": deepcad_log,
                }

            task_label = (
                "DeepCAD-RT 降噪并保存伪彩视频（合成 + 各颜色单通道）"
                if deepcad_enabled
                else "保存伪彩视频（合成 + 各颜色单通道）"
            )
            self.enqueue_task(task_label, save_pseudocolor, self._finish_pseudocolor_save)
            return

        if len(channel_movies) >= 2:
            if deepcad_enabled:
                weight = self.deepcad_weight()
                cached_denoised_channels = (
                    tuple(self.deepcad_denoised_channels)
                    if self.deepcad_cache_is_current()
                    else ()
                )
                out_dir = self.deepcad_temp_dir()
                invalid_start_frames = int(self.state.invalid_start_frames)

                def save_deepcad_channels(cancel_event):
                    denoised_movie = None
                    denoised_channels = cached_denoised_channels
                    deepcad_log = ""
                    if not denoised_channels:
                        denoised_movie, denoised_channels, deepcad_log = self.run_deepcad_sources(
                            channel_movies,
                            movie,
                            out_dir,
                            invalid_start_frames,
                            cancel_event,
                        )
                    path.parent.mkdir(parents=True, exist_ok=True)
                    saved = []
                    for idx, (raw_channel, denoised_channel) in enumerate(
                        zip(channel_movies, denoised_channels),
                        start=1,
                    ):
                        if cancel_event.is_set():
                            raise TaskCancelled()
                        channel_path = path.with_name(f"{path.stem}_ch{idx}{path.suffix}")
                        self.save_movie_to_path(
                            core.blend_movies(raw_channel, denoised_channel, weight),
                            channel_path,
                            fs=fs,
                            bit_depth=save_bit_depth,
                            display_settings=(shadows, highlights, brightness, contrast),
                        )
                        saved.append(channel_path)
                    return {
                        "paths": saved,
                        "movie": denoised_movie,
                        "channels": tuple(denoised_channels),
                        "invalid_start_frames": invalid_start_frames,
                        "log": deepcad_log,
                    }

                self.enqueue_task(
                    "DeepCAD-RT 降噪并保存各通道视频",
                    save_deepcad_channels,
                    self._finish_deepcad_channel_save,
                )
                return

            def save_channels(cancel_event):
                path.parent.mkdir(parents=True, exist_ok=True)
                saved = []
                for idx, channel_movie in enumerate(channel_movies, start=1):
                    if cancel_event.is_set():
                        raise TaskCancelled()
                    channel_path = path.with_name(f"{path.stem}_ch{idx}{path.suffix}")
                    self.save_movie_to_path(channel_movie, channel_path, fs=fs, bit_depth=save_bit_depth, display_settings=(shadows, highlights, brightness, contrast))
                    saved.append(channel_path)
                return saved

            self.enqueue_task(
                "保存各通道视频",
                save_channels,
                lambda saved: self.log("已分别保存各通道视频：" + ", ".join(str(item) for item in saved)),
            )
            return

        if not deepcad_enabled:
            def save_plain(cancel_event):
                path.parent.mkdir(parents=True, exist_ok=True)
                self.save_movie_to_path(movie, path, fs=fs, bit_depth=save_bit_depth, display_settings=(shadows, highlights, brightness, contrast))
                if cancel_event.is_set():
                    raise TaskCancelled()
                return path

            self.enqueue_task("保存当前视频", save_plain, lambda result: self.log(f"视频已保存：{result}"))
            return
        weight = self.deepcad_weight()
        if self.deepcad_cache_is_current():
            denoised = self.deepcad_denoised_movie

            def save_cached_denoise(cancel_event):
                path.parent.mkdir(parents=True, exist_ok=True)
                self.save_movie_to_path(
                    core.blend_movies(movie, denoised, weight),
                    path,
                    fs=fs,
                    bit_depth=save_bit_depth,
                    display_settings=(shadows, highlights, brightness, contrast),
                )
                if cancel_event.is_set():
                    raise TaskCancelled()
                return path

            self.enqueue_task(
                "保存 DeepCAD-RT 视频",
                save_cached_denoise,
                lambda result: self.log(f"DeepCAD-RT 混合视频已保存：{result}"),
            )
            return

        out_dir = self.deepcad_temp_dir()
        invalid_start_frames = int(self.state.invalid_start_frames)
        self.log("已加入任务流：保存前运行 DeepCAD-RT 深度学习降噪。")

        def save_with_denoise(cancel_event):
            payload = {"path": str(path), "movie": None, "channels": (), "log": "", "error": ""}
            try:
                denoised, denoised_channels, log = self.run_deepcad_sources(
                    channel_movies,
                    movie,
                    out_dir,
                    invalid_start_frames,
                    cancel_event,
                )
                path.parent.mkdir(parents=True, exist_ok=True)
                self.save_movie_to_path(
                    core.blend_movies(movie, denoised, weight),
                    path,
                    fs=fs,
                    bit_depth=save_bit_depth,
                    display_settings=(shadows, highlights, brightness, contrast),
                )
                payload.update({
                    "movie": denoised,
                    "channels": denoised_channels,
                    "log": log,
                    "invalid_start_frames": invalid_start_frames,
                })
            except Exception as exc:
                payload["error"] = str(exc)
            if cancel_event.is_set():
                raise TaskCancelled()
            return payload

        self.enqueue_task("DeepCAD-RT 降噪并保存", save_with_denoise, self._finish_deepcad_save)

    def _finish_pseudocolor_save(self, payload):
        if payload.get("movie") is not None and self.state.movie is not None:
            self.deepcad_denoised_movie = payload["movie"]
            self.deepcad_denoised_channels = tuple(payload.get("channels", ()) or ())
            self.deepcad_cache_movie_id = id(self.state.movie)
            self.deepcad_cache_invalid_start_frames = payload.get("invalid_start_frames")
            self.deepcad_projection_cache = {}
            self.clear_channel_render_cache()
            self.redraw(preserve_view=True)
        prefix = "DeepCAD-RT 伪彩视频" if payload.get("channels") else "伪彩视频"
        self.log(f"{prefix}已保存：{payload['path']}")
        channel_paths = list(payload.get("channel_paths", ()) or ())
        if channel_paths:
            self.log(
                f"{prefix}另存各颜色单通道：{', '.join(str(item.name) for item in channel_paths)}"
            )
        log = str(payload.get("log", "")).strip()
        if log:
            self.log(log[-800:])

    def _finish_deepcad_channel_save(self, payload):
        if payload.get("movie") is not None and self.state.movie is not None:
            self.deepcad_denoised_movie = payload["movie"]
            self.deepcad_denoised_channels = tuple(payload.get("channels", ()) or ())
            self.deepcad_cache_movie_id = id(self.state.movie)
            self.deepcad_cache_invalid_start_frames = payload.get("invalid_start_frames")
            self.deepcad_projection_cache = {}
            self.clear_channel_render_cache()
            self.redraw(preserve_view=True)
        self.log("DeepCAD-RT 各通道视频已保存：" + ", ".join(str(item) for item in payload["paths"]))
        log = str(payload.get("log", "")).strip()
        if log:
            self.log(log[-800:])

    def _finish_deepcad_save(self, payload):
        if payload.get("error"):
            self.log(f"DeepCAD-RT 保存失败：{payload['error']}")
            messagebox.showerror("DeepCAD-RT 保存", self.worker_error_summary(payload["error"]))
            return
        if payload.get("movie") is not None and self.state.movie is not None:
            self.deepcad_denoised_movie = payload["movie"]
            self.deepcad_denoised_channels = tuple(payload.get("channels", ()) or ())
            self.deepcad_cache_movie_id = id(self.state.movie)
            self.deepcad_cache_invalid_start_frames = payload.get("invalid_start_frames")
            self.deepcad_projection_cache = {}
        self.log(f"DeepCAD-RT 混合视频已保存：{payload['path']}")
        log = str(payload.get("log", "")).strip()
        if log:
            self.log(log[-800:])

    def param_dialog(self, title, fields):
        if self.parameter_panel is not None:
            done = tk.BooleanVar(value=False)
            result = {"values": None}

            def apply(values):
                result["values"] = values
                done.set(True)

            def cancel():
                result["values"] = None
                done.set(True)
                self.clear_parameter_panel()

            self.show_parameter_panel(
                title,
                fields,
                apply,
                description="请在此调整参数，然后应用。",
                apply_text="应用",
                cancel_command=cancel,
            )
            self.root.wait_variable(done)
            return result["values"]
        dlg = ParameterDialog(self.root, title, fields)
        return dlg.values

    def apply_movie_operation(
        self,
        label,
        func,
        on_complete=None,
        *,
        workflow_step=None,
        workflow_run_id=None,
        workflow_is_last=False,
        protocol_adapter=None,
    ):
        if not self.require_movie():
            return
        try:
            self.apply_protocol(update_baseline=False)
            protocol = {
                "frame_count": int(self.state.movie.shape[0]),
                "fs": float(self.state.fs),
                "invalid_start_frames": int(self.state.invalid_start_frames),
                "invalid_end_frames": int(getattr(self.state, "invalid_end_frames", 0)),
                "baseline_start_frame": int(self.state.baseline_start_frame),
                "baseline_duration_frames": int(self.state.baseline_duration_frames),
                "current_frame": int(self.current_frame.get()),
                "trigger_frames": np.asarray(self.state.trigger_frames, dtype=int).reshape(-1).copy(),
            }
            protocol_notes = []
            if protocol_adapter is not None:
                protocol, protocol_notes = protocol_adapter(protocol)
            baseline_start = int(protocol["baseline_start_frame"])
            baseline_duration = int(protocol["baseline_duration_frames"])
            invalid_start_frames = int(protocol["invalid_start_frames"])
            projection_mode = self.projection_mode.get()
            acceleration = self.acceleration()
            deepcad_snapshot = self.deepcad_blend_snapshot()

            def worker(cancel_event):
                source_id = id(self.state.movie)
                deepcad_weight_used = float(deepcad_snapshot["weight"]) if deepcad_snapshot else 0.0
                channel_sources = tuple(
                    self.blended_channel_inputs(self.channel_movies(), deepcad_snapshot))
                if channel_sources:
                    processed_channels = []
                    for source in channel_sources:
                        if cancel_event.is_set():
                            raise TaskCancelled()
                        processed_channels.append(func(np.asarray(source, dtype=np.float32).copy()))
                    processed_movie = core.two_photon_analysis_movie(tuple(processed_channels))
                else:
                    processed_channels = ()
                    blended = self.blended_movie_inputs(self.state.movie, deepcad_snapshot)
                    processed_movie = func(np.asarray(blended, dtype=np.float32).copy())
                if cancel_event.is_set():
                    raise TaskCancelled()
                cache_meta = self.prepare_cache_step(
                    label, tuple(processed_channels) or (processed_movie,), source_id=source_id
                )
                if cancel_event.is_set():
                    raise TaskCancelled()
                baseline = core.baseline_from_frames(
                    processed_movie,
                    baseline_start,
                    baseline_duration,
                    invalid_start_frames=invalid_start_frames,
                )
                projection = core.compute_projection(
                    processed_movie,
                    projection_mode,
                    acceleration=acceleration,
                    mean_start_frame=baseline_start,
                    mean_duration_frames=baseline_duration,
                    invalid_start_frames=invalid_start_frames,
                )
                return {
                    "source_id": source_id,
                    "movie": processed_movie,
                    "channels": tuple(processed_channels),
                    "baseline": baseline,
                    "projection": projection,
                    "deepcad_weight": deepcad_weight_used,
                    **cache_meta,
                }

            def finish(result):
                if result["source_id"] != id(self.state.movie):
                    self.discard_cache_step(result)
                    self.log(f"已忽略过期的处理结果：{label}")
                    return
                self.push_history(label)
                self.state.movie = result["movie"]
                self.mark_movie_changed()
                if protocol_adapter is not None:
                    for note in protocol_notes:
                        self.log(note)
                    self.apply_protocol_values(protocol)
                if result["channels"]:
                    self.state.converted_channel_movies = result["channels"]
                    self._converted_frame_cache = (None, None, None)
                    self._converted_projection_cache = {}
                self.state.baseline_image = result["baseline"]
                self.state.dff_movie = None
                self.state.traces = None
                self.state.display_image = result["projection"]
                self.display_source = ("projection", projection_mode)
                self.clear_deepcad_cache()
                self.update_frame_controls()
                self.update_channel_color_buttons()
                self.redraw(preserve_view=False)
                if result.get("deepcad_weight"):
                    self.log(
                        f"输入为 DeepCAD-RT 混合像素（权重 {result['deepcad_weight']:g}），降噪已并入本步结果。"
                    )
                self.commit_cache_step(
                    label,
                    result,
                    channels=tuple(result["channels"]) or (result["movie"],),
                    parameters=(workflow_step or {}).get("parameters"),
                    workflow_step=workflow_step,
                )
                self.log(f"处理完成：{label}")
                if on_complete is not None:
                    on_complete()

            return self.enqueue_task(
                label,
                worker,
                finish,
                workflow_step=workflow_step,
                workflow_run_id=workflow_run_id,
                workflow_is_last=workflow_is_last,
            )
        except Exception as exc:
            traceback.print_exc()
            messagebox.showerror(label, str(exc))

    def show_preprocess_parameters(self, action_id):
        spec = PREPROCESS_PANEL_SPECS.get(action_id)
        if spec is None:
            return
        if action_id == "auto_crop_edges":
            self.show_auto_crop_edges_panel()
            return
        fields = spec.get("fields", [])
        if action_id == "display_adjustment":
            fields = [
                ("shadows", "阴影 (%)", self.display_shadows_var.get()),
                ("highlights", "高亮 (%)", self.display_highlights_var.get()),
                ("brightness", "亮度 (-100 至 100)", self.display_brightness_var.get()),
                ("contrast", "对比 (0 至 300)", self.display_contrast_var.get()),
            ]
        self.show_parameter_panel(
            spec["label"],
            fields,
            lambda values, key=action_id: self.run_preprocess_action(key, values),
            description=spec.get("description", ""),
            apply_text="运行",
        )

    def clear_auto_crop_preview(self, redraw=True):
        self.auto_crop_fit_token += 1
        self.auto_crop_bounds = None
        self.auto_crop_drag_mode = None
        self.auto_crop_drag_start = None
        self.auto_crop_drag_origin_bounds = None
        if redraw and self.state.display_image is not None:
            self.redraw(preserve_view=True)

    def cancel_auto_crop_edges(self):
        if self.auto_crop_confirmation_pending:
            self.set_parameter_feedback("裁剪任务已提交，请等待当前任务完成。")
            return
        self.clear_parameter_panel()

    def _update_auto_crop_summary(self):
        if self.auto_crop_bounds is None:
            text = "尚未生成裁剪框"
        else:
            x0, y0, x1, y1 = self.auto_crop_bounds
            text = f"x={x0}:{x1}，y={y0}:{y1}；输出 {x1 - x0} x {y1 - y0} px"
        value_var = self.parameter_vars.get("crop_bounds_summary")
        if value_var is not None:
            value_var.set(text)

    def _auto_crop_hit_mode(self, x, y):
        if self.auto_crop_bounds is None:
            return None
        x0, y0, x1, y1 = self.auto_crop_bounds
        x_span = abs(float(self.ax.get_xlim()[1] - self.ax.get_xlim()[0]))
        y_span = abs(float(self.ax.get_ylim()[1] - self.ax.get_ylim()[0]))
        tolerance = max(2.0, min(x_span, y_span) * 0.018)
        near_left = abs(x - x0) <= tolerance
        near_right = abs(x - x1) <= tolerance
        near_top = abs(y - y0) <= tolerance
        near_bottom = abs(y - y1) <= tolerance
        within_x = x0 - tolerance <= x <= x1 + tolerance
        within_y = y0 - tolerance <= y <= y1 + tolerance
        for matched, mode in (
            (near_left and near_top, "top_left"),
            (near_right and near_top, "top_right"),
            (near_left and near_bottom, "bottom_left"),
            (near_right and near_bottom, "bottom_right"),
            (near_left and within_y, "left"),
            (near_right and within_y, "right"),
            (near_top and within_x, "top"),
            (near_bottom and within_x, "bottom"),
        ):
            if matched:
                return mode
        if x0 <= x <= x1 and y0 <= y <= y1:
            return "move"
        return None

    def _start_auto_crop_drag(self, event):
        if self.auto_crop_confirmation_pending or event.button != 1 or event.xdata is None or event.ydata is None:
            return
        x, y = float(event.xdata) + 0.5, float(event.ydata) + 0.5
        mode = self._auto_crop_hit_mode(x, y)
        if mode is None:
            return
        self.auto_crop_fit_token += 1
        self.auto_crop_drag_mode = mode
        self.auto_crop_drag_start = (x, y)
        self.auto_crop_drag_origin_bounds = tuple(self.auto_crop_bounds)

    def _update_auto_crop_drag(self, event):
        if (
            self.auto_crop_confirmation_pending
            or self.auto_crop_drag_mode is None
            or self.auto_crop_drag_start is None
            or self.auto_crop_drag_origin_bounds is None
            or event.inaxes != self.ax
            or event.xdata is None
            or event.ydata is None
            or self.state.display_image is None
        ):
            return
        height, width = np.asarray(self.state.display_image).shape[:2]
        minimum = min(16, height, width)
        x, y = float(event.xdata) + 0.5, float(event.ydata) + 0.5
        start_x, start_y = self.auto_crop_drag_start
        x0, y0, x1, y1 = self.auto_crop_drag_origin_bounds
        mode = self.auto_crop_drag_mode
        if mode == "move":
            crop_width, crop_height = x1 - x0, y1 - y0
            x0 = min(max(0, int(round(x0 + x - start_x))), width - crop_width)
            y0 = min(max(0, int(round(y0 + y - start_y))), height - crop_height)
            x1, y1 = x0 + crop_width, y0 + crop_height
        else:
            if "left" in mode:
                x0 = min(max(0, int(round(x))), x1 - minimum)
            if "right" in mode:
                x1 = max(min(width, int(round(x))), x0 + minimum)
            if "top" in mode:
                y0 = min(max(0, int(round(y))), y1 - minimum)
            if "bottom" in mode:
                y1 = max(min(height, int(round(y))), y0 + minimum)
        self.auto_crop_bounds = (int(x0), int(y0), int(x1), int(y1))
        self._update_auto_crop_summary()
        self.redraw(preserve_view=True)

    def show_auto_crop_edges_panel(self):
        spec = PREPROCESS_PANEL_SPECS["auto_crop_edges"]
        if self.auto_crop_confirmation_pending:
            if self.active_parameter_panel_id == "auto_crop_edges":
                self.set_parameter_feedback("裁剪任务已提交，请等待当前任务完成。")
            self.log("自动裁剪无效边缘任务仍在等待或执行，本次未重复打开。")
            return
        if self.state.movie is None:
            self.clear_auto_crop_preview(redraw=False)
            self.show_parameter_panel(
                spec["label"],
                [{"type": "note", "text": "请先在数据区域导入视频、TIFF 或双光子数据。"}],
                description=spec["description"],
                cancel_command=self.cancel_auto_crop_edges,
                panel_id="auto_crop_edges",
            )
            self.set_parameter_feedback("请先导入数据，再进行无效边缘拟合。")
            return
        height, width = np.asarray(self.state.movie).shape[1:]
        self.clear_auto_crop_preview(redraw=False)
        self.auto_crop_bounds = (0, 0, int(width), int(height))
        fields = [
            {
                "type": "readonly",
                "key": "crop_bounds_summary",
                "label": "当前裁剪范围",
                "default": "",
            },
            {
                "type": "buttons",
                "columns": 1,
                "actions": (
                    ("重新自动拟合", self.refit_auto_crop_edges),
                    ("确认裁剪", self.confirm_auto_crop_edges, "Accent.TButton"),
                ),
            },
            {
                "type": "note",
                "text": "拖动框内可移动整个范围；拖动四条边或八个控制点可调整尺寸。裁剪后可使用“撤销”恢复。",
            },
        ]
        self.show_parameter_panel(
            spec["label"],
            fields,
            description=spec["description"],
            cancel_command=self.cancel_auto_crop_edges,
            panel_id="auto_crop_edges",
        )
        self._update_auto_crop_summary()
        self.redraw(preserve_view=True)
        self.refit_auto_crop_edges()

    def refit_auto_crop_edges(self):
        if self.state.movie is None or self.active_parameter_panel_id != "auto_crop_edges":
            return
        self.auto_crop_fit_token += 1
        token = self.auto_crop_fit_token
        self.set_parameter_feedback("正在分析稳定有效边缘，结果会自动更新到主预览。")

        def worker(cancel_event):
            source = self.state.movie
            if source is None:
                raise ValueError("当前没有可拟合的视频。")
            source_id = id(source)
            bounds = core.estimate_stable_crop_bounds(np.asarray(source))
            if cancel_event.is_set():
                raise TaskCancelled()
            return source_id, bounds

        def finish(result):
            result_source_id, bounds = result
            if (
                token != self.auto_crop_fit_token
                or self.active_parameter_panel_id != "auto_crop_edges"
                or result_source_id != id(self.state.movie)
            ):
                return
            self.auto_crop_bounds = tuple(int(value) for value in bounds)
            self._update_auto_crop_summary()
            self.redraw(preserve_view=True)
            x0, y0, x1, y1 = self.auto_crop_bounds
            if (x0, y0, x1, y1) == (0, 0, self.state.movie.shape[2], self.state.movie.shape[1]):
                self.set_parameter_feedback("未发现可信的连续无效外缘；当前保留全画面，可手动拖动边界。")
            else:
                self.set_parameter_feedback("自动拟合完成。请检查主预览中的范围，必要时拖动调整后确认。")

        def fail(exc):
            if token == self.auto_crop_fit_token and self.active_parameter_panel_id == "auto_crop_edges":
                self.set_parameter_feedback(f"自动拟合失败：{exc}", error=True)
            self.log(f"自动裁剪无效边缘拟合失败：{exc}")

        self.enqueue_task("拟合有效画面边缘", worker, finish, on_error=fail)

    def confirm_auto_crop_edges(self):
        if self.state.movie is None or self.auto_crop_bounds is None or self.auto_crop_confirmation_pending:
            return
        bounds = tuple(int(value) for value in self.auto_crop_bounds)
        height, width = np.asarray(self.state.movie).shape[1:]
        if bounds == (0, 0, width, height):
            self.set_parameter_feedback("当前范围是完整画面，无需裁剪；可先拖动边界。")
            return
        try:
            self.apply_protocol(update_baseline=False)
            raw_source = self.state.movie
            source_id = id(raw_source)
            deepcad_snapshot = self.deepcad_blend_snapshot()
            source = self.blended_movie_inputs(raw_source, deepcad_snapshot)
            channel_sources = tuple(
                self.blended_channel_inputs(self.channel_movies(), deepcad_snapshot))
            roi_sources = tuple(np.asarray(mask, dtype=bool).copy() for mask in self.state.roi_masks)
            roi_names = tuple(self.state.roi_names)
            roi_metadata = tuple(dict(item) for item in self.state.roi_metadata)
            source_roi_revision = int(self.state.roi_revision)
            baseline_start = int(self.state.baseline_start_frame)
            baseline_duration = int(self.state.baseline_duration_frames)
            invalid_start_frames = int(self.state.invalid_start_frames)
            projection_mode = self.projection_mode.get()
            acceleration = self.acceleration()
            self.auto_crop_confirmation_token += 1
            confirmation_token = self.auto_crop_confirmation_token
            self.auto_crop_confirmation_pending = True
            self.set_parameter_feedback("裁剪已加入任务流，正在等待执行。")

            def worker(cancel_event):
                if channel_sources:
                    channels = []
                    for channel in channel_sources:
                        if cancel_event.is_set():
                            raise TaskCancelled()
                        channels.append(core.crop_movie_bounds(channel, bounds))
                    channels = tuple(channels)
                    movie = core.two_photon_analysis_movie(channels)
                else:
                    channels = ()
                    movie = core.crop_movie_bounds(source, bounds)
                cropped_rois = []
                cropped_names = []
                cropped_metadata = []
                for index, mask in enumerate(roi_sources):
                    cropped_mask = core.crop_spatial_mask(mask, bounds).astype(bool, copy=False)
                    if np.any(cropped_mask):
                        cropped_rois.append(cropped_mask)
                        cropped_names.append(roi_names[index] if index < len(roi_names) else f"ROI{index + 1}")
                        cropped_metadata.append(dict(roi_metadata[index]) if index < len(roi_metadata) else {})
                if cancel_event.is_set():
                    raise TaskCancelled()
                deepcad_weight_used = float(deepcad_snapshot["weight"]) if deepcad_snapshot else 0.0
                cache_meta = self.prepare_cache_step(
                    "自动裁剪无效边缘", tuple(channels) or (movie,), source_id=source_id)
                if cancel_event.is_set():
                    raise TaskCancelled()
                baseline = core.baseline_from_frames(
                    movie,
                    baseline_start,
                    baseline_duration,
                    invalid_start_frames=invalid_start_frames,
                )
                projection = core.compute_projection(
                    movie,
                    projection_mode,
                    acceleration=acceleration,
                    mean_start_frame=baseline_start,
                    mean_duration_frames=baseline_duration,
                    invalid_start_frames=invalid_start_frames,
                )
                return {
                    "source_id": source_id,
                    "roi_revision": source_roi_revision,
                    "movie": movie,
                    "channels": channels,
                    "rois": cropped_rois,
                    "roi_names": cropped_names,
                    "roi_metadata": cropped_metadata,
                    "baseline": baseline,
                    "projection": projection,
                    "removed_rois": len(roi_sources) - len(cropped_rois),
                    "deepcad_weight": deepcad_weight_used,
                    **cache_meta,
                }

            def finish(result):
                if confirmation_token != self.auto_crop_confirmation_token:
                    self.discard_cache_step(result)
                    return
                self.auto_crop_confirmation_pending = False
                if result["source_id"] != id(self.state.movie):
                    self.discard_cache_step(result)
                    if self.active_parameter_panel_id == "auto_crop_edges":
                        self.set_parameter_feedback("当前视频已变化，已忽略过期的裁剪结果。", error=True)
                    self.log("当前视频已变化，已忽略过期的自动裁剪结果。")
                    return
                if result["roi_revision"] != self.state.roi_revision:
                    self.discard_cache_step(result)
                    if self.active_parameter_panel_id == "auto_crop_edges":
                        self.set_parameter_feedback("ROI 已在等待期间变化，已忽略过期的裁剪结果。", error=True)
                    self.log("ROI 已在等待期间变化，已忽略过期的自动裁剪结果。")
                    return
                self.push_history("自动裁剪无效边缘", include_rois=True)
                self.state.movie = result["movie"]
                self.state.converted_channel_movies = tuple(result["channels"])
                self.state.roi_masks = list(result["rois"])
                self.state.roi_names = list(result["roi_names"])
                self.state.roi_metadata = [dict(item) for item in result["roi_metadata"]]
                self.state.roi_revision += 1
                self.state.baseline_image = result["baseline"]
                self.state.display_image = result["projection"]
                self.state.dff_movie = None
                self.state.traces = None
                self.display_source = ("projection", projection_mode)
                self.highlighted_roi_index = None
                self.current_polygon = []
                self.freehand_drawing = False
                self.vessel_mask = None
                self.mark_movie_changed()
                self.clear_channel_render_cache()
                self.clear_deepcad_cache()
                self.update_frame_controls()
                self.update_channel_color_buttons()
                self._view_limits = None
                self._view_is_fit = True
                if self.active_parameter_panel_id == "auto_crop_edges":
                    self.clear_parameter_panel()
                else:
                    self.clear_auto_crop_preview(redraw=False)
                self.redraw(preserve_view=False)
                self.refresh_roi_list_if_visible()
                removed = result["removed_rois"]
                roi_note = f"；移除 {removed} 个裁剪后为空的 ROI" if removed else ""
                self.log(
                    f"自动裁剪无效边缘完成：{width} x {height} -> "
                    f"{result['movie'].shape[2]} x {result['movie'].shape[1]} px{roi_note}。"
                )
                if result.get("deepcad_weight"):
                    self.log(
                        f"输入为 DeepCAD-RT 混合像素（权重 {result['deepcad_weight']:g}），降噪已并入本步结果。"
                    )
                self.commit_cache_step(
                    "自动裁剪无效边缘", result,
                    channels=tuple(result["channels"]) or (result["movie"],),
                    parameters={"bounds": [int(v) for v in bounds]},
                )

            def fail(exc):
                if confirmation_token != self.auto_crop_confirmation_token:
                    return
                self.auto_crop_confirmation_pending = False
                if self.active_parameter_panel_id == "auto_crop_edges":
                    self.set_parameter_feedback(f"裁剪失败：{exc}", error=True)
                self.log(f"自动裁剪无效边缘失败：{exc}")

            def cancelled():
                if confirmation_token != self.auto_crop_confirmation_token:
                    return
                self.auto_crop_confirmation_pending = False
                if self.active_parameter_panel_id == "auto_crop_edges":
                    self.set_parameter_feedback("已取消裁剪。")

            self.enqueue_task("自动裁剪无效边缘", worker, finish, on_error=fail, on_cancel=cancelled)
        except Exception as exc:
            self.auto_crop_confirmation_pending = False
            self.set_parameter_feedback(f"裁剪参数无效：{exc}", error=True)
            self.log(f"自动裁剪无效边缘参数无效：{exc}")

    def _param_float(self, values, key, default=0.0, min_value=None, max_value=None):
        raw = values.get(key, default)
        value = float(raw)
        if min_value is not None:
            value = max(float(min_value), value)
        if max_value is not None:
            value = min(float(max_value), value)
        return value

    def _param_int(self, values, key, default=0, min_value=None, max_value=None):
        value = int(round(self._param_float(values, key, default, min_value, max_value)))
        return value

    def run_preprocess_action(self, action_id, values, workflow_run_id=None, workflow_is_last=False):
        label = PREPROCESS_PANEL_SPECS.get(action_id, {}).get("label", {"load_roi": "载入 ROI"}.get(action_id, action_id))
        workflow_step = None
        if action_id in workflow_core.SUPPORTED_FUNCTIONS:
            workflow_step = {
                "function": action_id,
                "name": label,
                "parameters": dict(values),
            }
        workflow_options = {
            "workflow_step": workflow_step,
            "workflow_run_id": workflow_run_id,
            "workflow_is_last": workflow_is_last,
        }
        try:
            if action_id == "display_adjustment":
                shadows, highlights, brightness, contrast = core.normalized_display_controls(
                    values.get("shadows", 1),
                    values.get("highlights", 99),
                    values.get("brightness", 0),
                    values.get("contrast", 100),
                )
                self.display_shadows_var.set(f"{shadows:.4g}")
                self.display_highlights_var.set(f"{highlights:.4g}")
                self.display_brightness_var.set(f"{brightness:.4g}")
                self.display_contrast_var.set(f"{contrast:.4g}")
                self._display_limits_cache = {}
                self.redraw(preserve_view=True)
                self.set_parameter_feedback("显示调节已应用；仅影响预览和 AVI 导出。")
                return
            if action_id == "caiman_motion":
                return self.run_caiman_motion_from_values(values, **workflow_options)
            if action_id == "load_roi":
                return self.run_load_roi_from_values(values, **workflow_options)
            if action_id == "builtin_rigid_motion":
                reference_mode = str(values.get("reference_mode", "auto")).strip().lower()
                if reference_mode not in {"auto", "manual"}:
                    reference_mode = "auto"
                reference_start = self._param_int(values, "reference_start", 0, min_value=0)
                reference_frames = self._param_int(values, "reference_frames", 100, min_value=1)
                max_shift = self._param_float(values, "max_shift", 15.0, min_value=0.0)
                flexible_strength = self._param_float(values, "flexible_strength", 0.0, min_value=0.0, max_value=1.0)
                local_block_size = self._param_int(values, "local_block_size", 96, min_value=8)
                max_local_deformation = self._param_float(
                    values,
                    "max_local_deformation",
                    3.0,
                    min_value=0.0,
                )

                motion_details = {}

                def run(m):
                    corrected, shifts, info = core.fast_motion_correction(
                        m,
                        reference_mode=reference_mode,
                        reference_start=reference_start,
                        reference_frames=reference_frames,
                        max_shift=max_shift,
                        flexible_strength=flexible_strength,
                        local_block_size=local_block_size,
                        max_local_deformation=max_local_deformation,
                    )
                    shift_array = np.abs(np.asarray(shifts, dtype=np.float32))
                    motion_details["rigid"] = (
                        f"刚性参考区间：第 {info['reference_start']}-{info['reference_end'] - 1} 帧，"
                        f"锚定帧={info['anchor_frame']}；绝对位移中位数 dy/dx="
                        f"{np.median(shift_array, axis=0)}，最大值 dy/dx={np.max(shift_array, axis=0)}"
                    )
                    if info["local_applied"]:
                        motion_details["flexible"] = (
                            f"柔性矫正：强度={info['flexible_strength']:.2f}，"
                            f"有效块尺寸={info['local_block_size']} px，网格={info['local_grid_shape']}；"
                            f"局部绝对位移中位数 dy/dx={info['local_median_abs_shift']}，"
                            f"最大值 dy/dx={info['local_max_abs_shift_by_axis']}，"
                            f"触及形变上限比例={info['local_limit_hit_fraction']:.1%}"
                        )
                    elif info["local_skip_reason"] == "flexible_strength_zero":
                        motion_details["flexible"] = "柔性强度为 0，本次仅执行刚性矫正。"
                    else:
                        motion_details["flexible"] = f"柔性矫正未执行：{info['local_skip_reason']}"
                    return corrected

                def log_motion_details():
                    for line in motion_details.values():
                        self.log(line)

                return self.apply_movie_operation(
                    label,
                    run,
                    on_complete=log_motion_details,
                    **workflow_options,
                )
            if action_id == "image_shift":
                return self.run_image_shift_from_values(values, **workflow_options)
            if action_id == "gaussian_smooth":
                sigma = self._param_float(values, "sigma", 1.0, min_value=0.0)
                acceleration = self.acceleration()
                return self.apply_movie_operation(
                    label,
                    lambda m: core.gaussian_smooth_movie(m, sigma, acceleration=acceleration),
                    **workflow_options,
                )
            if action_id == "median_filter":
                size = self._param_int(values, "size", 3, min_value=1)
                return self.apply_movie_operation(
                    label,
                    lambda m: core.median_filter_movie(m, size),
                    **workflow_options,
                )
            if action_id == "temporal_bin_mean":
                bin_frames = max(2, self._param_int(values, "bin_frames", 4, min_value=1))
                return self.apply_movie_operation(
                    label,
                    lambda m: core.temporal_bin_mean_movie(m, bin_frames),
                    protocol_adapter=lambda protocol: core.remap_protocol_for_time_bin(protocol, bin_frames),
                    **workflow_options,
                )
            if action_id == "frame_moving_average":
                window = self._param_int(values, "window", 5, min_value=1)
                return self.apply_movie_operation(
                    label,
                    lambda m: core.frame_moving_average_movie(m, window),
                    **workflow_options,
                )
            if action_id == "background_subtract":
                percentile = self._param_float(values, "background_percentile", 20.0, min_value=0.0, max_value=99.0)
                sigma = self._param_float(values, "sigma", 20.0, min_value=1.0)
                strength = self._param_float(values, "subtraction_strength", 1.0, min_value=0.0, max_value=1.0)
                return self.apply_movie_operation(
                    label,
                    lambda m: core.background_subtract(
                        m,
                        sigma,
                        background_percentile=percentile,
                        subtraction_strength=strength,
                    ),
                    **workflow_options,
                )
            if action_id == "bleach_correction":
                return self.apply_movie_operation(label, core.bleach_correct, **workflow_options)
            if action_id == "enhance_contrast":
                clip_limit = self._param_float(values, "clip_limit", 0.02, min_value=0.001, max_value=1.0)
                return self.apply_movie_operation(
                    label,
                    lambda m: core.enhance_contrast(m, clip_limit=clip_limit),
                    **workflow_options,
                )
            if action_id == "detect_vessels":
                self.run_detect_vessels_from_values(values)
                return
            if action_id == "remove_vessel_artifact":
                threshold = self._param_float(values, "threshold", 90.0, min_value=0.0, max_value=100.0)
                return self.run_remove_vessels_from_values(label, threshold, **workflow_options)
        except Exception as exc:
            traceback.print_exc()
            messagebox.showerror(label, str(exc))

    def gaussian_smooth(self):
        self.show_preprocess_parameters("gaussian_smooth")

    def median_filter(self):
        self.show_preprocess_parameters("median_filter")

    def background_subtract(self):
        self.show_preprocess_parameters("background_subtract")

    def bleach_correct(self):
        self.show_preprocess_parameters("bleach_correction")

    def enhance_contrast(self):
        self.show_preprocess_parameters("enhance_contrast")

    def image_shift(self):
        self.show_preprocess_parameters("image_shift")

    def run_image_shift_from_values(
        self,
        values,
        *,
        workflow_step=None,
        workflow_run_id=None,
        workflow_is_last=False,
    ):
        search_range = self._param_int(values, "range", 10, min_value=0)
        row_parity = str(values.get("row_parity", "odd")).strip().lower()
        if row_parity not in {"odd", "even"}:
            row_parity = "odd"
        if search_range < 0:
            messagebox.showerror("图像行偏移校正", "搜索范围必须大于或等于 0。")
            return
        if not self.require_movie():
            return
        try:
            self.apply_protocol(update_baseline=False)
            baseline_start = int(self.state.baseline_start_frame)
            baseline_duration = int(self.state.baseline_duration_frames)
            invalid_start_frames = int(self.state.invalid_start_frames)
            projection_mode = self.projection_mode.get()
            acceleration = self.acceleration()
            deepcad_snapshot = self.deepcad_blend_snapshot()

            def worker(cancel_event):
                source_id = id(self.state.movie)
                sources = tuple(self.blended_channel_inputs(self.channel_movies(), deepcad_snapshot))
                source_movie = sources[0] if sources else self.blended_movie_inputs(self.state.movie, deepcad_snapshot)
                shift = core.estimate_interlacing_shift_from_movie(source_movie, search_range=search_range, row_parity=row_parity)
                if cancel_event.is_set():
                    raise TaskCancelled()
                if shift == 0:
                    return {"source_id": source_id, "shift": 0}
                if sources:
                    processed_channels = tuple(np.asarray(movie, dtype=np.float32).copy() for movie in sources)
                    for movie in processed_channels:
                        core.apply_interlacing_shift_movie_inplace(movie, shift, row_parity=row_parity)
                    processed_movie = core.two_photon_analysis_movie(processed_channels)
                else:
                    processed_channels = ()
                    processed_movie = core.apply_interlacing_shift_movie(
                        np.asarray(source_movie, dtype=np.float32).copy(), shift, row_parity=row_parity
                    )
                if cancel_event.is_set():
                    raise TaskCancelled()
                cache_meta = self.prepare_cache_step(
                    "图像行偏移校正", tuple(processed_channels) or (processed_movie,), source_id=source_id
                )
                return {
                    "source_id": source_id,
                    "shift": int(shift),
                    "movie": processed_movie,
                    "channels": processed_channels,
                    "deepcad_weight": float(deepcad_snapshot["weight"]) if deepcad_snapshot else 0.0,
                    "baseline": core.baseline_from_frames(
                        processed_movie,
                        baseline_start,
                        baseline_duration,
                        invalid_start_frames=invalid_start_frames,
                    ),
                    "projection": core.compute_projection(
                        processed_movie,
                        projection_mode,
                        acceleration=acceleration,
                        mean_start_frame=baseline_start,
                        mean_duration_frames=baseline_duration,
                        invalid_start_frames=invalid_start_frames,
                    ),
                    **cache_meta,
                }

            def finish(result):
                if result["source_id"] != id(self.state.movie):
                    self.discard_cache_step(result)
                    self.log("已忽略过期的图像行偏移校正结果。")
                    return
                if result["shift"] == 0:
                    self.log("图像行偏移校正：估计偏移=0 px，未应用校正。")
                    return
                self.push_history("图像行偏移校正")
                self.state.movie = result["movie"]
                self.mark_movie_changed()
                if result["channels"]:
                    self.state.converted_channel_movies = result["channels"]
                    self.clear_channel_render_cache()
                self.state.baseline_image = result["baseline"]
                self.state.dff_movie = None
                self.state.traces = None
                self.state.display_image = result["projection"]
                self.display_source = ("projection", projection_mode)
                self.clear_deepcad_cache()
                self.update_frame_controls()
                self.update_channel_color_buttons()
                self.redraw(preserve_view=False)
                row_name = "奇数行" if row_parity == "odd" else "偶数行"
                channel_note = "，已应用于全部通道" if result["channels"] else ""
                self.log(f"图像行偏移校正：估计偏移={result['shift']} px，移动{row_name}{channel_note}。")
                if result.get("deepcad_weight"):
                    self.log(
                        f"输入为 DeepCAD-RT 混合像素（权重 {result['deepcad_weight']:g}），降噪已并入本步结果。"
                    )
                self.commit_cache_step(
                    "图像行偏移校正", result,
                    channels=tuple(result["channels"]) or (result["movie"],),
                    parameters={"shift_px": int(result["shift"]), "row_parity": row_parity,
                                "search_range": int(search_range)},
                    workflow_step=workflow_step,
                )

            return self.enqueue_task(
                "图像行偏移校正",
                worker,
                finish,
                workflow_step=workflow_step,
                workflow_run_id=workflow_run_id,
                workflow_is_last=workflow_is_last,
            )
        except Exception as exc:
            traceback.print_exc()
            messagebox.showerror("图像行偏移校正", str(exc))

    def builtin_motion(self):
        self.show_preprocess_parameters("builtin_rigid_motion")

    def detect_vessels(self):
        self.show_preprocess_parameters("detect_vessels")

    def run_detect_vessels_from_values(self, values):
        if not self.require_movie():
            return
        threshold = self._param_float(values, "threshold", 90.0, min_value=0.0, max_value=100.0)
        alpha = self._param_float(values, "alpha", 0.45, min_value=0.0, max_value=1.0)
        fs = float(self.state.fs)

        def worker(cancel_event):
            source_id = id(self.state.movie)
            mask, vesselness = core.detect_vessels(np.asarray(self.state.movie, dtype=np.float32), fs, threshold)
            if cancel_event.is_set():
                raise TaskCancelled()
            return source_id, mask, vesselness

        def finish(result):
            source_id, mask, _vesselness = result
            if source_id != id(self.state.movie):
                self.log("已忽略过期的血管检测结果。")
                return
            self.vessel_mask = mask
            extra = np.zeros(mask.shape + (4,), dtype=np.float32)
            extra[..., 0] = mask
            extra[..., 3] = mask * alpha
            self.redraw(extra=extra)
            self.log(f"检测到血管/伪影像素：{int(mask.sum())}")

        self.enqueue_task("血管/伪影检测", worker, finish)

    def run_remove_vessels_from_values(
        self,
        label,
        threshold,
        *,
        workflow_step=None,
        workflow_run_id=None,
        workflow_is_last=False,
    ):
        if not self.require_movie():
            return
        self.apply_protocol(update_baseline=False)
        baseline_start = int(self.state.baseline_start_frame)
        baseline_duration = int(self.state.baseline_duration_frames)
        invalid_start_frames = int(self.state.invalid_start_frames)
        projection_mode = self.projection_mode.get()
        acceleration = self.acceleration()
        fs = float(self.state.fs)
        deepcad_snapshot = self.deepcad_blend_snapshot()

        def worker(cancel_event):
            source_id = id(self.state.movie)
            source_movie = self.blended_movie_inputs(self.state.movie, deepcad_snapshot)
            mask, _vesselness = core.detect_vessels(np.asarray(source_movie, dtype=np.float32), fs, threshold)
            if cancel_event.is_set():
                raise TaskCancelled()
            sources = tuple(self.blended_channel_inputs(self.channel_movies(), deepcad_snapshot))
            if sources:
                channels = tuple(core.suppress_vessels(np.asarray(movie, dtype=np.float32).copy(), mask) for movie in sources)
                processed = core.two_photon_analysis_movie(channels)
            else:
                channels = ()
                processed = core.suppress_vessels(np.asarray(source_movie, dtype=np.float32).copy(), mask)
            if cancel_event.is_set():
                raise TaskCancelled()
            cache_meta = self.prepare_cache_step(
                label, tuple(channels) or (processed,), source_id=source_id
            )
            return {
                "source_id": source_id,
                "mask": mask,
                "movie": processed,
                "channels": channels,
                "deepcad_weight": float(deepcad_snapshot["weight"]) if deepcad_snapshot else 0.0,
                "baseline": core.baseline_from_frames(
                    processed,
                    baseline_start,
                    baseline_duration,
                    invalid_start_frames=invalid_start_frames,
                ),
                "projection": core.compute_projection(
                    processed,
                    projection_mode,
                    acceleration=acceleration,
                    mean_start_frame=baseline_start,
                    mean_duration_frames=baseline_duration,
                    invalid_start_frames=invalid_start_frames,
                ),
                **cache_meta,
            }

        def finish(result):
            if result["source_id"] != id(self.state.movie):
                self.discard_cache_step(result)
                self.log(f"已忽略过期的处理结果：{label}")
                return
            self.push_history(label)
            self.vessel_mask = result["mask"]
            self.state.movie = result["movie"]
            self.mark_movie_changed()
            if result["channels"]:
                self.state.converted_channel_movies = result["channels"]
                self.clear_channel_render_cache()
            self.state.baseline_image = result["baseline"]
            self.state.dff_movie = None
            self.state.traces = None
            self.state.display_image = result["projection"]
            self.display_source = ("projection", projection_mode)
            self.clear_deepcad_cache()
            self.update_frame_controls()
            self.update_channel_color_buttons()
            self.redraw(preserve_view=False)
            self.log(f"处理完成：{label}")
            if result.get("deepcad_weight"):
                self.log(
                    f"输入为 DeepCAD-RT 混合像素（权重 {result['deepcad_weight']:g}），降噪已并入本步结果。"
                )
            self.commit_cache_step(
                label, result,
                channels=tuple(result["channels"]) or (result["movie"],),
                parameters={"threshold": float(threshold)},
                workflow_step=workflow_step,
            )

        return self.enqueue_task(
            label,
            worker,
            finish,
            workflow_step=workflow_step,
            workflow_run_id=workflow_run_id,
            workflow_is_last=workflow_is_last,
        )

    def remove_vessels(self):
        self.show_preprocess_parameters("remove_vessel_artifact")

    def show_dff_heatmap(self):
        if not self.require_movie():
            return
        def operation(movie, baseline, _traces, _masks, _names, _fs, _frames, context, _cancel_event):
            return np.mean(
                core.compute_dff(movie, baseline, acceleration=context["acceleration"]),
                axis=0,
            )

        def finish(heatmap):
            self.state.display_image = heatmap
            self.display_source = ("custom", "dff_heatmap")
            self.redraw(preserve_view=False)
            self.log("正在显示均值 dF/F 热图。")

        self.queue_analysis_operation("计算均值 dF/F 热图", operation, finish)

    def heatmap_mask(self, use_roi=True):
        if use_roi and self.state.roi_masks:
            return np.any(np.stack(self.state.roi_masks).astype(bool), axis=0)
        return np.ones(self.state.movie.shape[1:], dtype=bool)

    def generate_heatmap_avi(self):
        if not self.require_movie():
            return
        def operation(movie, baseline, _traces, _masks, _names, _fs, _frames, context, _cancel_event):
            return core.compute_dff(movie, baseline, acceleration=context["acceleration"])

        self.queue_analysis_operation("准备热图 AVI", operation, self._show_heatmap_video_panel)

    def _show_heatmap_video_panel(self, dff):
        saved = self.user_settings.get("heatmap_avi", {})
        self._heatmap_panel_state = {
            "dff": np.asarray(dff, dtype=np.float32),
            "task": None,
            "original_source": self.display_source,
        }
        self.show_parameter_panel(
            "生成热图 AVI",
            [
                ("alpha", "叠加透明度", saved.get("alpha", 0.55)),
                ("sigma", "平滑 sigma", saved.get("sigma", 1.2)),
                ("low", "低百分位", saved.get("low", 1)),
                ("high", "高百分位", saved.get("high", 99)),
                ("max_display", "最大显示强度", saved.get("max_display", "auto")),
                {"key": "show_colorbar", "label": "显示色条", "default": bool(saved.get("show_colorbar", True)), "type": "checkbox"},
                {"key": "heatmap_only", "label": "仅显示热图", "default": bool(saved.get("heatmap_only", False)), "type": "checkbox"},
                {"key": "roi_only", "label": "仅显示 ROI", "default": bool(saved.get("roi_only", True)), "type": "checkbox"},
                {"type": "note", "text": "预览使用底部时间条选择的当前帧，并显示在主图像区域。"},
                {
                    "type": "buttons",
                    "columns": 1,
                    "actions": (
                        ("刷新预览", self._update_heatmap_preview_from_panel),
                        ("保存 AVI", self._save_heatmap_video_from_panel, "Accent.TButton"),
                        ("取消当前生成", self.cancel_current_task),
                    ),
                },
            ],
            cancel_command=self._close_heatmap_video_panel,
        )
        self._update_heatmap_preview_from_panel()

    def _close_heatmap_video_panel(self):
        state = self._heatmap_panel_state
        self._heatmap_panel_state = None
        self.clear_parameter_panel()
        if state and getattr(self, "display_source", (None,))[0] == "heatmap_preview":
            self._restore_movie_display_source(state.get("original_source"))

    def _heatmap_panel_values(self):
        values = self.panel_parameter_values()
        low = float(values["low"])
        high = float(values["high"])
        if high <= low:
            high = low + 1.0
        return {
            "alpha": float(values["alpha"]),
            "sigma": float(values["sigma"]),
            "low": low,
            "high": high,
            "max_display": core.parse_optional_float(values.get("max_display", "auto")),
            "show_colorbar": bool(values.get("show_colorbar", True)),
            "heatmap_only": bool(values.get("heatmap_only", False)),
            "roi_only": bool(values.get("roi_only", True)),
        }

    def _update_heatmap_preview_from_panel(self):
        state = getattr(self, "_heatmap_panel_state", None)
        if not state or self.state.movie is None:
            return
        try:
            values = self._heatmap_panel_values()
            frame = min(max(0, int(self.current_frame.get())), self.state.movie.shape[0] - 1)
            mask = self.heatmap_mask(use_roi=values["roi_only"])
            vmin, vmax = core.heatmap_limits(
                state["dff"],
                values["low"],
                values["high"],
                max_display=values["max_display"],
            )
            preview = core.render_heatmap_frame_rgb(
                state["dff"][frame],
                self.state.movie[frame],
                mask,
                vmin,
                vmax,
                values["alpha"],
                values["sigma"],
                show_colorbar=values["show_colorbar"],
                heatmap_only=values["heatmap_only"],
            )
            self.state.display_image = preview
            self.display_source = ("heatmap_preview", frame)
            self.redraw(preserve_view=False)
            self.set_parameter_feedback(f"已更新第 {frame + 1}/{self.state.movie.shape[0]} 帧热图预览。")
        except Exception as exc:
            self.set_parameter_feedback(f"热图预览失败：{exc}", error=True)

    def _save_heatmap_video_from_panel(self):
        state = getattr(self, "_heatmap_panel_state", None)
        if not state or self.state.movie is None:
            return
        try:
            values = self._heatmap_panel_values()
        except (TypeError, ValueError) as exc:
            self.set_parameter_feedback(f"热图参数无效：{exc}", error=True)
            return
        path = filedialog.asksaveasfilename(
            title="保存热图 AVI",
            initialdir=str(self.analysis_default_dir()),
            initialfile=f"{self.analysis_name()}_heatmap.avi",
            defaultextension=".avi",
            filetypes=[("AVI 视频", "*.avi")],
            confirmoverwrite=True,
        )
        if not path:
            return
        self.user_settings["heatmap_avi"] = dict(values)
        self.user_settings["heatmap_avi"]["max_display"] = self.panel_parameter_values().get("max_display", "auto")
        save_user_settings(self.user_settings)
        mask = self.heatmap_mask(use_roi=values["roi_only"])
        movie = np.asarray(self.state.movie, dtype=np.float32).copy()
        dff = np.asarray(state["dff"], dtype=np.float32).copy()
        fs = float(self.state.fs)
        self.set_parameter_feedback("已加入任务流，等待生成热图 AVI。")

        def progress(done, total):
            self.post_ui_callback(self._update_heatmap_save_progress, done, total)

        def worker(cancel_event):
            completed = core.save_heatmap_video(
                path,
                dff,
                movie,
                mask,
                fs,
                alpha=values["alpha"],
                sigma=values["sigma"],
                low_percentile=values["low"],
                high_percentile=values["high"],
                max_display=values["max_display"],
                show_colorbar=values["show_colorbar"],
                heatmap_only=values["heatmap_only"],
                cancel_event=cancel_event,
                progress_callback=progress,
            )
            if cancel_event.is_set():
                raise TaskCancelled()
            return path, completed

        state["task"] = self.enqueue_task(
            "生成热图 AVI",
            worker,
            self._finish_heatmap_video_save,
            on_cancel=lambda: self.set_parameter_feedback("已取消生成热图 AVI。"),
        )

    def _update_heatmap_save_progress(self, done, total):
        if self._heatmap_panel_state is not None:
            self.set_parameter_feedback(f"正在生成热图 AVI：{done}/{total}")

    def _finish_heatmap_video_save(self, result):
        path, completed = result
        if completed:
            self.set_parameter_feedback(f"热图 AVI 已保存：{path}")
            self.log(f"热图 AVI 已保存：{path}")
        else:
            self.set_parameter_feedback("已取消生成热图 AVI。")

    def analysis_default_dir(self):
        if self.state.source_path:
            return Path(self.state.source_path).parent
        return APP_DIR

    def analysis_name(self):
        if self.state.source_path:
            stem = Path(self.state.source_path).stem
            if stem:
                return stem
        return "NewLight"

    def configured_peak_percentile(self):
        try:
            value = float(self.user_settings.get("peak_detection", {}).get("min_percentile", 25.0))
        except (TypeError, ValueError):
            return 25.0
        return value if np.isfinite(value) and 0.0 <= value <= 100.0 else 25.0

    def ask_analysis_save_path(self, title, initialfile, defaultextension, filetypes):
        path = filedialog.asksaveasfilename(
            title=title,
            initialdir=str(self.analysis_default_dir()),
            initialfile=initialfile,
            defaultextension=defaultextension,
            filetypes=filetypes,
            confirmoverwrite=True,
        )
        return Path(path) if path else None

    def ensure_baseline_image(self):
        if self.state.movie is not None and self.state.baseline_image is None:
            self.recompute_baseline_image()
        return self.state.baseline_image

    def ensure_traces(self, show_window=False):
        if self.state.traces is None:
            self.extract_traces(show_window=show_window)
        return self.state.traces

    def _trace_filter_settings(self):
        mode_var = getattr(self, "trace_filter_mode_var", None)
        low_var = getattr(self, "trace_filter_low_var", None)
        high_var = getattr(self, "trace_filter_high_var", None)
        mode_display = mode_var.get().strip() if mode_var is not None else "关闭"
        mode = "adaptive" if mode_display.startswith("自适应") else "manual" if mode_display.startswith("手动") else "off"
        try:
            low = float(low_var.get()) if low_var is not None else 0.1
            high = float(high_var.get()) if high_var is not None else 5.0
        except ValueError as exc:
            raise ValueError(f"带通频率必须是数字：{exc}")
        return mode, low, high

    def _trace_filter_signature(self):
        mode, low, high = self._trace_filter_settings()
        return mode, float(low), float(high)

    def _update_trace_filter_controls(self):
        mode = self.trace_filter_mode_var.get().strip()
        enabled = not mode.startswith("关闭")
        for var in (self.trace_filter_low_var, self.trace_filter_high_var):
            if not enabled:
                var.set(var.get())
        if mode.startswith("自适应"):
            self.trace_filter_band_var.set("自适应频带：运行提取后显示")
        elif mode.startswith("手动"):
            self.trace_filter_band_var.set("手动频带将受 Nyquist 频率限制")
        else:
            self.trace_filter_band_var.set("滤波已关闭")

    def _apply_trace_filter(self, traces, fs):
        mode, low, high = self._trace_filter_settings()
        if mode == "off":
            return np.asarray(traces, dtype=np.float32).copy(), None
        filtered, info = core.filter_trace_signals(
            np.asarray(traces, dtype=np.float32), float(fs),
            mode=mode, low_hz=low, high_hz=high,
        )
        return filtered, info

    def _refresh_trace_filter_band_label(self, traces, fs):
        band_var = getattr(self, "trace_filter_band_var", None)
        if band_var is None:
            return
        try:
            mode, low, high = self._trace_filter_settings()
            if mode == "off":
                band_var.set("滤波已关闭")
            elif mode == "adaptive":
                low, high = core.adaptive_trace_band(np.asarray(traces), float(fs))
                band_var.set(f"自适应频带：{low:.3g} - {high:.3g} Hz（CPU）")
            else:
                band_var.set(f"实际带通：{low:.3g} - {high:.3g} Hz（CPU）")
        except Exception as exc:
            band_var.set(f"频带估计失败：{exc}")

    def show_trace_spectrum(self):
        if not self.require_movie():
            return
        if not self.state.roi_masks:
            self.ensure_global_roi()
        self.apply_protocol(update_baseline=False)
        roi_masks = [np.asarray(mask, dtype=bool).copy() for mask in self.state.roi_masks]
        fs = float(self.state.fs)
        self.queue_analysis_operation(
            "计算 dF/F FFT 频谱热图",
            lambda movie, baseline, _traces, masks, names, fs_value, _frames, _context, _cancel: {
                "freqs": core.trace_spectrum(
                    core.process_traces(
                        core.extract_traces(movie, masks, "dff", baseline, acceleration="cpu"),
                        baseline_correct=bool(self.trace_baseline_correct_var.get()),
                        baseline_window=int(float(self.trace_baseline_window_var.get())),
                        smooth_window=int(float(self.trace_smooth_window_var.get())),
                        filter_mode="off",
                    ),
                    float(fs_value),
                ),
                "names": list(names),
            },
            self._finish_trace_spectrum,
            need_traces=False,
            depends_on_rois=True,
        )

    def _save_figure(self, fig, initialfile):
        path = self.ask_analysis_save_path(
            "保存频谱热图",
            initialfile,
            ".png",
            [("PNG 图片", "*.png"), ("全部文件", "*.*")],
        )
        if path:
            fig.savefig(path, dpi=200, bbox_inches="tight")
            self.log(f"FFT 频谱热图已保存：{path}")

    def _finish_trace_spectrum(self, result):
        (freqs, power), names = result["freqs"], result["names"]
        win = tk.Toplevel(self.root)
        win.title("dF/F FFT 频谱热图（CPU）")
        win.configure(bg=THEME["bg"])
        fig = Figure(figsize=(9, 5), dpi=100, facecolor="white")
        fig.patch.set_facecolor("white")
        ax = fig.add_subplot(111)
        ax.set_facecolor("white")
        image = ax.imshow(np.log1p(power.T), aspect="auto", origin="lower", extent=[float(freqs[0]), float(freqs[-1]), 0.5, len(names) + 0.5], cmap="jet")
        ax.set_xlabel("频率 (Hz)")
        ax.set_ylabel("ROI")
        ax.set_yticks(np.arange(1, len(names) + 1))
        ax.set_yticklabels(names)
        ax.set_title("dF/F FFT 功率谱热图（已抑制 50/60 Hz 工频及谐波）")
        ax.tick_params(colors="#1f2933")
        for spine in ax.spines.values():
            spine.set_color("#9aa8b2")
        colorbar = fig.colorbar(image, ax=ax, label="log(1 + power)")
        colorbar.ax.set_facecolor("white")
        canvas = FigureCanvasTkAgg(fig, master=win)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)
        ttk.Button(win, text="保存频谱热图", command=lambda: self._save_figure(fig, "dff_fft_spectrum_heatmap.png")).pack(pady=(0, 8))

    def queue_analysis_operation(
        self,
        label,
        operation,
        on_complete,
        *,
        need_traces=False,
        need_baseline=True,
        depends_on_rois=False,
        depends_on_peak_settings=False,
    ):
        """Run an analysis/export from a coherent movie snapshot in the FIFO queue."""
        if not self.require_movie():
            return None
        self.apply_protocol(update_baseline=False)
        roi_dependent = bool(need_traces or depends_on_rois)
        snapshot = {}

        def current_analysis_signature():
            trace_signature = None
            if need_traces:
                trace_signature = (
                    bool(self.trace_baseline_correct_var.get()),
                    int(float(self.trace_baseline_window_var.get())),
                    int(float(self.trace_smooth_window_var.get())),
                    self._trace_filter_signature(),
                )
            return (
                int(self.state.baseline_start_frame),
                int(self.state.baseline_duration_frames),
                int(self.state.invalid_start_frames),
                int(getattr(self.state, "invalid_end_frames", 0)),
                float(self.state.fs),
                tuple(np.asarray(self.state.trigger_frames, dtype=int).tolist()),
                float(self.state.pre_trigger_s),
                float(self.state.post_trigger_s),
                self.acceleration(),
                self.configured_peak_percentile() if depends_on_peak_settings else None,
                trace_signature,
            )

        def prepare():
            source = self.state.movie
            if source is None:
                raise ValueError("当前没有可分析的视频。")
            if need_traces and not self.state.roi_masks:
                self.ensure_global_roi()
            if len(self.state.roi_names) != len(self.state.roi_masks):
                self.sync_roi_names()
            snapshot.clear()
            snapshot.update(
                source=source,
                source_id=id(source),
                roi_revision=int(self.state.roi_revision),
                roi_masks=tuple(self.state.roi_masks),
                roi_names=tuple(self.state.roi_names),
                baseline_start=int(self.state.baseline_start_frame),
                baseline_duration=int(self.state.baseline_duration_frames),
                invalid_start_frames=int(self.state.invalid_start_frames),
                invalid_end_frames=int(getattr(self.state, "invalid_end_frames", 0)),
                fs=float(self.state.fs),
                trigger_frames=np.asarray(self.state.trigger_frames, dtype=int).copy(),
                pre_trigger_s=float(self.state.pre_trigger_s),
                post_trigger_s=float(self.state.post_trigger_s),
                acceleration=self.acceleration(),
                peak_min_percentile=self.configured_peak_percentile(),
                baseline_correct=bool(self.trace_baseline_correct_var.get()),
                baseline_window=int(float(self.trace_baseline_window_var.get())),
                smooth_window=int(float(self.trace_smooth_window_var.get())),
                filter_settings=self._trace_filter_signature(),
            )
            snapshot["analysis_signature"] = current_analysis_signature()

        def worker(cancel_event):
            current = dict(snapshot)
            source = current["source"]
            source_id = current["source_id"]
            roi_revision = current["roi_revision"]
            original_movie = np.asarray(source, dtype=np.float32)
            analysis_start = int(current["invalid_start_frames"])
            analysis_end = int(current["invalid_end_frames"])
            movie = core.valid_movie_slice(original_movie, analysis_start, analysis_end).copy()
            roi_masks = [np.asarray(mask, dtype=bool).copy() for mask in current["roi_masks"]]
            roi_names = list(current["roi_names"])
            if roi_dependent and int(self.state.roi_revision) != roi_revision:
                raise RuntimeError("ROI 在分析快照创建期间发生变化，请重新运行。")
            if need_traces and not roi_masks:
                raise RuntimeError("未能为曲线提取建立有效 ROI，请重新运行。")
            if need_traces and any(mask.shape != movie.shape[1:] for mask in roi_masks):
                raise ValueError("ROI 尺寸与当前视频不一致，请重新载入或绘制 ROI。")
            if len(roi_names) != len(roi_masks):
                roi_names = [roi_names[index] if index < len(roi_names) else f"ROI{index + 1}" for index in range(len(roi_masks))]
            baseline_start = max(0, current["baseline_start"] - analysis_start)
            baseline_duration = current["baseline_duration"]
            invalid_start_frames = current["invalid_start_frames"]
            invalid_end_frames = current["invalid_end_frames"]
            fs = current["fs"]
            trigger_frames = core.remap_trigger_frames(
                current["trigger_frames"],
                original_movie.shape[0],
                analysis_start,
                analysis_end,
            )
            baseline = None
            if need_baseline or need_traces:
                baseline = core.baseline_from_frames(
                    movie,
                    baseline_start,
                    baseline_duration,
                    invalid_start_frames=0,
                    invalid_end_frames=0,
                )
            if cancel_event.is_set():
                raise TaskCancelled()
            traces = None
            if need_traces:
                traces = core.extract_traces(
                    movie,
                    roi_masks,
                    "dff",
                    baseline,
                    acceleration=current["acceleration"],
                )
                traces = core.process_traces(
                    traces,
                    baseline_correct=current["baseline_correct"],
                    baseline_window=current["baseline_window"],
                    smooth_window=current["smooth_window"],
                    fs=current["fs"],
                    filter_mode=current["filter_settings"][0],
                    filter_low_hz=current["filter_settings"][1],
                    filter_high_hz=current["filter_settings"][2],
                )
            if cancel_event.is_set():
                raise TaskCancelled()
            context = {
                "acceleration": current["acceleration"],
                "pre_trigger_s": current["pre_trigger_s"],
                "post_trigger_s": current["post_trigger_s"],
                "peak_min_percentile": current["peak_min_percentile"],
            }
            output = operation(
                movie,
                baseline,
                traces,
                roi_masks,
                roi_names,
                fs,
                trigger_frames,
                context,
                cancel_event,
            )
            if cancel_event.is_set():
                raise TaskCancelled()
            return {
                "source_id": source_id,
                "roi_revision": roi_revision if roi_dependent else None,
                "analysis_signature": current["analysis_signature"],
                "peak_min_percentile": current["peak_min_percentile"],
                "baseline": baseline,
                "traces": traces,
                "output": output,
            }

        def finish(result):
            if result["source_id"] != id(self.state.movie):
                self.log(f"已忽略过期的分析结果：{label}")
                return
            if result["roi_revision"] is not None and result["roi_revision"] != self.state.roi_revision:
                self.log(f"ROI 已变化，已忽略过期的分析结果：{label}")
                return
            try:
                signature_matches = result["analysis_signature"] == current_analysis_signature()
            except (TypeError, ValueError):
                signature_matches = False
            if not signature_matches:
                if depends_on_peak_settings:
                    self.log(f"峰值分位参数或实验协议已变化，已忽略过期的分析结果：{label}")
                else:
                    self.log(f"实验协议或曲线参数已变化，已忽略过期的分析结果：{label}")
                return
            baseline = result["baseline"]
            traces = result["traces"]
            if baseline is not None:
                self.state.baseline_image = baseline
                self.state.dff_movie = None
            if traces is not None:
                self.state.traces = traces
                self._refresh_trace_filter_band_label(traces, self.state.fs)
            on_complete(result["output"])

        return self.enqueue_task(label, worker, finish, on_start=prepare)

    def event_trigger_frames(self, pre_s, post_s):
        if not self.require_movie():
            return np.array([], dtype=int)
        self.apply_protocol(update_baseline=False)
        try:
            interval = float(self.trigger_interval_var.get())
            start = float(self.trigger_start_var.get())
            if interval > 0:
                frames = core.generate_interval_triggers(
                    start,
                    interval,
                    self.state.fs,
                    self.state.movie.shape[0],
                    pre_s,
                    post_s,
                )
            elif self.state.stimulus is not None:
                samples = core.detect_stimulus_triggers(
                    self.state.stimulus,
                    self.state.stimulus_fs,
                    threshold=float(self.trigger_threshold_var.get()),
                )
                frames = core.map_stimulus_triggers_to_frames(
                    samples,
                    self.state.stimulus_fs,
                    self.state.fs,
                    self.state.movie.shape[0],
                    pre_s,
                    post_s,
                )
            elif self.state.trigger_frames.size:
                frames = self.state.trigger_frames.astype(int)
            else:
                frames = np.array([], dtype=int)
        except Exception as exc:
            messagebox.showerror("刺激触发", str(exc))
            return np.array([], dtype=int)
        return np.asarray(frames, dtype=int)

    def stimulus_event_average(self):
        if not self.require_movie():
            return
        default_pre = self.state.pre_trigger_s if self.state.pre_trigger_s > 0 else 1.0
        default_post = self.state.post_trigger_s if self.state.post_trigger_s > 0 else 5.0
        vals = self.param_dialog(
            "刺激事件对齐平均",
            [
                ("pre_s", "事件前时间 (s)", default_pre),
                ("post_s", "事件后时间 (s)", default_post),
                ("heatmap_start_s", "热图起始时间 (s)", 0.0),
                ("heatmap_end_s", "热图结束时间 (s)", default_post),
                ("top_percent", "最高荧光比例 (%)", 0),
            ],
        )
        if not vals:
            return
        try:
            pre_s = max(0.0, float(vals["pre_s"]))
            post_s = max(0.0, float(vals["post_s"]))
            heatmap_start_s = float(vals["heatmap_start_s"])
            heatmap_end_s = float(vals["heatmap_end_s"])
            top_percent = core.parse_optional_float(vals.get("top_percent", "0"))
            if top_percent is not None:
                top_percent = max(0.0, min(100.0, float(top_percent)))
        except Exception as exc:
            messagebox.showerror("刺激事件对齐平均", f"参数无效：{exc}")
            return
        out_dir = filedialog.askdirectory(title="选择刺激事件分析输出文件夹", initialdir=str(self.analysis_default_dir()))
        if not out_dir:
            return
        try:
            self.apply_protocol(update_baseline=False)
            if not self.state.roi_masks:
                self.ensure_global_roi()
            if len(self.state.roi_names) != len(self.state.roi_masks):
                self.sync_roi_names()
            frames = np.asarray(self.state.trigger_frames, dtype=int).copy()
            interval = float(self.trigger_interval_var.get())
            stimulus = None if self.state.stimulus is None else np.asarray(self.state.stimulus, dtype=np.float32).copy()
            if frames.size == 0 and interval <= 0 and stimulus is None:
                self.log("刺激事件对齐平均需要已检测的触发事件或有效的间隔触发设置。")
                return
            baseline_start = int(self.state.baseline_start_frame)
            baseline_duration = int(self.state.baseline_duration_frames)
            invalid_start_frames = int(self.state.invalid_start_frames)
            invalid_end_frames = int(getattr(self.state, "invalid_end_frames", 0))
            roi_masks = [np.asarray(mask, dtype=bool).copy() for mask in self.state.roi_masks]
            roi_names = list(self.state.roi_names)
            fs = float(self.state.fs)
            stimulus_fs = float(self.state.stimulus_fs)
            trigger_start = float(self.trigger_start_var.get())
            trigger_threshold = float(self.trigger_threshold_var.get())
            movie_frames = int(self.state.movie.shape[0])
            name = self.analysis_name()
            acceleration = self.acceleration()
            baseline_correct = bool(self.trace_baseline_correct_var.get())
            baseline_window = int(float(self.trace_baseline_window_var.get()))
            smooth_window = int(float(self.trace_smooth_window_var.get()))
            filter_mode, filter_low, filter_high = self._trace_filter_settings()

            def worker(cancel_event):
                source_id = id(self.state.movie)
                original_event_frames = frames
                if original_event_frames.size == 0:
                    if interval > 0:
                        original_event_frames = core.generate_interval_triggers(
                            trigger_start, interval, fs, movie_frames, pre_s, post_s
                        )
                    else:
                        samples = core.detect_stimulus_triggers(stimulus, stimulus_fs, threshold=trigger_threshold)
                        original_event_frames = core.map_stimulus_triggers_to_frames(
                            samples, stimulus_fs, fs, movie_frames, pre_s, post_s
                        )
                original_event_frames = np.asarray(original_event_frames, dtype=int)
                event_frames = core.remap_trigger_frames(
                    original_event_frames,
                    movie_frames,
                    invalid_start_frames,
                    invalid_end_frames,
                )
                if event_frames.size == 0:
                    raise ValueError("未检测到可用于事件对齐的有效刺激触发。")
                movie = core.valid_movie_slice(
                    np.asarray(self.state.movie, dtype=np.float32),
                    invalid_start_frames,
                    invalid_end_frames,
                ).copy()
                baseline_start_effective = max(0, baseline_start - invalid_start_frames)
                baseline = core.baseline_from_frames(
                    movie,
                    baseline_start_effective,
                    baseline_duration,
                    invalid_start_frames=0,
                    invalid_end_frames=0,
                )
                traces = core.extract_traces(movie, roi_masks, "dff", baseline, acceleration=acceleration)
                traces = core.process_traces(
                    traces,
                    baseline_correct=baseline_correct,
                    baseline_window=baseline_window,
                    smooth_window=smooth_window,
                    fs=fs,
                    filter_mode=filter_mode,
                    filter_low_hz=filter_low,
                    filter_high_hz=filter_high,
                )
                if cancel_event.is_set():
                    raise TaskCancelled()
                paths = core.export_event_aligned_response(
                    out_dir,
                    name,
                    movie,
                    baseline,
                    roi_masks,
                    roi_names,
                    traces,
                    event_frames,
                    fs,
                    pre_s,
                    post_s,
                    heatmap_start_s=heatmap_start_s,
                    heatmap_end_s=heatmap_end_s,
                    top_percent=top_percent,
                    acceleration=acceleration,
                )
                if cancel_event.is_set():
                    raise TaskCancelled()
                return source_id, baseline, traces, event_frames, original_event_frames, paths

            def finish(result):
                source_id, baseline, traces, event_frames, original_event_frames, paths = result
                if source_id == id(self.state.movie):
                    self.state.baseline_image = baseline
                    self.state.dff_movie = None
                    self.state.traces = traces
                    self.state.trigger_frames = original_event_frames
                    self.redraw()
                self.log(f"刺激事件对齐平均已导出 {len(paths)} 个文件到 {out_dir}")
                messagebox.showinfo("刺激事件对齐平均", f"刺激事件分析已保存到：\n{out_dir}")

            self.enqueue_task("刺激事件对齐平均", worker, finish)
        except Exception as exc:
            traceback.print_exc()
            messagebox.showerror("刺激事件对齐平均失败", str(exc))

    def export_traces_csv(self):
        if not self.require_movie():
            return
        path = self.ask_analysis_save_path(
            "导出曲线 CSV",
            f"{self.analysis_name()}_deltaF_F_multiROI.csv",
            ".csv",
            [("CSV", "*.csv"), ("所有文件", "*.*")],
        )
        if path is None:
            return

        def operation(_movie, _baseline, traces, _masks, names, fs, _frames, _context, _cancel_event):
            core.save_traces_csv(str(path), traces, names, fs)
            return path

        self.queue_analysis_operation("导出曲线 CSV", operation, lambda result: self.log(f"曲线 CSV 已导出：{result}"), need_traces=True)

    def export_trace_plot_png(self):
        if not self.require_movie():
            return
        path = self.ask_analysis_save_path(
            "导出曲线图 PNG",
            f"{self.analysis_name()}_traces.png",
            ".png",
            [("PNG 图像", "*.png"), ("所有文件", "*.*")],
        )
        if path is None:
            return

        def operation(_movie, _baseline, traces, _masks, names, fs, frames, _context, _cancel_event):
            t = np.arange(traces.shape[0]) / fs
            core.plot_traces(str(path), t, traces, names, frames, fs)
            return path

        self.queue_analysis_operation("导出曲线图 PNG", operation, lambda result: self.log(f"曲线图 PNG 已导出：{result}"), need_traces=True)

    def export_roi_statistics_table(self):
        if not self.require_movie():
            return
        path = self.ask_analysis_save_path(
            "导出 ROI 统计",
            f"{self.analysis_name()}_ROI_statistics.xlsx",
            ".xlsx",
            [("Excel 工作簿", "*.xlsx"), ("CSV", "*.csv"), ("所有文件", "*.*")],
        )
        if path is None:
            return
        def operation(movie, _baseline, traces, masks, names, fs, frames, context, _cancel_event):
            stats = core.roi_statistics(
                traces,
                names,
                fs,
                frames,
                min_peak_percentile=context["peak_min_percentile"],
            )
            core.save_roi_statistics_table(
                str(path),
                stats,
                movie=movie,
                fs=fs,
                roi_count=len(masks),
                trigger_count=len(frames),
                pre_trigger_s=context["pre_trigger_s"],
                post_trigger_s=context["post_trigger_s"],
            )
            return path

        self.queue_analysis_operation(
            "导出 ROI 统计",
            operation,
            lambda result: self.log(f"ROI 统计已导出：{result}"),
            need_traces=True,
            depends_on_peak_settings=True,
        )

    def export_correlation_outputs(self):
        if not self.require_movie():
            return
        out_dir = filedialog.askdirectory(title="选择相关性结果输出文件夹", initialdir=str(self.analysis_default_dir()))
        if not out_dir:
            return
        name = self.analysis_name()

        def operation(_movie, _baseline, traces, _masks, names, _fs, _frames, _context, _cancel_event):
            if traces.shape[1] < 2:
                raise ValueError("导出相关性至少需要两条 ROI 曲线。")
            return core.save_correlation_outputs(out_dir, name, traces, names)

        self.queue_analysis_operation(
            "导出 ROI 相关性",
            operation,
            lambda paths: self.log(f"相关性结果已导出：{len(paths)} 个文件，位置为 {out_dir}"),
            need_traces=True,
        )

    def export_heatmap_png(self):
        if not self.require_movie():
            return
        path = self.ask_analysis_save_path(
            "导出均值 dF/F 热图",
            f"{self.analysis_name()}_diff_heatmap.png",
            ".png",
            [("PNG 图像", "*.png"), ("所有文件", "*.*")],
        )
        if path is None:
            return
        def operation(movie, baseline, _traces, masks, _names, _fs, _frames, context, _cancel_event):
            combined = np.any(np.stack(masks).astype(bool), axis=0) if masks else np.ones_like(baseline, dtype=bool)
            dff = core.compute_dff(movie, baseline, acceleration=context["acceleration"])
            core.save_heatmap(str(path), np.mean(dff, axis=0), combined)
            return path

        self.queue_analysis_operation(
            "导出 dF/F 热图",
            operation,
            lambda result: self.log(f"dF/F 热图 PNG 已导出：{result}"),
            depends_on_rois=True,
        )

    def export_roi_snapshot(self):
        if not self.require_movie():
            return
        if len(self.state.roi_names) != len(self.state.roi_masks):
            self.sync_roi_names()
        out_dir = filedialog.askdirectory(title="选择 ROI 快照输出文件夹", initialdir=str(self.analysis_default_dir()))
        if not out_dir:
            return
        name = self.analysis_name()

        def operation(_movie, baseline, _traces, masks, names, _fs, _frames, _context, _cancel_event):
            return core.save_roi_snapshot_outputs(out_dir, name, baseline, masks, names)

        self.queue_analysis_operation(
            "导出 ROI 快照",
            operation,
            lambda paths: self.log(f"ROI 快照已导出：{len(paths)} 个文件，位置为 {out_dir}"),
            depends_on_rois=True,
        )

    def export_summary_json(self):
        if not self.require_movie():
            return
        path = self.ask_analysis_save_path(
            "导出摘要 JSON",
            f"{self.analysis_name()}_summary.json",
            ".json",
            [("JSON", "*.json"), ("所有文件", "*.*")],
        )
        if path is None:
            return
        name = self.analysis_name()

        def operation(movie, _baseline, _traces, masks, _names, fs, frames, _context, _cancel_event):
            return core.save_summary_json(str(path), name, movie, fs, masks, frames)

        self.queue_analysis_operation(
            "导出摘要 JSON",
            operation,
            lambda result: self.log(f"摘要 JSON 已导出：{result}"),
            need_baseline=False,
            depends_on_rois=True,
        )

    @staticmethod
    def _roi_preset_updates(engine, preset_name):
        if preset_name == "custom":
            return {}
        preset = roi_fit.QUALITY_PRESETS.get(preset_name, roi_fit.QUALITY_PRESETS["balanced"])
        updates = {"similarity_limit": preset.similarity_limit}
        if engine == "fast":
            updates["confidence"] = preset.fast_confidence
        else:
            updates.update(
                min_snr=preset.caiman_min_snr,
                rval_threshold=preset.caiman_rval,
                min_cnn_threshold=preset.caiman_cnn,
            )
        return updates

    def _apply_roi_quality_preset(self, engine):
        values = self.panel_parameter_values()
        preset_name = str(values.get("quality_preset", "balanced"))
        updates = self._roi_preset_updates(engine, preset_name)
        if not updates:
            self.set_parameter_feedback("自定义预设保留当前高级参数。")
            return
        for key, value in updates.items():
            variable = self.parameter_vars.get(key)
            if variable is not None:
                variable.set(f"{float(value):.6g}")
        self.set_parameter_feedback("质量预设已应用到可见参数；模型权重未改变。")

    def _fill_fast_area_from_current_rois(self):
        try:
            current_min = self._param_int(self.panel_parameter_values(), "min_area", 20, min_value=1)
            current_max = self._param_int(self.panel_parameter_values(), "max_area", 4000, min_value=1)
        except (TypeError, ValueError) as exc:
            self.set_parameter_feedback(f"面积参数无效：{exc}", error=True)
            return
        suggested_min, suggested_max = roi_fit.suggest_area_range(
            self.state.roi_masks,
            current_min,
            current_max,
        )
        if not self.state.roi_masks:
            self.set_parameter_feedback("当前没有 ROI，面积范围保持不变。")
            return
        self.parameter_vars["min_area"].set(str(suggested_min))
        self.parameter_vars["max_area"].set(str(suggested_max))
        if len(self.state.roi_masks) == 1:
            self.set_parameter_feedback(f"已按 1 个 ROI 填入最大面积 {suggested_max}；最小面积保持不变。")
        else:
            self.set_parameter_feedback(f"已按当前 ROI 填入面积范围 {suggested_min}-{suggested_max} px^2。")

    def _fill_caiman_diameter_range_from_current_rois(self):
        try:
            values = self.panel_parameter_values()
            current_min = self._param_float(values, "cell_diameter_min", 12, min_value=1)
            current_max = self._param_float(values, "cell_diameter_max", 24, min_value=1)
        except (TypeError, ValueError) as exc:
            self.set_parameter_feedback(f"细胞直径参数无效：{exc}", error=True)
            return
        suggested_min, suggested_max = roi_fit.suggest_cell_diameter_range(
            self.state.roi_masks,
            current_min,
            current_max,
        )
        if not self.state.roi_masks:
            self.set_parameter_feedback("当前没有 ROI，细胞直径范围保持不变。")
            return
        self.parameter_vars["cell_diameter_min"].set(f"{suggested_min:.4g}")
        self.parameter_vars["cell_diameter_max"].set(f"{suggested_max:.4g}")
        if len(self.state.roi_masks) == 1:
            self.set_parameter_feedback(f"已按 1 个 ROI 填入最大细胞直径 {suggested_max:.4g} px；最小直径保持不变。")
        else:
            self.set_parameter_feedback(f"已按当前 ROI 填入细胞直径范围 {suggested_min:.4g}-{suggested_max:.4g} px。")

    def _run_adaptive_roi_from_panel(self, engine):
        values = self.panel_parameter_values()
        if engine == "fast":
            self._run_fast_roi_from_panel(values, adaptive=True)
        else:
            self._run_caiman_roi_from_panel(values, adaptive=True)

    @staticmethod
    def _caiman_diameter_defaults(saved):
        values = dict(saved or {})
        legacy_diameter = float(values.get("cell_diameter", 12))
        old_default_min = max(1, round(legacy_diameter * 0.67))
        old_default_max = max(old_default_min, round(legacy_diameter * 1.5))
        default_min = values.get("cell_diameter_min", max(1, round(legacy_diameter)))
        default_max = values.get("cell_diameter_max", max(default_min, round(legacy_diameter * 2.0)))
        if default_min == old_default_min and default_max == old_default_max:
            default_min = max(1, round(legacy_diameter))
            default_max = max(default_min, round(legacy_diameter * 2.0))
        return legacy_diameter, float(default_min), float(default_max)

    def caiman_roi(self):
        if not self.require_movie():
            return
        saved = self.user_settings.get("caiman_roi", {})
        legacy_diameter, default_min, default_max = self._caiman_diameter_defaults(saved)
        self.show_parameter_panel(
            MODEL_NAMES["caiman_roi"],
            [
                {
                    "key": "quality_preset",
                    "label": "质量预设",
                    "default": saved.get("quality_preset", "balanced"),
                    "choices": (("recall", "高召回"), ("balanced", "均衡"), ("precision", "高精度"), ("custom", "自定义")),
                    "on_change": lambda: self._apply_roi_quality_preset("caiman"),
                },
                ("mode", "成像模式", saved.get("mode", "two_photon"), (("two_photon", "双光子 CNMF"), ("one_photon", "一光子 CNMF-E"))),
                ("size_mode", "细胞大小模式", saved.get("size_mode", "range_adaptive"), (("range_adaptive", "范围自适应（推荐）"), ("single", "快速单尺度"))),
                ("cell_diameter_min", "最小细胞直径 (px)", default_min),
                ("cell_diameter_max", "最大细胞直径 (px)", default_max),
                ("cell_diameter", "单尺度细胞直径 (px)", legacy_diameter),
                ("components_per_patch", "每 Patch 初始成分数", saved.get("components_per_patch", 4)),
                ("background_components", "背景成分数", saved.get("background_components", 2)),
                ("spatial_subsample", "空间降采样", saved.get("spatial_subsample", 2)),
                ("temporal_subsample", "时间降采样", saved.get("temporal_subsample", 2)),
                ("ar_order", "钙信号 AR 阶数", saved.get("ar_order", 1)),
                ("merge_threshold", "成分合并阈值", saved.get("merge_threshold", 0.85)),
                ("min_snr", "最小时间 SNR", saved.get("min_snr", 2.0)),
                ("rval_threshold", "最小空间相关", saved.get("rval_threshold", 0.80)),
                {"key": "use_cnn", "label": "启用 CaImAn CNN 质量筛选", "default": bool(saved.get("use_cnn", True)), "type": "checkbox"},
                ("min_cnn_threshold", "最小 CNN 分数", saved.get("min_cnn_threshold", 0.90)),
                ("cnn_lowest", "CNN 最低拒绝界限", saved.get("cnn_lowest", 0.1)),
                ("footprint_threshold", "空间轮廓阈值", saved.get("footprint_threshold", 0.20)),
                ("similarity_limit", "自适应相似距离", saved.get("similarity_limit", 2.3)),
                {
                    "type": "buttons",
                    "columns": 1,
                    "actions": (
                        ("从当前 ROI 填入直径范围", self._fill_caiman_diameter_range_from_current_rois),
                        ("根据当前 ROI 自适应拟合并运行", lambda: self._run_adaptive_roi_from_panel("caiman"), "Accent.TButton"),
                    ),
                },
            ],
            self._run_caiman_roi_from_panel,
            description="在当前已预处理视频上进行钙源分解，输出相互独立的任意形状 ROI。运行时间通常长于快速分割。",
            apply_text="运行 CaImAn 分割",
            help_text=(
                "范围自适应会以最小值、几何中间值、最大值分别运行 CaImAn；换算为 gSig = max(1, round(直径/4))。"
                "有效 gSig 相同的尺度会自动跳过，跨尺度的重复候选会按空间 IoU 和轨迹相关去重，保留质量较高的成分。"
                "快速单尺度保留旧行为，只使用单尺度细胞直径。范围模式通常会运行 2-3 次，耗时相应增加。"
                "每 Patch 成分数控制局部初始化密度；SNR、空间相关和 CNN 分数越高，筛选越严格。"
                "空间轮廓阈值是每个 footprint 相对峰值阈值，降低可扩大轮廓，提高会收紧轮廓。"
                "一光子 CNMF-E 使用环形背景模型；双光子数据通常保持默认 CNMF。"
                "自适应拟合只校准轮廓、质量和相似度阈值，不训练或修改模型权重。"
            ),
        )

    def _run_caiman_roi_from_panel(self, values, adaptive=False):
        try:
            values = dict(values)
            _legacy_diameter, default_min, default_max = self._caiman_diameter_defaults(
                self.user_settings.get("caiman_roi", {})
            )
            quality_preset = str(values.get("quality_preset", "balanced"))
            if quality_preset not in {"recall", "balanced", "precision", "custom"}:
                raise ValueError("质量预设无效")
            values.update(self._roi_preset_updates("caiman", quality_preset))
            size_mode = str(values.get("size_mode", "range_adaptive"))
            if size_mode not in {"range_adaptive", "single"}:
                raise ValueError("细胞大小模式无效")
            if adaptive and self.state.roi_masks and size_mode == "range_adaptive":
                fitted_min, fitted_max = roi_fit.suggest_cell_diameter_range(
                    self.state.roi_masks,
                    values.get("cell_diameter_min", default_min),
                    values.get("cell_diameter_max", default_max),
                )
                values["cell_diameter_min"] = fitted_min
                values["cell_diameter_max"] = fitted_max
                self.parameter_vars["cell_diameter_min"].set(f"{fitted_min:.4g}")
                self.parameter_vars["cell_diameter_max"].set(f"{fitted_max:.4g}")
                self.set_parameter_feedback(f"当前 ROI 建议细胞直径范围 {fitted_min:.3g}-{fitted_max:.3g} px；已加入自适应任务。")
            mode = str(values.get("mode", "two_photon"))
            if mode not in {"two_photon", "one_photon"}:
                raise ValueError("成像模式无效")
            settings = {
                "quality_preset": quality_preset,
                "mode": mode,
                "size_mode": size_mode,
                "cell_diameter_min": self._param_float(values, "cell_diameter_min", default_min, min_value=1),
                "cell_diameter_max": self._param_float(values, "cell_diameter_max", default_max, min_value=1),
                "cell_diameter": self._param_float(values, "cell_diameter", 12, min_value=1),
                "components_per_patch": self._param_int(values, "components_per_patch", 4, min_value=1),
                "background_components": self._param_int(values, "background_components", 2, min_value=0),
                "spatial_subsample": self._param_int(values, "spatial_subsample", 2, min_value=1),
                "temporal_subsample": self._param_int(values, "temporal_subsample", 2, min_value=1),
                "ar_order": self._param_int(values, "ar_order", 1, min_value=0, max_value=2),
                "merge_threshold": self._param_float(values, "merge_threshold", 0.85, min_value=0, max_value=1),
                "min_snr": self._param_float(values, "min_snr", 2.0, min_value=0),
                "rval_threshold": self._param_float(values, "rval_threshold", 0.85, min_value=-1, max_value=1),
                "use_cnn": bool(values.get("use_cnn", True)),
                "min_cnn_threshold": self._param_float(values, "min_cnn_threshold", 0.99, min_value=0, max_value=1),
                "cnn_lowest": self._param_float(values, "cnn_lowest", 0.1, min_value=0, max_value=1),
                "footprint_threshold": self._param_float(values, "footprint_threshold", 0.20, min_value=0.01, max_value=1),
                "similarity_limit": self._param_float(values, "similarity_limit", 2.3, min_value=0.1, max_value=10),
            }
            if settings["cell_diameter_max"] < settings["cell_diameter_min"]:
                raise ValueError("最大细胞直径必须大于或等于最小细胞直径")
        except (TypeError, ValueError) as exc:
            self.set_parameter_feedback(f"CaImAn 参数无效：{exc}", error=True)
            return
        self.apply_protocol(update_baseline=False)
        self.user_settings["caiman_roi"] = dict(settings)
        save_user_settings(self.user_settings)
        movie_source = self.state.movie
        source_id = id(movie_source)
        frame_rate = float(self.state.fs)
        invalid_start_frames = int(self.state.invalid_start_frames)

        if adaptive:
            self._enqueue_adaptive_roi("caiman", settings)
            return

        backend_settings = {
            key: value
            for key, value in settings.items()
            if key not in {"quality_preset", "similarity_limit", "size_mode", "cell_diameter_min", "cell_diameter_max"}
        }
        scale_diameters = (
            (settings["cell_diameter"],)
            if settings["size_mode"] == "single"
            else roi_fit.caiman_multiscale_diameters(
                settings["cell_diameter_min"],
                settings["cell_diameter_max"],
            )
        )

        def worker(cancel_event):
            movie_snapshot = np.array(movie_source, copy=True)
            if cancel_event.is_set():
                raise TaskCancelled()
            scale_results = []
            for diameter in scale_diameters:
                scale_settings = dict(backend_settings)
                scale_settings["cell_diameter"] = diameter
                result = core.run_caiman_roi_segmentation(
                    movie_snapshot,
                    session_dir=str(self.session_temp_dir),
                    frame_rate=frame_rate,
                    invalid_start_frames=invalid_start_frames,
                    **scale_settings,
                )
                scale_results.append((diameter, result))
                if cancel_event.is_set():
                    raise TaskCancelled()
            result = (
                scale_results[0][1]
                if len(scale_results) == 1
                else core.merge_caiman_multiscale_roi_results(
                    scale_results,
                    min_snr=settings["min_snr"],
                    rval_threshold=settings["rval_threshold"],
                    require_non_cnn_evidence=True,
                )
            )
            if cancel_event.is_set():
                raise TaskCancelled()
            return source_id, result

        def finish(payload):
            result_source_id, result = payload
            if result_source_id != id(self.state.movie):
                self.log("已忽略过期的 CaImAn ROI 分割结果。")
                return
            self._finish_caiman_roi(result)

        self.enqueue_task(MODEL_NAMES["caiman_roi"], worker, finish)
        scale_text = "、".join(f"{diameter:.4g}" for diameter in scale_diameters)
        self.set_parameter_feedback(
            f"已加入任务流；CaImAn 将在后台按 {len(scale_diameters)} 个尺度 ({scale_text} px) 执行，界面可继续操作。"
        )

    def _finish_caiman_roi(self, result):
        if result.masks.shape[0] == 0:
            self.log("CaImAn 未筛选出有效成分；已保留当前 ROI，请降低质量阈值或检查细胞直径。")
            self.set_parameter_feedback("未检测到 ROI，现有 ROI 未改变。", error=True)
            return
        self.last_roi_backend_result = result
        self.set_rois(result.masks, MODEL_NAMES["caiman_roi"], names=result.names)
        quality = []
        for key, label in (("snr", "SNR"), ("r_values", "空间相关"), ("cnn_scores", "CNN")):
            values = np.asarray(result.arrays.get(key, []), dtype=np.float32)
            finite = values[np.isfinite(values)]
            if finite.size:
                quality.append(f"{label}均值={float(np.mean(finite)):.3g}")
        if quality:
            self.log("CaImAn 成分质量：" + "，".join(quality))
        if result.metadata.get("multiscale"):
            scales = "、".join(f"{value:.4g}" for value in result.metadata.get("scale_diameters", []))
            duplicates = int(result.metadata.get("multiscale_duplicate_count", 0))
            quality_rejected = int(result.metadata.get("multiscale_quality_rejected_count", 0))
            self.log(
                f"CaImAn 范围自适应：尺度 {scales} px；"
                f"排除仅 CNN 支持的低质量候选 {quality_rejected} 个；跨尺度去重 {duplicates} 个。"
            )
        if result.log:
            self.log(clean_backend_log(result.log)[-1200:])
        self.log(f"CaImAn ROI 摘要：{result.summary_path}")
        self.set_parameter_feedback(f"完成：检测到 {result.masks.shape[0]} 个 ROI。")

    def fast_roi(self):
        if not self.require_movie():
            return
        saved = self.user_settings.get("fast_roi", {})
        default_projection = saved.get("projection_mode", self.projection_mode.get())
        self.show_parameter_panel(
            MODEL_NAMES["fast_roi"],
            [
                {
                    "key": "quality_preset",
                    "label": "质量预设",
                    "default": saved.get("quality_preset", "balanced"),
                    "choices": (("recall", "高召回"), ("balanced", "均衡"), ("precision", "高精度"), ("custom", "自定义")),
                    "on_change": lambda: self._apply_roi_quality_preset("fast"),
                },
                ("projection_mode", "输入投影视图", default_projection, (("mean", "均值"), ("max", "最大值"), ("std", "标准差"), ("p25", "25% 分位"))),
                ("confidence", "检测置信度", saved.get("confidence", 0.25)),
                ("iou", "实例 IoU 阈值", saved.get("iou", 0.70)),
                ("image_size", "模型输入尺寸", saved.get("image_size", 960)),
                ("min_area", "最小面积 (px^2)", saved.get("min_area", 20)),
                ("max_area", "最大面积 (px^2)", saved.get("max_area", 4000)),
                ("device", "运行设备", saved.get("device", "auto"), (("auto", "自动"), ("cpu", "CPU"), ("0", "CUDA 0"))),
                ("similarity_limit", "自适应相似距离", saved.get("similarity_limit", 2.3)),
                {
                    "type": "buttons",
                    "columns": 1,
                    "actions": (
                        ("从当前 ROI 填入面积", self._fill_fast_area_from_current_rois),
                        ("根据当前 ROI 自适应拟合并运行", lambda: self._run_adaptive_roi_from_panel("fast"), "Accent.TButton"),
                    ),
                },
            ],
            self._run_fast_roi_from_panel,
            description=(
                "使用已授权的 NeuSuite 神经结构实例模型处理所选科学灰度投影；不使用伪彩或显示对比度。"
                "运行设备选“自动”时：检测到可用 CUDA 设备就用 GPU 扩展加速，否则用软件内置模型以 CPU 运行。"
            ),
            apply_text="运行快速分割",
            help_text=(
                "置信度越低召回越高，也会增加假阳性；建议从 0.25 开始。IoU 控制重叠实例的抑制，"
                "较高值更容易保留邻近结构。模型输入尺寸越大越利于小结构，但显存占用和耗时增加。"
                "面积范围按恢复到原始分辨率后的实际像素计算。"
                "自适应拟合只校准轮廓、质量和相似度阈值，不训练或修改模型权重。"
            ),
        )

    def _run_fast_roi_from_panel(self, values, adaptive=False):
        try:
            values = dict(values)
            quality_preset = str(values.get("quality_preset", "balanced"))
            if quality_preset not in {"recall", "balanced", "precision", "custom"}:
                raise ValueError("质量预设无效")
            values.update(self._roi_preset_updates("fast", quality_preset))
            projection_mode = str(values.get("projection_mode", "mean"))
            if projection_mode not in {"mean", "max", "std", "p25"}:
                raise ValueError("投影视图无效")
            settings = {
                "quality_preset": quality_preset,
                "projection_mode": projection_mode,
                "confidence": self._param_float(values, "confidence", 0.25, min_value=0, max_value=1),
                "iou": self._param_float(values, "iou", 0.70, min_value=0, max_value=1),
                "image_size": self._param_int(values, "image_size", 960, min_value=320, max_value=1920),
                "min_area": self._param_int(values, "min_area", 20, min_value=1),
                "max_area": self._param_int(values, "max_area", 4000, min_value=1),
                "device": str(values.get("device", "auto")),
                "similarity_limit": self._param_float(values, "similarity_limit", 2.3, min_value=0.1, max_value=10),
            }
            if settings["max_area"] < settings["min_area"]:
                raise ValueError("最大面积必须大于或等于最小面积")
        except (TypeError, ValueError) as exc:
            self.set_parameter_feedback(f"快速 ROI 参数无效：{exc}", error=True)
            return
        self.apply_protocol(update_baseline=False)
        self.user_settings["fast_roi"] = dict(settings)
        save_user_settings(self.user_settings)
        movie_source = self.state.movie
        source_id = id(movie_source)
        baseline_start = int(self.state.baseline_start_frame)
        baseline_duration = int(self.state.baseline_duration_frames)
        invalid_start_frames = int(self.state.invalid_start_frames)
        invalid_end_frames = int(getattr(self.state, "invalid_end_frames", 0))
        acceleration = self.acceleration()

        if adaptive:
            self._enqueue_adaptive_roi("fast", settings)
            return

        backend_settings = {
            key: value
            for key, value in settings.items()
            if key not in {"quality_preset", "similarity_limit"}
        }

        def worker(cancel_event):
            projection = core.compute_projection(
                np.asarray(movie_source, dtype=np.float32),
                projection_mode,
                acceleration=acceleration,
                mean_start_frame=baseline_start,
                mean_duration_frames=baseline_duration,
                invalid_start_frames=invalid_start_frames,
                invalid_end_frames=invalid_end_frames,
            )
            if cancel_event.is_set():
                raise TaskCancelled()
            result = core.run_fast_roi_segmentation(
                projection,
                session_dir=str(self.session_temp_dir),
                **backend_settings,
            )
            if cancel_event.is_set():
                raise TaskCancelled()
            return source_id, result

        def finish(payload):
            result_source_id, result = payload
            if result_source_id != id(self.state.movie):
                self.log("已忽略过期的快速 ROI 分割结果。")
                return
            self._finish_fast_roi(result)

        self.enqueue_task(MODEL_NAMES["fast_roi"], worker, finish)
        self.set_parameter_feedback("已加入任务流；快速分割将在后台执行。")

    def _finish_fast_roi(self, result):
        if result.masks.shape[0] == 0:
            self.log("快速 ROI 分割未检测到实例；已保留当前 ROI。")
            self.set_parameter_feedback("未检测到 ROI，现有 ROI 未改变。", error=True)
            return
        self.last_roi_backend_result = result
        self.set_rois(result.masks, MODEL_NAMES["fast_roi"], names=result.names)
        scores = np.asarray(result.arrays.get("scores", []), dtype=np.float32)
        if scores.size:
            self.log(f"快速 ROI 置信度：均值={float(np.mean(scores)):.3g}，最低={float(np.min(scores)):.3g}")
        if result.log:
            self.log(clean_backend_log(result.log)[-1200:])
        self.log(f"快速 ROI 摘要：{result.summary_path}")
        self.set_parameter_feedback(f"完成：检测到 {result.masks.shape[0]} 个 ROI。")

    @staticmethod
    def _roi_backend_settings(engine, settings):
        excluded = {
            "quality_preset",
            "similarity_limit",
            "size_mode",
            "cell_diameter_min",
            "cell_diameter_max",
        }
        values = {key: value for key, value in settings.items() if key not in excluded}
        if engine == "fast":
            return values
        values.pop("projection_mode", None)
        return values

    @staticmethod
    def _roi_generation_parameters(engine, settings, frame_rate):
        if engine == "fast":
            keys = ("image_size", "iou", "min_area", "max_area", "device")
            values = {key: settings[key] for key in keys}
            values["candidate_confidence"] = 0.05
            return values
        keys = (
            "mode",
            "size_mode",
            "cell_diameter_min",
            "cell_diameter_max",
            "cell_diameter",
            "components_per_patch",
            "background_components",
            "spatial_subsample",
            "temporal_subsample",
            "ar_order",
            "merge_threshold",
            "use_cnn",
            "footprint_threshold",
        )
        values = {key: settings[key] for key in keys}
        values["frame_rate"] = float(frame_rate)
        return values

    @staticmethod
    def _roi_path_identity(path):
        path = Path(path).resolve()
        try:
            if path.is_file():
                stat = path.stat()
                return (str(path), 1, int(stat.st_size), int(stat.st_mtime_ns))
            if path.is_dir():
                entries = []
                for item in sorted(candidate for candidate in path.rglob("*") if candidate.is_file()):
                    stat = item.stat()
                    entries.append((str(item.relative_to(path)), int(stat.st_size), int(stat.st_mtime_ns)))
                return (str(path), len(entries), tuple(entries))
        except OSError:
            pass
        return (str(path), 0)

    @staticmethod
    def _roi_model_identity(engine):
        if engine != "fast":
            environment = core.caiman_worker_environment()
            prefix = core.resolve_conda_environment_prefix(environment)
            runtime = Path(environment) if prefix is None else prefix / "conda-meta"
            return (
                str(environment),
                NewLightApp._roi_path_identity(runtime),
                NewLightApp._roi_path_identity(core.CAIMAN_RESOURCE_DIR),
            )
        return (
            NewLightApp._roi_path_identity(core.NEUSUITE_DEFAULT_WEIGHTS),
            NewLightApp._roi_path_identity(core.NEUSUITE_RUNTIME_ROOT),
            NewLightApp._roi_path_identity(core.PROJECT_DIR / "NeuSuite_RuntimeDeps"),
        )

    @staticmethod
    def _candidate_bank_from_result(engine, result, signature, generation_parameters):
        quality_keys = (
            ("scores", "source_indices")
            if engine == "fast"
            else ("snr", "r_values", "cnn_scores", "component_indices", "preset_accepted")
        )
        quality = {
            key: np.asarray(result.arrays[key]).copy()
            for key in quality_keys
            if key in result.arrays
        }
        return roi_fit.CandidateBank(
            engine=engine,
            masks=np.asarray(result.masks, dtype=bool).copy(),
            names=tuple(result.names),
            model_quality=quality,
            source_signature=signature,
            generation_parameters=dict(generation_parameters),
        )

    @staticmethod
    def _adaptive_quality_preset(engine, settings):
        preset_name = str(settings.get("quality_preset", "balanced"))
        if preset_name != "custom":
            return preset_name
        balanced = roi_fit.QUALITY_PRESETS["balanced"]
        return roi_fit.QualityPreset(
            fast_confidence=float(settings.get("confidence", balanced.fast_confidence)),
            caiman_min_snr=float(settings.get("min_snr", balanced.caiman_min_snr)),
            caiman_rval=float(settings.get("rval_threshold", balanced.caiman_rval)),
            caiman_cnn=float(settings.get("min_cnn_threshold", balanced.caiman_cnn)),
            similarity_limit=float(settings.get("similarity_limit", balanced.similarity_limit)),
        )

    def _enqueue_adaptive_roi(self, engine, settings):
        movie_source = self.state.movie
        source_id = id(movie_source)
        source_generation = int(self.movie_generation)
        source_roi_revision = int(self.state.roi_revision)
        reference_masks = tuple(np.asarray(mask, dtype=bool).copy() for mask in self.state.roi_masks)
        reference_metadata = tuple(dict(item) for item in self.state.roi_metadata)
        frame_rate = float(self.state.fs)
        invalid_start_frames = int(self.state.invalid_start_frames)
        baseline_window = (
            int(self.state.baseline_start_frame),
            int(self.state.baseline_duration_frames),
        )
        projection_mode = str(settings.get("projection_mode", "mean")) if engine == "fast" else "mean"
        generation_parameters = self._roi_generation_parameters(engine, settings, frame_rate)
        signature = roi_fit.candidate_source_signature(
            engine,
            source_generation,
            tuple(movie_source.shape[1:]),
            invalid_start_frames,
            projection_mode,
            baseline_window if engine == "fast" else (0, 0),
            self._roi_model_identity(engine),
            generation_parameters,
        )
        cached_bank = self.roi_candidate_banks[engine]
        quality_preset = self._adaptive_quality_preset(engine, settings)
        backend_settings = self._roi_backend_settings(engine, settings)
        acceleration = self.acceleration()

        def worker(cancel_event):
            movie_snapshot = np.asarray(movie_source, dtype=np.float32).copy()
            valid_movie = movie_snapshot[invalid_start_frames:]
            if cancel_event.is_set():
                raise TaskCancelled()
            if engine == "fast":
                projection = core.compute_projection(
                    movie_snapshot,
                    projection_mode,
                    acceleration=acceleration,
                    mean_start_frame=baseline_window[0],
                    mean_duration_frames=baseline_window[1],
                    invalid_start_frames=invalid_start_frames,
                )
            else:
                projection = core.compute_projection(
                    movie_snapshot,
                    "mean",
                    acceleration=acceleration,
                    invalid_start_frames=invalid_start_frames,
                )
            bank = cached_bank
            reused = bank is not None and bank.source_signature == signature
            backend_result = None
            if not reused:
                if engine == "fast":
                    backend_result = core.run_fast_roi_segmentation(
                        projection,
                        session_dir=str(self.session_temp_dir),
                        candidate_mode=True,
                        candidate_confidence=0.05,
                        **backend_settings,
                    )
                else:
                    scale_diameters = (
                        (settings["cell_diameter"],)
                        if settings.get("size_mode", "range_adaptive") == "single"
                        else roi_fit.caiman_multiscale_diameters(
                            settings["cell_diameter_min"],
                            settings["cell_diameter_max"],
                        )
                    )
                    scale_results = []
                    for diameter in scale_diameters:
                        scale_settings = dict(backend_settings)
                        scale_settings["cell_diameter"] = diameter
                        backend_result = core.run_caiman_roi_segmentation(
                            movie_snapshot,
                            session_dir=str(self.session_temp_dir),
                            frame_rate=frame_rate,
                            invalid_start_frames=invalid_start_frames,
                            candidate_mode=True,
                            **scale_settings,
                        )
                        scale_results.append((diameter, backend_result))
                        if cancel_event.is_set():
                            raise TaskCancelled()
                    backend_result = (
                        scale_results[0][1]
                        if len(scale_results) == 1
                        else core.merge_caiman_multiscale_roi_results(scale_results)
                    )
                bank = self._candidate_bank_from_result(
                    engine,
                    backend_result,
                    signature,
                    generation_parameters,
                )
            if cancel_event.is_set():
                raise TaskCancelled()
            fitted = roi_fit.adapt_candidate_bank(
                valid_movie,
                projection,
                reference_masks,
                reference_metadata,
                bank,
                quality_preset,
            )
            if cancel_event.is_set():
                raise TaskCancelled()
            return {
                "source_id": source_id,
                "source_generation": source_generation,
                "source_roi_revision": source_roi_revision,
                "bank": bank,
                "reused": reused,
                "backend_result": backend_result,
                "fitted": fitted,
            }

        def finish(payload):
            if (
                payload["source_id"] != id(self.state.movie)
                or payload["source_generation"] != self.movie_generation
            ):
                self.log("视频已变化，已忽略过期的自适应 ROI 结果。")
                return
            self.roi_candidate_banks[engine] = payload["bank"]
            if not roi_fit.adaptive_result_is_current(
                payload["source_generation"],
                payload["source_roi_revision"],
                current_generation=self.movie_generation,
                current_roi_revision=self.state.roi_revision,
            ):
                self.log("ROI 列表已变化；候选缓存已保留，请重新运行自适应拟合。")
                self.set_parameter_feedback("ROI 已在任务期间变化，未覆盖当前列表；请重新运行。", error=True)
                return
            fitted = payload["fitted"]
            if not fitted.masks:
                self.log("自适应候选为空；当前 ROI 列表保持不变。")
                self.set_parameter_feedback("未找到可用候选，当前 ROI 未改变。", error=True)
                return
            names = [item["base_name"] for item in fitted.metadata]
            self.set_rois(
                fitted.masks,
                f"{MODEL_NAMES['fast_roi'] if engine == 'fast' else MODEL_NAMES['caiman_roi']} 自适应",
                names=names,
                metadata=fitted.metadata,
            )
            cache_text = "复用候选缓存" if payload["reused"] else "新建候选缓存"
            if payload["backend_result"] is not None:
                self.last_roi_backend_result = payload["backend_result"]
            summary = (
                f"{cache_text}；保护 {fitted.protected_count} 个，新增 {fitted.selected_count} 个，"
                f"低质量保留 {fitted.low_quality_count} 个。"
            )
            self.log(f"自适应 ROI 完成：{summary}")
            self.set_parameter_feedback(summary)

        label = f"{MODEL_NAMES['fast_roi'] if engine == 'fast' else MODEL_NAMES['caiman_roi']} 自适应拟合"
        self.enqueue_task(label, worker, finish)
        reference_text = f"参考 ROI={len(reference_masks)}" if reference_masks else "无参考 ROI，将按质量预设筛选"
        self.set_parameter_feedback(f"已加入任务流；{reference_text}。拟合只校准参数，不训练模型权重。")

    def auto_roi(self):
        if not self.require_movie():
            return
        image = self.state.display_image if self.state.display_image is not None else self.state.baseline_image
        if image is not None and np.asarray(image).ndim != 2:
            image = self.state.baseline_image
        min_area_default = 20
        max_area_default = 4000
        if image is not None and self.last_cursor_image_xy is not None:
            estimate = core.estimate_auto_roi_area_range(image, self.last_cursor_image_xy)
            if estimate is not None:
                min_area_default, max_area_default = estimate
                x, y = self.last_cursor_image_xy
                cell_area_est = (min_area_default / 0.5 + max_area_default / 2.5) / 2.0
                cell_diameter_est = 2.0 * float(np.sqrt(cell_area_est / np.pi))
                self.log(
                    f"内置自动 ROI 种子点 ({x:.1f}, {y:.1f}) 建议面积范围 {min_area_default}-{max_area_default} px^2 "
                    f"（估计面积约 {cell_area_est:.0f} px^2，直径约 {cell_diameter_est:.1f} px）。"
                )
        self.show_parameter_panel(
            "内置自动 ROI",
            [
                ("min_area", "最小面积 (px^2)", min_area_default),
                ("max_area", "最大面积 (px^2)", max_area_default),
                {
                    "type": "action",
                    "text": "使用最后 2 个 ROI 估算面积范围",
                    "command": self._auto_roi_use_current_samples,
                },
            ],
            self._run_auto_roi_from_panel,
            description="可先绘制最小和最大的示例 ROI，再自动填入面积范围。",
            apply_text="运行自动 ROI",
        )

    def _auto_roi_use_current_samples(self):
        masks = list(getattr(self.state, "roi_masks", []))
        if len(masks) < 2:
            self.set_parameter_feedback("请先绘制至少两个示例 ROI。", error=True)
            return
        areas = [int(np.count_nonzero(np.asarray(mask, dtype=bool))) for mask in masks[-2:]]
        areas = [area for area in areas if area > 0]
        if len(areas) < 2:
            self.set_parameter_feedback("最后两个 ROI 的面积必须大于 0。", error=True)
            return
        sample_min = max(3, int(round(min(areas) * 0.9)))
        sample_max = max(sample_min + 1, int(round(max(areas) * 1.1)))
        self.parameter_vars["min_area"].set(str(sample_min))
        self.parameter_vars["max_area"].set(str(sample_max))
        self.set_parameter_feedback(f"已根据示例 ROI 填入：{areas[0]}、{areas[1]} px^2。")
        self.log(f"内置自动 ROI 已根据最后两个 ROI 填入面积范围：{areas[0]}、{areas[1]} px^2 -> {sample_min}-{sample_max} px^2。")

    def _run_auto_roi_from_panel(self, values):
        try:
            min_area = max(3, int(float(values["min_area"])))
            max_area = max(min_area + 1, int(float(values["max_area"])))
        except (KeyError, TypeError, ValueError):
            self.set_parameter_feedback("请输入有效的数字面积范围。", error=True)
            return
        image = self.state.display_image if self.state.display_image is not None else self.state.baseline_image
        if image is not None and np.asarray(image).ndim != 2:
            image = self.state.baseline_image
        if image is None:
            self.set_parameter_feedback("没有可用于自动 ROI 的图像。", error=True)
            return
        image_snapshot = np.asarray(image, dtype=np.float32).copy()
        self.run_worker(
            "内置自动 ROI",
            lambda: core.auto_roi_from_image(image_snapshot, min_area, max_area),
            lambda rois: self.set_rois(rois, "内置自动 ROI"),
        )
        self.set_parameter_feedback("已加入任务流，正在运行自动 ROI。")

    def neuroseg3_roi(self):
        if not self.require_movie():
            return
        weights = core.available_neuroseg3_weights()
        saved = self.user_settings.get("neuroseg3", {})
        default_weight = saved.get("weights") if saved.get("weights") in weights else (weights[0] if weights else "")
        for path in weights:
            if not saved.get("weights") and "segmentation" in path.lower():
                default_weight = path
                break
        choices = tuple((path, Path(path).name) for path in weights)
        self.show_parameter_panel(
            MODEL_NAMES["neuroseg3"],
            [
                ("conf", "检测置信度", saved.get("conf", 0.002)),
                {"key": "mask_threshold", "label": "蒙版像素阈值", "default": "固定为 0.50", "type": "readonly"},
                {
                    "key": "weights",
                    "label": "模型权重 (.pt)",
                    "default": default_weight,
                    "type": "path",
                    "choices": choices,
                    "browse": {
                        "title": "选择 NeuroSeg3 模型权重",
                        "filetypes": [("PyTorch 权重", "*.pt"), ("所有文件", "*.*")],
                        "initialdir": str(core.NEUROSEG3_DIR / "weights") if (core.NEUROSEG3_DIR / "weights").exists() else str(APP_DIR),
                    },
                },
                {"key": "fallback", "label": "未检测到蒙版时使用内置方法", "default": bool(saved.get("fallback", True)), "type": "checkbox"},
            ],
            self._run_neuroseg3_from_panel,
            description="检测置信度通常需要很低的值；0.002 是当前数据的推荐起点。",
            apply_text="运行 NeuroSeg3",
        )

    def _run_neuroseg3_from_panel(self, values):
        try:
            conf = float(values["conf"])
        except (KeyError, TypeError, ValueError):
            self.set_parameter_feedback("检测置信度必须是数字。", error=True)
            return
        if not 0.0 <= conf <= 1.0:
            self.set_parameter_feedback("检测置信度必须位于 0 到 1 之间。", error=True)
            return
        weights_path = str(values.get("weights", "")).strip() or None
        fallback = bool(values.get("fallback", True))
        self.user_settings["neuroseg3"] = {"conf": round(conf, 6), "weights": weights_path or "", "fallback": fallback}
        save_user_settings(self.user_settings)
        image = self.state.display_image if self.state.display_image is not None else self.state.baseline_image
        if image is not None and np.asarray(image).ndim != 2:
            image = self.state.baseline_image
        if image is None:
            self.set_parameter_feedback("没有可用于分割的图像。", error=True)
            return
        out_dir = self.temp_work_dir("NeuroSeg3")
        mask_threshold = 0.5
        image_snapshot = np.asarray(image, dtype=np.float32).copy()
        self.run_worker(
            MODEL_NAMES["neuroseg3"],
            lambda: core.run_neuroseg3(image_snapshot, str(out_dir), weights=weights_path, conf=conf, mask_threshold=mask_threshold),
            lambda result: self._finish_neuroseg3(result, fallback=fallback),
        )
        self.set_parameter_feedback("已加入任务流，正在运行 NeuroSeg3 自动 ROI 分割。")

    def _finish_neuroseg3(self, result, fallback=True):
        masks, log = result
        if not masks and fallback:
            image = self.state.display_image if self.state.display_image is not None else self.state.baseline_image
            masks = core.auto_roi_from_image(image, 20, 4000)
            self.set_rois(masks, "NeuroSeg3 未检测到 ROI，已使用内置方法")
        else:
            self.set_rois(masks, MODEL_NAMES["neuroseg3"])
        if log.strip():
            self.log(log.strip()[-800:])

    def caiman_motion(self):
        self.show_preprocess_parameters("caiman_motion")

    def run_caiman_motion_from_values(
        self,
        values,
        *,
        workflow_step=None,
        workflow_run_id=None,
        workflow_is_last=False,
    ):
        if not self.require_movie():
            return
        mode = str(values.get("mode", "piecewise")).strip().lower()
        if mode not in {"rigid", "piecewise"}:
            mode = "piecewise"
        max_shift = self._param_int(values, "max_shift", 12, min_value=1)
        stride = self._param_int(values, "stride", 48, min_value=1)
        overlap = self._param_int(values, "overlap", 24, min_value=0)
        max_deviation = self._param_int(values, "max_deviation", 5, min_value=0)
        out_dir = self.temp_work_dir("CaImAn")
        previous_source = self.display_source
        def worker(cancel_event):
            source_id = id(self.state.movie)
            movie = np.asarray(self.state.movie, dtype=np.float32).copy()
            result = core.run_caiman_motion(
                movie,
                str(out_dir),
                mode=mode,
                max_shift=max_shift,
                stride=stride,
                overlap=overlap,
                max_deviation=max_deviation,
            )
            if cancel_event.is_set():
                raise TaskCancelled()
            cache_meta = self.prepare_cache_step(
                MODEL_NAMES["caiman"], (result[0],), source_id=source_id)
            if cache_meta:
                cache_meta["cache_parameters"] = {
                    "mode": str(mode),
                    "max_shift": int(max_shift),
                    "stride": int(stride),
                    "overlap": int(overlap),
                    "max_deviation": float(max_deviation),
                }
                cache_meta["cache_workflow_step"] = workflow_step
            if cancel_event.is_set():
                raise TaskCancelled()
            return source_id, result, cache_meta

        def finish(payload):
            source_id, result, cache_meta = payload
            if source_id != id(self.state.movie):
                self.discard_cache_step(cache_meta)
                self.log("已忽略过期的 CaImAn 运动矫正结果。")
                return
            self.push_history(MODEL_NAMES["caiman"])
            self._finish_caiman_motion(result, previous_source=previous_source, cache_meta=cache_meta)

        return self.enqueue_task(
            MODEL_NAMES["caiman"],
            worker,
            finish,
            workflow_step=workflow_step,
            workflow_run_id=workflow_run_id,
            workflow_is_last=workflow_is_last,
        )

    def _finish_caiman_motion(self, result, previous_source=("projection", "mean"), cache_meta=None):
        movie, log, preview_path = result
        self.state.movie = movie
        self.mark_movie_changed()
        self.clear_converted_color_source()
        self.state.converted_channel_movies = (movie,)
        self.state.channel_colors = ("gray",)
        self.update_channel_color_buttons()
        self.clear_deepcad_cache()
        self.state.baseline_image = None
        self.state.dff_movie = None
        self.state.traces = None
        self.update_frame_controls()
        if previous_source[0] == "frame":
            self.show_frame(previous_source[1])
        else:
            self.state.display_image = movie[0]
            self.display_source = ("frame", 0)
            self.redraw(preserve_view=False)
        self.queue_movie_view_refresh("生成 CaImAn 结果预览")
        self.log("CaImAn 结果已载入当前临时预览；请使用“保存当前视频”永久保存。")
        self.log(f"CaImAn 临时预览文件：{preview_path}")
        if cache_meta:
            self.commit_cache_step(MODEL_NAMES["caiman"], cache_meta, channels=(movie,))
        log = clean_backend_log(log)
        if log:
            self.log(log[-800:])

    def enqueue_task(
        self,
        label,
        worker,
        callback,
        on_error=None,
        on_cancel=None,
        cancellable=True,
        on_start=None,
        workflow_step=None,
        workflow_run_id=None,
        workflow_is_last=False,
    ):
        """Queue a cancellable worker that never accesses Tk directly."""
        guarded_worker = worker
        guarded_callback = callback
        if workflow_run_id is not None:
            def guarded_worker(cancel_event):
                if self.workflow_runs.get(workflow_run_id) != "running":
                    raise TaskCancelled()
                try:
                    return worker(cancel_event)
                except TaskCancelled:
                    if self.workflow_runs.get(workflow_run_id) == "running":
                        self.workflow_runs[workflow_run_id] = "cancelled"
                    raise
                except BaseException:
                    if self.workflow_runs.get(workflow_run_id) == "running":
                        self.workflow_runs[workflow_run_id] = "failed"
                    raise

            def guarded_callback(result):
                try:
                    callback(result)
                except BaseException:
                    if self.workflow_runs.get(workflow_run_id) == "running":
                        self.workflow_runs[workflow_run_id] = "failed"
                    raise
                if workflow_is_last and self.workflow_runs.get(workflow_run_id) == "running":
                    self.workflow_runs[workflow_run_id] = "completed"
                    self.log("工作流执行完成。")

        def handle_error(exc):
            if workflow_run_id is not None and self.workflow_runs.get(workflow_run_id) == "running":
                self.workflow_runs[workflow_run_id] = "failed"
            if on_error is not None:
                on_error(exc)
                return
            self.log(f"后台处理失败：{exc}")
            messagebox.showerror("后台处理失败", self.worker_error_summary(str(exc)))

        def handle_cancel():
            run_state = None
            if workflow_run_id is not None:
                run_state = self.workflow_runs.get(workflow_run_id)
                if run_state == "running":
                    self.workflow_runs[workflow_run_id] = "cancelled"
            if on_cancel is not None:
                on_cancel()
            elif run_state in {"failed", "cancelled"}:
                self.log(f"已跳过工作流步骤：{label}")
            else:
                self.log(f"已取消：{label}")

        task = self.task_controller.enqueue_task(
            label,
            guarded_worker,
            guarded_callback,
            handle_error,
            handle_cancel,
            cancellable=cancellable,
            on_start=on_start,
            workflow_step=workflow_step,
            workflow_run_id=workflow_run_id,
            workflow_is_last=workflow_is_last,
        )
        self.log(f"已加入任务流：{label}")
        self.render_task_flow(force=True)
        return task

    def run_worker(
        self,
        label,
        func,
        callback,
        on_error=None,
        on_cancel=None,
        cancellable=True,
        *,
        workflow_step=None,
        workflow_run_id=None,
        workflow_is_last=False,
    ):
        """Queue a legacy zero-argument worker through the global FIFO controller."""
        def worker(cancel_event):
            if cancel_event.is_set():
                raise TaskCancelled()
            result = func()
            if cancel_event.is_set():
                raise TaskCancelled()
            return result

        return self.enqueue_task(
            label,
            worker,
            callback,
            on_error,
            on_cancel,
            cancellable,
            workflow_step=workflow_step,
            workflow_run_id=workflow_run_id,
            workflow_is_last=workflow_is_last,
        )

    def _poll_worker(self):
        try:
            while True:
                callback, args = self.ui_callback_queue.get_nowait()
                callback(*args)
        except queue.Empty:
            pass
        self.task_controller.drain_results()
        self.render_task_flow()
        self.root.after(100, self._poll_worker)

    def queue_trace_extraction(self, label="提取 dF/F 曲线", show_window=True, on_ready=None):
        if not self.require_movie():
            return None
        if not self.state.roi_masks:
            self.ensure_global_roi()
        self.apply_protocol(update_baseline=False)
        if len(self.state.roi_names) != len(self.state.roi_masks):
            self.sync_roi_names()
        baseline_start = int(self.state.baseline_start_frame)
        baseline_duration = int(self.state.baseline_duration_frames)
        invalid_start_frames = int(self.state.invalid_start_frames)
        invalid_end_frames = int(getattr(self.state, "invalid_end_frames", 0))
        roi_masks = [np.asarray(mask, dtype=bool).copy() for mask in self.state.roi_masks]
        fs = float(self.state.fs)
        baseline_correct = bool(self.trace_baseline_correct_var.get())
        baseline_window = int(float(self.trace_baseline_window_var.get()))
        smooth_window = int(float(self.trace_smooth_window_var.get()))
        filter_mode, filter_low, filter_high = self._trace_filter_settings()
        acceleration = self.acceleration()
        analysis_start = invalid_start_frames
        analysis_end = invalid_end_frames

        def worker(cancel_event):
            source_id = id(self.state.movie)
            movie = core.valid_movie_slice(
                np.asarray(self.state.movie, dtype=np.float32),
                analysis_start,
                analysis_end,
            ).copy()
            effective_baseline_start = max(0, baseline_start - analysis_start)
            baseline = core.baseline_from_frames(
                movie,
                effective_baseline_start,
                baseline_duration,
                invalid_start_frames=0,
                invalid_end_frames=0,
            )
            if cancel_event.is_set():
                raise TaskCancelled()
            traces = core.extract_traces(movie, roi_masks, "dff", baseline, acceleration=acceleration)
            traces = core.process_traces(
                traces,
                baseline_correct=baseline_correct,
                baseline_window=baseline_window,
                smooth_window=smooth_window,
                fs=fs,
                filter_mode=filter_mode,
                filter_low_hz=filter_low,
                filter_high_hz=filter_high,
            )
            if cancel_event.is_set():
                raise TaskCancelled()
            return source_id, baseline, traces

        def finish(result):
            source_id, baseline, traces = result
            if source_id != id(self.state.movie):
                self.log(f"已忽略过期的曲线提取结果：{label}")
                return
            self.state.baseline_image = baseline
            self.state.dff_movie = None
            self.state.traces = traces
            self._refresh_trace_filter_band_label(traces, self.state.fs)
            correction = "开启" if baseline_correct else "关闭"
            self.log(f"已提取曲线：{traces.shape}，基线校正={correction}，平滑窗口={smooth_window}")
            if on_ready is not None:
                on_ready(traces, baseline)
            if show_window:
                self.show_trace_window(traces)

        return self.enqueue_task(label, worker, finish)

    def extract_traces(self, show_window=True):
        self.queue_trace_extraction(show_window=show_window)

    def show_trace_window(self, traces):
        win = tk.Toplevel(self.root)
        win.title("ROI dF/F 曲线")
        win.configure(bg=THEME["bg"])
        fig = Figure(figsize=(9, 5), dpi=100)
        fig.patch.set_facecolor(THEME["bg"])
        ax = fig.add_subplot(111)
        ax.set_facecolor("#06101f")
        t = np.arange(traces.shape[0]) / self.state.fs
        offsets = np.arange(traces.shape[1]) * (np.nanstd(traces) * 4 + 0.1)
        for i in range(traces.shape[1]):
            ax.plot(t, traces[:, i] + offsets[i], color=core.roi_color_hex(i), lw=0.9)
        for frame in self.state.trigger_frames:
            if 0 <= frame < traces.shape[0]:
                ax.axvline(frame / self.state.fs, color="red", linestyle="--", linewidth=0.8, alpha=0.55)
        ax.set_yticks(offsets)
        ax.set_yticklabels(self.state.roi_names)
        ax.set_xlabel("时间 (s)")
        ax.set_title("ROI dF/F 曲线")
        ax.tick_params(colors=THEME["muted"])
        ax.xaxis.label.set_color(THEME["text"])
        ax.yaxis.label.set_color(THEME["text"])
        ax.title.set_color(THEME["text"])
        for spine in ax.spines.values():
            spine.set_color(THEME["border"])
        ax.grid(True, alpha=0.22, color="#5b789b")
        canvas = FigureCanvasTkAgg(fig, master=win)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)

    def show_roi_statistics(self):
        def operation(_movie, _baseline, traces, _masks, names, fs, frames, _context, _cancel_event):
            min_peak_percentile = _context["peak_min_percentile"]
            stats = core.roi_statistics(
                traces,
                names,
                fs,
                frames,
                min_peak_percentile=min_peak_percentile,
            )
            return stats, min_peak_percentile

        def finish(result):
            stats, min_peak_percentile = result
            win = tk.Toplevel(self.root)
            win.title(f"ROI 统计 - 峰值最低分位 {min_peak_percentile:g}%")
            win.configure(bg=THEME["bg"])
            table = ttk.Treeview(win, columns=list(stats.columns), show="headings", height=min(18, max(4, len(stats))))
            for col in stats.columns:
                table.heading(col, text=ROI_STAT_COLUMN_LABELS.get(col, col))
                table.column(col, width=110, anchor="center")
            for _, row in stats.iterrows():
                values = [f"{value:.5g}" if isinstance(value, float) else str(value) for value in row]
                table.insert("", "end", values=values)
            table.pack(fill="both", expand=True)

        self.queue_analysis_operation(
            "计算 ROI 统计",
            operation,
            finish,
            need_traces=True,
            depends_on_peak_settings=True,
        )

    def show_trial_average(self):
        if not self.require_movie():
            return
        self.apply_protocol(update_baseline=False)
        if not self.state.roi_masks:
            self.ensure_global_roi()
        if len(self.state.roi_names) != len(self.state.roi_masks):
            self.sync_roi_names()

        trigger_frames = np.asarray(self.state.trigger_frames, dtype=int).copy()
        try:
            interval = float(self.trigger_interval_var.get())
            trigger_start = float(self.trigger_start_var.get())
            trigger_threshold = float(self.trigger_threshold_var.get())
        except ValueError as exc:
            messagebox.showerror("试次平均", f"刺激触发参数无效：{exc}")
            return
        stimulus = None if self.state.stimulus is None else np.asarray(self.state.stimulus, dtype=np.float32).copy()
        if trigger_frames.size == 0 and interval <= 0 and stimulus is None:
            self.log("试次平均需要已检测的触发事件、有效的触发间隔或刺激输入数据。")
            return

        baseline_start = int(self.state.baseline_start_frame)
        baseline_duration = int(self.state.baseline_duration_frames)
        invalid_start_frames = int(self.state.invalid_start_frames)
        invalid_end_frames = int(getattr(self.state, "invalid_end_frames", 0))
        roi_masks = [np.asarray(mask, dtype=bool).copy() for mask in self.state.roi_masks]
        roi_names = list(self.state.roi_names)
        fs = float(self.state.fs)
        stimulus_fs = float(self.state.stimulus_fs)
        pre_trigger_s = float(self.state.pre_trigger_s)
        post_trigger_s = float(self.state.post_trigger_s)
        acceleration = self.acceleration()
        baseline_correct = bool(self.trace_baseline_correct_var.get())
        baseline_window = int(float(self.trace_baseline_window_var.get()))
        smooth_window = int(float(self.trace_smooth_window_var.get()))
        filter_mode, filter_low, filter_high = self._trace_filter_settings()

        def worker(cancel_event):
            source_id = id(self.state.movie)
            original_movie = np.asarray(self.state.movie, dtype=np.float32)
            movie = core.valid_movie_slice(
                original_movie,
                invalid_start_frames,
                invalid_end_frames,
            ).copy()
            event_frames = trigger_frames
            if event_frames.size == 0:
                if interval > 0:
                    event_frames = core.generate_interval_triggers(
                        trigger_start,
                        interval,
                        fs,
                        movie.shape[0],
                        pre_trigger_s,
                        post_trigger_s,
                    )
                else:
                    samples = core.detect_stimulus_triggers(
                        stimulus,
                        stimulus_fs,
                        threshold=trigger_threshold,
                    )
                    event_frames = core.map_stimulus_triggers_to_frames(
                        samples,
                        stimulus_fs,
                        fs,
                        movie.shape[0],
                        pre_trigger_s,
                        post_trigger_s,
                    )
            original_event_frames = np.asarray(event_frames, dtype=int)
            event_frames = core.remap_trigger_frames(
                original_event_frames,
                original_movie.shape[0],
                invalid_start_frames,
                invalid_end_frames,
            )
            if event_frames.size == 0:
                raise ValueError("未检测到可用于试次平均的有效刺激触发。")
            if cancel_event.is_set():
                raise TaskCancelled()
            baseline = core.baseline_from_frames(
                movie,
                max(0, baseline_start - invalid_start_frames),
                baseline_duration,
                invalid_start_frames=0,
                invalid_end_frames=0,
            )
            traces = core.extract_traces(movie, roi_masks, "dff", baseline, acceleration=acceleration)
            traces = core.process_traces(
                traces,
                baseline_correct=baseline_correct,
                baseline_window=baseline_window,
                smooth_window=smooth_window,
                fs=fs,
                filter_mode=filter_mode,
                filter_low_hz=filter_low,
                filter_high_hz=filter_high,
            )
            if cancel_event.is_set():
                raise TaskCancelled()
            trials, trial_t = core.trial_average(traces, event_frames, fs, pre_trigger_s, post_trigger_s)
            if trials.size == 0:
                raise ValueError("所选事件前后窗口内没有完整试次。")
            return source_id, baseline, traces, event_frames, trials, trial_t, original_event_frames

        def finish(result):
            source_id, baseline, traces, event_frames, trials, trial_t, original_event_frames = result
            if source_id != id(self.state.movie):
                self.log("已忽略过期的试次平均结果。")
                return
            self.state.baseline_image = baseline
            self.state.dff_movie = None
            self.state.traces = traces
            self._refresh_trace_filter_band_label(traces, fs)
            self.state.trigger_frames = original_event_frames
            self._show_trial_average_window(trials, trial_t, roi_names)
            self.log(f"已显示试次平均，n={trials.shape[0]}。")

        self.enqueue_task("计算试次平均", worker, finish)

    def _show_trial_average_window(self, trials, trial_t, roi_names):
        mean_trial = np.nanmean(trials, axis=0)
        win = tk.Toplevel(self.root)
        win.title("试次平均")
        win.configure(bg=THEME["bg"])
        fig = Figure(figsize=(9, 5), dpi=100)
        fig.patch.set_facecolor(THEME["bg"])
        ax = fig.add_subplot(111)
        ax.set_facecolor("#06101f")
        offsets = np.arange(mean_trial.shape[1]) * (np.nanstd(mean_trial) * 4 + 0.1)
        for i in range(mean_trial.shape[1]):
            ax.plot(trial_t, mean_trial[:, i] + offsets[i], color=core.roi_color_hex(i), lw=1.0)
        ax.axvline(0, color="red", linestyle="--", linewidth=1.0)
        ax.set_yticks(offsets)
        ax.set_yticklabels(roi_names)
        ax.set_xlabel("相对触发时间 (s)")
        ax.set_title(f"试次平均，n={trials.shape[0]}")
        ax.tick_params(colors=THEME["muted"])
        ax.xaxis.label.set_color(THEME["text"])
        ax.yaxis.label.set_color(THEME["text"])
        ax.title.set_color(THEME["text"])
        for spine in ax.spines.values():
            spine.set_color(THEME["border"])
        ax.grid(True, alpha=0.22, color="#5b789b")
        canvas = FigureCanvasTkAgg(fig, master=win)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)

    @staticmethod
    def draw_peak_trace_axis(ax, trace, peaks, fs, roi_index, roi_name):
        fs = float(fs)
        if not np.isfinite(fs) or fs <= 0:
            raise ValueError("视频帧率必须大于 0，才能绘制峰值时间。")
        trace = np.asarray(trace, dtype=np.float32)
        if trace.ndim != 1:
            raise ValueError(f"峰值图需要一维 ROI 曲线，实际 shape 为 {trace.shape}")
        peaks = np.asarray(peaks, dtype=int)
        peaks = peaks[(peaks >= 0) & (peaks < trace.size)]
        if peaks.size:
            peaks = peaks[np.isfinite(trace[peaks])]
        t = np.arange(trace.size, dtype=np.float32) / fs
        ax.clear()
        ax.set_facecolor("#06101f")
        ax.plot(t, trace, color=core.roi_color_hex(roi_index), linewidth=1.1)
        if peaks.size:
            ax.scatter(
                t[peaks],
                trace[peaks],
                s=34,
                marker="o",
                facecolor="#fb7185",
                edgecolor="#ffffff",
                linewidth=0.8,
                zorder=4,
                label="检测峰值",
            )
            legend = ax.legend(loc="upper right", frameon=False)
            for text in legend.get_texts():
                text.set_color(THEME["text"])
        ax.set_xlabel("时间 (s)")
        ax.set_ylabel("dF/F")
        ax.set_title(f"{roi_name} dF/F 峰值 (n={len(peaks)})")
        ax.tick_params(colors=THEME["muted"])
        ax.xaxis.label.set_color(THEME["text"])
        ax.yaxis.label.set_color(THEME["text"])
        ax.title.set_color(THEME["text"])
        for spine in ax.spines.values():
            spine.set_color(THEME["border"])
        ax.grid(True, alpha=0.22, color="#5b789b")
        return peaks

    def show_peak_detection_window(self, traces, names, peaks_by_roi, fs, min_percentile=25.0):
        traces = np.asarray(traces, dtype=np.float32)
        if traces.ndim != 2 or traces.shape[1] <= 0:
            raise ValueError(f"峰值图需要二维 ROI 曲线，实际 shape 为 {traces.shape}")
        fs = float(fs)
        if not np.isfinite(fs) or fs <= 0:
            raise ValueError("视频帧率必须大于 0，才能绘制峰值时间。")
        roi_names = [names[index] if index < len(names) else f"ROI{index + 1}" for index in range(traces.shape[1])]
        roi_peaks = [
            np.asarray(peaks_by_roi[index] if index < len(peaks_by_roi) else (), dtype=int)
            for index in range(traces.shape[1])
        ]
        win = tk.Toplevel(self.root)
        win.title(f"dF/F 峰值检测 - 最低分位 {float(min_percentile):g}%")
        win.configure(bg=THEME["bg"])
        selector_row = ttk.Frame(win, padding=(8, 8, 8, 4))
        selector_row.pack(fill="x")
        ttk.Label(selector_row, text="ROI").pack(side="left", padx=(0, 8))
        selector_values = tuple(
            f"{index + 1}. {roi_names[index]}（{len(roi_peaks[index])} 个峰值）"
            for index in range(traces.shape[1])
        )
        selector = ttk.Combobox(selector_row, values=selector_values, state="readonly")
        selector.pack(side="left", fill="x", expand=True)
        selector.current(0)
        fig = Figure(figsize=(10, 5.5), dpi=100)
        fig.patch.set_facecolor(THEME["bg"])
        ax = fig.add_subplot(111)
        canvas = FigureCanvasTkAgg(fig, master=win)
        toolbar = PeakPlotToolbar(canvas, win, pack_toolbar=False)
        toolbar.update()
        toolbar.pack(fill="x")
        canvas.get_tk_widget().pack(fill="both", expand=True)

        def render_selected_roi(_event=None):
            index = selector.current()
            if index < 0:
                index = 0
            self.draw_peak_trace_axis(ax, traces[:, index], roi_peaks[index], fs, index, roi_names[index])
            fig.tight_layout()
            canvas.draw_idle()

        def step_selected_roi(delta):
            index = wrapped_view_index(selector.current(), traces.shape[1], delta)
            selector.current(index)
            render_selected_roi()

        def on_peak_scroll(event):
            delta = peak_scroll_delta(event)
            if delta:
                step_selected_roi(delta)

        selector.bind("<<ComboboxSelected>>", render_selected_roi)
        toolbar.set_view_step_callback(step_selected_roi)
        canvas.mpl_connect("scroll_event", on_peak_scroll)
        render_selected_roi()
        return win

    def peak_detection(self):
        self.show_parameter_panel(
            "峰值检测参数",
            [
                {
                    "key": "min_percentile",
                    "label": "最低峰值分位数 (%)",
                    "default": self.configured_peak_percentile(),
                    "type": "entry",
                },
            ],
            apply_command=self.run_peak_detection,
            description="候选峰值必须高于该 ROI 曲线的指定分位值。",
            help_text=(
                "最低阈值按每条 ROI 曲线独立计算：Qp = percentile(dF/F, p)。"
                "峰值需同时满足 dF/F >= Qp 和原有突出度条件。"
                "提高 p 会减少低峰，降低 p 会保留更多小峰；允许范围为 0-100。"
            ),
            apply_text="运行峰值检测",
            panel_id="peak_detection",
        )

    def run_peak_detection(self, values=None):
        values = dict(values or {})
        try:
            min_percentile = float(values.get("min_percentile", 25.0))
        except (TypeError, ValueError):
            self.set_parameter_feedback("最低峰值分位数必须是数字。", error=True)
            return
        if not np.isfinite(min_percentile) or not 0.0 <= min_percentile <= 100.0:
            self.set_parameter_feedback("最低峰值分位数必须位于 0 到 100 之间。", error=True)
            return
        self.user_settings["peak_detection"] = {"min_percentile": round(min_percentile, 6)}
        save_user_settings(self.user_settings)
        self.set_parameter_feedback(f"峰值检测已加入任务流；最低分位 {min_percentile:g}%。")

        def operation(_movie, _baseline, traces, _masks, names, fs, _frames, _context, _cancel_event):
            fs = float(fs)
            if not np.isfinite(fs) or fs <= 0:
                raise ValueError("视频帧率必须大于 0，才能进行峰值检测。")
            peaks = tuple(
                core.detect_trace_peaks(
                    traces[:, index],
                    fs,
                    min_percentile=min_percentile,
                )
                for index in range(traces.shape[1])
            )
            return {
                "traces": np.asarray(traces, dtype=np.float32).copy(),
                "names": list(names),
                "peaks": peaks,
                "fs": float(fs),
                "min_percentile": min_percentile,
            }

        def finish(result):
            self.show_peak_detection_window(
                result["traces"],
                result["names"],
                result["peaks"],
                result["fs"],
                result["min_percentile"],
            )
            summary = "，".join(
                f"{result['names'][index]}={len(peaks)}"
                for index, peaks in enumerate(result["peaks"])
                if index < len(result["names"])
            )
            if summary:
                self.log(f"峰值检测完成（最低分位 {min_percentile:g}%）：{summary}")
            else:
                self.log(f"峰值检测完成（最低分位 {min_percentile:g}%）：未发现峰值。")

        self.queue_analysis_operation("峰值检测", operation, finish, need_traces=True)

    def roi_correlation(self):
        def operation(_movie, _baseline, traces, _masks, names, _fs, _frames, _context, _cancel_event):
            if traces.shape[1] < 2:
                raise ValueError("ROI 相关性至少需要两条 ROI 曲线。")
            return np.corrcoef(traces.T), names

        def finish(result):
            corr, names = result
            win = tk.Toplevel(self.root)
            win.title("ROI 相关性")
            win.configure(bg=THEME["bg"])
            fig = Figure(figsize=(6, 5), dpi=100)
            fig.patch.set_facecolor(THEME["bg"])
            ax = fig.add_subplot(111)
            ax.set_facecolor("#06101f")
            im = ax.imshow(corr, cmap="hot", vmin=-1, vmax=1)
            ax.set_xticks(np.arange(len(names)))
            ax.set_yticks(np.arange(len(names)))
            ax.set_xticklabels(names, rotation=45, ha="right")
            ax.set_yticklabels(names)
            ax.tick_params(colors=THEME["muted"])
            for spine in ax.spines.values():
                spine.set_color(THEME["border"])
            cbar = fig.colorbar(im, ax=ax)
            cbar.ax.tick_params(colors=THEME["muted"])
            canvas = FigureCanvasTkAgg(fig, master=win)
            canvas.draw()
            canvas.get_tk_widget().pack(fill="both", expand=True)

        self.queue_analysis_operation("计算 ROI 相关性", operation, finish, need_traces=True)

    def export_analysis(self):
        if not self.require_movie():
            return
        out_dir = filedialog.askdirectory()
        if not out_dir:
            return
        name = Path(self.state.source_path).stem or "NewLight"
        def operation(movie, baseline, traces, masks, names, fs, frames, context, _cancel_event):
            return core.export_results(
                out_dir,
                name,
                movie,
                baseline,
                masks,
                names,
                traces,
                fs,
                frames,
                context["pre_trigger_s"],
                context["post_trigger_s"],
                min_peak_percentile=context["peak_min_percentile"],
            )

        def finish(paths):
            self.log(f"已导出 {len(paths)} 个文件到 {out_dir}")
            messagebox.showinfo("导出完成", f"结果已导出到：\n{out_dir}")

        self.queue_analysis_operation(
            "导出完整分析",
            operation,
            finish,
            need_traces=True,
            depends_on_peak_settings=True,
        )


def finish_application(application=None):
    """End the process this application owns after running its exit cleanup.

    Tk services a posted menu from its own loop, so closing the window while a
    dropdown is open never returns from ``mainloop()`` and the process survives
    windowless; exiting here does not depend on library teardown.
    """
    if application is not None:
        try:
            application.cleanup_session_temp()
        except Exception:
            pass
    try:
        core.terminate_active_workers()
    except Exception:
        pass
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except Exception:
            pass
    os._exit(0)


def main():
    root = tk.Tk()
    apply_dark_theme(root)
    application = NewLightApp(root)
    application.exits_process_on_close = True
    root.mainloop()
    finish_application(application)


if __name__ == "__main__":
    main()
