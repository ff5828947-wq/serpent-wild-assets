#!/usr/bin/env python3
"""
Continuous-Ribbon 3D & Solid-Core Auto-Cleaner for Serpent Wild: Apex (v4)
- Restores 100% solid interior core (dark/black skins like Mafia Don never turn transparent)
- Outputs full-bleed seamless body blocks (blk_0..blk_3) ready for Native OpenGL Continuous 3D Ribbon Mesh
- Preserves the real pointed tail tip automatically & smoothly blends ONLY the joining wide end
- Renders a realistic curved 3D ribbon preview in preview_check.png
"""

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


def strip_background_and_watermark(src_path, mode="part"):
    img = Image.open(src_path).convert("RGBA")
    orig = img.copy()
    orig_px = orig.load()
    w, h = img.size
    px = img.load()

    corners = [px[2, 2], px[w - 3, 2], px[2, h - 3], px[w - 3, h - 3]]
    already_alpha = sum(1 for c in corners if c[3] < 180) >= 2

    if not already_alpha:
        border_lums = []
        for x in range(0, w, max(1, w // 96)):
            for y in (1, h - 2):
                r, g, b, _ = px[x, y]
                if max(r, g, b) - min(r, g, b) <= 18:
                    border_lums.append((r + g + b) // 3)
        for y in range(0, h, max(1, h // 96)):
            for x in (1, w - 2):
                r, g, b, _ = px[x, y]
                if max(r, g, b) - min(r, g, b) <= 18:
                    border_lums.append((r + g + b) // 3)

        if border_lums:
            border_lums.sort()
            lo_l = border_lums[int(len(border_lums) * 0.06)]
            hi_l = border_lums[int(len(border_lums) * 0.94)]
        else:
            lo_l, hi_l = 0, 4

        is_checker = (hi_l - lo_l) >= 14
        is_white = (not is_checker) and lo_l >= 220
        is_pure_black = (not is_checker) and (not is_white) and hi_l <= 8

        # 1. Clear Gemini grey star watermark in outer 16% corners FIRST
        cx_cut = int(w * 0.16)
        cy_cut = int(h * 0.16)
        for x0, y0, x1, y1 in ((w - cx_cut, h - cy_cut, w, h), (0, 0, cx_cut, cy_cut)):
            for y in range(y0, y1):
                for x in range(x0, x1):
                    r, g, b, a = px[x, y]
                    if a > 0 and (max(r, g, b) - min(r, g, b)) <= 24 and ((r + g + b) // 3) <= 190:
                        px[x, y] = (0, 0, 0, 0)

        def is_bg(r, g, b):
            mx = max(r, g, b)
            mn = min(r, g, b)
            sat = mx - mn
            lum = (r + g + b) // 3
            if is_white:
                return sat <= 22 and lum >= 226
            if is_checker:
                return sat <= 18 and (lo_l - 18) <= lum <= (hi_l + 18)
            if is_pure_black:
                return mx <= 8 and sat <= 7
            return sat <= 14 and lum <= hi_l + 6 and mx <= hi_l + 10

        # 2. Flood-fill outer background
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

        # 3. SOLID INTERIOR CORE RESTORATION (seals ALL dark/black body holes)
        row_l = [None] * h
        row_r = [None] * h
        first_y, last_y = h, -1
        for y in range(h):
            lx = -1
            rx = -1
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
                if y < first_y:
                    first_y = y
                if y > last_y:
                    last_y = y

        valid_ls = sorted(v for v in row_l if v is not None)
        valid_rs = sorted(v for v in row_r if v is not None)

        if valid_ls and valid_rs and first_y <= last_y:
            if mode == "body":
                core_l = valid_ls[int(len(valid_ls) * 0.22)]
                core_r = valid_rs[int(len(valid_rs) * 0.78)]
                for y in range(first_y, last_y + 1):
                    lx = row_l[y] if row_l[y] is not None else core_l
                    rx = row_r[y] if row_r[y] is not None else core_r
                    fill_l = min(lx, core_l)
                    fill_r = max(rx, core_r)
                    for x in range(fill_l, fill_r + 1):
                        if px[x, y][3] < 255:
                            r, g, b, _ = orig_px[x, y]
                            px[x, y] = (max(r, 10), max(g, 10), max(b, 14), 255)
            else:
                col_t = [None] * w
                col_b = [None] * w
                for x in range(w):
                    ty = -1
                    by = -1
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
                            if ct is not None and cb is not None and ct <= y <= cb:
                                r, g, b, _ = orig_px[x, y]
                                px[x, y] = (max(r, 10), max(g, 10), max(b, 14), 255)

    bbox = img.getbbox()
    if not bbox:
        raise ValueError(f"Empty image after background removal: {src_path}")
    return img.crop(bbox)


def feather_tail_join(im, top_frac=0.0, bot_frac=0.0):
    """Smoothly feathers ONLY the wide joining edge of tail.png so it melts invisibly into the 3D ribbon."""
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


def make_full_bleed_ribbon_tile(crop_im, target_px=256):
    """
    Produces a clean, full-height, 100% solid 256x256 ribbon block (NO top/bottom alpha fade holes!)
    so OpenGL Continuous 3D Ribbon Mesh wraps it seamlessly around the snake with zero cut seams.
    """
    im = crop_im.convert("RGBA")
    w, h = im.size
    px = im.load()

    # Trim outer jagged transparent margins horizontally so left/right edges align edge-to-edge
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
        # Use 20th/80th percentile to cut ragged fringes cleanly while keeping full body width
        cl = row_ls[int(len(row_ls) * 0.15)]
        cr = row_rs[int(len(row_rs) * 0.85)]
        if cr > cl + 16:
            im = im.crop((cl, 0, min(w, cr + 1), h))

    out = im.resize((target_px, target_px), LANCZOS)
    r_ch, g_ch, b_ch, a_ch = out.split()
    rgb = Image.merge("RGB", (r_ch, g_ch, b_ch))
    rgb = ImageEnhance.Color(rgb).enhance(1.08)
    rgb = ImageEnhance.Contrast(rgb).enhance(1.04)
    rgb = rgb.filter(ImageFilter.UnsharpMask(radius=0.7, percent=105, threshold=3))
    out = Image.merge("RGBA", (*rgb.split(), a_ch))

    # Guarantee 100% solid interior across all rows (no edge transparency pinholes)
    opx = out.load()
    for y in range(target_px):
        for x in range(target_px):
            r, g, b, a = opx[x, y]
            if a < 240:
                opx[x, y] = (max(r, 10), max(g, 10), max(b, 14), 255)
    return out


def detect_tail_tip_at_bottom(tail_im):
    w, h = tail_im.size
    px = tail_im.load()

    def avg_width(y0, y1):
        ws = []
        for y in range(max(0, y0), min(h, y1)):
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
                ws.append(rx - lx + 1)
        return sum(ws) / len(ws) if ws else w

    top_w = avg_width(0, max(2, int(h * 0.22)))
    bot_w = avg_width(int(h * 0.78), h)
    return bot_w <= top_w


def square_resize_crisp(crop_im, target_px, pad_ratio=1.03):
    cw, ch = crop_im.size
    side = max(16, int(max(cw, ch) * pad_ratio))
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(crop_im, ((side - cw) // 2, (side - ch) // 2), crop_im)
    out = sq.resize((target_px, target_px), LANCZOS)
    r_ch, g_ch, b_ch, a_ch = out.split()
    rgb = Image.merge("RGB", (r_ch, g_ch, b_ch))
    rgb = ImageEnhance.Color(rgb).enhance(1.08)
    rgb = ImageEnhance.Contrast(rgb).enhance(1.05)
    rgb = rgb.filter(ImageFilter.UnsharpMask(radius=0.7, percent=110, threshold=3))
    return Image.merge("RGBA", (*rgb.split(), a_ch))


def build_preview(out_dir, parts):
    W, H = 960, 320
    bg = Image.new("RGBA", (W, H), (22, 62, 126, 255))
    draw = ImageDraw.Draw(bg)
    for x in range(0, W, 48):
        draw.line([(x, 0), (x, H)], fill=(36, 92, 168, 255), width=1)
    for y in range(0, H, 48):
        draw.line([(0, y), (W, y)], fill=(36, 92, 168, 255), width=1)
    draw.line([(40, 36), (220, 36)], fill=(120, 245, 255, 255), width=4)
    draw.polygon([(220, 26), (242, 36), (220, 46)], fill=(120, 245, 255, 255))

    # Dense curved 3D preview matching the Native OpenGL Continuous Ribbon look
    pts = [(755 - k * 28, 178 + int(math.sin(k * 0.36) * 38)) for k in range(22)]

    def paste_rot(im, cx, cy, sz, move_ang):
        deg_cw = math.degrees(move_ang - math.pi * 0.5)
        part = im.resize((sz, sz), LANCZOS).rotate(-deg_cw, expand=True, resample=BICUBIC)
        bg.alpha_composite(part, (int(cx - part.width / 2), int(cy - part.height / 2)))

    tx, ty = pts[-1]
    t_ang = math.atan2(pts[-2][1] - ty, pts[-2][0] - tx)
    paste_rot(parts["tail"], tx - math.cos(t_ang) * 26, ty - math.sin(t_ang) * 26, 118, t_ang)

    for k in range(len(pts) - 1, 0, -1):
        cx, cy = pts[k]
        fx, fy = pts[k - 1]
        bx, by = pts[k + 1] if k + 1 < len(pts) else (cx, cy)
        ang = math.atan2(fy - by, fx - bx)
        from_tail = len(pts) - 1 - k
        taper = 0.45 + 0.55 * (from_tail / 6.0) if from_tail < 6 else 1.0
        paste_rot(parts[f"blk_{(k >> 1) & 3}"], cx, cy, int(92 * taper), ang)

    hx, hy = pts[0]
    paste_rot(parts["head"], hx + 22, hy, 134, 0.0)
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
    parts_out["head"] = square_resize_crisp(head_crop, 512, pad_ratio=1.03)

    # 2. Smart Pointed Tail (never chops the pointed tip; feathers ONLY the wide body-joining side!)
    tail_crop = strip_background_and_watermark(tail_p, mode="part")
    tw, th = tail_crop.size
    tip_at_bottom = detect_tail_tip_at_bottom(tail_crop)
    if th > int(tw * 1.45):
        keep_h = min(th, int(tw * 1.30))
        if tip_at_bottom:
            tail_crop = tail_crop.crop((0, th - keep_h, tw, th))
        else:
            tail_crop = tail_crop.crop((0, 0, tw, keep_h))

    if tip_at_bottom:
        tail_crop = feather_tail_join(tail_crop, top_frac=0.28, bot_frac=0.0)
    else:
        tail_crop = feather_tail_join(tail_crop, top_frac=0.0, bot_frac=0.28)
    parts_out["tail"] = square_resize_crisp(tail_crop, 256, pad_ratio=1.02)

    # 3. Full-Bleed Solid Seamless Body Tiles (blk_0..blk_3) for Continuous 3D Ribbon Mesh!
    if all(blk_ps):
        for i in range(4):
            bc = strip_background_and_watermark(blk_ps[i], mode="body")
            parts_out[f"blk_{i}"] = make_full_bleed_ribbon_tile(bc, 256)
    else:
        body_crop = strip_background_and_watermark(body_p, mode="body")
        bw, bh = body_crop.size
        if bh >= int(bw * 1.85):
            # Split cleanly into 4 continuous non-cut sequential quarters along the full body strip
            qh = bh / 4.0
            for i in range(4):
                y0 = int(round(i * qh))
                y1 = int(round((i + 1) * qh))
                sl = body_crop.crop((0, y0, bw, max(y0 + 16, min(bh, y1))))
                parts_out[f"blk_{i}"] = make_full_bleed_ribbon_tile(sl, 256)
        elif bh > int(bw * 1.15):
            half_h = bh // 2
            sl_a = body_crop.crop((0, 0, bw, half_h))
            sl_b = body_crop.crop((0, half_h, bw, bh))
            blk_a = make_full_bleed_ribbon_tile(sl_a, 256)
            blk_b = make_full_bleed_ribbon_tile(sl_b, 256)
            parts_out["blk_0"] = blk_a
            parts_out["blk_1"] = blk_b
            parts_out["blk_2"] = blk_a
            parts_out["blk_3"] = blk_b
        else:
            sq_body = make_full_bleed_ribbon_tile(body_crop, 256)
            for i in range(4):
                parts_out[f"blk_{i}"] = sq_body

    for name, im in parts_out.items():
        im.save(os.path.join(out_dir, f"{name}.png"), "PNG", optimize=True)

    build_preview(out_dir, parts_out)
    print(f"[OK] {skin_id} -> 6/6 ribbon-ready solid PNGs + preview_check.png saved in {out_dir}/")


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
