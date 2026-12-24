#!/usr/bin/env python3
"""
Universal Smart 3D Auto-Cleaner for Serpent Wild: Apex (v6)
Automatically prepares ALL snake archetypes with ZERO black side border lines & crisp heads:
  1. tube       — Solid continuous 3D cylinders (e.g. Mafia Don black tuxedo)
                  AND ornate/garland/finned tubes (e.g. Royal Utsav flowers & tassels on black BG)
                  -> Restores pure-black interior ONLY inside the true solid inner core (p82/p18),
                     NEVER fills transparent side gaps around protruding flowers/tassels/spikes!
  2. stem_bead  — 3D objects connected by a central stick/skewer/rope/cord (e.g. Toasted Smore)
  3. bead       — Shaped/round 3D linked beads (e.g. Donuts, Boba, Scoops, Pumpkins, Gems)
"""

import json
import math
import os
from collections import deque
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

_RES = getattr(Image, "Resampling", Image)
LANCZOS = _RES.LANCZOS
BICUBIC = _RES.BICUBIC

RAW_ROOT = "raw_skins"
OUT_ROOT = "skins"
IMAGE_EXTS = (".png", ".webp", ".jpg", ".jpeg")


def find_raw_parts(folder):
    files = sorted(
        f for f in os.listdir(folder)
        if os.path.isfile(os.path.join(folder, f))
        and f.lower().endswith(IMAGE_EXTS)
        and "preview" not in f.lower()
    )

    def pick(aliases):
        for f in files:
            stem = os.path.splitext(f)[0].lower()
            if stem in aliases:
                return os.path.join(folder, f)
        for f in files:
            stem = os.path.splitext(f)[0].lower()
            if any(a in stem for a in aliases):
                return os.path.join(folder, f)
        return None

    head = pick(("head", "real_head"))
    tail = pick(("tail", "real_tail"))
    blks = [
        pick(("blk_0", "blk0", "body_0", "body0", "block_0")),
        pick(("blk_1", "blk1", "body_1", "body1", "block_1")),
        pick(("blk_2", "blk2", "body_2", "body2", "block_2")),
        pick(("blk_3", "blk3", "body_3", "body3", "block_3")),
    ]
    body_single = pick(("body", "blk_0", "blk0", "body_0", "body0", "strip"))
    return head, tail, blks, body_single


def _remove_isolated_corner_watermarks(img):
    """Safely removes small isolated grey Gemini star watermarks in outer 16% corners only."""
    w, h = img.size
    px = img.load()
    cx_cut = max(8, int(w * 0.16))
    cy_cut = max(8, int(h * 0.16))
    max_blob = max(140, int(w * h * 0.02))

    for x0, y0, x1, y1 in ((w - cx_cut, h - cy_cut, w, h), (0, 0, cx_cut, cy_cut)):
        seen = set()
        for sy in range(y0, y1):
            for sx in range(x0, x1):
                if (sx, sy) in seen:
                    continue
                r, g, b, a = px[sx, sy]
                if a <= 20:
                    continue
                if (max(r, g, b) - min(r, g, b)) > 26 or ((r + g + b) // 3) > 205:
                    continue
                q = deque([(sx, sy)])
                seen.add((sx, sy))
                comp = []
                touches_inner = False
                while q:
                    cx, cy = q.popleft()
                    comp.append((cx, cy))
                    if len(comp) > max_blob:
                        touches_inner = True
                        break
                    for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                        if not (0 <= nx < w and 0 <= ny < h) or (nx, ny) in seen:
                            continue
                        nr, ng, nb, na = px[nx, ny]
                        if na <= 20:
                            continue
                        if not (x0 <= nx < x1 and y0 <= ny < y1):
                            touches_inner = True
                            break
                        if (max(nr, ng, nb) - min(nr, ng, nb)) <= 26 and ((nr + ng + nb) // 3) <= 205:
                            seen.add((nx, ny))
                            q.append((nx, ny))
                    if touches_inner:
                        break
                if not touches_inner and comp:
                    for cx, cy in comp:
                        px[cx, cy] = (0, 0, 0, 0)


def _defringe_light_edges(img, min_lum):
    """Softens 1-2px neutral white/light-grey checkerboard fringe halos touching alpha==0."""
    w, h = img.size
    px = img.load()
    for _pass in range(2):
        to_fade = []
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                if a < 20:
                    continue
                sat = max(r, g, b) - min(r, g, b)
                lum = (r + g + b) // 3
                if sat > 22 or lum < min_lum:
                    continue
                adj_zero = False
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < w and 0 <= ny < h and px[nx, ny][3] < 20:
                        adj_zero = True
                        break
                if adj_zero:
                    if sat <= 12 and lum >= min_lum + 18:
                        to_fade.append((x, y, 0))
                    else:
                        to_fade.append((x, y, int(a * 0.30)))
        if not to_fade:
            break
        for x, y, na in to_fade:
            if na == 0:
                px[x, y] = (0, 0, 0, 0)
            else:
                r, g, b, _ = px[x, y]
                px[x, y] = (r, g, b, na)


def _defringe_dark_edges(img):
    """Softens 1-2px pure-black anti-aliasing fringe on colored art cropped from pure-black BG."""
    w, h = img.size
    px = img.load()
    for _pass in range(2):
        to_fade = []
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                if a < 20:
                    continue
                mx = max(r, g, b)
                if mx > 24:
                    continue
                adj_zero = False
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < w and 0 <= ny < h and px[nx, ny][3] < 20:
                        adj_zero = True
                        break
                if adj_zero:
                    if mx <= 12:
                        to_fade.append((x, y, 0))
                    else:
                        to_fade.append((x, y, int(a * 0.35)))
        if not to_fade:
            break
        for x, y, na in to_fade:
            if na == 0:
                px[x, y] = (0, 0, 0, 0)
            else:
                r, g, b, _ = px[x, y]
                px[x, y] = (r, g, b, na)


def strip_background_and_watermark(src_path, mode="part"):
    img = Image.open(src_path).convert("RGBA")
    orig = img.copy()
    orig_px = orig.load()
    w, h = img.size
    px = img.load()

    corners = [px[2, 2], px[w - 3, 2], px[2, h - 3], px[w - 3, h - 3]]
    already_alpha = sum(1 for c in corners if c[3] < 180) >= 2

    if already_alpha:
        _remove_isolated_corner_watermarks(img)
    else:
        border_lums = []
        for x in range(0, w, max(1, w // 96)):
            for y in (1, h - 2):
                r, g, b, _ = px[x, y]
                if max(r, g, b) - min(r, g, b) <= 24:
                    border_lums.append((r + g + b) // 3)
        for y in range(0, h, max(1, h // 96)):
            for x in (1, w - 2):
                r, g, b, _ = px[x, y]
                if max(r, g, b) - min(r, g, b) <= 24:
                    border_lums.append((r + g + b) // 3)

        if border_lums:
            border_lums.sort()
            lo_l = border_lums[int(len(border_lums) * 0.04)]
            hi_l = border_lums[int(len(border_lums) * 0.96)]
        else:
            lo_l, hi_l = 0, 4

        is_checker = (hi_l - lo_l) >= 14 and lo_l >= 90
        is_white = (not is_checker) and lo_l >= 216
        is_pure_black = (not is_checker) and (not is_white) and hi_l <= 10

        def is_bg(r, g, b):
            mx = max(r, g, b)
            mn = min(r, g, b)
            sat = mx - mn
            lum = (r + g + b) // 3
            if is_white:
                return sat <= 24 and lum >= 220
            if is_checker:
                return sat <= 22 and (lo_l - 22) <= lum <= (hi_l + 18)
            if is_pure_black:
                return mx <= 13 and sat <= 9
            return sat <= 16 and (lo_l - 10) <= lum <= (hi_l + 12)

        vis = bytearray(w * h)
        q = deque()
        for x in range(w):
            for y in (0, h - 1):
                if px[x, y][3] == 0 or is_bg(*px[x, y][:3]):
                    idx = y * w + x
                    if not vis[idx]:
                        vis[idx] = 1
                        q.append((x, y))
        for y in range(h):
            for x in (0, w - 1):
                if px[x, y][3] == 0 or is_bg(*px[x, y][:3]):
                    idx = y * w + x
                    if not vis[idx]:
                        vis[idx] = 1
                        q.append((x, y))

        while q:
            cx, cy = q.popleft()
            px[cx, cy] = (0, 0, 0, 0)
            for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                if 0 <= nx < w and 0 <= ny < h:
                    nidx = ny * w + nx
                    if not vis[nidx]:
                        r, g, b, a = px[nx, ny]
                        if a == 0 or is_bg(r, g, b):
                            vis[nidx] = 1
                            q.append((nx, ny))

        _remove_isolated_corner_watermarks(img)

        if is_checker or is_white:
            _defringe_light_edges(img, max(176, lo_l - 20))

        # Smart interior core restoration ONLY for pure-black BG skins (e.g. Mafia Don black suit!)
        # CRITICAL v6 FIX: Uses INNER core walls (p82 left, p18 right) so protruding side ornaments
        # (like Royal Utsav's flowers/tassels) NEVER get boxed in with black border strips!
        if is_pure_black:
            row_l = [None] * h
            row_r = [None] * h
            widths = []
            first_y, last_y = h, -1
            for y in range(h):
                lx, rx = -1, -1
                for x in range(w):
                    if px[x, y][3] > 20:
                        lx = x
                        break
                if lx != -1:
                    for x in range(w - 1, lx - 1, -1):
                        if px[x, y][3] > 20:
                            rx = x
                            break
                    row_l[y] = lx
                    row_r[y] = rx
                    widths.append(rx - lx + 1)
                    if y < first_y:
                        first_y = y
                    if y > last_y:
                        last_y = y

            if widths and first_y <= last_y:
                sw = sorted(widths)
                p90 = sw[int(len(sw) * 0.90)]
                solid_frac = sum(1 for vw in widths if vw >= p90 * 0.72) / max(1, h)
                valid_ls = sorted(v for v in row_l if v is not None)
                valid_rs = sorted(v for v in row_r if v is not None)

                # Check if the body itself is genuinely dark-colored (e.g. Mafia Don) vs bright colored (Royal Utsav)
                inner_l = valid_ls[int(len(valid_ls) * 0.82)]
                inner_r = valid_rs[int(len(valid_rs) * 0.18)]

                if mode == "body" and solid_frac >= 0.72 and inner_r > inner_l + 16:
                    # Restore ONLY inside the strict inner cylinder walls (inner_l..inner_r)!
                    # Never fills empty background gaps between protruding outer flowers/tassels!
                    for y in range(first_y, last_y + 1):
                        for x in range(inner_l, inner_r + 1):
                            if px[x, y][3] < 255:
                                r, g, b, _ = orig_px[x, y]
                                px[x, y] = (max(r, 10), max(g, 10), max(b, 14), 255)
                else:
                    # Head, tail, or shaped dark-BG body: restore ONLY enclosed interior holes (not flood-filled!)
                    col_t = [None] * w
                    col_b = [None] * w
                    for x in range(w):
                        ty, by = -1, -1
                        for y in range(h):
                            if px[x, y][3] > 20:
                                ty = y
                                break
                        if ty != -1:
                            for y in range(h - 1, ty - 1, -1):
                                if px[x, y][3] > 20:
                                    by = y
                                    break
                            col_t[x] = ty
                            col_b[x] = by

                    for y in range(first_y, last_y + 1):
                        lx, rx = row_l[y], row_r[y]
                        if lx is None or rx is None:
                            continue
                        for x in range(lx, rx + 1):
                            if px[x, y][3] < 255:
                                ct, cb = col_t[x], col_b[x]
                                if not vis[y * w + x] and ct is not None and cb is not None and ct <= y <= cb:
                                    r, g, b, _ = orig_px[x, y]
                                    px[x, y] = (max(r, 10), max(g, 10), max(b, 14), 255)

            # Remove 1-2px dark halo on bright/colored outer art (skip if overall body is very dark like Mafia Don)
            lum_samples = []
            step_x = max(1, w // 48)
            step_y = max(1, h // 48)
            for y in range(0, h, step_y):
                for x in range(0, w, step_x):
                    r, g, b, a = px[x, y]
                    if a > 200:
                        lum_samples.append((r + g + b) // 3)
            if lum_samples and (sum(lum_samples) / len(lum_samples)) > 55:
                _defringe_dark_edges(img)

    bbox = img.getbbox()
    if not bbox:
        raise ValueError(f"Empty image after background removal: {src_path}")
    return img.crop(bbox)


def _measure_rows(im):
    w, h = im.size
    px = im.load()
    widths = [0] * h
    centers = [w * 0.5] * h
    opaque = 0
    for y in range(h):
        lx, rx = -1, -1
        for x in range(w):
            if px[x, y][3] > 60:
                lx = x
                break
        if lx != -1:
            for x in range(w - 1, lx - 1, -1):
                if px[x, y][3] > 60:
                    rx = x
                    break
            widths[y] = rx - lx + 1
            centers[y] = 0.5 * (lx + rx)
            for x in range(lx, rx + 1):
                if px[x, y][3] > 60:
                    opaque += 1
    return widths, centers, opaque


def analyze_body_style(im):
    """Classifies cleaned body image as 'tube', 'stem_bead', or 'bead' + extracts stem info."""
    im = im.convert("RGBA")
    w, h = im.size
    widths, centers, opaque = _measure_rows(im)
    nz = sorted(vw for vw in widths if vw > 0)
    if not nz:
        return {"mode": "tube", "alpha_fill": 1.0, "has_stem": False, "stem_ratio": 0.0, "stem_rgb": [158, 102, 62]}

    max_w = max(1, nz[int(len(nz) * 0.95)])
    med_w = max(1, nz[int(len(nz) * 0.50)])
    alpha_fill = opaque / max(1, max_w * h)

    end_n = max(2, int(h * 0.12))
    top_ws = [widths[y] for y in range(0, end_n) if widths[y] > 0]
    bot_ws = [widths[y] for y in range(h - end_n, h) if widths[y] > 0]
    top_avg = (sum(top_ws) / len(top_ws)) if top_ws else 0.0
    bot_avg = (sum(bot_ws) / len(bot_ws)) if bot_ws else 0.0
    edge_ratio_max = min(top_avg, bot_avg) / max_w
    edge_ratio_med = min(top_avg, bot_avg) / med_w

    def check_stem_end(y0, y1):
        ws = [widths[y] for y in range(y0, y1) if widths[y] > 0]
        cs = [centers[y] for y in range(y0, y1) if widths[y] > 0]
        if len(ws) < max(2, (y1 - y0) // 2):
            return False, 0.0
        avg_w = sum(ws) / len(ws)
        if not (0.05 * max_w <= avg_w <= 0.44 * max_w):
            return False, 0.0
        avg_c = sum(cs) / len(cs)
        if abs(avg_c - w * 0.5) > 0.18 * max_w:
            return False, 0.0
        std_w = math.sqrt(sum((vw - avg_w) ** 2 for vw in ws) / len(ws))
        return (std_w <= 0.095 * max_w), avg_w

    t_ok, t_w = check_stem_end(0, end_n)
    b_ok, b_w = check_stem_end(h - end_n, h)
    has_stem = t_ok and b_ok

    stem_rgb = [158, 102, 62]
    stem_ratio = 0.0
    if has_stem:
        stem_ratio = round(((t_w + b_w) * 0.5) / max_w, 3)
        px = im.load()
        rs, gs, bs = [], [], []
        for y in list(range(0, end_n)) + list(range(h - end_n, h)):
            for x in range(w):
                r, g, b, a = px[x, y]
                if a > 200:
                    rs.append(r)
                    gs.append(g)
                    bs.append(b)
        if rs:
            rs.sort(); gs.sort(); bs.sort()
            mid = len(rs) // 2
            stem_rgb = [rs[mid], gs[mid], bs[mid]]

    if has_stem:
        mode = "stem_bead"
    elif edge_ratio_max >= 0.72 and alpha_fill >= 0.80:
        mode = "tube"
    elif edge_ratio_med >= 0.76 and alpha_fill >= 0.58:
        mode = "tube"
    else:
        mode = "bead"

    return {
        "mode": mode,
        "alpha_fill": round(alpha_fill, 3),
        "edge_ratio_max": round(edge_ratio_max, 3),
        "edge_ratio_med": round(edge_ratio_med, 3),
        "has_stem": has_stem,
        "stem_ratio": stem_ratio,
        "stem_rgb": stem_rgb,
    }


def _find_bead_waists(im, target_count=4):
    w, h = im.size
    widths, _, _ = _measure_rows(im)
    sm = [
        sum(widths[max(0, y - 3):min(h, y + 4)]) / max(1, min(h, y + 4) - max(0, y - 3))
        for y in range(h)
    ]
    cuts = [0]
    for i in range(1, target_count):
        approx = int(h * i / target_count)
        lo = max(cuts[-1] + 24, approx - int(h * 0.14))
        hi = min(h - 24, approx + int(h * 0.14))
        if hi <= lo:
            cuts.append(approx)
        else:
            best_y = min(range(lo, hi), key=lambda y: sm[y])
            cuts.append(best_y)
    cuts.append(h)
    return cuts


def feather_tail_join(im, top_frac=0.0, bot_frac=0.0):
    out = im.convert("RGBA").copy()
    w, h = out.size
    px = out.load()
    top_rows = max(1, int(h * top_frac)) if top_frac > 0.0 else 0
    bot_rows = max(1, int(h * bot_frac)) if bot_frac > 0.0 else 0
    for y in range(h):
        mul = 1.0
        if top_rows > 0 and y < top_rows:
            t = y / float(top_rows)
            mul *= t * t * (3.0 - 2.0 * t)
        if bot_rows > 0 and (h - 1 - y) < bot_rows:
            t = (h - 1 - y) / float(bot_rows)
            mul *= t * t * (3.0 - 2.0 * t)
        if mul < 1.0:
            for x in range(w):
                r, g, b, a = px[x, y]
                if a > 0:
                    px[x, y] = (r, g, b, int(a * mul))
    return out


def make_tube_tile(crop_im, target_px=256):
    """
    v6 Tube Tile Builder (ZERO black side bands!):
    - If edges are flush solid (Mafia Don): full-bleed crisp 256x256 tile.
    - If edges have protruding ornaments (Royal Utsav flowers/tassels, dragon fins):
      preserves 100% transparent alpha around the protruding ornaments so ZERO black bars appear!
    """
    im = crop_im.convert("RGBA")
    w, h = im.size
    px = im.load()

    row_ls, row_rs = [], []
    for y in range(h):
        lx, rx = -1, -1
        for x in range(w):
            if px[x, y][3] > 60:
                lx = x
                break
        if lx != -1:
            for x in range(w - 1, lx - 1, -1):
                if px[x, y][3] > 60:
                    rx = x
                    break
            row_ls.append(lx)
            row_rs.append(rx)

    if row_ls and row_rs:
        row_ls.sort()
        row_rs.sort()
        outer_l = row_ls[int(len(row_ls) * 0.02)]
        outer_r = row_rs[int(len(row_rs) * 0.98)]
        if outer_r > outer_l + 16:
            im = im.crop((outer_l, 0, min(w, outer_r + 1), h))

    out = im.resize((target_px, target_px), LANCZOS)
    r_ch, g_ch, b_ch, a_ch = out.split()
    rgb = Image.merge("RGB", (r_ch, g_ch, b_ch))
    rgb = ImageEnhance.Color(rgb).enhance(1.08)
    rgb = ImageEnhance.Contrast(rgb).enhance(1.04)
    rgb = rgb.filter(ImageFilter.UnsharpMask(radius=0.7, percent=105, threshold=3))
    out = Image.merge("RGBA", (*rgb.split(), a_ch))
    # NEVER force transparent edge pixels to black! Preserve natural alpha!
    return out


def make_transparent_bead_tile(crop_im, target_px=256, pad_ratio=1.04):
    """Preserves 100% crisp transparent silhouette + color polish (ZERO forced black fill)."""
    im = crop_im.convert("RGBA")
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    cw, ch = im.size
    side = max(16, int(max(cw, ch) * pad_ratio))
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(im, ((side - cw) // 2, (side - ch) // 2), im)
    out = sq.resize((target_px, target_px), LANCZOS)
    r_ch, g_ch, b_ch, a_ch = out.split()
    rgb = Image.merge("RGB", (r_ch, g_ch, b_ch))
    rgb = ImageEnhance.Color(rgb).enhance(1.09)
    rgb = ImageEnhance.Contrast(rgb).enhance(1.05)
    rgb = rgb.filter(ImageFilter.UnsharpMask(radius=0.7, percent=110, threshold=3))
    return Image.merge("RGBA", (*rgb.split(), a_ch))


def detect_tail_tip_at_bottom(tail_im):
    w, h = tail_im.size
    widths, _, _ = _measure_rows(tail_im)
    end_n = max(2, int(h * 0.22))
    top_ws = [vw for vw in widths[:end_n] if vw > 0]
    bot_ws = [vw for vw in widths[h - end_n:] if vw > 0]
    top_w = sum(top_ws) / len(top_ws) if top_ws else w
    bot_w = sum(bot_ws) / len(bot_ws) if bot_ws else w
    return bot_w <= top_w


def _trim_stem_for_preview(im):
    w, h = im.size
    widths, _, _ = _measure_rows(im)
    nz = sorted(vw for vw in widths if vw > 0)
    if not nz:
        return im
    max_w = max(1, nz[int(len(nz) * 0.95)])
    thresh = max(8, max_w * 0.48)
    y0, y1 = 0, h - 1
    for y in range(h):
        if widths[y] >= thresh:
            y0 = max(0, y - 2)
            break
    for y in range(h - 1, -1, -1):
        if widths[y] >= thresh:
            y1 = min(h - 1, y + 2)
            break
    if y1 <= y0 + 16:
        return im
    cropped = im.crop((0, y0, w, y1 + 1))
    bb = cropped.getbbox()
    return cropped.crop(bb) if bb else cropped


def build_preview(out_dir, parts, style_info):
    W, H = 960, 320
    bg = Image.new("RGBA", (W, H), (22, 62, 126, 255))
    draw = ImageDraw.Draw(bg)
    for x in range(0, W, 48):
        draw.line([(x, 0), (x, H)], fill=(36, 92, 168, 255), width=1)
    for y in range(0, H, 48):
        draw.line([(0, y), (W, y)], fill=(36, 92, 168, 255), width=1)
    draw.line([(40, 36), (220, 36)], fill=(120, 245, 255, 255), width=4)
    draw.polygon([(220, 26), (242, 36), (220, 46)], fill=(120, 245, 255, 255))

    mode = style_info.get("mode", "tube")
    draw.text((260, 28), f"MODE: {mode.upper()} (v6)", fill=(255, 232, 117, 255))

    def paste_rot(im, cx, cy, sz_w, sz_h, move_ang):
        deg_cw = math.degrees(move_ang - math.pi * 0.5)
        part = im.resize((max(4, int(sz_w)), max(4, int(sz_h))), LANCZOS).rotate(-deg_cw, expand=True, resample=BICUBIC)
        bg.alpha_composite(part, (int(cx - part.width / 2), int(cy - part.height / 2)))

    if mode == "stem_bead":
        pts = [(755 - k * 24, 178 + int(math.sin(k * 0.30) * 38)) for k in range(25)]
        sr, sg, sb = style_info.get("stem_rgb", [158, 102, 62])
        stem_w = max(8, int(88 * max(0.10, min(0.28, style_info.get("stem_ratio", 0.14)))))
        sh_pts = [(x + 4, y + 7) for x, y in pts]
        draw.line(sh_pts, fill=(0, 0, 0, 95), width=stem_w + 6, joint="curve")
        draw.line(pts, fill=(max(0, sr - 48), max(0, sg - 36), max(0, sb - 26), 255), width=stem_w + 3, joint="curve")
        draw.line(pts, fill=(sr, sg, sb, 255), width=stem_w, joint="curve")
        draw.line([(x, y - 2) for x, y in pts], fill=(min(255, sr + 40), min(255, sg + 32), min(255, sb + 24), 255), width=max(2, stem_w // 3), joint="curve")

        tx, ty = pts[-1]
        t_ang = math.atan2(pts[-2][1] - ty, pts[-2][0] - tx)
        paste_rot(parts["tail"], tx - math.cos(t_ang) * 20, ty - math.sin(t_ang) * 20, 96, 96, t_ang)

        bead_ims = [_trim_stem_for_preview(parts[f"blk_{i}"]) for i in range(4)]
        bw, bh = bead_ims[0].size
        aspect = max(0.55, min(1.30, bh / max(1, bw)))
        for k in range(len(pts) - 3, 2, -3):
            cx, cy = pts[k]
            fx, fy = pts[max(0, k - 1)]
            bx, by = pts[min(len(pts) - 1, k + 1)]
            ang = math.atan2(fy - by, fx - bx)
            from_tail = len(pts) - 1 - k
            taper = 0.68 + 0.32 * min(1.0, from_tail / 7.0)
            sz_w = 88 * taper
            sz_h = sz_w * aspect
            paste_rot(bead_ims[(k // 3) & 3], cx, cy, sz_w, sz_h, ang)

        hx, hy = pts[0]
        paste_rot(parts["head"], hx + 18, hy, 124, 124, 0.0)
    elif mode == "bead":
        pts = [(755 - k * 42, 178 + int(math.sin(k * 0.50) * 36)) for k in range(15)]
        tx, ty = pts[-1]
        t_ang = math.atan2(pts[-2][1] - ty, pts[-2][0] - tx)
        paste_rot(parts["tail"], tx - math.cos(t_ang) * 22, ty - math.sin(t_ang) * 22, 102, 102, t_ang)
        for k in range(len(pts) - 1, 0, -1):
            cx, cy = pts[k]
            fx, fy = pts[k - 1]
            bx, by = pts[k + 1] if k + 1 < len(pts) else (cx, cy)
            ang = math.atan2(fy - by, fx - bx)
            from_tail = len(pts) - 1 - k
            taper = 0.56 + 0.44 * (from_tail / 5.0) if from_tail < 5 else 1.0
            paste_rot(parts[f"blk_{k & 3}"], cx, cy, 94 * taper, 94 * taper, ang)
        hx, hy = pts[0]
        paste_rot(parts["head"], hx + 20, hy, 128, 128, 0.0)
    else:
        pts = [(755 - k * 28, 178 + int(math.sin(k * 0.36) * 38)) for k in range(22)]
        tx, ty = pts[-1]
        t_ang = math.atan2(pts[-2][1] - ty, pts[-2][0] - tx)
        paste_rot(parts["tail"], tx - math.cos(t_ang) * 26, ty - math.sin(t_ang) * 26, 118, 118, t_ang)
        for k in range(len(pts) - 1, 0, -1):
            cx, cy = pts[k]
            fx, fy = pts[k - 1]
            bx, by = pts[k + 1] if k + 1 < len(pts) else (cx, cy)
            ang = math.atan2(fy - by, fx - bx)
            from_tail = len(pts) - 1 - k
            taper = 0.45 + 0.55 * (from_tail / 6.0) if from_tail < 6 else 1.0
            paste_rot(parts[f"blk_{(k >> 1) & 3}"], cx, cy, 92 * taper, 92 * taper, ang)
        hx, hy = pts[0]
        paste_rot(parts["head"], hx + 22, hy, 134, 134, 0.0)

    bg.convert("RGB").save(os.path.join(out_dir, "preview_check.png"), "PNG", optimize=True)


def process_skin(skin_id):
    in_dir = os.path.join(RAW_ROOT, skin_id)
    head_p, tail_p, blk_ps, body_p = find_raw_parts(in_dir)
    if not head_p or not tail_p or (not all(blk_ps) and not body_p):
        print(f"[SKIP] {skin_id}: head, tail aur body/blk_0 chahiye")
        return

    out_dir = os.path.join(OUT_ROOT, skin_id)
    os.makedirs(out_dir, exist_ok=True)
    parts_out = {}

    # 1. Crisp 512x512 Transparent Head
    head_crop = strip_background_and_watermark(head_p, mode="part")
    parts_out["head"] = make_transparent_bead_tile(head_crop, 512, pad_ratio=1.02)

    # 2. Smart Pointed Tail (never chops tip; feathers ONLY the wide joining edge!)
    tail_crop = strip_background_and_watermark(tail_p, mode="part")
    tw, th = tail_crop.size
    tip_at_bottom = detect_tail_tip_at_bottom(tail_crop)
    if th > int(tw * 1.45):
        keep_h = min(th, int(tw * 1.32))
        if tip_at_bottom:
            tail_crop = tail_crop.crop((0, th - keep_h, tw, th))
        else:
            tail_crop = tail_crop.crop((0, 0, tw, keep_h))

    if tip_at_bottom:
        tail_crop = feather_tail_join(tail_crop, top_frac=0.26, bot_frac=0.0)
    else:
        tail_crop = feather_tail_join(tail_crop, top_frac=0.0, bot_frac=0.26)
    parts_out["tail"] = make_transparent_bead_tile(tail_crop, 256, pad_ratio=1.02)

    # 3. Clean & Auto-Classify Body Blocks (tube / stem_bead / bead — ZERO black border fill!)
    if all(blk_ps):
        raw_crops = [strip_background_and_watermark(blk_ps[i], mode="body") for i in range(4)]
        style_info = analyze_body_style(raw_crops[0])
        for i in range(4):
            if style_info["mode"] == "tube":
                parts_out[f"blk_{i}"] = make_tube_tile(raw_crops[i], 256)
            else:
                parts_out[f"blk_{i}"] = make_transparent_bead_tile(raw_crops[i], 256, pad_ratio=1.02)
    else:
        body_crop = strip_background_and_watermark(body_p, mode="body")
        style_info = analyze_body_style(body_crop)
        bw, bh = body_crop.size

        if bh >= int(bw * 1.85):
            if style_info["mode"] == "tube":
                qh = bh / 4.0
                for i in range(4):
                    y0 = int(round(i * qh))
                    y1 = int(round((i + 1) * qh))
                    sl = body_crop.crop((0, y0, bw, max(y0 + 16, min(bh, y1))))
                    parts_out[f"blk_{i}"] = make_tube_tile(sl, 256)
            else:
                cuts = _find_bead_waists(body_crop, 4)
                for i in range(4):
                    sl = body_crop.crop((0, cuts[i], bw, max(cuts[i] + 16, cuts[i + 1])))
                    parts_out[f"blk_{i}"] = make_transparent_bead_tile(sl, 256, pad_ratio=1.02)
        elif bh > int(bw * 1.35) and style_info["mode"] != "stem_bead":
            if style_info["mode"] == "tube":
                half_h = bh // 2
                sl_a = body_crop.crop((0, 0, bw, half_h))
                sl_b = body_crop.crop((0, half_h, bw, bh))
                blk_a = make_tube_tile(sl_a, 256)
                blk_b = make_tube_tile(sl_b, 256)
            else:
                cuts = _find_bead_waists(body_crop, 2)
                sl_a = body_crop.crop((0, cuts[0], bw, max(cuts[0] + 16, cuts[1])))
                sl_b = body_crop.crop((0, cuts[1], bw, max(cuts[1] + 16, cuts[2])))
                blk_a = make_transparent_bead_tile(sl_a, 256, pad_ratio=1.02)
                blk_b = make_transparent_bead_tile(sl_b, 256, pad_ratio=1.02)
            parts_out["blk_0"] = blk_a
            parts_out["blk_1"] = blk_b
            parts_out["blk_2"] = blk_a
            parts_out["blk_3"] = blk_b
        else:
            sq_body = make_tube_tile(body_crop, 256) if style_info["mode"] == "tube" else make_transparent_bead_tile(body_crop, 256, pad_ratio=1.02)
            for i in range(4):
                parts_out[f"blk_{i}"] = sq_body

    for name, im in parts_out.items():
        im.save(os.path.join(out_dir, f"{name}.png"), "PNG", optimize=True)

    with open(os.path.join(out_dir, "meta.json"), "w", encoding="utf-8") as mf:
        json.dump(style_info, mf, indent=2)

    build_preview(out_dir, parts_out, style_info)
    print(f"[OK] {skin_id} -> mode={style_info['mode']} alpha_fill={style_info['alpha_fill']} (6 PNGs + preview_check.png + meta.json)")


def main():
    if not os.path.isdir(RAW_ROOT):
        print(f"[INFO] {RAW_ROOT}/ folder nahi mila, skip kar rahe hain.")
        return
    for entry in sorted(os.listdir(RAW_ROOT)):
        if entry.startswith("."):
            continue
        full = os.path.join(RAW_ROOT, entry)
        if os.path.isdir(full):
            process_skin(entry)


if __name__ == "__main__":
    main()
