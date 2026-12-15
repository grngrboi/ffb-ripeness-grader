"""
Desktop app for checking oil palm bunch ripeness from a photo.

A thin GUI over hsv_baseline.py -- it calls the same functions the CLI uses,
so any number shown here is the number the CLI would print for the same
inputs and settings. Nothing about the method is reimplemented.

    python hsv_gui.py

Written for someone who has not read the paper: plain wording on the surface,
every expert control and statistic behind the "Advanced" switch. The jargon
lives in this file's comments instead of on screen.

  Check one bunch -- pick a photo (and optionally a second photo of the other
    side), see the bunch the program found, the ripe-coloured areas, the ripe
    percentage and the grade.
  Check many photos -- point it at a dataset folder (one subfolder per grade)
    or a labels.csv, get a per-photo table, a plain-language score and, if
    asked, the confusion matrix and per-grade precision/recall for the report.

The background removal (paper Section 3.2) only depends on the morphology
settings, so it is cached per photo; moving a colour slider re-runs steps 3-4
only. "Picture detail" caps the resolution the method runs at -- see
SIZE_CHOICES. It applies to both tabs and is written into summary.json, so a
run stays reproducible.
"""

from __future__ import annotations

import csv
import json
import os
import queue
import threading
import traceback
from dataclasses import asdict

import numpy as np
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

import calibrate
from baseline_settings import load_settings
from calibrate import read_csv_rows, scan_folder
from hsv_baseline import (CATEGORIES, HSVParams, classify, evaluate,
                          extract_bunch_mask, fit_long_edge, load_mask, load_rgb,
                          photo_warnings, ripe_mask, ripe_percentage, save_panel)

THUMB = (260, 260)

# Long edge the photo is processed at. "Full detail" is the paper's behaviour;
# the others trade a little accuracy for speed on multi-megapixel photos,
# where the structuring element (0.5% of the image) becomes an 81x81 disk and
# a single photo takes ~100 s. Measured drift on a 12 MP photo: 1600 px loses
# under 0.8 percentage points of ripe %, 1024 px about 1.5 -- neither changed
# the grade.
SIZE_CHOICES = [("Normal — recommended", 1600),
                ("Full detail — very slow", 0),
                ("Faster", 1024),
                ("Fastest", 768)]

# Plain-language reading of Table 1, and a colour per grade.
GRADE_TEXT = {
    "unripe": ("Not ready", "Leave it on the tree.", "#1b5e20"),
    "under ripe": ("Almost ready", "Getting there, but not yet.", "#9e7b00"),
    "ripe": ("Ready to harvest", "This is the one you want.", "#e65100"),
    "over ripe": ("Too late", "Past its best — harvest sooner next time.", "#b71c1c"),
}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def to_thumb(arr: np.ndarray) -> ImageTk.PhotoImage:
    """float RGB [0,1] -> a thumbnail for a Label."""
    img = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8))
    img.thumbnail(THUMB, Image.LANCZOS)
    return ImageTk.PhotoImage(img)


def blank_thumb() -> ImageTk.PhotoImage:
    return ImageTk.PhotoImage(Image.new("RGB", THUMB, (240, 240, 240)))


def highlight(rgb: np.ndarray, bunch: np.ndarray, ripe: np.ndarray) -> np.ndarray:
    """
    The ripe areas in full colour, everything else greyed down. Easier to read
    than the paper's black-background cut-out, which looks like a bug to
    anyone who has not seen Fig. 5.
    """
    grey = rgb.mean(axis=2, keepdims=True).repeat(3, axis=2) * 0.45 + 0.1
    out = np.where(ripe[..., None], rgb, grey)
    # a soft red edge so small ripe patches are still visible when zoomed out
    edge = ripe ^ np.roll(ripe, 1, axis=0) | ripe ^ np.roll(ripe, 1, axis=1)
    out[edge & ripe] = [1.0, 0.1, 0.1]
    return out


class Side:
    """One photo: its pixels, its cached bunch mask, its latest result."""

    def __init__(self, path: str, mask_path: str | None = None):
        self.path = path
        self.mask_path = mask_path
        self.rgb: np.ndarray | None = None
        self.bunch: np.ndarray | None = None
        self.ripe: np.ndarray | None = None
        self.percent = 0.0

    def load(self, p: HSVParams):
        """Steps 1-2. Slow -- called on a worker thread."""
        self.rgb = fit_long_edge(load_rgb(self.path), p.max_size)
        if self.mask_path:
            self.bunch = load_mask(self.mask_path, self.rgb.shape[:2])
        else:
            self.bunch = extract_bunch_mask(self.rgb, p)

    def apply_thresholds(self, p: HSVParams):
        """Steps 3-4. Fast -- fine to call while a slider moves."""
        self.ripe = ripe_mask(self.rgb, self.bunch, p)
        self.percent = ripe_percentage(self.ripe, self.bunch)


# --------------------------------------------------------------------------- #
# App
# --------------------------------------------------------------------------- #
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Oil palm ripeness checker")
        self.geometry("1180x840")
        self.minsize(980, 700)

        self.jobs: queue.Queue = queue.Queue()
        self.sides: list[Side] = []
        self.thumbs: list = []          # keep PhotoImage refs alive
        self.busy = False
        self.batch_rows: list[dict] = []

        self._build_vars()
        self._build_layout()
        self.after(80, self._poll)

    # ---------------- settings ---------------- #
    def _build_vars(self):
        d = HSVParams()
        self.v_s_low = tk.DoubleVar(value=d.s_low)
        self.v_s_high = tk.DoubleVar(value=d.s_high)
        self.v_h_low = tk.DoubleVar(value=d.h_low)
        self.v_h_high = tk.DoubleVar(value=d.h_high)
        self.v_v_low = tk.DoubleVar(value=d.v_low)
        self.v_v_high = tk.DoubleVar(value=d.v_high)
        self.v_unripe = tk.DoubleVar(value=d.unripe_max)
        self.v_under = tk.DoubleVar(value=d.underripe_max)
        self.v_ripe = tk.DoubleVar(value=d.ripe_max)
        self.v_morph = tk.DoubleVar(value=d.morph_radius_frac)
        self.v_size = tk.StringVar(value=SIZE_CHOICES[0][0])
        self.v_advanced = tk.BooleanVar(value=False)
        self.v_stats = tk.BooleanVar(value=False)
        self.v_status = tk.StringVar(value="Pick a photo to begin.")
        self.v_settings_name = tk.StringVar(value="Using: the study's settings")

    def params(self) -> HSVParams:
        return HSVParams(
            s_low=self.v_s_low.get(), s_high=self.v_s_high.get(),
            h_low=self.v_h_low.get(), h_high=self.v_h_high.get(),
            v_low=self.v_v_low.get(), v_high=self.v_v_high.get(),
            unripe_max=self.v_unripe.get(), underripe_max=self.v_under.get(),
            ripe_max=self.v_ripe.get(), morph_radius_frac=self.v_morph.get(),
            max_size=self.max_size())

    def max_size(self) -> int:
        return dict(SIZE_CHOICES).get(self.v_size.get(), 1600)

    # ---------------- layout ---------------- #
    def _build_layout(self):
        style = ttk.Style(self)
        style.configure("Big.TButton", padding=8)
        style.configure("Hint.TLabel", foreground="#666")

        root = ttk.Frame(self, padding=10)
        root.pack(fill="both", expand=True)

        self.nb = ttk.Notebook(root)
        self.nb.pack(fill="both", expand=True)
        self.tab_one = ttk.Frame(self.nb, padding=10)
        self.tab_many = ttk.Frame(self.nb, padding=10)
        self.nb.add(self.tab_one, text="   Check one bunch   ")
        self.nb.add(self.tab_many, text="   Check many photos   ")

        self._build_one(self.tab_one)
        self._build_many(self.tab_many)

        bar = ttk.Frame(root)
        bar.pack(fill="x", pady=(8, 0))
        ttk.Separator(bar).pack(fill="x", pady=(0, 5))
        ttk.Label(bar, textvariable=self.v_status, style="Hint.TLabel").pack(side="left")
        self.progress = ttk.Progressbar(bar, mode="indeterminate", length=160)
        self.progress.pack(side="right")

    # ---- "check one bunch" ---- #
    def _build_one(self, parent):
        parent.columnconfigure(1, weight=1)
        parent.rowconfigure(0, weight=1)

        left = ttk.Frame(parent)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 14))
        self._build_side_panel(left)

        right = ttk.Frame(parent)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)

        # the answer, in words first
        card = ttk.Frame(right, padding=(0, 0, 0, 8))
        card.grid(row=0, column=0, sticky="ew")
        self.lbl_grade = ttk.Label(card, text="No photo yet",
                                   font=("Segoe UI", 24, "bold"))
        self.lbl_grade.pack(anchor="w")
        self.lbl_says = ttk.Label(card, text="Pick a photo on the left.",
                                  font=("Segoe UI", 12))
        self.lbl_says.pack(anchor="w", pady=(2, 0))
        self.lbl_pct = ttk.Label(card, text="", style="Hint.TLabel")
        self.lbl_pct.pack(anchor="w", pady=(4, 0))

        hdr = ttk.Frame(right)
        hdr.grid(row=1, column=0, sticky="ew")
        for i, t in enumerate(["Your photo", "The bunch it found",
                               "Ripe-coloured areas"]):
            hdr.columnconfigure(i, weight=1)
            ttk.Label(hdr, text=t, anchor="center",
                      font=("Segoe UI", 10, "bold")).grid(row=0, column=i, sticky="ew")

        self.rows = []
        for r in range(2):
            box = ttk.LabelFrame(right, text="First photo" if r == 0 else "Second photo",
                                 padding=8)
            box.grid(row=2 + r, column=0, sticky="nsew", pady=5)
            right.rowconfigure(2 + r, weight=1)
            imgs = []
            for c in range(3):
                box.columnconfigure(c, weight=1)
                lab = ttk.Label(box, anchor="center")
                lab.grid(row=0, column=c, sticky="nsew", padx=4)
                imgs.append(lab)
            note = ttk.Label(box, text="", anchor="w", style="Hint.TLabel")
            note.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(5, 0))
            self.rows.append((box, note, imgs))
        self._clear_previews()

    def _build_side_panel(self, c):
        pick = ttk.LabelFrame(c, text="Photos", padding=10)
        pick.pack(fill="x")
        ttk.Button(pick, text="Choose a photo…", style="Big.TButton",
                   command=lambda: self._open(0)).pack(fill="x", pady=3)
        ttk.Button(pick, text="Add the other side (optional)",
                   command=lambda: self._open(1)).pack(fill="x", pady=3)
        ttk.Label(pick, text="Two photos of the same bunch are\naveraged, as in the study.",
                  style="Hint.TLabel", justify="left").pack(anchor="w", pady=(4, 0))
        ttk.Button(pick, text="Start over", command=self._clear).pack(fill="x", pady=(8, 2))

        guide = ttk.LabelFrame(c, text="What the grades mean", padding=10)
        guide.pack(fill="x", pady=10)
        for name, (title, _, colour) in GRADE_TEXT.items():
            row = ttk.Frame(guide)
            row.pack(fill="x", pady=1)
            tk.Label(row, text="  ", bg=colour).pack(side="left", padx=(0, 6))
            ttk.Label(row, text=title).pack(side="left")
        self.lbl_bands = ttk.Label(guide, text="", style="Hint.TLabel", justify="left")
        self.lbl_bands.pack(anchor="w", pady=(6, 0))
        self._update_bands()

        save = ttk.Frame(c)
        save.pack(fill="x")
        ttk.Button(save, text="Save these pictures…",
                   command=self._save_panels).pack(fill="x", pady=2)
        ttk.Button(save, text="Copy the numbers",
                   command=self._copy_json).pack(fill="x", pady=2)

        ttk.Separator(c).pack(fill="x", pady=10)
        ttk.Checkbutton(c, text="Advanced settings", variable=self.v_advanced,
                        command=self._toggle_advanced).pack(anchor="w")
        self.adv = ttk.Frame(c)
        self._build_advanced(self.adv)

    def _build_advanced(self, c):
        """Everything that needs the paper to interpret."""
        colour = ttk.LabelFrame(c, text="Colour range counted as ripe", padding=8)
        colour.pack(fill="x", pady=(8, 0))
        ttk.Label(colour, text="HSV, 0–1. The study gives saturation\n0.68–1.0 only; hue and value are\nleft wide open. Hue min above hue\nmax wraps round through red.",
                  style="Hint.TLabel", justify="left").pack(anchor="w", pady=(0, 4))
        self._slider(colour, "Saturation min", self.v_s_low, 0, 1)
        self._slider(colour, "Saturation max", self.v_s_high, 0, 1)
        self._slider(colour, "Hue min", self.v_h_low, 0, 1)
        self._slider(colour, "Hue max", self.v_h_high, 0, 1)
        self._slider(colour, "Value min", self.v_v_low, 0, 1)
        self._slider(colour, "Value max", self.v_v_high, 0, 1)

        bands = ttk.LabelFrame(c, text="Grade cut-offs (% ripe)", padding=8)
        bands.pack(fill="x", pady=8)
        self._slider(bands, "Not ready up to", self.v_unripe, 0, 100, fmt="{:.0f}",
                     after=self._update_bands)
        self._slider(bands, "Almost ready up to", self.v_under, 0, 100, fmt="{:.0f}",
                     after=self._update_bands)
        self._slider(bands, "Ready up to", self.v_ripe, 0, 100, fmt="{:.0f}",
                     after=self._update_bands)

        other = ttk.LabelFrame(c, text="Finding the bunch", padding=8)
        other.pack(fill="x")
        self._slider(other, "Smoothing", self.v_morph, 0.001, 0.03,
                     fmt="{:.3f}", reload=True)
        row = ttk.Frame(other)
        row.pack(fill="x", pady=(6, 0))
        ttk.Label(row, text="Picture detail").pack(side="left")
        box = ttk.Combobox(row, textvariable=self.v_size, state="readonly", width=20,
                           values=[n for n, _ in SIZE_CHOICES])
        box.pack(side="right")
        box.bind("<<ComboboxSelected>>", lambda _: self._reload())
        ttk.Label(other, text="A 12-megapixel photo takes about\n100 s at full detail and 5 s at\nnormal, and the ripe % moves by\nless than 1 point.",
                  style="Hint.TLabel", justify="left").pack(anchor="w", pady=(4, 0))

        ttk.Button(c, text="Back to the study's settings",
                   command=self._reset).pack(fill="x", pady=(8, 2))
        ttk.Button(c, text="Load a settings file…",
                   command=self._load_settings_file).pack(fill="x", pady=2)
        ttk.Label(c, textvariable=self.v_settings_name, style="Hint.TLabel",
                  wraplength=230, justify="left").pack(anchor="w", pady=(2, 0))

    def _toggle_advanced(self):
        if self.v_advanced.get():
            self.adv.pack(fill="x")
        else:
            self.adv.pack_forget()

    def _slider(self, parent, text, var, lo, hi, fmt="{:.2f}", reload=False, after=None):
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=1)
        ttk.Label(row, text=text, width=17).pack(side="left")
        val = ttk.Label(row, text=fmt.format(var.get()), width=6, anchor="e")
        val.pack(side="right")
        s = ttk.Scale(row, from_=lo, to=hi, variable=var, orient="horizontal")
        s.pack(side="left", fill="x", expand=True)

        def refresh(final: bool):
            val.config(text=fmt.format(var.get()))
            if after:
                after()
            if reload:
                if final:
                    self._reload()
            else:
                self._refresh_thresholds()

        s.configure(command=lambda _=None: refresh(False))
        s.bind("<ButtonRelease-1>", lambda _=None: refresh(True))
        return s

    def _update_bands(self):
        p = self.params()
        self.lbl_bands.config(
            text=f"up to {p.unripe_max:.0f}% ripe → not ready\n"
                 f"{p.unripe_max:.0f}–{p.underripe_max:.0f}% → almost ready\n"
                 f"{p.underripe_max:.0f}–{p.ripe_max:.0f}% → ready\n"
                 f"over {p.ripe_max:.0f}% → too late")

    # ---- "check many photos" ---- #
    def _build_many(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(3, weight=1)

        self.v_mode = tk.StringVar(value="photos")
        self.v_src = tk.StringVar()
        self.v_outdir = tk.StringVar(value=os.path.abspath("results"))
        self.v_panels = tk.BooleanVar(value=False)
        self.picked_rows: list[dict] = []
        self.row_by_id: dict[str, dict] = {}

        intro = ttk.Label(parent, justify="left", text=(
            "Grade a whole set of photos, one after another, and see how often the program "
            "agrees with the grade you already assigned.\n"
            "Start uses the current settings. Auto-calibrate and test does what the study "
            "did: it sets the colours from 30 of your bunches, then tests on the rest "
            "with both the study's settings and the calibrated ones."))
        intro.grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))

        src = ttk.LabelFrame(parent, text="Which photos?", padding=10)
        src.grid(row=1, column=0, columnspan=3, sticky="ew")
        src.columnconfigure(1, weight=1)
        ttk.Radiobutton(src, text="Choose photos (pick as many as you like)",
                        variable=self.v_mode, value="photos",
                        command=self._mode_changed).grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Radiobutton(src, text="A folder with one subfolder per grade",
                        variable=self.v_mode, value="folder",
                        command=self._mode_changed).grid(row=1, column=0, columnspan=3, sticky="w")
        ttk.Radiobutton(src, text="A labels.csv list (for front and back pairs)",
                        variable=self.v_mode, value="csv",
                        command=self._mode_changed).grid(row=2, column=0, columnspan=3, sticky="w")
        ttk.Entry(src, textvariable=self.v_src).grid(row=3, column=0, columnspan=2,
                                                     sticky="ew", pady=(6, 0))
        ttk.Button(src, text="Browse…", command=self._pick_src).grid(row=3, column=2,
                                                                     padx=(6, 0), pady=(6, 0))
        self.lbl_src = ttk.Label(src, text="", style="Hint.TLabel")
        self.lbl_src.grid(row=4, column=0, columnspan=3, sticky="w", pady=(6, 0))

        act = ttk.Frame(parent)
        act.grid(row=2, column=0, columnspan=3, sticky="ew", pady=10)
        ttk.Button(act, text="Start", style="Big.TButton",
                   command=self._run_batch).pack(side="left")
        ttk.Button(act, text="Auto-calibrate and test", style="Big.TButton",
                   command=self._auto_calibrate).pack(side="left", padx=(6, 0))
        ttk.Button(act, text="Stop", command=self._stop_batch).pack(side="left", padx=(6, 14))
        ttk.Checkbutton(act, text="also save a picture per photo",
                        variable=self.v_panels).pack(side="left")
        ttk.Label(act, textvariable=self.v_outdir, style="Hint.TLabel").pack(side="right")
        ttk.Button(act, text="Results folder…",
                   command=self._pick_out).pack(side="right", padx=6)

        cols = ("id", "pct", "said", "expected", "match")
        heads = {"id": "Photo", "pct": "% ripe", "said": "Program says",
                 "expected": "You said", "match": "Agree?"}
        widths = {"id": 260, "pct": 90, "said": 150, "expected": 150, "match": 90}
        self.tree = ttk.Treeview(parent, columns=cols, show="headings", height=14)
        for col in cols:
            self.tree.heading(col, text=heads[col])
            self.tree.column(col, width=widths[col],
                             anchor="w" if col == "id" else "center")
        self.tree.grid(row=3, column=0, sticky="nsew")
        sb = ttk.Scrollbar(parent, orient="vertical", command=self.tree.yview)
        sb.grid(row=3, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.tag_configure("bad", background="#ffe6e6")
        self.tree.bind("<<TreeviewSelect>>", lambda _: self._preview_selected())

        # The photo being graded now, or the one clicked in the table.
        pv = ttk.LabelFrame(parent, text="Photo", padding=6)
        pv.grid(row=3, column=2, sticky="n", padx=(10, 0))
        self.pv_img = ttk.Label(pv)
        self.pv_img.pack()
        self.pv_thumb = blank_thumb()
        self.pv_img.config(image=self.pv_thumb)
        self.pv_text = ttk.Label(pv, text="Ripe-coloured areas are shown in colour.\n"
                                          "Click a row to see that photo.",
                                 style="Hint.TLabel", justify="left", wraplength=260)
        self.pv_text.pack(anchor="w", pady=(4, 0))

        self.lbl_score = ttk.Label(parent, text="", font=("Segoe UI", 13, "bold"))
        self.lbl_score.grid(row=4, column=0, columnspan=3, sticky="w", pady=(10, 2))
        self.lbl_score_note = ttk.Label(parent, text="", style="Hint.TLabel", justify="left")
        self.lbl_score_note.grid(row=5, column=0, columnspan=3, sticky="w")

        ttk.Checkbutton(parent, text="Show the detailed statistics (for the report)",
                        variable=self.v_stats,
                        command=self._toggle_stats).grid(row=6, column=0, sticky="w",
                                                         pady=(8, 0))
        self.txt_stats = tk.Text(parent, height=12, font=("Consolas", 9), wrap="none")
        self.summary: dict | None = None
        self._mode_changed()

    def _toggle_stats(self):
        if self.v_stats.get():
            self.txt_stats.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(6, 0))
            self._write_stats()
        else:
            self.txt_stats.grid_forget()

    def _mode_changed(self):
        self.lbl_src.config(text={
            "photos": "Press Browse and select the photos (Ctrl or Shift to pick many). Each "
                      "photo is one bunch. If a photo sits in a folder named after a grade "
                      "(e.g. 'Masak'), that grade is used to check the program's answer.",
            "folder": "Example: a folder holding 'Masak', 'Belum Masak' and 'Terlalu Masak', "
                      "each full of photos. Folder names in Malay or English are understood.",
            "csv": "A .csv with the columns id, front, back, label — see the README.",
        }[self.v_mode.get()])
        self.v_src.set("")
        self.picked_rows = []

    def _rows_for_source(self) -> list[dict] | None:
        """The rows to grade for the chosen source, or None (with a message)."""
        if self.v_mode.get() == "photos":
            if not self.picked_rows:
                messagebox.showerror("Nothing chosen", "Press Browse and choose some photos first.")
                return None
            return self.picked_rows
        src = self.v_src.get().strip()
        if not src or not os.path.exists(src):
            messagebox.showerror("Nothing chosen", "Pick a folder or a labels.csv first.")
            return None
        try:
            rows = scan_folder(src) if os.path.isdir(src) else read_csv_rows(src)
        except Exception as exc:
            messagebox.showerror("Could not read that", str(exc))
            return None
        if not rows:
            messagebox.showerror("No photos found",
                                 "No subfolder matched a known grade name. Use "
                                 "'Choose photos' instead, or rename the folders.")
            return None
        return rows

    def _show_preview(self, arr, text):
        self.pv_thumb = to_thumb(arr)
        self.pv_img.config(image=self.pv_thumb)
        self.pv_text.config(text=text)

    def _preview_selected(self):
        """Show the clicked row's photo with its ripe areas (re-read from disk)."""
        sel = self.tree.selection()
        if not sel or self.busy:
            return
        rid = self.tree.item(sel[0], "values")[0]
        row = self.row_by_id.get(rid)
        if not row:
            return
        p = self.params()

        def work():
            s = Side(row["front"], row.get("front_mask") or None)
            s.load(p)
            s.apply_thresholds(p)
            return s

        self._start(work, lambda s: (self._show_preview(
            highlight(s.rgb, s.bunch, s.ripe),
            f"{rid}\n{s.percent:.0f}% ripe-coloured (front photo)"),
            self.v_status.set("Done.")), "Opening the photo…")

    # ---------------- one-bunch actions ---------------- #
    def _open(self, slot: int):
        path = filedialog.askopenfilename(
            title="Choose a photo" if slot == 0 else "Choose the other side",
            filetypes=[("Photos", "*.jpg *.jpeg *.png *.bmp *.tif *.tiff"), ("All files", "*.*")])
        if not path:
            return
        if slot == 0:
            self.sides = [Side(path)] + self.sides[1:]
        else:
            if not self.sides:
                messagebox.showinfo("One at a time",
                                    "Choose the first photo before the second one.")
                return
            self.sides = self.sides[:1] + [Side(path)]
        self._reload()

    def _clear(self):
        self.sides = []
        self._clear_previews()
        self.lbl_grade.config(text="No photo yet", foreground="")
        self.lbl_says.config(text="Pick a photo on the left.")
        self.lbl_pct.config(text="")
        self.v_status.set("Cleared.")

    def _clear_previews(self):
        self.thumbs = []
        for i, (box, note, imgs) in enumerate(self.rows):
            box.config(text="First photo" if i == 0 else "Second photo")
            note.config(text="")
            for lab in imgs:
                b = blank_thumb()
                self.thumbs.append(b)
                lab.config(image=b)

    def _set_params(self, d: HSVParams, name: str):
        for var, val in [(self.v_s_low, d.s_low), (self.v_s_high, d.s_high),
                         (self.v_h_low, d.h_low), (self.v_h_high, d.h_high),
                         (self.v_v_low, d.v_low), (self.v_v_high, d.v_high),
                         (self.v_unripe, d.unripe_max), (self.v_under, d.underripe_max),
                         (self.v_ripe, d.ripe_max), (self.v_morph, d.morph_radius_frac)]:
            var.set(val)
        self.v_settings_name.set(f"Using: {name}")
        self._update_bands()
        self._reload()

    def _reset(self):
        self._set_params(HSVParams(), "the study's settings")

    def _load_settings_file(self):
        path = filedialog.askopenfilename(title="Choose a settings file",
                                          filetypes=[("Settings", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            p = load_settings(path)
        except Exception as exc:
            messagebox.showerror("Could not read that", str(exc))
            return
        self._set_params(p, os.path.basename(path))

    def _reload(self):
        """Re-run steps 1-2 (finding the bunch) on a worker thread."""
        if not self.sides:
            return
        if self.busy:
            self.v_status.set("Still working — one moment.")
            return
        p = self.params()
        sides = self.sides

        def work():
            for s in sides:
                s.load(p)
                s.apply_thresholds(p)
            return sides

        self._start(work, self._show_sides, "Looking at the photo…")

    def _refresh_thresholds(self):
        """Re-run steps 3-4 only. Cheap enough for the main thread."""
        if not self.sides or self.sides[0].rgb is None or self.busy:
            return
        p = self.params()
        try:
            for s in self.sides:
                s.apply_thresholds(p)
        except Exception as exc:
            self.v_status.set(f"Something went wrong: {exc}")
            return
        self._show_sides(self.sides, quiet=True)

    def _show_sides(self, sides, quiet=False):
        self.thumbs = []
        p = self.params()
        for i, (box, note, imgs) in enumerate(self.rows):
            if i < len(sides) and sides[i].rgb is not None:
                s = sides[i]
                views = [s.rgb, s.rgb * s.bunch[..., None],
                         highlight(s.rgb, s.bunch, s.ripe)]
                for lab, arr in zip(imgs, views):
                    t = to_thumb(arr)
                    self.thumbs.append(t)
                    lab.config(image=t)
                box.config(text=("First photo: " if i == 0 else "Second photo: ")
                                + os.path.basename(s.path))
                note.config(text=f"{s.percent:.0f}% of this bunch looks ripe")
            else:
                box.config(text="Second photo — not added" if i else "First photo")
                note.config(text="")
                for lab in imgs:
                    b = blank_thumb()
                    self.thumbs.append(b)
                    lab.config(image=b)

        pcts = [s.percent for s in sides if s.rgb is not None]
        if pcts:
            avg = float(np.mean(pcts))
            grade = classify(avg, p)
            title, says, colour = GRADE_TEXT[grade]
            self.lbl_grade.config(text=title, foreground=colour)
            self.lbl_says.config(text=says)
            self.lbl_pct.config(
                text=f"{avg:.0f}% of the bunch is ripe-coloured"
                     + ("  ·  average of your two photos" if len(pcts) > 1
                        else "  ·  from one photo")
                     + f"  ·  the study calls this “{grade}”")
        if not quiet:
            self.v_status.set("Done.")

    def _save_panels(self):
        if not self.sides or self.sides[0].rgb is None:
            messagebox.showinfo("Nothing to save", "Check a bunch first.")
            return
        out = filedialog.askdirectory(title="Where should the pictures go?")
        if not out:
            return
        for s in self.sides:
            if s.rgb is not None:
                save_panel(s.rgb, s.bunch, s.ripe, s.percent, s.path, out)
        self.v_status.set(f"Pictures saved to {out}")

    def _copy_json(self):
        if not self.sides or self.sides[0].rgb is None:
            messagebox.showinfo("Nothing to copy", "Check a bunch first.")
            return
        p = self.params()
        pcts = [s.percent for s in self.sides if s.rgb is not None]
        avg = round(float(np.mean(pcts)), 2)
        payload = {
            "sides": [{"image": os.path.basename(s.path),
                       "mask": os.path.basename(s.mask_path) if s.mask_path else None,
                       "bunch_area_px": int(s.bunch.sum()),
                       "ripe_area_px": int(s.ripe.sum()),
                       "ripe_percent": round(s.percent, 2)}
                      for s in self.sides if s.rgb is not None],
            "average_percent": avg,
            "category": classify(avg, p),
            "params": asdict(p),
        }
        self.clipboard_clear()
        self.clipboard_append(json.dumps(payload, indent=2))
        self.v_status.set("Copied — paste it anywhere.")

    # ---------------- many-photo actions ---------------- #
    def _pick_src(self):
        mode = self.v_mode.get()
        if mode == "photos":
            paths = filedialog.askopenfilenames(
                title="Choose the photos to grade",
                filetypes=[("Photos", "*.jpg *.jpeg *.png *.bmp *.tif *.tiff"),
                           ("All files", "*.*")])
            if not paths:
                return
            rows = calibrate.photo_rows(list(paths))
            self.picked_rows = rows
            self.v_src.set(f"{len(rows)} photos chosen")
            self.v_outdir.set(os.path.join(os.path.dirname(paths[0]), "results"))
        else:
            if mode == "folder":
                path = filedialog.askdirectory(title="Folder holding one subfolder per grade")
            else:
                path = filedialog.askopenfilename(title="labels.csv",
                                                  filetypes=[("CSV", "*.csv"), ("All files", "*.*")])
            if not path:
                return
            self.v_src.set(path)
            base = path if os.path.isdir(path) else os.path.dirname(path)
            self.v_outdir.set(os.path.join(base, "results"))
            try:
                rows = scan_folder(path) if mode == "folder" else read_csv_rows(path)
            except Exception as exc:
                self.lbl_src.config(text=f"Could not read that: {exc}")
                return
        if mode == "photos" and not any(r["label"] for r in rows):
            self.lbl_src.config(text=(
                f"Chose {len(rows)} photos. Their folders are not named after a grade, so "
                "each photo is graded but there is nothing to check the answer against "
                "(and Auto-calibrate needs graded photos)."))
            return
        counts = {}
        for r in rows:
            counts[r["label"] or "no grade given"] = counts.get(r["label"] or "no grade given", 0) + 1
        found = ",  ".join(f"{v} {k}" for k, v in sorted(counts.items()))
        missing = [c for c in CATEGORIES if not counts.get(c)]
        text = f"Found {len(rows)} photos:  {found}"
        if rows and missing:
            text += (f"\nNo photos for: {', '.join(missing)}. The program can still "
                     f"give that grade, and every time it does it will be counted "
                     f"as a disagreement.")
        self.lbl_src.config(text=text)

    def _pick_out(self):
        path = filedialog.askdirectory(title="Where should the results go?")
        if path:
            self.v_outdir.set(path)

    def _stop_batch(self):
        if self.busy:
            self.cancel = True
            self.v_status.set("Stopping after the current photo…")

    def _run_batch(self):
        if self.busy:
            return
        rows = self._rows_for_source()
        if not rows:
            return
        self.row_by_id = {r["id"]: r for r in rows}

        p, out, panels = self.params(), self.v_outdir.get().strip(), self.v_panels.get()
        self.tree.delete(*self.tree.get_children())
        self.lbl_score.config(text="")
        self.lbl_score_note.config(text="")
        self.cancel = False
        self.progress.config(mode="determinate", maximum=len(rows), value=0)

        def work():
            # One photo at a time, the same steps as grade_bunch, so each photo
            # can be shown as it is graded. Only a small preview is kept.
            os.makedirs(out, exist_ok=True)
            done, y_true, y_pred = [], [], []
            for i, row in enumerate(rows, 1):
                if self.cancel:
                    break
                sides = [Side(row["front"], row["front_mask"] or None)]
                if row["back"]:
                    sides.append(Side(row["back"], row["back_mask"] or None))
                notes = []
                try:
                    for s in sides:
                        s.load(p)
                        s.apply_thresholds(p)
                        if not s.mask_path:
                            notes += photo_warnings(s.rgb, s.bunch)
                        if panels:
                            save_panel(s.rgb, s.bunch, s.ripe, s.percent, s.path, out)
                except ValueError as exc:  # no bunch found
                    rec = {"id": row["id"], "front_pct": "", "back_pct": "",
                           "average_pct": "", "predicted": "", "manual": row["label"],
                           "status": "", "check": f"skipped: {exc}"}
                    done.append(rec)
                    self.jobs.put(("progress", None, (i, len(rows), rec)))
                    continue
                avg = round(float(np.mean([s.percent for s in sides])), 2)
                grade = classify(avg, p)
                rec = {"id": row["id"],
                       "front_pct": round(sides[0].percent, 2),
                       "back_pct": round(sides[1].percent, 2) if len(sides) > 1 else "",
                       "average_pct": avg,
                       "predicted": grade, "manual": row["label"],
                       "status": ("OK" if row["label"] == grade else "Misclassified")
                                 if row["label"] else "",
                       "check": "; ".join(dict.fromkeys(notes))}
                done.append(rec)
                if row["label"]:
                    y_true.append(row["label"])
                    y_pred.append(grade)
                prev = Image.fromarray((np.clip(highlight(sides[0].rgb, sides[0].bunch,
                                                          sides[0].ripe), 0, 1) * 255
                                        ).astype(np.uint8))
                prev.thumbnail(THUMB)
                self.jobs.put(("progress", None, (i, len(rows), rec)))
                self.jobs.put(("preview", None,
                               (np.asarray(prev) / 255.0,
                                f"{row['id']}\n{avg:.0f}% ripe-coloured → "
                                f"{GRADE_TEXT[grade][0].lower()}")))

            if not done:
                raise ValueError("Nothing was graded.")
            with open(os.path.join(out, "results.csv"), "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(done[0].keys()))
                w.writeheader()
                w.writerows(done)
            summary = {"params": asdict(p)}
            if y_true:
                summary["evaluation"] = evaluate(y_true, y_pred)
            with open(os.path.join(out, "summary.json"), "w") as f:
                json.dump(summary, f, indent=2)
            return done, summary, out

        self._start(work, self._show_batch, f"Grading {len(rows)} photos…")

    def _auto_calibrate(self):
        """Calibrate on 30 bunches, test A1 and A2 on the rest (calibrate.run)."""
        if self.busy:
            return
        rows = self._rows_for_source()
        if not rows:
            return
        self.row_by_id = {r["id"]: r for r in rows}
        src = rows
        out = self.v_outdir.get().strip()
        self.tree.delete(*self.tree.get_children())
        self.lbl_score.config(text="")
        self.lbl_score_note.config(text="")
        self.cancel = False
        self.progress.config(mode="determinate", maximum=1, value=0)

        def progress(msg, i, n):
            self.jobs.put(("status", None, (msg, i, n)))

        def work():
            return calibrate.run(src, out, max_size=self.max_size(), progress=progress,
                                 cancel=lambda: self.cancel)

        self._start(work, self._show_calibration, "Calibrating…")

    def _show_calibration(self, r):
        for rec in r["results"]["A2"]:
            self._add_row(rec)
        ev1, ev2 = r["evaluation"].get("A1"), r["evaluation"].get("A2")
        self.summary = {"params": asdict(r["settings"]), "evaluation": ev2}
        self.lbl_score.config(
            text=f"Calibrated settings: {ev2['accuracy'] * 100:.1f}% agreed  ·  "
                 f"study's settings: {ev1['accuracy'] * 100:.1f}%  "
                 f"(on {ev2['n']} test bunches)")
        note = [f"Report, settings file and results written to {r['out']}",
                "The calibrated settings are now loaded; the table shows them."]
        missing = r["calibration"]["grades_missing"]
        if missing:
            note.append(f"No photos of: {', '.join(missing)}, so that grade is never given.")
        self.lbl_score_note.config(text="\n".join(note))
        self._set_params(r["settings"], "settings calibrated on your photos "
                                        f"({os.path.join(r['out'], 'baseline_settings.json')})")
        self._write_stats()
        self.progress.config(mode="indeterminate", value=0)
        self.v_status.set("Finished.")

    def _add_row(self, rec):
        if not rec["predicted"]:  # no bunch found in the photo
            self.tree.insert("", "end", values=[rec["id"], "—", "no bunch found", "—", "—"],
                             tags=("bad",))
            self.tree.yview_moveto(1.0)
            return
        self.tree.insert("", "end", values=[
            rec["id"], f"{rec['average_pct']:.0f}%",
            GRADE_TEXT[rec["predicted"]][0],
            GRADE_TEXT[rec["manual"]][0] if rec["manual"] else "—",
            {"OK": "yes", "Misclassified": "no", "": "—"}[rec["status"]]],
            tags=("bad",) if rec["status"] == "Misclassified" else ())
        self.tree.yview_moveto(1.0)

    def _show_batch(self, result):
        done, summary, out = result
        self.summary = summary
        ev = summary.get("evaluation")
        if ev:
            right = int(round(ev["accuracy"] * ev["n"]))
            self.lbl_score.config(
                text=f"Agreed with your grading on {right} of {ev['n']} photos "
                     f"({ev['accuracy'] * 100:.1f}%)")
            worst = min(ev["per_class"].items(),
                        key=lambda kv: (kv[1]["recall"] if kv[1]["support"] else 9))
            note = [f"Results written to {out}"]
            if worst[1]["support"]:
                note.append(f"Weakest grade: {GRADE_TEXT[worst[0]][0].lower()} "
                            f"— found {worst[1]['recall'] * 100:.0f}% of them.")
            self.lbl_score_note.config(text="\n".join(note))
        else:
            self.lbl_score.config(text=f"Graded {len(done)} photos")
            self.lbl_score_note.config(
                text=f"No grades were supplied, so there is nothing to compare "
                     f"against. Results written to {out}")
        self._write_stats()
        self.progress.config(mode="indeterminate", value=0)
        self.v_status.set("Finished.")

    def _write_stats(self):
        """The report-grade numbers. Hidden unless asked for."""
        if not self.v_stats.get():
            return
        lines = []
        ev = (self.summary or {}).get("evaluation")
        if not ev:
            lines.append("Run a set of photos with grades to see these numbers.")
        else:
            lines.append(f"Accuracy: {ev['accuracy'] * 100:.2f}%  on {ev['n']} photos")
            lines.append("")
            lines.append("Confusion matrix (rows = your grade, cols = program's)")
            lines.append(f"{'':>12}" + "".join(f"{c[:10]:>12}" for c in CATEGORIES))
            for c, row in zip(CATEGORIES, ev["confusion_matrix"]["matrix"]):
                lines.append(f"{c:>12}" + "".join(f"{v:>12}" for v in row))
            lines.append("")
            lines.append(f"{'grade':>12}{'precision':>12}{'recall':>12}{'support':>12}")
            for c, m in ev["per_class"].items():
                lines.append(f"{c:>12}{m['precision']:>12}{m['recall']:>12}{m['support']:>12}")
            lines.append("")
            lines.append("Settings used: " + json.dumps(self.summary["params"]))
        self.txt_stats.config(state="normal")
        self.txt_stats.delete("1.0", "end")
        self.txt_stats.insert("1.0", "\n".join(lines))
        self.txt_stats.config(state="disabled")

    # ---------------- threading ---------------- #
    def _start(self, work, on_done, message):
        self.busy = True
        self.cancel = False
        self.v_status.set(message)
        if str(self.progress.cget("mode")) == "indeterminate":
            self.progress.start(12)

        def runner():
            try:
                self.jobs.put(("ok", on_done, work()))
            except Exception as exc:
                self.jobs.put(("err", on_done, (exc, traceback.format_exc())))

        threading.Thread(target=runner, daemon=True).start()

    def _poll(self):
        try:
            while True:
                kind, on_done, payload = self.jobs.get_nowait()
                if kind == "progress":
                    i, n, rec = payload
                    self.progress.config(value=i)
                    self.v_status.set(f"Photo {i} of {n}…")
                    self._add_row(rec)
                    continue
                if kind == "preview":
                    self._show_preview(*payload)
                    continue
                if kind == "status":
                    msg, i, n = payload
                    self.progress.config(maximum=n, value=i)
                    self.v_status.set(msg)
                    continue
                self.busy = False
                self.progress.stop()
                if kind == "ok":
                    on_done(payload)
                else:
                    exc, tb = payload
                    self.v_status.set(f"Something went wrong: {exc}")
                    messagebox.showerror("It did not work", f"{exc}\n\n{tb}")
        except queue.Empty:
            pass
        self.after(80, self._poll)


if __name__ == "__main__":
    App().mainloop()
