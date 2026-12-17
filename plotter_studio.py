#!/usr/bin/env python3
"""
Plotter Studio - Image -> G-code pour Genmitsu 3018 Pro (GRBL 1.1)

Application de bureau : importez une image (clic ou glisser-déposer), réglez les curseurs,
voyez le résultat en direct sur la feuille, simulez le tracé, puis exportez le G-code.

Installation (une fois) :
    pip install opencv-python numpy pillow
    pip install tkinterdnd2        # optionnel : glisser-déposer d'images dans la fenêtre

Lancement :
    python3 plotter_studio.py            # ou : python3 plotter_studio.py mon_image.png

REPÈRE : le zéro pièce G54 est le COIN HAUT-GAUCHE DE LA FEUILLE, Z0 = surface du papier.
         X vers la droite, Y négatif vers le bas de la feuille.
"""
import math
import os
import queue
import sys
import threading
import traceback

import cv2
import numpy as np
from PIL import Image, ImageTk

# ----------------------------------------------------------------------------
# Machine : Genmitsu 3018 Pro
# ----------------------------------------------------------------------------
AREA_X, AREA_Y, MAX_Z = 300.0, 180.0, 45.0           # mm
PAPERS = {"A6": (148.0, 105.0), "A5": (210.0, 148.0)}  # paysage, mm (A4 ne rentre pas en Y)
RAPID_MM_MIN = 2000.0                                  # estimation du temps des déplacements


# ============================================================================
#  MOTEUR (sans interface) : traitement d'image, tracés, G-code
# ============================================================================
def load_gray(path):
    """Lit une image (chemins Unicode OK, PNG transparent -> fond blanc) en niveaux de gris."""
    data = np.fromfile(path, dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ValueError("Format d'image non reconnu.")
    if img.dtype != np.uint8:
        img = cv2.normalize(img, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    if img.ndim == 3 and img.shape[2] == 4:
        alpha = img[:, :, 3:4] / 255.0
        img = (img[:, :, :3] * alpha + 255 * (1 - alpha)).astype(np.uint8)
    if img.ndim == 3:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return img


def preprocess(gray, p):
    """Redimensionnement, rotation, miroir, luminosité/contraste, flou, inversion."""
    h, w = gray.shape
    s = p["max_px"] / max(h, w)
    if s < 1:
        gray = cv2.resize(gray, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA)
    k = int(p["rot"]) % 4
    if k:
        gray = np.rot90(gray, k)
    if p["mirror"]:
        gray = gray[:, ::-1]
    g = (gray.astype(np.float32) - 128.0) * p["contrast"] + 128.0 + p["brightness"]
    g = np.clip(g, 0, 255).astype(np.uint8)
    b = int(p["blur"])
    if b >= 3:
        b += (b % 2 == 0)
        g = cv2.GaussianBlur(g, (b, b), 0)
    if p["invert"]:
        g = 255 - g
    return np.ascontiguousarray(g)


def paper_dims(p):
    if p["paper"] in PAPERS:
        return PAPERS[p["paper"]]
    return float(p["pw"]), float(p["ph"])


def layout(img_w, img_h, p):
    """Place le dessin sur la feuille (centré, marge, échelle, décalage)."""
    pw, ph = paper_dims(p)
    err = None
    if pw > AREA_X or ph > AREA_Y:
        err = f"Feuille {pw:.0f}x{ph:.0f} mm > zone machine {AREA_X:.0f}x{AREA_Y:.0f} mm"
    if pw < 20 or ph < 20:
        err = "Feuille trop petite"
    avail_w, avail_h = pw - 2 * p["margin"], ph - 2 * p["margin"]
    if avail_w <= 1 or avail_h <= 1:
        err = err or "Marge trop grande pour cette feuille"
        avail_w, avail_h = max(avail_w, 1.0), max(avail_h, 1.0)
    fit = min(avail_w / img_w, avail_h / img_h)
    scale = fit * p["scale_pct"] / 100.0
    w_mm, h_mm = img_w * scale, img_h * scale
    ox = (pw - w_mm) / 2 + p["off_x"]
    oy = (ph - h_mm) / 2 + p["off_y"]
    if err is None and (ox < -1e-6 or oy < -1e-6 or ox + w_mm > pw + 1e-6 or oy + h_mm > ph + 1e-6):
        err = "Le dessin sort de la feuille (réduisez l'échelle ou le décalage)"
    return dict(pw=pw, ph=ph, scale=scale, ox=ox, oy=oy, w_mm=w_mm, h_mm=h_mm, err=err)


def thin_if_possible(binary):
    try:
        return cv2.ximgproc.thinning(binary)
    except Exception:
        return binary


def contour_paths(g, p, scale):
    """Contours (polylignes fermées, en pixels image)."""
    if p["c_mode"] == "Canny":
        b = cv2.Canny(g, int(p["canny_lo"]), int(p["canny_hi"]))
        b = thin_if_possible(cv2.dilate(b, np.ones((2, 2), np.uint8)))
    else:
        if p["thr"] <= 0:
            _, b = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        else:
            _, b = cv2.threshold(g, int(p["thr"]), 255, cv2.THRESH_BINARY_INV)
    contours, _ = cv2.findContours(b, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    eps_px = p["eps"] / scale
    min_px = p["min_len"] / scale
    out = []
    for c in contours:
        if len(c) < 2:
            continue
        pts = cv2.approxPolyDP(c, eps_px, True) if eps_px > 0 else c
        pts = pts.reshape(-1, 2).astype(np.float64)
        if len(pts) < 2:
            continue
        pts = np.vstack([pts, pts[0]])
        if np.sum(np.hypot(*np.diff(pts, axis=0).T)) >= min_px:
            out.append(pts)
    return out


def hatch_paths(g, p, scale):
    """Hachures d'ombrage : plusieurs niveaux, chacun avec son angle (croisement)."""
    h, w = g.shape
    dark = 255 - g
    n = int(p["h_levels"])
    lo = float(p["h_thr"])
    spacing = max(1.0, p["h_space"] / scale)
    min_px = max(2.0, p["min_len"] / scale)
    join_px = spacing * 1.8
    D = int(math.ceil(math.hypot(h, w))) + 4
    out = []
    for i in range(n):
        thr = lo + (235.0 - lo) * i / n
        mask = (dark > thr).astype(np.uint8) * 255
        mask = cv2.medianBlur(mask, 3)
        angle = p["h_angle"] + i * 180.0 / n
        M = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angle, 1.0)
        M[0, 2] += D / 2.0 - w / 2.0
        M[1, 2] += D / 2.0 - h / 2.0
        rot = cv2.warpAffine(mask, M, (D, D), flags=cv2.INTER_NEAREST, borderValue=0)
        inv = cv2.invertAffineTransform(M)
        polylines = []   # dans le repère tourné
        cur = None
        ys = np.arange(spacing / 2.0 + (i * spacing / max(n, 1)), D, spacing)
        for k, yv in enumerate(ys):
            yi = int(round(yv))
            if yi >= D:
                break
            row = (rot[yi] > 0).astype(np.int8)
            d = np.diff(np.concatenate(([0], row, [0])))
            starts = np.where(d == 1)[0]
            ends = np.where(d == -1)[0]
            keep = (ends - starts) >= min_px
            starts, ends = starts[keep], ends[keep]
            if len(starts) == 0:
                continue
            segs = [(float(a), float(b)) for a, b in zip(starts, ends)]
            if k % 2 == 1:
                segs = [(b, a) for a, b in reversed(segs)]
            for a, b in segs:
                if p["h_join"] and cur is not None:
                    last = cur[-1]
                    if math.hypot(a - last[0], yi - last[1]) < join_px:
                        cur.append((a, yi))
                        cur.append((b, yi))
                        continue
                if cur is not None:
                    polylines.append(cur)
                cur = [(a, yi), (b, yi)]
        if cur is not None:
            polylines.append(cur)
        for pl in polylines:
            arr = np.array(pl, dtype=np.float64)
            out.append(arr @ inv[:, :2].T + inv[:, 2])
    return out


def order_paths(paths):
    """Réduit les déplacements à vide (plus proche voisin), départ au coin (0,0)."""
    n = len(paths)
    if n <= 1:
        return paths
    if n <= 300:  # contours fermés : on peut changer le point de départ
        closed = all(np.allclose(q[0], q[-1]) for q in paths)
        if closed:
            remaining, ordered, pos = set(range(n)), [], np.zeros(2)
            while remaining:
                bi, bd, bk = None, float("inf"), 0
                for i in remaining:
                    q = paths[i][:-1]
                    d = np.hypot(q[:, 0] - pos[0], q[:, 1] - pos[1])
                    k = int(np.argmin(d))
                    if d[k] < bd:
                        bi, bd, bk = i, d[k], k
                q = np.roll(paths[bi][:-1], -bk, axis=0)
                q = np.vstack([q, q[0]])
                ordered.append(q)
                pos = q[-1]
                remaining.discard(bi)
            return ordered
    starts = np.array([q[0] for q in paths])
    used = np.zeros(n, bool)
    pos, order = np.zeros(2), []
    for _ in range(n):
        d = np.hypot(starts[:, 0] - pos[0], starts[:, 1] - pos[1])
        d[used] = np.inf
        i = int(np.argmin(d))
        used[i] = True
        order.append(i)
        pos = paths[i][-1]
    return [paths[i] for i in order]


def path_stats(paths_mm, p):
    draw, travel, pos = 0.0, 0.0, np.zeros(2)
    for q in paths_mm:
        travel += float(np.hypot(*(q[0] - pos)))
        draw += float(np.sum(np.hypot(*np.diff(q, axis=0).T)))
        pos = q[-1]
    travel += float(np.hypot(*pos))
    minutes = draw / max(p["feed"], 1.0) + travel / RAPID_MM_MIN
    if p["tool"] == "Stylo":
        minutes += len(paths_mm) * abs(p["pen_up"] - p["pen_down"]) / max(p["plunge"], 1.0)
    return dict(strokes=len(paths_mm), draw=draw, travel=travel, minutes=minutes)


def compute(gray_full, p):
    """Pipeline complet : image -> tracés en mm (repère feuille, Y vers le bas)."""
    g = preprocess(gray_full, p)
    h, w = g.shape
    lay = layout(w, h, p)
    scale = lay["scale"]
    layers = []
    if p["do_contour"]:
        layers.append(order_paths(contour_paths(g, p, scale)))
    if p["do_hatch"]:
        layers.append(hatch_paths(g, p, scale))
    off = np.array([lay["ox"], lay["oy"]])
    paths = [q * scale + off for layer in layers for q in layer]
    return dict(g=g, lay=lay, paths=paths, stats=path_stats(paths, p))


def build_gcode(paths, lay, p, name="image"):
    """G-code GRBL. Repère : X0 Y0 = coin haut-gauche de la feuille ; Y négatif vers le bas."""
    pw, ph = lay["pw"], lay["ph"]
    tool = p["tool"]

    def fmt(v):
        s = f"{v:.2f}"
        return "0.00" if s == "-0.00" else s

    g = [
        "; Genere par Plotter Studio - Genmitsu 3018 Pro (GRBL 1.1)",
        f"; Source : {name}",
        f"; Feuille {pw:.0f} x {ph:.0f} mm | outil : {tool} | traces : {len(paths)}",
        "; ZERO PIECE G54 = COIN HAUT-GAUCHE DE LA FEUILLE ; Z0 = surface du papier",
        "G21 ; mm", "G90 ; absolu", "G17 G94 G54",
    ]
    pause = ["M0 ; PAUSE : verifiez la position de l'outil puis reprenez"] if p["pause"] else []
    if tool == "Stylo":
        up = f"G0 Z{fmt(p['pen_up'])}"
        down = f"G1 Z{fmt(p['pen_down'])} F{p['plunge']:.0f}"
        g += [up, "G0 X0 Y0 ; DEPART : coin haut-gauche (stylo leve)"] + pause
    elif tool == "Gravure":
        up = f"G0 Z{fmt(p['safe_z'])}"
        down = f"G1 Z{fmt(p['depth'])} F{p['plunge']:.0f}"
        g += [up, "G0 X0 Y0 ; DEPART : coin haut-gauche (outil leve)"] + pause
        g += [f"M3 S{int(p['rpm'])}", "G4 P2 ; montee en regime"]
    else:
        up = down = None
        g += ["M4 S0 ; laser dynamique ($32=1 requis)", "G0 X0 Y0 ; DEPART : coin haut-gauche"] + pause

    feed = f"{p['feed']:.0f}"
    for q in paths:
        g.append(f"G0 X{fmt(q[0][0])} Y{fmt(-q[0][1])}")
        if tool == "Laser":
            for i, (x, y) in enumerate(q[1:]):
                extra = f" S{int(p['power'])} F{feed}" if i == 0 else ""
                g.append(f"G1 X{fmt(x)} Y{fmt(-y)}{extra}")
            g.append("G1 S0")
        else:
            g.append(down)
            for i, (x, y) in enumerate(q[1:]):
                g.append(f"G1 X{fmt(x)} Y{fmt(-y)}" + (f" F{feed}" if i == 0 else ""))
            g.append(up)

    if tool == "Gravure":
        g += [f"G0 Z{fmt(p['safe_z'])}", "M5"]
    elif tool == "Laser":
        g.append("M5")
    g += ["G0 X0 Y0 ; retour au coin haut-gauche", "M30"]
    return "\n".join(g) + "\n"


def fmt_minutes(m):
    if m < 1:
        return f"{m * 60:.0f} s"
    if m < 60:
        return f"{m:.0f} min"
    return f"{int(m // 60)} h {int(m % 60):02d} min"


# ============================================================================
#  RENDU DE LA PRÉVISUALISATION (numpy / OpenCV)
# ============================================================================
PAPER_BG = (21, 22, 26)


def paper_canvas(W, H, pw, ph):
    """Fond + feuille + grille + point de départ. Retourne (image RGB, px/mm, offx, offy)."""
    W, H = max(W, 50), max(H, 50)
    s = min((W - 40) / pw, (H - 40) / ph)
    offx, offy = (W - pw * s) / 2, (H - ph * s) / 2
    img = np.full((H, W, 3), PAPER_BG, np.uint8)
    x0, y0, x1, y1 = int(offx), int(offy), int(offx + pw * s), int(offy + ph * s)
    cv2.rectangle(img, (x0 + 5, y0 + 6), (x1 + 5, y1 + 6), (10, 10, 12), -1)
    cv2.rectangle(img, (x0, y0), (x1, y1), (250, 250, 247), -1)
    step = 10
    for gx in range(step, int(pw), step):
        xx = int(offx + gx * s)
        cv2.line(img, (xx, y0), (xx, y1), (236, 236, 232), 1)
    for gy in range(step, int(ph), step):
        yy = int(offy + gy * s)
        cv2.line(img, (x0, yy), (x1, yy), (236, 236, 232), 1)
    cv2.rectangle(img, (x0, y0), (x1, y1), (120, 120, 130), 1)
    cv2.circle(img, (x0, y0), 6, (255, 90, 40), -1, cv2.LINE_AA)
    cv2.putText(img, "X0 Y0", (x0 + 10, y0 - 8 if y0 > 16 else y0 + 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 140, 90), 1, cv2.LINE_AA)
    return img, s, offx, offy


def draw_paths(img, paths, s, offx, offy, pen_w, show_travel, ink=(25, 25, 40)):
    SH = 4
    k = 1 << SH
    thick = max(1, int(round(pen_w * s)))
    off = np.array([offx, offy])
    if show_travel and paths:
        trav, pos = [], np.zeros(2)
        for q in paths:
            trav.append(np.round(np.array([pos, q[0]]) * s * k + off * k).astype(np.int32))
            pos = q[-1]
        trav.append(np.round(np.array([pos, [0, 0]]) * s * k + off * k).astype(np.int32))
        cv2.polylines(img, trav, False, (235, 110, 110), 1, cv2.LINE_AA, SH)
    pts = [np.round(q * s * k + off * k).astype(np.int32) for q in paths]
    if pts:
        cv2.polylines(img, pts, False, ink, thick, cv2.LINE_AA, SH)


def fit_image(arr, W, H):
    h, w = arr.shape[:2]
    s = min((W - 20) / w, (H - 20) / h)
    s = max(s, 0.01)
    out = cv2.resize(arr, (max(1, int(w * s)), max(1, int(h * s))),
                     interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
    return out


# ============================================================================
#  INTERFACE
# ============================================================================
def run_gui(initial_file=None):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    try:
        from tkinterdnd2 import DND_FILES, TkinterDnD
        root = TkinterDnD.Tk()
        dnd = True
    except Exception:
        root = tk.Tk()
        dnd = False
        DND_FILES = None

    # --- thème --------------------------------------------------------------
    BG, BG2, BG3 = "#16171b", "#1e2025", "#2a2c33"
    FG, FG_DIM, ACC, ACC2, BORDER = "#e8e9ed", "#9a9ca6", "#ff7a1a", "#ff9a4d", "#33353d"
    FONT = ("Helvetica Neue", 12) if sys.platform == "darwin" else ("Segoe UI", 10)
    FONT_B = (FONT[0], FONT[1], "bold")

    root.title("Plotter Studio — image vers G-code (Genmitsu 3018 Pro)")
    root.configure(bg=BG)
    root.geometry("1440x860")
    root.minsize(1100, 680)

    st = ttk.Style()
    st.theme_use("clam")
    st.configure(".", background=BG2, foreground=FG, fieldbackground=BG3, bordercolor=BORDER,
                 lightcolor=BG2, darkcolor=BG2, troughcolor=BG3, focuscolor=BG2, font=FONT)
    st.configure("Panel.TFrame", background=BG2)
    st.configure("Bar.TFrame", background=BG)
    st.configure("TLabel", background=BG2, foreground=FG)
    st.configure("Dim.TLabel", foreground=FG_DIM)
    st.configure("Bar.TLabel", background=BG, foreground=FG_DIM)
    st.configure("Title.TLabel", foreground=ACC, font=FONT_B)
    st.configure("TButton", background=BG3, foreground=FG, padding=(12, 7), relief="flat", borderwidth=0)
    st.map("TButton", background=[("active", "#3a3d47"), ("disabled", BG2)], foreground=[("disabled", "#666")])
    st.configure("Accent.TButton", background=ACC, foreground="#111", font=FONT_B)
    st.map("Accent.TButton", background=[("active", ACC2), ("disabled", "#5a4030")],
           foreground=[("disabled", "#222")])
    st.configure("TCheckbutton", background=BG2, foreground=FG)
    st.configure("TCheckbutton", indicatorbackground=BG3, indicatorforeground="#111", indicatormargin=(0, 0, 6, 0))
    st.map("TCheckbutton", background=[("active", BG2)],
           indicatorbackground=[("selected", ACC), ("!selected", "#3a3d47")])
    st.configure("TRadiobutton", background=BG2, foreground=FG)
    st.map("TRadiobutton", background=[("active", BG2)],
           indicatorbackground=[("selected", ACC), ("!selected", "#3a3d47")])
    st.configure("Horizontal.TScale", background=ACC, troughcolor="#3a3d47", bordercolor=BG2,
                 lightcolor=ACC, darkcolor=ACC, sliderlength=18, sliderthickness=14)
    st.map("Horizontal.TScale", background=[("active", ACC2)], lightcolor=[("active", ACC2)],
           darkcolor=[("active", ACC2)])
    st.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 4, 0, 0))
    st.configure("TNotebook.Tab", background=BG2, foreground=FG_DIM, padding=(14, 7), borderwidth=0,
                 bordercolor=BG, lightcolor=BG2, darkcolor=BG2)
    st.map("TNotebook.Tab", background=[("selected", BG3)], foreground=[("selected", ACC)])
    st.configure("TCombobox", fieldbackground=BG3, background=BG3, foreground=FG, arrowcolor=FG)
    st.map("TCombobox", fieldbackground=[("readonly", BG3)], foreground=[("readonly", FG)])
    st.configure("TSpinbox", fieldbackground=BG3, background=BG3, foreground=FG, arrowcolor=FG)
    st.configure("Vertical.TScrollbar", background="#444752", troughcolor=BG2, bordercolor=BG2,
                 arrowcolor=FG_DIM, lightcolor="#444752", darkcolor="#444752", gripcount=0)
    st.map("Vertical.TScrollbar", background=[("active", "#5a5d69"), ("!active", "#444752")],
           lightcolor=[("active", "#5a5d69")], darkcolor=[("active", "#5a5d69")])
    st.configure("TPanedwindow", background=BG)
    root.option_add("*TCombobox*Listbox.background", BG3)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    root.option_add("*TCombobox*Listbox.selectBackground", ACC)

    # --- état ---------------------------------------------------------------
    state = dict(gray=None, name=None, result=None, gen=0, sim=None, sim_after=None, busy=False,
                 timer=None, resize_timer=None, photos={})
    V = {}          # variables tk
    DEFAULTS = {}   # valeurs par défaut

    # ---------- composants d'aide --------------------------------------------
    class ScrollFrame(ttk.Frame):
        def __init__(self, parent):
            super().__init__(parent, style="Panel.TFrame")
            self.canvas = tk.Canvas(self, highlightthickness=0, bg=BG2, bd=0)
            vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
            self.inner = ttk.Frame(self.canvas, style="Panel.TFrame")
            self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
            self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
            self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.win, width=e.width))
            self.canvas.configure(yscrollcommand=vsb.set)
            self.canvas.pack(side="left", fill="both", expand=True)
            vsb.pack(side="right", fill="y")
            self.canvas.bind("<Enter>", self._bind_wheel)
            self.canvas.bind("<Leave>", self._unbind_wheel)

        def _bind_wheel(self, _):
            self.canvas.bind_all("<MouseWheel>", self._wheel)

        def _unbind_wheel(self, _):
            self.canvas.unbind_all("<MouseWheel>")

        def _wheel(self, e):
            self.canvas.yview_scroll(-2 if e.delta > 0 else 2, "units")

    def title(parent, text):
        ttk.Label(parent, text=text.upper(), style="Title.TLabel").pack(anchor="w", padx=14, pady=(16, 4))

    def slider(parent, text, key, lo, hi, init, step=0.1, fmt="{:.1f}", unit="", hint=None):
        var = tk.DoubleVar(value=init)
        V[key] = var
        DEFAULTS[key] = init
        row = ttk.Frame(parent, style="Panel.TFrame")
        row.pack(fill="x", padx=14, pady=2)
        top = ttk.Frame(row, style="Panel.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text=text).pack(side="left")
        val = ttk.Label(top, text="", style="Dim.TLabel", width=9, anchor="e")
        val.pack(side="right")

        def show(*_):
            try:
                val.config(text=fmt.format(var.get()) + unit)
            except tk.TclError:
                pass

        def moved(v):
            v = round(float(v) / step) * step
            v = min(max(v, lo), hi)
            var.set(round(v, 6))

        ttk.Scale(row, from_=lo, to=hi, variable=var, command=moved).pack(fill="x", pady=(0, 2))
        var.trace_add("write", show)
        var.trace_add("write", lambda *_: changed())
        show()
        if hint:
            ttk.Label(row, text=hint, style="Dim.TLabel", wraplength=300).pack(anchor="w")

    def check(parent, text, key, init):
        var = tk.BooleanVar(value=init)
        V[key] = var
        DEFAULTS[key] = init
        ttk.Checkbutton(parent, text=text, variable=var).pack(anchor="w", padx=14, pady=3)
        var.trace_add("write", lambda *_: changed())

    def combo(parent, text, key, values, init):
        var = tk.StringVar(value=init)
        V[key] = var
        DEFAULTS[key] = init
        row = ttk.Frame(parent, style="Panel.TFrame")
        row.pack(fill="x", padx=14, pady=4)
        ttk.Label(row, text=text).pack(side="left")
        cb = ttk.Combobox(row, textvariable=var, values=values, state="readonly", width=14)
        cb.pack(side="right")
        var.trace_add("write", lambda *_: changed())

    def spin(parent, text, key, lo, hi, init, step=1):
        var = tk.DoubleVar(value=init)
        V[key] = var
        DEFAULTS[key] = init
        row = ttk.Frame(parent, style="Panel.TFrame")
        row.pack(fill="x", padx=14, pady=4)
        ttk.Label(row, text=text).pack(side="left")
        ttk.Spinbox(row, from_=lo, to=hi, increment=step, textvariable=var, width=8).pack(side="right")
        var.trace_add("write", lambda *_: changed())

    # ---------- barre du haut --------------------------------------------------
    bar = ttk.Frame(root, style="Bar.TFrame")
    bar.pack(fill="x", padx=12, pady=(10, 6))
    btn_import = ttk.Button(bar, text="Importer une image…", style="Accent.TButton")
    btn_import.pack(side="left")
    btn_export = ttk.Button(bar, text="Exporter le G-code", state="disabled")
    btn_export.pack(side="left", padx=8)
    btn_sim = ttk.Button(bar, text="Simuler le tracé", state="disabled")
    btn_sim.pack(side="left")
    ttk.Label(bar, text="Vitesse :", style="Bar.TLabel").pack(side="left", padx=(14, 4))
    V["sim_speed"] = tk.DoubleVar(value=40)
    ttk.Scale(bar, from_=2, to=200, variable=V["sim_speed"], length=120).pack(side="left")
    btn_reset = ttk.Button(bar, text="Réinitialiser les réglages")
    btn_reset.pack(side="right")
    file_label = ttk.Label(bar, text="Aucune image", style="Bar.TLabel")
    file_label.pack(side="right", padx=14)

    # ---------- corps ----------------------------------------------------------
    body = ttk.PanedWindow(root, orient="horizontal")
    body.pack(fill="both", expand=True, padx=12, pady=4)

    left = ttk.Frame(body, style="Panel.TFrame", width=350)
    body.add(left, weight=0)
    nb = ttk.Notebook(left)
    nb.pack(fill="both", expand=True)

    def tab(name):
        sf = ScrollFrame(nb)
        nb.add(sf, text=name)
        return sf.inner

    # --- Onglet Image
    t = tab("Image")
    title(t, "Préparation")
    slider(t, "Luminosité", "brightness", -100, 100, 0, 1, "{:+.0f}")
    slider(t, "Contraste", "contrast", 0.3, 3.0, 1.0, 0.05, "{:.2f}")
    slider(t, "Flou (lisse le bruit)", "blur", 0, 9, 3, 1, "{:.0f}")
    slider(t, "Précision de calcul", "max_px", 300, 1600, 800, 50, "{:.0f}", " px",
           hint="Plus haut = plus fin mais plus lent.")
    check(t, "Inverser clair / foncé", "invert", False)
    check(t, "Miroir horizontal", "mirror", False)
    V["rot"] = tk.IntVar(value=0)
    DEFAULTS["rot"] = 0
    rb = ttk.Frame(t, style="Panel.TFrame")
    rb.pack(fill="x", padx=14, pady=8)
    ttk.Button(rb, text="Rotation 90°", command=lambda: V["rot"].set((V["rot"].get() + 1) % 4)).pack(side="left")
    V["rot"].trace_add("write", lambda *_: changed())

    # --- Onglet Tracé
    t = tab("Tracé")
    title(t, "Contours")
    check(t, "Tracer les contours", "do_contour", True)
    combo(t, "Méthode", "c_mode", ["Seuil", "Canny"], "Seuil")
    slider(t, "Seuil de noir (0 = auto)", "thr", 0, 254, 0, 1, "{:.0f}")
    slider(t, "Canny bas", "canny_lo", 0, 255, 60, 1, "{:.0f}", hint="Méthode Canny : photos, détails fins.")
    slider(t, "Canny haut", "canny_hi", 0, 255, 150, 1, "{:.0f}")
    slider(t, "Simplification des lignes", "eps", 0.0, 1.0, 0.2, 0.05, "{:.2f}", " mm")
    slider(t, "Longueur minimale", "min_len", 0.0, 10.0, 1.0, 0.1, "{:.1f}", " mm",
           hint="Supprime les petits parasites.")
    title(t, "Ombrage (hachures)")
    check(t, "Ajouter des hachures", "do_hatch", False)
    slider(t, "Niveaux de gris (croisements)", "h_levels", 1, 4, 2, 1, "{:.0f}",
           hint="Chaque niveau ajoute une couche de hachures plus sombre, à un autre angle.")
    slider(t, "Seuil des ombres", "h_thr", 0, 230, 90, 1, "{:.0f}",
           hint="Plus bas = ombre dans les zones plus claires.")
    slider(t, "Espacement des traits", "h_space", 0.3, 6.0, 1.2, 0.1, "{:.1f}", " mm")
    slider(t, "Angle des hachures", "h_angle", 0, 179, 45, 1, "{:.0f}", "°")
    check(t, "Relier les hachures (moins de levées de stylo)", "h_join", True)

    # --- Onglet Feuille
    t = tab("Feuille")
    title(t, "Papier")
    combo(t, "Format", "paper", ["A6", "A5", "Perso"], "A5")
    spin(t, "Largeur (mm)", "pw", 20, AREA_X, 210, 1)
    spin(t, "Hauteur (mm)", "ph", 20, AREA_Y, 148, 1)
    ttk.Label(t, text=f"Zone machine : {AREA_X:.0f} x {AREA_Y:.0f} mm", style="Dim.TLabel").pack(anchor="w", padx=14)
    title(t, "Mise en page")
    slider(t, "Marge", "margin", 0, 40, 10, 1, "{:.0f}", " mm")
    slider(t, "Échelle du dessin", "scale_pct", 10, 100, 100, 1, "{:.0f}", " %")
    slider(t, "Décalage horizontal", "off_x", -60, 60, 0, 0.5, "{:+.1f}", " mm")
    slider(t, "Décalage vertical", "off_y", -60, 60, 0, 0.5, "{:+.1f}", " mm")
    title(t, "Aperçu")
    slider(t, "Épaisseur du stylo", "pen_w", 0.1, 2.0, 0.4, 0.05, "{:.2f}", " mm")
    check(t, "Afficher les déplacements à vide", "show_travel", False)

    # --- Onglet Machine
    t = tab("Machine")
    title(t, "Outil")
    combo(t, "Outil", "tool", ["Stylo", "Gravure", "Laser"], "Stylo")
    slider(t, "Vitesse de tracé", "feed", 100, 2000, 800, 50, "{:.0f}", " mm/min")
    slider(t, "Vitesse de plongée Z", "plunge", 50, 600, 200, 10, "{:.0f}", " mm/min")
    check(t, "Pause (M0) au coin de départ", "pause", False)
    title(t, "Stylo (axe Z)")
    slider(t, "Stylo levé (Z)", "pen_up", 0.5, 20, 3.0, 0.5, "{:.1f}", " mm")
    slider(t, "Stylo baissé (Z)", "pen_down", -5, 2, 0.0, 0.1, "{:+.1f}", " mm",
           hint="0 = au contact. -1 = ressort enfoncé de 1 mm (porte-stylo à ressort).")
    title(t, "Gravure")
    slider(t, "Z de sécurité", "safe_z", 0.5, 20, 2.0, 0.5, "{:.1f}", " mm")
    slider(t, "Profondeur", "depth", -3.0, -0.05, -0.2, 0.05, "{:.2f}", " mm")
    slider(t, "Vitesse broche", "rpm", 1000, 10000, 8000, 500, "{:.0f}", " tr/min")
    title(t, "Laser")
    slider(t, "Puissance (S)", "power", 0, 1000, 800, 10, "{:.0f}")

    # --- zone d'aperçu
    right = ttk.PanedWindow(body, orient="horizontal")
    body.add(right, weight=1)

    def make_view(name, weight=1):
        f = ttk.Frame(right, style="Bar.TFrame")
        ttk.Label(f, text=name, style="Bar.TLabel", font=FONT_B).pack(anchor="w", padx=6, pady=(0, 4))
        c = tk.Canvas(f, bg=BG, highlightthickness=0, bd=0)
        c.pack(fill="both", expand=True)
        right.add(f, weight=weight)
        return c

    cv_src = make_view("IMAGE TRAITÉE")
    cv_out = make_view("APERÇU SUR LA FEUILLE", 2)

    status = ttk.Label(root, text="Importez une image pour commencer.", style="Bar.TLabel")
    status.pack(fill="x", padx=14, pady=(2, 10))

    # ---------- paramètres -----------------------------------------------------
    def get_params():
        p = {}
        for k, var in V.items():
            try:
                p[k] = var.get()
            except tk.TclError:
                p[k] = DEFAULTS.get(k, 0)
        p["rot"] = int(p["rot"])
        for k in ("h_levels", "blur"):
            p[k] = int(round(p[k]))
        return p

    # ---------- calcul en arrière-plan ------------------------------------------
    results_q = queue.Queue()
    cond = threading.Condition()
    pending = {"req": None}

    def worker():
        while True:
            with cond:
                while pending["req"] is None:
                    cond.wait()
                req, pending["req"] = pending["req"], None
            gen, gray, p = req
            try:
                res = compute(gray, p)
                results_q.put((gen, "ok", res, p))
            except Exception:
                results_q.put((gen, "err", traceback.format_exc(), p))

    threading.Thread(target=worker, daemon=True).start()

    def changed():
        if state["timer"]:
            root.after_cancel(state["timer"])
        state["timer"] = root.after(140, launch)

    def launch():
        state["timer"] = None
        if state["gray"] is None:
            render_out()
            return
        state["gen"] += 1
        state["busy"] = True
        status.config(text="Calcul en cours…")
        with cond:
            pending["req"] = (state["gen"], state["gray"], get_params())
            cond.notify()

    def poll():
        try:
            while True:
                gen, kind, data, p = results_q.get_nowait()
                if gen != state["gen"]:
                    continue
                state["busy"] = False
                if kind == "ok":
                    state["result"] = data
                    state["params"] = p
                    stop_sim()
                    render_src()
                    render_out()
                    update_status(data, p)
                else:
                    status.config(text="Erreur de calcul (voir le terminal).")
                    print(data, file=sys.stderr)
        except queue.Empty:
            pass
        root.after(40, poll)

    def update_status(res, p):
        s, lay = res["stats"], res["lay"]
        if not res["paths"]:
            status.config(text="Aucun tracé : ajustez le seuil, le contraste ou activez « Inverser ».")
            btn_export.config(state="disabled")
            btn_sim.config(state="disabled")
            return
        ok = lay["err"] is None
        if p["tool"] == "Stylo" and p["pen_up"] <= p["pen_down"]:
            ok, msg = False, "Stylo levé doit être au-dessus du stylo baissé"
        else:
            msg = lay["err"]
        txt = (f"{s['strokes']} tracés  |  dessin {lay['w_mm']:.0f} x {lay['h_mm']:.0f} mm sur feuille "
               f"{lay['pw']:.0f} x {lay['ph']:.0f} mm  |  {s['draw'] / 1000:.2f} m tracés  |  "
               f"durée ≈ {fmt_minutes(s['minutes'])}")
        if not ok:
            txt = "⚠ " + msg + "   —   " + txt
        status.config(text=txt)
        btn_export.config(state="normal" if ok else "disabled")
        btn_sim.config(state="normal")

    # ---------- rendu ---------------------------------------------------------------
    def put(canvas, arr, key):
        photo = ImageTk.PhotoImage(Image.fromarray(arr))
        state["photos"][key] = photo
        canvas.delete("all")
        canvas.create_image(canvas.winfo_width() // 2, canvas.winfo_height() // 2, image=photo)

    def render_src():
        W, H = cv_src.winfo_width(), cv_src.winfo_height()
        cv_src.delete("all")
        if state["gray"] is None:
            empty_state()
            return
        g = state["result"]["g"] if state["result"] else state["gray"]
        rgb = cv2.cvtColor(fit_image(g, W, H), cv2.COLOR_GRAY2RGB)
        put(cv_src, rgb, "src")

    def empty_state():
        W, H = cv_src.winfo_width(), cv_src.winfo_height()
        cv_src.delete("all")
        cv_src.create_rectangle(24, 24, W - 24, H - 24, outline="#4a4d57", dash=(6, 6), width=2)
        cv_src.create_text(W // 2, H // 2 - 14, text="Cliquez ici pour importer une image",
                           fill=FG, font=(FONT[0], 16, "bold"))
        sub = "ou glissez-la dans la fenêtre" if dnd else "PNG, JPG, BMP, TIFF, WEBP"
        cv_src.create_text(W // 2, H // 2 + 16, text=sub, fill=FG_DIM, font=FONT)

    def current_paper():
        res, p = state["result"], get_params()
        if res:
            return res["lay"]["pw"], res["lay"]["ph"]
        return paper_dims(p)

    def render_out():
        W, H = cv_out.winfo_width(), cv_out.winfo_height()
        p = get_params()
        pw, ph = paper_dims(p)
        img, s, offx, offy = paper_canvas(W, H, pw, ph)
        res = state["result"]
        if res and state["gray"] is not None:
            draw_paths(img, res["paths"], s, offx, offy, p["pen_w"], p["show_travel"])
        put(cv_out, img, "out")

    # ---------- simulation ------------------------------------------------------------
    def stop_sim():
        if state["sim_after"]:
            root.after_cancel(state["sim_after"])
            state["sim_after"] = None
        state["sim"] = None
        btn_sim.config(text="Simuler le tracé")

    def start_sim():
        if state["sim"] is not None:
            stop_sim()
            render_out()
            return
        res = state["result"]
        if not res or not res["paths"]:
            return
        p = get_params()
        W, H = cv_out.winfo_width(), cv_out.winfo_height()
        pw, ph = paper_dims(p)
        img, s, offx, offy = paper_canvas(W, H, pw, ph)
        A, B, C, pos = [], [], [], np.zeros(2)
        for q in res["paths"]:
            A.append(pos)
            B.append(q[0])
            C.append(False)
            for a, b in zip(q[:-1], q[1:]):
                A.append(a)
                B.append(b)
                C.append(True)
            pos = q[-1]
        A.append(pos)
        B.append(np.zeros(2))
        C.append(False)
        off = np.array([offx, offy])
        A = np.round(np.array(A) * s + off).astype(int).tolist()
        B = np.round(np.array(B) * s + off).astype(int).tolist()
        state["sim"] = dict(img=img, A=A, B=B, C=C, i=0, thick=max(1, int(round(p["pen_w"] * s))),
                            travel=p["show_travel"])
        btn_sim.config(text="Arrêter la simulation")
        sim_tick()

    def sim_tick():
        S = state["sim"]
        if S is None:
            return
        K = max(1, int(V["sim_speed"].get()) * 6)
        i, M = S["i"], len(S["C"])
        j = min(i + K, M)
        img = S["img"]
        for k in range(i, j):
            if S["C"][k]:
                cv2.line(img, tuple(S["A"][k]), tuple(S["B"][k]), (25, 25, 40), S["thick"], cv2.LINE_AA)
            elif S["travel"]:
                cv2.line(img, tuple(S["A"][k]), tuple(S["B"][k]), (235, 110, 110), 1, cv2.LINE_AA)
        S["i"] = j
        show = img.copy()
        head = tuple(S["B"][j - 1]) if j > 0 else (0, 0)
        cv2.circle(show, head, 6, (255, 90, 40), 2, cv2.LINE_AA)
        put(cv_out, show, "out")
        if j < M:
            state["sim_after"] = root.after(25, sim_tick)
        else:
            state["sim_after"] = None
            state["sim"] = None
            btn_sim.config(text="Simuler le tracé")
            status.config(text="Simulation terminée.")

    # ---------- actions -----------------------------------------------------------------
    def load_file(path):
        try:
            gray = load_gray(path)
        except Exception as e:
            messagebox.showerror("Import impossible", f"{os.path.basename(path)}\n\n{e}")
            return
        stop_sim()
        state["gray"] = gray
        state["name"] = os.path.basename(path)
        state["result"] = None
        file_label.config(text=f"{state['name']}  ({gray.shape[1]}x{gray.shape[0]} px)")
        render_src()
        launch()

    def do_import(_=None):
        path = filedialog.askopenfilename(
            title="Choisir une image",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp"), ("Tous les fichiers", "*.*")])
        if path:
            load_file(path)

    def do_export():
        res = state["result"]
        if not res or not res["paths"]:
            return
        p = get_params()
        base = os.path.splitext(state["name"] or "dessin")[0]
        path = filedialog.asksaveasfilename(
            title="Enregistrer le G-code", defaultextension=".nc", initialfile=base + ".nc",
            filetypes=[("G-code GRBL", "*.nc"), ("G-code", "*.gcode"), ("Tous les fichiers", "*.*")])
        if not path:
            return
        text = build_gcode(res["paths"], res["lay"], p, state["name"] or "image")
        with open(path, "w") as f:
            f.write(text)
        messagebox.showinfo(
            "G-code exporté",
            f"{os.path.basename(path)} — {text.count(chr(10))} lignes.\n\n"
            "Avant de lancer :\n"
            "1. Amenez l'outil au coin HAUT-GAUCHE de la feuille, pointe au contact du papier.\n"
            "2. Mettez X, Y et Z à zéro dans votre logiciel (UGS, Candle…).\n"
            "3. Faites un premier essai sans stylo.")

    def do_reset():
        for k, v in DEFAULTS.items():
            V[k].set(v)
        changed()

    btn_import.config(command=do_import)
    btn_export.config(command=do_export)
    btn_sim.config(command=start_sim)
    btn_reset.config(command=do_reset)
    cv_src.bind("<Button-1>", lambda e: do_import() if state["gray"] is None else None)
    root.bind("<Command-o>", do_import)
    root.bind("<Control-o>", do_import)

    # préréglage de la feuille (A6 / A5) <-> largeur / hauteur
    lock = {"on": False}

    def paper_changed(*_):
        name = V["paper"].get()
        if name in PAPERS:
            lock["on"] = True
            V["pw"].set(PAPERS[name][0])
            V["ph"].set(PAPERS[name][1])
            lock["on"] = False

    def size_changed(*_):
        if lock["on"]:
            return
        try:
            cur = (float(V["pw"].get()), float(V["ph"].get()))
        except (tk.TclError, ValueError):
            return
        name = V["paper"].get()
        if name in PAPERS and cur != PAPERS[name]:
            V["paper"].set("Perso")

    V["paper"].trace_add("write", paper_changed)
    V["pw"].trace_add("write", size_changed)
    V["ph"].trace_add("write", size_changed)

    if dnd:
        def on_drop(event):
            raw = event.data.strip()
            path = raw[1:raw.index("}")] if raw.startswith("{") else raw.split(" /")[0] if " /" in raw else raw
            if os.path.isfile(path):
                load_file(path)
        for w in (cv_src, cv_out):
            w.drop_target_register(DND_FILES)
            w.dnd_bind("<<Drop>>", on_drop)

    def on_resize(_=None):
        if state["resize_timer"]:
            root.after_cancel(state["resize_timer"])

        def redo():
            state["resize_timer"] = None
            if state["sim"] is not None:
                stop_sim()
            render_src()
            render_out()
        state["resize_timer"] = root.after(80, redo)

    cv_src.bind("<Configure>", on_resize)
    cv_out.bind("<Configure>", on_resize)

    root.after(40, poll)
    root.after(200, lambda: (render_src(), render_out()))
    if initial_file and os.path.isfile(initial_file):
        root.after(300, lambda: load_file(initial_file))

    # expose pour les tests automatisés
    root._studio = dict(state=state, V=V, load_file=load_file, get_params=get_params,
                        cv_src=cv_src, cv_out=cv_out, status=status, btn_export=btn_export,
                        btn_sim=btn_sim, start_sim=start_sim, DEFAULTS=DEFAULTS)
    root.mainloop()


if __name__ == "__main__":
    run_gui(sys.argv[1] if len(sys.argv) > 1 else None)
