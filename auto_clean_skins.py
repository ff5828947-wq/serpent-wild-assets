#!/usr/bin/env python3
"""
Auto-Cleaner & 4-Block Body Slicer for Serpent Wild: Apex Cloud Skins
Reads raw images from:  raw_skins/<skin_id>/  (head, tail, body or blk_0..blk_3)
Writes clean PNGs to:   skins/<skin_id>/      (head.png 512x512, tail.png & blk_0..3.png 256x256, preview_check.png)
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


def strip_background_and_watermark(src_path):
    img = Image.open(src_path).convert("RGBA")
    w, h = img.size
    px = img.load()

    corners = [px[2, 2], px[w - 3, 2], px[2, h - 3], px[w - 3, h - 3]]
    already_alpha = sum(1 for c in corners if c[3] < 180) >= 2

    if not already_alpha:
        border_lums = []
        for x in range(0, w, max(1, w // 96)):
            for y in (1, h - 2):
                r, g, b, _ = px[x, y]
                if max(r, g, b) - min(r, g, b) <= 22:
                    border_lums.append((r + g + b) // 3)
        for y in range(0, h, max(1, h // 96)):
            for x in (1, w - 2):
                r, g, b, _ = px[x, y]
                if max(r, g, b) - min(r, g, b) <= 22:
                    border_lums.append((r + g + b) // 3)

        if border_lums:
            border_lums.sort()
            lo_l = border_lums[int(len(border_lums) * 0.06)]
            hi_l = border_lums[int(len(border_lums) * 0.94)]
        else:
            lo_l, hi_l = 0, 12

        is_checker = (hi_l - lo_l) >= 14
        is_white = (not is_checker) and lo_l >= 220

        # Tight threshold protects dark charcoal/black snake art (like Mafia Don)
        def is_bg(r, g, b):
            mx = max(r, g, b)
            mn = min(r, g, b)
            sat = mx - mn
            lum = (r + g + b) // 3
            if is_white:
                return sat <= 24 and lum >= 224
            if is_checker:
                return sat <= 20 and (lo_l - 20) <= lum <= (hi_l + 20)
            return sat <= 18 and lum <= max(18, hi_l + 12) and mx <= max(24, hi_l + 16)

        vis = bytearray(w * h)
        q = deque()
        edge_ring = []

        for x in range(w):
            for y in (0, h - 1):
                if is_bg(*px[x, y][:3]):
                    idx = y * w + x
                    if not vis[idx]:
                        vis[idx] = 1
                        q.append((x, y))
        for y in range(h):
            for x in (0, w - 1):
                if is_bg(*px[x, y][:3]):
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
                        if is_bg(*px[nx, ny][:3]):
                            vis[nidx] = 1
                            q.append((nx, ny))
                        else:
                            edge_ring.append((nx, ny))

        # Soft 1px anti-alias fringe cleanup
        for ex, ey in edge_ring:
            r, g, b, a = px[ex, ey]
            if a <= 0:
                continue
            sat = max(r, g, b) - min(r, g, b)
            lum = (r + g + b) // 3
            if not is_white and sat <= 20:
                if lum <= 18:
                    px[ex, ey] = (0, 0, 0, 0)
                elif lum <= 30:
                    px[ex, ey] = (r, g, b, int(a * 0.40))
            elif is_white and sat <= 24 and lum >= 208:
                px[ex, ey] = (r, g, b, int(a * 0.35))

        # Clear grey Gemini star watermark in both bottom-right AND top-left (for 180-deg rotated tails)
        cx_cut = int(w * 0.17)
        cy_cut = int(h * 0.17)
        corner_boxes = [
            (w - cx_cut, h - cy_cut, w, h),  # bottom-right
            (0, 0, cx_cut, cy_cut),          # top-left
        ]
        for x0, y0, x1, y1 in corner_boxes:
            for y in range(y0, y1):
                for x in range(x0, x1):
                    r, g, b, a = px[x, y]
                    if a > 0 and (max(r, g, b) - min(r, g, b)) <= 26 and ((r + g + b) // 3) <= 190:
                        px[x, y] = (0, 0, 0, 0)

    bbox = img.getbbox()
    if not bbox:
        raise ValueError(f"Empty image after background removal: {src_path}")
    return img.crop(bbox)


def feather_vertical_edges(im, top_frac=0.0, bot_frac=0.0):
    if top_frac <= 0.0 and bot_frac <= 0.0:
        return im
    out = im.copy()
    w, h = out.size
    px = out.load()
    top_rows = int(h * top_frac)
    bot_rows = int(h * bot_frac)
    for y in range(top_rows):
        mul = (y + 0.5) / max(1, top_rows)
        for x in range(w):
            r, g, b, a = px[x, y]
            if a > 0:
                px[x, y] = (r, g, b, int(a * mul))
    for y in range(h - bot_rows, h):
        mul = (h - y - 0.5) / max(1, bot_rows)
        for x in range(w):
            r, g, b, a = px[x, y]
            if a > 0:
                px[x, y] = (r, g, b, int(a * mul))
    return out


def square_resize_crisp(crop_im, target_px, pad_ratio=1.05):
    cw, ch = crop_im.size
    side = max(16, int(max(cw, ch) * pad_ratio))
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(crop_im, ((side - cw) // 2, (side - ch) // 2), crop_im)
    out = sq.resize((target_px, target_px), LANCZOS)
    r_ch, g_ch, b_ch, a_ch = out.split()
    rgb = Image.merge("RGB", (r_ch, g_ch, b_ch))
    rgb = ImageEnhance.Color(rgb).enhance(1.10)
    rgb = ImageEnhance.Contrast(rgb).enhance(1.06)
    rgb = rgb.filter(ImageFilter.UnsharpMask(radius=0.8, percent=120, threshold=2))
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

    pts = [(760 - k * 66, 178 + int(math.sin(k * 0.72) * 32)) for k in range(10)]

    def paste_rot(im, cx, cy, sz, move_ang):
        deg_cw = math.degrees(move_ang - math.pi * 0.5)
        part = im.resize((sz, sz), LANCZOS).rotate(-deg_cw, expand=True, resample=BICUBIC)
        bg.alpha_composite(part, (int(cx - part.width / 2), int(cy - part.height / 2)))

    tx, ty = pts[-1]
    t_ang = math.atan2(pts[-2][1] - ty, pts[-2][0] - tx)
    paste_rot(parts["tail"], tx - math.cos(t_ang) * 30, ty - math.sin(t_ang) * 30, 118, t_ang)

    for k in range(len(pts) - 1, 0, -1):
        cx, cy = pts[k]
        fx, fy = pts[k - 1]
        bx, by = pts[k + 1] if k + 1 < len(pts) else (cx, cy)
        ang = math.atan2(fy - by, fx - bx)
        taper = 0.70 + 0.30 * (len(pts) - 1 - k) / 4.0 if k >= len(pts) - 4 else 1.0
        paste_rot(parts[f"blk_{k & 3}"], cx, cy, int(98 * taper), ang)

    hx, hy = pts[0]
    paste_rot(parts["head"], hx + 28, hy, 128, 0.0)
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

    # 1. Head (512x512 tight transparent square)
    head_crop = strip_background_and_watermark(head_p)
    parts_out["head"] = square_resize_crisp(head_crop, 512, pad_ratio=1.05)

    # 2. Tail (256x256 tight transparent square; long strip trimmed to top tip + soft bottom blend)
    tail_crop = strip_background_and_watermark(tail_p)
    tw, th = tail_crop.size
    if th > int(tw * 1.65):
        keep_h = min(th, int(tw * 1.45))
        tail_crop = tail_crop.crop((0, 0, tw, keep_h))
        tail_crop = feather_vertical_edges(tail_crop, top_frac=0.0, bot_frac=0.14)
    parts_out["tail"] = square_resize_crisp(tail_crop, 256, pad_ratio=1.05)

    # 3. Body Blocks (either 4 separate uploads OR auto-slice 1 vertical strip into 4 seamless square blocks)
    if all(blk_ps):
        for i in range(4):
            bc = strip_background_and_watermark(blk_ps[i])
            parts_out[f"blk_{i}"] = square_resize_crisp(bc, 256, pad_ratio=1.04)
    else:
        body_crop = strip_background_and_watermark(body_p)
        bw, bh = body_crop.size
        if bh > int(bw * 1.35):
            # Auto-slice tall strip into 4 full-width square blocks
            win = bw
            span = max(0, bh - win)
            for i in range(4):
                y0 = int(round(span * (i / 3.0)))
                sl = body_crop.crop((0, y0, bw, min(bh, y0 + win)))
                sl = feather_vertical_edges(sl, top_frac=0.08, bot_frac=0.08)
                parts_out[f"blk_{i}"] = square_resize_crisp(sl, 256, pad_ratio=1.04)
        else:
            sq_body = square_resize_crisp(body_crop, 256, pad_ratio=1.05)
            for i in range(4):
                parts_out[f"blk_{i}"] = sq_body

    for name, im in parts_out.items():
        im.save(os.path.join(out_dir, f"{name}.png"), "PNG", optimize=True)

    build_preview(out_dir, parts_out)
    print(f"[OK] {skin_id} -> 6/6 clean transparent PNGs + preview_check.png saved in {out_dir}/")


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
