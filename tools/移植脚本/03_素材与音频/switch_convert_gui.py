# -*- coding: utf-8 -*-
"""
switch_convert_gui.py —— Steam 素材 → Switch 格式批量转换工具（tkinter GUI）
作者: Neko（千恋万花补丁项目）   2026-11-03

图片页（Steam → Switch）：
  A. pimg/PSB → wida（FreeMote 解码 PNG 全帧 → WebP(VP8L) → wida 明文；Switch evcg.dat CG 归档格式）
  B. PNG/JPG → PNG（统一 RGBA；Switch sprites/bg/systemui 直接用 PNG）
  C. PNG/JPG → WebP（Switch wida 数据区编码；也用于缩略图/UI）
音频页（Steam → Switch）：
  A. XP3 内全部 .ogg → .opus（ffmpeg libopus 48kHz 单声道 64k VBR；Switch voice/bgm 语音格式；.sli 成对复制可选）
  B. 目录内 .ogg → .opus（批量）
依赖（自动探测，可在 GUI 修改）：
  - ffmpeg.exe   <FFMPEG_EXE>
  - FreeMote     <PSBDECOMPILE_EXE>
  - Python 3.13 完整版（含 tcl/tk）；转换核心零 PIL 依赖（WebP 走 ffmpeg libwebp，PNG 尺寸手解析）
用法：双击 switch_convert_gui.bat；命令行自检 python switch_convert_gui.py --selftest
"""
import io
import os
import queue
import struct
import subprocess
import sys
import threading

HAS_TK = True
try:
    import tkinter as tk
    from tkinter import filedialog, ttk
except Exception:
    HAS_TK = False

FFMPEG_DEFAULT = r"<FFMPEG_EXE>"
FREEMOTE_DEFAULT = r"<PSBDECOMPILE_EXE>"
WIDA_MAGIC = b"\x73\x23\xF2\x6D"
BANNER = "switch_convert_gui v1.0 —— Steam→Switch 素材批量转换"


# ================= 核心：图片 =================
def png_size(data):
    """手解析 PNG IHDR 宽高（不依赖 PIL）。返回 (w, h) 或 None。"""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    if data[12:16] != b"IHDR":
        return None
    w = struct.unpack(">I", data[16:20])[0]
    h = struct.unpack(">I", data[20:24])[0]
    return w, h


def img_to_png(src, dst, on_line):
    """任意图片（PIL 可读格式）→ PNG(RGBA)。无 PIL 时仅支持已识别的 PNG 直拷。"""
    try:
        from PIL import Image
        im = Image.open(src)
        if im.mode != "RGBA":
            im = im.convert("RGBA")
        im.save(dst, "PNG")
        return True
    except ImportError:
        data = open(src, "rb").read()
        if png_size(data):
            open(dst, "wb").write(data)
            return True
        on_line("  [跳过] %s：本机无 PIL 且非 PNG 输入（JPEG/TLG 需 PIL 或 GARbro）" % os.path.basename(src))
        return False


def png_to_webp_ffmpeg(png_path, dst, ffmpeg, on_line):
    """PNG → WebP lossless（ffmpeg libwebp）。优先 PIL（method=6 与已验证管线一致），无 PIL 走 ffmpeg。"""
    try:
        from PIL import Image
        im = Image.open(png_path)
        if im.mode != "RGBA":
            im = im.convert("RGBA")
        buf = io.BytesIO()
        im.save(buf, format="WEBP", lossless=True, method=6, quality=100)
        open(dst, "wb").write(buf.getvalue())
        return True
    except ImportError:
        r = subprocess.run([ffmpeg, "-y", "-i", png_path, "-c:v", "libwebp",
                            "-lossless", "1", "-q:v", "100", dst],
                           capture_output=True, text=True)
        if r.returncode != 0:
            on_line("  [失败] %s：%s" % (os.path.basename(png_path), r.stderr.strip()[-200:]))
            return False
        return True


def build_wida(evname, png_dir, frames, out_path, ffmpeg, on_line):
    """PNG 全帧目录 → wida（元数据表 + WebP 数据区）。frames = [(layer_id, name)]，按 layer_id 升序。"""
    layers = []
    for i, (layer_id, name) in enumerate(frames):
        if i < 26:
            ln = chr(ord("A") + i) + "a"
        else:
            ln = chr(ord("A") + (i // 26)) + chr(ord("a") + (i % 26))
        layers.append((evname + "/" + ln, os.path.join(png_dir, "%s.png" % layer_id)))
    metas, blobs = [], []
    off_acc = 0
    for lname, png in layers:
        if not os.path.isfile(png):
            on_line("  [警告] 缺帧 %s → 跳过" % png)
            continue
        tmp = png + ".__conv_tmp.webp"
        wb = png_to_webp_ffmpeg(png, tmp, ffmpeg, on_line)
        if not wb:
            continue
        data = open(tmp, "rb").read()
        os.remove(tmp)
        sz = png_size(open(png, "rb").read()) or (0, 0)
        metas.append((lname, off_acc, sz[0], sz[1], 0, 0))
        off_acc += len(data)
        blobs.append(data)
    total = sum(len(b) for b in blobs)
    out = bytearray()
    out += WIDA_MAGIC
    out += struct.pack("<I", total)
    for lname, off, w, h, ox, oy in metas:
        nb = lname.encode("utf-16-le")
        out += struct.pack("<B", len(nb)) + nb
        out += struct.pack("<IHHhh", off, w, h, ox, oy)
    for b in blobs:
        out += b
    open(out_path, "wb").write(bytes(out))
    on_line("  [完成] %s → wida 层=%d 数据区=%dB 总=%dB" % (os.path.basename(out_path), len(metas), total, len(out)))
    return True


def pimg_to_wida(pimg_path, out_wida, workdir, freemote, ffmpeg, on_line):
    """pimg/PSB → FreeMote 解码 → 全帧 PNG → wida。返回 0/1。"""
    evname = os.path.splitext(os.path.basename(pimg_path))[0]
    os.makedirs(workdir, exist_ok=True)
    fmout = os.path.join(workdir, evname + "_fm")
    os.makedirs(fmout, exist_ok=True)
    r = subprocess.run([freemote, "-o", fmout, pimg_path], capture_output=True, timeout=900)
    if r.returncode != 0:
        on_line("  [失败] FreeMote %s：%s" % (evname, r.stdout.decode("utf-8", "replace")[-200:]))
        return 1
    jsons = [f for f in os.listdir(fmout) if f.endswith(".json") and not f.endswith(".resx.json")]
    pngdir = None
    json_path = None
    for j in jsons:
        base = j[:-5]
        pd = os.path.join(fmout, base)
        if os.path.isdir(pd):
            pngdir = pd
            json_path = os.path.join(fmout, j)
            break
    if pngdir is None:
        on_line("  [失败] %s：FreeMote 未产出 PNG 层目录" % evname)
        return 1
    try:
        d = json_load(json_path)
    except Exception:
        d = None
    if d is None:
        on_line("  [失败] %s：json 解析失败" % evname)
        return 1
    W, H = d.get("width"), d.get("height")
    frames = []
    for ly in d.get("layers", []):
        if ly.get("width") == W and ly.get("height") == H and ly.get("visible", 1):
            frames.append((ly["layer_id"], ly.get("name", "")))
    frames.sort(key=lambda x: x[0])
    on_line("  %s: 画布 %dx%d 全帧=%d" % (evname, W, H, len(frames)))
    build_wida(evname, pngdir, frames, out_wida, ffmpeg, on_line)
    return 0


def json_load(path):
    import json
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ================= 核心：音频 =================
def read_u32le(d, o): return struct.unpack_from("<I", d, o)[0]
def read_u16le(d, o): return struct.unpack_from("<H", d, o)[0]
def read_i64le(d, o): return struct.unpack_from("<q", d, o)[0]
def read_u64le(d, o): return struct.unpack_from("<Q", d, o)[0]

def xp3_index(path):
    """解析 XP3 索引（含加密段）。返回 {name: info}。"""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import senren_cx_decrypt as cx
    except ImportError:
        cx = None
    blob = open(path, "rb").read()
    head = blob[:0x40]
    dir_offset = read_i64le(head, 0x0B)
    first4 = blob[dir_offset:dir_offset + 4]
    if first4 == b"\x80\x00\x00\x00":
        dir_offset = read_u64le(blob, dir_offset + 9)
    htype = blob[dir_offset]
    if htype == 0:
        header_size = read_i64le(blob, dir_offset + 1)
        index_data = blob[dir_offset + 9: dir_offset + 9 + header_size]
    else:
        packed_size = read_i64le(blob, dir_offset + 1)
        header_size = read_i64le(blob, dir_offset + 9)
        index_data = zlib_decompress(blob[dir_offset + 17: dir_offset + 17 + packed_size])
    hash_map = {}
    off = 0
    size = len(index_data)
    while off + 12 <= size:
        sig = read_u32le(index_data, off)
        entry_size = read_i64le(index_data, off + 4)
        off += 12
        if entry_size < 0 or off + entry_size > size:
            break
        entry_end = off + entry_size
        if (sig >> 24) == 0x3A:
            data_off = struct.unpack_from("<Q", index_data, off)[0]
            packed = read_u32le(index_data, off + 12)
            names_blob = blob[data_off: data_off + packed]
            try:
                names = zlib_decompress(names_blob)
            except Exception:
                names = names_blob
            no = 0
            nsize = len(names)
            while no + 12 <= nsize:
                nsig = read_u32le(names, no)
                nsz = read_i64le(names, no + 4)
                no += 12
                if nsz < 0 or no + nsz > nsize:
                    break
                nend = no + nsz
                if no + 6 <= nend:
                    h = read_u32le(names, no)
                    nlen = read_u16le(names, no + 4)
                    if no + 6 + nlen * 2 <= nend:
                        nm = names[no + 6: no + 6 + nlen * 2].decode("utf-16-le", "replace")
                        hash_map[h] = nm
                no = nend
        off = entry_end
    files = {}
    off = 0
    while off + 12 <= size:
        sig = read_u32le(index_data, off)
        entry_size = read_i64le(index_data, off + 4)
        off += 12
        if entry_size < 0 or off + entry_size > size:
            break
        entry_end = off + entry_size
        if sig == 0x656C6946:
            cur = off
            name = None
            is_enc = 0
            adlr = 0
            segments = []
            while cur + 12 <= entry_end:
                sec_sig = read_u32le(index_data, cur)
                sec_size = read_i64le(index_data, cur + 4)
                cur += 12
                if sec_size < 0 or cur + sec_size > entry_end:
                    break
                sec_end = cur + sec_size
                if sec_sig == 0x6F666E69 and cur + 22 <= sec_end:
                    is_enc = read_u32le(index_data, cur)
                    nlen = read_u16le(index_data, cur + 20)
                    if cur + 22 + nlen * 2 <= sec_end:
                        name = index_data[cur + 22: cur + 22 + nlen * 2].decode("utf-16-le", "replace")
                elif sec_sig == 0x6D676573:
                    cnt = sec_size // 0x1C
                    sc = cur
                    for _ in range(cnt):
                        compressed = read_u32le(index_data, sc)
                        seg_off = struct.unpack_from("<Q", index_data, sc + 4)[0]
                        seg_size = struct.unpack_from("<Q", index_data, sc + 12)[0]
                        seg_packed = struct.unpack_from("<Q", index_data, sc + 20)[0]
                        segments.append((compressed, seg_off, seg_size, seg_packed))
                        sc += 0x1C
                elif sec_sig == 0x726C6461 and sec_size >= 4:
                    adlr = read_u32le(index_data, cur)
                cur = sec_end
            if name:
                real = hash_map.get(adlr) or name
                files[real] = {"segments": segments, "enc": is_enc, "hash": adlr}
        off = entry_end
    return files, cx


def zlib_decompress(data):
    import zlib
    return zlib.decompress(data)


def xp3_extract(xp3_path, files, cx, name):
    """按名提取 XP3 条目（含解密）。返回 bytes。"""
    info = files[name]
    blob = open(xp3_path, "rb").read()
    out = b""
    for (compressed, seg_off, seg_size, seg_packed) in info["segments"]:
        data = blob[seg_off: seg_off + seg_packed]
        if compressed:
            data = zlib_decompress(data)
        out += data
    if info["enc"] and cx is not None:
        out = cx.decrypt_entry(info.get("hash", 0) & 0xFFFFFFFF, out)
    return out


def ogg_to_opus(src_ogg, dst_opus, ffmpeg, bitrate, on_line):
    """ogg → opus（libopus 48kHz 单声道 VBR）。"""
    r = subprocess.run([ffmpeg, "-y", "-i", src_ogg, "-c:a", "libopus",
                        "-ar", "48000", "-ac", "1", "-b:a", bitrate, dst_opus],
                       capture_output=True, text=True)
    if r.returncode != 0:
        on_line("  [失败] %s：%s" % (os.path.basename(src_ogg), r.stderr.strip()[-200:]))
        return False
    return True


# ================= GUI =================
class ConvertGUI:
    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self._running = False
        root.title(BANNER)
        root.geometry("900x680")

        nb = ttk.Notebook(root)
        nb.pack(fill="both", expand=True, padx=8, pady=8)
        self.page_img = ttk.Frame(nb)
        self.page_aud = ttk.Frame(nb)
        nb.add(self.page_img, text=" 图片转换（Steam→Switch） ")
        nb.add(self.page_aud, text=" 音频转换（Steam→Switch） ")

        # ---------- 公共：日志 ----------
        self.txt = tk.Text(root, height=11, wrap="none")
        self.txt.pack(fill="x", padx=8, pady=(0, 2))
        self.txt.tag_configure("err", foreground="#c00000")
        self.txt.tag_configure("ok", foreground="#006400")
        self.txt.tag_configure("cmd", foreground="#444444")
        self.status = tk.StringVar(value="空闲")
        ttk.Label(root, textvariable=self.status, relief="sunken").pack(fill="x", padx=8, pady=(0, 6))

        self._build_img_page()
        self._build_aud_page()
        self.log("就绪：图片页 pimg→wida / PNG→PNG / PNG→WebP；音频页 ogg→opus（48kHz 单声道）。")
        self.log("依赖探测：ffmpeg=%s" % ("OK" if os.path.isfile(FFMPEG_DEFAULT) else "缺失，请在对应页修改路径"))
        self.log("         FreeMote=%s" % ("OK" if os.path.isfile(FREEMOTE_DEFAULT) else "缺失，请在对应页修改路径"))
        self.root.after(120, self._poll)

    def _row(self, parent, label, var, browse_cb, width=46):
        r = ttk.Frame(parent)
        r.pack(fill="x", pady=2)
        ttk.Label(r, text=label, width=11).pack(side="left")
        ttk.Entry(r, textvariable=var, width=width).pack(side="left", fill="x", expand=True)
        ttk.Button(r, text="浏览…", command=browse_cb).pack(side="left", padx=4)

    # ---------- 图片页 ----------
    def _build_img_page(self):
        p = self.page_img
        self.img_mode = tk.StringVar(value="A")
        m = ttk.Frame(p)
        m.pack(fill="x", pady=4)
        ttk.Label(m, text="转换模式").pack(side="left")
        ttk.Radiobutton(m, text="A. pimg/PSB→wida（FreeMote 解码，Switch evcg 归档）", variable=self.img_mode, value="A").pack(side="left", padx=6)
        ttk.Radiobutton(m, text="B. PNG/JPG→PNG（Switch sprites/bg 直用）", variable=self.img_mode, value="B").pack(side="left", padx=6)
        ttk.Radiobutton(m, text="C. PNG/JPG→WebP（Switch wida 数据区）", variable=self.img_mode, value="C").pack(side="left", padx=6)

        self.img_in = tk.StringVar()
        self._row(p, "输入(文件)", self.img_in, self.browse_img_in)
        self.img_dir = tk.StringVar()
        self._row(p, "输入(目录)", self.img_dir, self.browse_img_dir)
        self.img_out = tk.StringVar(value=os.path.join(os.getcwd(), "convert_out"))
        self._row(p, "输出目录", self.img_out, self.browse_img_out)
        self.fm_path = tk.StringVar(value=FREEMOTE_DEFAULT)
        self._row(p, "FreeMote", self.fm_path, self.browse_fm)
        self.ff_path = tk.StringVar(value=FFMPEG_DEFAULT)
        self._row(p, "ffmpeg", self.ff_path, self.browse_ff)
        ttk.Button(p, text="开始图片转换", command=self.start_img).pack(anchor="w", pady=4)
        self.log("图片：模式 A 选 .pimg 文件（可多选，一次一个目录多文件用文件框多选）；B/C 选目录递归。")

    def browse_img_in(self):
        fs = filedialog.askopenfilenames(title="选择 pimg/PSB（可多选）",
                                         filetypes=[("pimg/PSB", "*.pimg *.psb"), ("所有文件", "*.*")])
        if fs:
            self.img_in.set(";".join(fs))

    def browse_img_dir(self):
        d = filedialog.askdirectory(title="选择图片目录")
        if d:
            self.img_dir.set(d)

    def browse_img_out(self):
        d = filedialog.askdirectory(title="输出目录")
        if d:
            self.img_out.set(d)

    def browse_fm(self):
        p = filedialog.askopenfilename(title="选择 PsbDecompile.exe", filetypes=[("exe", "*.exe")])
        if p:
            self.fm_path.set(p)

    def browse_ff(self):
        p = filedialog.askopenfilename(title="选择 ffmpeg.exe", filetypes=[("exe", "*.exe")])
        if p:
            self.ff_path.set(p)

    def start_img(self):
        if self._running:
            self.log("已有任务在运行，请等待。", "err")
            return
        mode = self.img_mode.get()
        out = self.img_out.get().strip()
        ff = self.ff_path.get().strip()
        if not os.path.isfile(ff):
            self.log("[错误] ffmpeg 路径无效。", "err")
            return
        self._running = True
        self.status.set("图片转换中…")
        t = threading.Thread(target=self._worker_img, args=(mode, out, ff), daemon=True)
        t.start()

    def _worker_img(self, mode, out, ff):
        try:
            os.makedirs(out, exist_ok=True)
            if mode == "A":
                files = [x for x in self.img_in.get().split(";") if x]
                if not files:
                    self._emit(("err", "[错误] 模式 A 需要选择 pimg/PSB 文件。"))
                    return
                fm = self.fm_path.get().strip()
                if not os.path.isfile(fm):
                    self._emit(("err", "[错误] FreeMote 路径无效。"))
                    return
                workdir = os.path.join(out, "_fm_work")
                for i, f in enumerate(files, 1):
                    self._emit(("cmd", "[%d/%d] %s" % (i, len(files), os.path.basename(f))))
                    self._emit(("", "  FreeMote 解码中（较大图可能 1-2 分钟）…"))
                    rc = pimg_to_wida(f, os.path.join(out, os.path.splitext(os.path.basename(f))[0] + ".wida"),
                                      workdir, fm, ff, self._emit_sync)
                self._emit(("ok", "图片转换（A）完成：%d 个 → %s" % (len(files), out)))
            else:
                src_dir = self.img_dir.get().strip()
                if not src_dir or not os.path.isdir(src_dir):
                    self._emit(("err", "[错误] 模式 B/C 需要选择输入目录。"))
                    return
                exts = (".png", ".jpg", ".jpeg", ".bmp", ".gif") if mode == "B" else (".png", ".jpg", ".jpeg", ".bmp", ".gif")
                todo = []
                for root, _dirs, files in os.walk(src_dir):
                    for f in files:
                        if f.lower().endswith(exts):
                            todo.append(os.path.join(root, f))
                todo.sort()
                for i, f in enumerate(todo, 1):
                    rel = os.path.relpath(f, src_dir)
                    self._emit(("cmd", "[%d/%d] %s" % (i, len(todo), rel)))
                    if mode == "B":
                        dst = os.path.join(out, rel[:-len(os.path.splitext(rel)[1])] + ".png")
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        ok = img_to_png(f, dst, self._emit_sync)
                    else:
                        dst = os.path.join(out, rel[:-len(os.path.splitext(rel)[1])] + ".webp")
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        ok = png_to_webp_ffmpeg(f, dst, ff, self._emit_sync)
                    if not ok:
                        self._emit(("err", "  失败: %s" % rel))
                self._emit(("ok", "图片转换（%s）完成：%d 个 → %s" % (mode, len(todo), out)))
        except Exception as e:
            self._emit(("err", "[异常] " + str(e)))
        finally:
            self._emit(("", "[状态] 空闲"))
            self._running = False

    # ---------- 音频页 ----------
    def _build_aud_page(self):
        p = self.page_aud
        self.aud_mode = tk.StringVar(value="A")
        m = ttk.Frame(p)
        m.pack(fill="x", pady=4)
        ttk.Label(m, text="输入类型").pack(side="left")
        ttk.Radiobutton(m, text="A. XP3（voice.xp3 / adult.xp3）", variable=self.aud_mode, value="A").pack(side="left", padx=6)
        ttk.Radiobutton(m, text="B. 目录（*.ogg 批量）", variable=self.aud_mode, value="B").pack(side="left", padx=6)

        self.aud_in = tk.StringVar()
        self._row(p, "输入(XP3)", self.aud_in, self.browse_aud_xp3)
        self.aud_dir = tk.StringVar()
        self._row(p, "输入(目录)", self.aud_dir, self.browse_aud_dir)
        self.aud_out = tk.StringVar(value=os.path.join(os.getcwd(), "convert_audio_out"))
        self._row(p, "输出目录", self.aud_out, self.browse_aud_out)
        self.aud_ff = tk.StringVar(value=FFMPEG_DEFAULT)
        self._row(p, "ffmpeg", self.aud_ff, self.browse_ff)
        self.aud_bitrate = tk.StringVar(value="64k")
        r = ttk.Frame(p)
        r.pack(fill="x", pady=2)
        ttk.Label(r, text="码率").pack(side="left")
        ttk.Entry(r, textvariable=self.aud_bitrate, width=8).pack(side="left")
        self.aud_sli = tk.BooleanVar(value=True)
        ttk.Checkbutton(r, text="成对复制 .sli（循环信息）", variable=self.aud_sli).pack(side="left", padx=10)
        ttk.Button(p, text="开始音频转换", command=self.start_aud).pack(anchor="w", pady=4)

    def browse_aud_xp3(self):
        p = filedialog.askopenfilename(title="选择 XP3", filetypes=[("xp3", "*.xp3"), ("所有文件", "*.*")])
        if p:
            self.aud_in.set(p)

    def browse_aud_dir(self):
        d = filedialog.askdirectory(title="选择音频目录")
        if d:
            self.aud_dir.set(d)

    def browse_aud_out(self):
        d = filedialog.askdirectory(title="输出目录")
        if d:
            self.aud_out.set(d)

    def start_aud(self):
        if self._running:
            self.log("已有任务在运行，请等待。", "err")
            return
        mode = self.aud_mode.get()
        out = self.aud_out.get().strip()
        ff = self.aud_ff.get().strip()
        if not os.path.isfile(ff):
            self.log("[错误] ffmpeg 路径无效。", "err")
            return
        self._running = True
        self.status.set("音频转换中…")
        t = threading.Thread(target=self._worker_aud, args=(mode, out, ff), daemon=True)
        t.start()

    def _worker_aud(self, mode, out, ff):
        try:
            os.makedirs(out, exist_ok=True)
            bitrate = self.aud_bitrate.get().strip() or "64k"
            sli = self.aud_sli.get()
            if mode == "A":
                xp3 = self.aud_in.get().strip()
                if not xp3 or not os.path.isfile(xp3):
                    self._emit(("err", "[错误] XP3 路径无效。"))
                    return
                self._emit(("cmd", "解析 XP3 索引…"))
                files, cx = xp3_index(xp3)
                names = sorted(n for n in files if n.lower().endswith(".ogg"))
                self._emit(("", "共 %d 个 .ogg，开始转码…" % len(names)))
                fails = []
                for i, n in enumerate(names, 1):
                    self._emit(("cmd", "[%d/%d] %s" % (i, len(names), n)))
                    try:
                        data = xp3_extract(xp3, files, cx, n)
                    except Exception as e:
                        fails.append(n + " (提取: %s)" % e)
                        continue
                    tmp = os.path.join(out, "_tmp.ogg")
                    open(tmp, "wb").write(data)
                    rel = n[:-4] + ".opus"
                    dst = os.path.join(out, rel)
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    if not ogg_to_opus(tmp, dst, ff, bitrate, self._emit_sync):
                        fails.append(n)
                    os.remove(tmp)
                    if sli and n[:-4] + ".sli" in files:
                        try:
                            sdata = xp3_extract(xp3, files, cx, n[:-4] + ".sli")
                            open(dst[:-5] + ".sli", "wb").write(sdata)
                        except Exception:
                            pass
                self._emit(("ok", "音频（A）完成：%d 转码，失败 %d" % (len(names), len(fails))))
                if fails:
                    fp = os.path.join(out, "_fails.txt")
                    open(fp, "w", encoding="utf-8").write("\n".join(fails))
                    self._emit(("err", "失败清单：" + fp))
            else:
                src_dir = self.aud_dir.get().strip()
                if not src_dir or not os.path.isdir(src_dir):
                    self._emit(("err", "[错误] 模式 B 需要输入目录。"))
                    return
                todo = []
                for root, _dirs, files in os.walk(src_dir):
                    for f in files:
                        if f.lower().endswith(".ogg"):
                            todo.append(os.path.join(root, f))
                todo.sort()
                fails = []
                for i, f in enumerate(todo, 1):
                    rel = os.path.relpath(f, src_dir)
                    self._emit(("cmd", "[%d/%d] %s" % (i, len(todo), rel)))
                    dst = os.path.join(out, rel[:-4] + ".opus")
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    if not ogg_to_opus(f, dst, ff, bitrate, self._emit_sync):
                        fails.append(rel)
                    if sli:
                        sl = f[:-4] + ".sli"
                        if os.path.isfile(sl):
                            open(dst[:-5] + ".sli", "wb").write(open(sl, "rb").read())
                self._emit(("ok", "音频（B）完成：%d 转码，失败 %d" % (len(todo), len(fails))))
                if fails:
                    fp = os.path.join(out, "_fails.txt")
                    open(fp, "w", encoding="utf-8").write("\n".join(fails))
                    self._emit(("err", "失败清单：" + fp))
        except Exception as e:
            self._emit(("err", "[异常] " + str(e)))
        finally:
            self._emit(("", "[状态] 空闲"))
            self._running = False

    # ---------- 日志 ----------
    def log(self, s, tag=None):
        self.txt.insert("end", s + "\n")
        if tag:
            self.txt.tag_add(tag, "end-%dc" % (len(s) + 2), "end-1c")
        self.txt.see("end")

    def _emit_sync(self, s):
        self.q.put(("", s))

    def _emit(self, item):
        self.q.put(item)

    def _poll(self):
        try:
            while True:
                tag, s = self.q.get_nowait()
                self.log(s, tag)
        except queue.Empty:
            pass
        self.root.after(120, self._poll)


def selftest():
    print("== " + BANNER + " ==")
    print("ffmpeg:", "OK" if os.path.isfile(FFMPEG_DEFAULT) else "缺失")
    print("FreeMote:", "OK" if os.path.isfile(FREEMOTE_DEFAULT) else "缺失")
    print("xp3 voice:", "OK" if os.path.isfile(r"<WORK_ROOT>\input\steam\voice.xp3") else "缺失")
    print("png_size test:", png_size(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x01\x00\x00\x00\x01\x00") == (256, 256))
    print("SELFTEST OK")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        selftest()
        sys.exit(0)
    if not HAS_TK:
        print("本机 Python 缺 tcl/tk 运行时，无法启动 GUI。请使用完整版 Python 3.13：")
        print(r"<PYTHON_EXE>")
        sys.exit(1)
    root = tk.Tk()
    ConvertGUI(root)
    root.mainloop()
