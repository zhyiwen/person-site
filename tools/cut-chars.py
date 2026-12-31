#!/usr/bin/env python3
# ============================================
# 集字切图工具：从整张习作照片里切出单字，生成透明底 PNG
# 输出：src/assets/ink/chars/序号-字[-出处].png（420×420，alpha 即字形）
#
# 依赖：python3 + Pillow（pip3 install pillow）
#
# 典型流程（两步）：
#   1. 先看切法对不对（会画一张带网格线的预览图）
#      python3 tools/cut-chars.py 照片.jpg --rect 10,30,1480,950 \
#          --rows 3 --cols 7 --preview /tmp/grid.png
#   2. 没问题就切字（格子 1 起，行:列）
#      python3 tools/cut-chars.py 照片.jpg --rect 10,30,1480,950 \
#          --rows 3 --cols 7 --cells 1:1,1:2,1:3 --chars 嗣,世,稱 \
#          --source 单字日课
#
# 常用参数：
#   --rect x,y,w,h   网格块在照片里的位置（像素），不传就是整张图
#   --invert         白字黑底的图（如集字软件导出）
#   --threshold 128  墨色阈值，字切不全就调大，边上带纸纹就调小
#   --start N        起始序号，默认接在现有文件后面
# ============================================

import argparse
import glob
import os
import re
import sys

from PIL import Image, ImageDraw

OUT_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "src", "assets", "ink", "chars"))
CANVAS = 420        # 输出画布边长
GLYPH_RATIO = 0.88  # 字形最长边占画布的比例（与早期手工切的一批对齐）


def split_block(size, rows, cols, rect, inset=0.0):
    """把 rect 区域切成 rows×cols 的格子，返回 [[box, ...], ...]

    inset 按格子的百分比向内收，用来避开格子边框线（打印格线常被误当笔画）
    """
    w, h = size
    x, y, bw, bh = rect or (0, 0, w, h)
    cw, ch = bw / cols, bh / rows
    mx, my = cw * inset, ch * inset
    return [
        [
            (round(x + c * cw + mx), round(y + r * ch + my),
             round(x + (c + 1) * cw - mx), round(y + (r + 1) * ch - my))
            for c in range(cols)
        ]
        for r in range(rows)
    ]


def paper_map(region, block=None, q=0.88):
    """估计每一小块的「纸面亮度」，再插值回整张格子。

    取每块的高分位值（亮的大概率是纸），既避开墨迹把背景拉黑，
    也能吸收照片的明暗渐变。返回与格子同尺寸的 L 图。
    """
    w, h = region.size
    # 分块大小随图片尺寸走：大图上笔画也粗，块太小会把笔画本身当成纸面
    if block is None:
        block = max(16, min(w, h) // 10)
    px = region.load()
    bw, bh = (w + block - 1) // block, (h + block - 1) // block
    small = Image.new("L", (bw, bh), 235)
    sp = small.load()
    for by in range(bh):
        for bx in range(bw):
            vals = []
            for y in range(by * block, min(h, (by + 1) * block), 3):
                for x in range(bx * block, min(w, (bx + 1) * block), 3):
                    vals.append(px[x, y])
            if vals:
                vals.sort()
                sp[bx, by] = vals[min(len(vals) - 1, int(len(vals) * q))]
    return small.resize((w, h), Image.BILINEAR)



def otsu_threshold(hist):
    """大津法：自动找把图像分成「纸/墨」两类的最佳灰度阈值"""
    total = sum(hist)
    if not total:
        return 128
    sum_all = sum(i * hist[i] for i in range(256))
    w0 = sum0 = 0
    best, best_var = 128, -1
    for t in range(256):
        w0 += hist[t]
        if not w0:
            continue
        w1 = total - w0
        if not w1:
            break
        sum0 += t * hist[t]
        m0, m1 = sum0 / w0, (sum_all - sum0) / w1
        var = w0 * w1 * (m0 - m1) ** 2
        if var > best_var:
            best_var, best = var, t
    return best


def drop_specks(mask, min_frac=0.05):
    """只保留够大的连通块，去掉纸上的墨点、杂点"""
    w, h = mask.size
    px = mask.load()
    seen = [bytearray(w) for _ in range(h)]
    comps = []
    for y in range(h):
        for x in range(w):
            if px[x, y] and not seen[y][x]:
                stack, comp = [(x, y)], []
                seen[y][x] = 1
                while stack:
                    cx, cy = stack.pop()
                    comp.append((cx, cy))
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                        nx, ny = cx + dx, cy + dy
                        if 0 <= nx < w and 0 <= ny < h and px[nx, ny] and not seen[ny][nx]:
                            seen[ny][nx] = 1
                            stack.append((nx, ny))
                comps.append(comp)
    if not comps:
        return mask
    floor = max(20, max(len(c) for c in comps) * min_frac)
    out = Image.new("L", (w, h), 0)
    op = out.load()
    for comp in comps:
        if len(comp) >= floor:
            for x, y in comp:
                op[x, y] = 255
    return out


def cut_cell(gray, box, invert, threshold, contrast, clean=False):
    """切一格 → 居中放到 420 画布，输出 RGBA

    clean=True（干净截图/单字帖）：大津法固定阈值 + 软边，不做开运算和去杂点，
        「此」中间的小撇、「道」走之的点这类独立细笔画都能保住。
    默认（照片/带格线习作）：局部纸面自适应 + 开运算 + 去杂点。
    """
    region = gray.crop(box)

    if clean:
        th = otsu_threshold(region.histogram())
        w, h = region.size
        rpx = region.load()
        mask = Image.new("L", (w, h), 0)
        mpx = mask.load()
        for y in range(h):
            for x in range(w):
                v = rpx[x, y]
                if invert:
                    d = v - th
                else:
                    d = th - v
                # 软边：越过阈值的部分线性映射到 alpha，抗锯齿更自然
                mpx[x, y] = max(0, min(255, int(d * 6 + 128)))
    else:
        bg = paper_map(region)
        w, h = region.size
        rpx, bpx = region.load(), bg.load()
        mask = Image.new("L", (w, h), 0)
        mpx = mask.load()
        for y in range(h):
            for x in range(w):
                paper = max(1, bpx[x, y])
                ink = (rpx[x, y] / paper) if invert else (1 - rpx[x, y] / paper)
                # 墨迹占纸面亮度的比例越接近 0 越确定是笔画；淡格线只到 0.15 左右
                mpx[x, y] = 0 if ink < contrast / 100 else min(255, int((ink - contrast / 100) * 1400))

        # 形态学开运算：先腐蚀再膨胀，把 1~2px 的打印格线和纸纹点掉，
        # 笔画（这一档分辨率下通常 5px 以上）基本不受影响
        from PIL import ImageFilter
        mask = mask.point(lambda v: 255 if v > 40 else 0)
        mask = mask.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))
        mask = drop_specks(mask)

    return mask_to_canvas(mask)


def mask_to_canvas(mask):
    """裁掉透明边、等比缩放到 420 画布，输出墨黑 RGBA。"""
    bbox = mask.getbbox()
    if not bbox:
        return None
    pad = 4
    bbox = (max(0, bbox[0] - pad), max(0, bbox[1] - pad),
            min(mask.width, bbox[2] + pad), min(mask.height, bbox[3] + pad))
    mask = mask.crop(bbox)

    side = int(CANVAS * GLYPH_RATIO)
    scale = min(side / mask.width, side / mask.height)
    nw, nh = max(1, int(mask.width * scale)), max(1, int(mask.height * scale))
    mask = mask.resize((nw, nh), Image.LANCZOS).point(lambda v: 0 if v < 55 else min(255, int(v * 1.25)))

    glyph = Image.new("L", (CANVAS, CANVAS), 0)
    glyph.paste(mask, ((CANVAS - nw) // 2, (CANVAS - nh) // 2))

    out = Image.new("RGBA", (CANVAS, CANVAS), (17, 17, 17, 0))
    out.paste(Image.new("RGBA", (CANVAS, CANVAS), (17, 17, 17, 255)), (0, 0), glyph)
    return out


def cut_chroma_cell(img, box, threshold=8):
    """蓝墨照片专用：蓝通道减红通道，纸纹归零、蓝墨保留。

    纯灰度会把蓝墨和暖色纸面的亮度差压小，阴影处容易整片变墨；
    色差则只响应「偏蓝」的墨迹。threshold 越低越保淡笔，越高越干净。
    """
    from PIL import ImageChops, ImageFilter
    region = img.crop(box)
    r, _, b = region.split()
    score = ImageChops.subtract(b, r).filter(ImageFilter.GaussianBlur(0.6))
    sp = score.load()
    mask = Image.new("L", region.size, 0)
    mp = mask.load()
    for y in range(region.height):
        for x in range(region.width):
            mp[x, y] = max(0, min(255, int((sp[x, y] - threshold) * 12)))
    return mask_to_canvas(mask)


def next_index():
    mx = 0
    for f in glob.glob(os.path.join(OUT_DIR, "*.png")):
        m = re.match(r"^(\d+)", os.path.basename(f))
        if m:
            mx = max(mx, int(m.group(1)))
    return mx + 1


def parse_rect(s):
    nums = [int(n) for n in s.split(",")]
    if len(nums) != 4:
        sys.exit("--rect 要四个数：x,y,w,h")
    return tuple(nums)


def main():
    ap = argparse.ArgumentParser(description="从习作照片切集字")
    ap.add_argument("photo")
    ap.add_argument("--rect", help="网格块位置 x,y,w,h（像素），默认整张图")
    ap.add_argument("--rows", type=int, help="网格行数")
    ap.add_argument("--cols", type=int, help="网格列数")
    ap.add_argument("--cells", help="要哪些格（1 起，行:列），如 1:1,1:2,2:3")
    ap.add_argument("--chars", help="对应的字，逗号分隔，如 嗣,世,稱")
    ap.add_argument("--script", default="", help="书体：篆/隶/楷/行/草，会写进文件名，网站用来显示角标")

    ap.add_argument("--source", default="", help="出处，会写进文件名，如 单字日课")
    ap.add_argument("--start", type=int, default=0, help="起始序号，默认接在现有文件后面")
    ap.add_argument("--preview", help="只画切分预览图到这个路径，不切字")
    ap.add_argument("--invert", action="store_true", help="白字黑底的图用这个")
    ap.add_argument("--threshold", type=int, default=128, help="（保留兼容，自适应算法下不再使用）")
    ap.add_argument("--single", action="store_true", help="整张图就是同一个字（已切好的单字图），配合 --chars 用")
    ap.add_argument("--inset", type=float, default=5, help="每格向内收的百分比，用来避开格线，默认 5")
    ap.add_argument("--contrast", type=int, default=30, help="判定为笔画的最小反差百分比（默认 30，即比纸面暗 30%%）；带格线残留就调大，笔画残缺就调小")
    ap.add_argument("--clean", action="store_true", help="干净截图/字帖专用：大津法固定阈值+软边，不做开运算和去杂点，保住点、撇等细笔画")
    ap.add_argument("--chroma", action="store_true", help="蓝墨照片专用：用蓝通道减红通道分离墨迹，避免纸纹/阴影被当成笔画")
    ap.add_argument("--chroma-threshold", type=int, default=8, help="蓝墨色差阈值，默认 8；淡笔丢失就调低，纸纹残留就调高")
    args = ap.parse_args()

    img = Image.open(args.photo).convert("RGB")
    gray = img.convert("L")
    rect = parse_rect(args.rect) if args.rect else None

    if args.preview:
        if not (args.rows and args.cols):
            sys.exit("--preview 需要同时给 --rows 和 --cols")
        draw = ImageDraw.Draw(img)
        for row in split_block(img.size, args.rows, args.cols, rect, args.inset / 100):
            for box in row:
                draw.rectangle(box, outline=(220, 40, 40), width=3)
        img.resize((img.width // 2, img.height // 2), Image.LANCZOS).save(args.preview)
        print(f"预览已存 {args.preview}")
        return

    if not args.single and not (args.rows and args.cols and args.cells and args.chars):
        sys.exit("需要 --rows --cols --cells --chars（想先看切法就加 --preview）")

    if args.single:
        if not args.chars:
            sys.exit("--single 需要 --chars")
        idx = args.start or next_index()

        # 小图（截图/缩略图）直接放大到 420 画布会有明显马赛克：
        # 先把源图 LANCZOS 放大到短边 >= 560 再取样，边缘才平滑
        from PIL import ImageFilter
        short = min(img.size)
        if short < 560:
            k = 560 / short
            img = img.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS)
            img = img.filter(ImageFilter.UnsharpMask(radius=2.0, percent=60, threshold=2))
            gray = img.convert("L")
        w, h = img.size
        box = (round(w * 0.02), round(h * 0.02), round(w * 0.98), round(h * 0.98))
        for ch in [c.strip() for c in args.chars.split(",")]:
            out = (cut_chroma_cell(img, box, args.chroma_threshold) if args.chroma
                   else cut_cell(gray, box, args.invert, args.threshold, args.contrast, args.clean))
            if out is None:
                print(f"跳过 {ch}（没找到墨迹，试试调 --contrast）")
                continue
            name = (f"{idx:02d}-" + (f"{args.script}-" if args.script else "") + ch
                    + (f"-{args.source}" if args.source else "") + ".png")
            out.save(os.path.join(OUT_DIR, name))
            print(f"✓ {name}")
            idx += 1
        return

    grid = split_block(img.size, args.rows, args.cols, rect, args.inset / 100)
    cells = [tuple(int(n) for n in c.split(":")) for c in args.cells.split(",")]
    chars = [c.strip() for c in args.chars.split(",")]
    if len(cells) != len(chars):
        sys.exit(f"--cells 有 {len(cells)} 个、--chars 有 {len(chars)} 个，数量对不上")

    idx = args.start or next_index()
    for (r, c), ch in zip(cells, chars):
        out = (cut_chroma_cell(img, grid[r - 1][c - 1], args.chroma_threshold) if args.chroma
               else cut_cell(gray, grid[r - 1][c - 1], args.invert, args.threshold, args.contrast, args.clean))
        if out is None:
            print(f"跳过 {r}:{c}（这格没找到墨迹，试试调 --threshold）")
            continue
        name = (f"{idx:02d}-" + (f"{args.script}-" if args.script else "") + ch
                    + (f"-{args.source}" if args.source else "") + ".png")
        out.save(os.path.join(OUT_DIR, name))
        print(f"✓ {name}  <- 格 {r}:{c}")
        idx += 1


if __name__ == "__main__":
    main()
