# -*- coding: utf-8 -*-
"""Standalone A4 papercraft layout builder (python3 + reportlab)."""
import json, math, os
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor, Color
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

pdfmetrics.registerFont(TTFont('DV', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'))
pdfmetrics.registerFont(TTFont('DVB', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'))

OUT = '/home/z/my-project/download/Maski'
CM = 28.3465
COLORS = {
    'orange': (0.78, 0.34, 0.09),
    'white': (0.93, 0.91, 0.86),
    'black': (0.13, 0.12, 0.11),
}
FONT = 'DV'
FONTB = 'DVB'


def tab_poly(a, b, width=0.55, inset=0.30):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L = math.hypot(dx, dy)
    if L < 2 * inset + 0.05:
        return None
    tx, ty = dx / L, dy / L
    nx, ny = ty, -tx
    p1 = (ax + tx * inset, ay + ty * inset)
    p2 = (bx - tx * inset, by - ty * inset)
    return [p1, p2, (p2[0] + nx * width, p2[1] + ny * width),
            (p1[0] + nx * width, p1[1] + ny * width)]


def draw_poly(c, pts, ox, oy, stroke=0.5, fill=None, dash=None):
    if not pts:
        return
    c.saveState()
    p = c.beginPath()
    p.moveTo((ox + pts[0][0]) * CM, (oy + pts[0][1]) * CM)
    for q in pts[1:]:
        p.lineTo((ox + q[0]) * CM, (oy + q[1]) * CM)
    p.close()
    if fill is not None:
        c.setFillColor(fill)
        c.drawPath(p, stroke=0, fill=1)
    if dash:
        c.setDash(*dash)
    c.setStrokeColor(HexColor('#1a1a1a'))
    c.setLineWidth(stroke)
    c.drawPath(p, stroke=1, fill=0)
    c.restoreState()


def draw_part(c, part, ox, oy, labels=True, tab_fill=None):
    col = COLORS.get(part['color'], (0.8, 0.8, 0.8))
    tint = Color(col[0], col[1], col[2], alpha=0.92)
    for loop in part['loops']:
        for i in range(len(loop) - 1):
            tb = tab_poly(loop[i], loop[i + 1])
            if tb:
                draw_poly(c, tb, ox, oy, stroke=0.3,
                          fill=tab_fill or Color(0.80, 0.78, 0.72, alpha=0.95))
    for loop in part['loops']:
        draw_poly(c, loop, ox, oy, stroke=0.55, fill=tint)
    for h in part['holes']:
        draw_poly(c, h, ox, oy, stroke=0.55, fill=Color(1, 1, 1))
    c.saveState()
    c.setStrokeColor(HexColor('#1a1a1a'))
    c.setLineWidth(0.35)
    c.setDash(2.4, 1.9)
    for a, b in part['creases']:
        c.line((ox + a[0]) * CM, (oy + a[1]) * CM,
               (ox + b[0]) * CM, (oy + b[1]) * CM)
    c.restoreState()
    if labels:
        x0, y0, x1, y1 = part['bounds']
        c.setFont(FONTB, 9)
        c.setFillColor(HexColor('#1a1a1a'))
        c.drawCentredString((ox + (x0 + x1) / 2) * CM, (oy + y0 - 0.85) * CM,
                            '№ ' + part['num'])


def header(c, title, sub, num):
    c.setFont(FONTB, 15)
    c.setFillColor(HexColor('#1a1a1a'))
    c.drawString(18 * mm, 285 * mm, title)
    c.setFont(FONT, 8.5)
    c.setFillColor(HexColor('#5a5a5a'))
    c.drawString(18 * mm, 280 * mm, sub)
    c.setFont(FONT, 8)
    c.drawRightString(192 * mm, 285 * mm, num)
    c.setStrokeColor(HexColor('#bbbbbb'))
    c.setLineWidth(0.4)
    c.line(18 * mm, 277 * mm, 192 * mm, 277 * mm)


def scale_bar(c, x, y):
    c.setLineWidth(0.4)
    c.setStrokeColor(HexColor('#1a1a1a'))
    for i in range(5):
        c.setFillColor(HexColor('#1a1a1a') if i % 2 == 0 else HexColor('#ffffff'))
        c.rect((x + i) * CM, y * CM, 1 * CM, 0.32 * CM, stroke=1, fill=1)
    c.setFont(FONT, 6.5)
    c.setFillColor(HexColor('#1a1a1a'))
    for i in range(6):
        c.drawCentredString((x + i) * CM, (y - 0.45) * CM, str(i))
    c.drawString((x + 5.3) * CM, (y - 0.02) * CM, 'см')


def legend(c, x, y):
    c.setFont(FONT, 7.5)
    c.setFillColor(HexColor('#1a1a1a'))
    c.setStrokeColor(HexColor('#1a1a1a'))
    c.setLineWidth(0.5)
    c.line(x * CM, y * CM, (x + 1.8) * CM, y * CM)
    c.drawString((x + 2.1) * CM, (y - 0.12) * CM, 'линия разреза')
    c.setDash(2.4, 1.9)
    c.line(x * CM, (y - 0.7) * CM, (x + 1.8) * CM, (y - 0.7) * CM)
    c.setDash()
    c.drawString((x + 2.1) * CM, (y - 0.82) * CM, 'линия сгиба')
    c.setFillColor(Color(0.80, 0.78, 0.72))
    c.rect(x * CM, (y - 1.4) * CM, 1.8 * CM, 0.45 * CM, stroke=1, fill=1)
    c.drawString((x + 2.1) * CM, (y - 1.35) * CM, 'клеевой клапан')


def pack(parts, top=26.0, left=2.2, right=18.8, gap=1.1):
    """simple shelf packing, returns list of (part, ox, oy)"""
    out = []
    y = top
    x = left
    row_h = 0
    for p in parts:
        x0, y0, x1, y1 = p['bounds']
        w = x1 - x0
        h = y1 - y0
        if x + w > right and x > left:
            x = left
            y -= row_h + gap
            row_h = 0
        if y - h < 3.2:
            break
        ox = x - x0
        oy = y - y1
        out.append((p, ox, oy))
        x += w + gap
        row_h = max(row_h, h)
    return out


def build():
    parts = {p['num']: p for p in json.load(open(os.path.join(OUT, 'parts_2d.json')))}
    steps = [os.path.join(OUT, 'step%d.png' % (i + 1)) for i in range(6)]
    c = Canvas(os.path.join(OUT, 'fox_mask_papercraft.pdf'), pagesize=A4)
    sheets = [
        ('Лист 1 из 5 · Деталь 1 — основа маски', ['1']),
        ('Лист 2 из 5 · Лобовая часть и белые детали морды', ['2', '3.1', '3.2']),
        ('Лист 3 из 5 · Уши', ['2.1', '2.2', '2.3', '2.4', '2.5', '2.8']),
        ('Лист 4 из 5 · Морда, нос и щёчная шерсть', ['3.3', '3.4', '2.9', '2.10', '3.5', '3.8', '3.9', '3.6', '3.7']),
    ]
    for idx, (sub, nums) in enumerate(sheets):
        header(c, 'МАСКА ЛИСЫ · ПАПЕРКРАФТ', sub, '%d / 5' % (idx + 1))
        placed = pack([parts[n] for n in nums], top=26.2, gap=1.0)
        got = [p['num'] for p, _, _ in placed]
        missing = [n for n in nums if n not in got]
        if missing:
            print('WARN missing on sheet', idx + 1, missing)
        for p, ox, oy in placed:
            draw_part(c, p, ox, oy)
        scale_bar(c, 2.2, 2.0)
        legend(c, 9.8, 2.8)
        c.showPage()

    # ---------------- sheet 5 : assembly
    header(c, 'МАСКА ЛИСЫ · ПАПЕРКРАФТ', 'Лист 5 из 5 · Схема сборки', '5 / 5')
    caps = ['Шаг 1. Основа: согнуть, склеить клапаны',
            'Шаг 2. Приклеить лобовую часть (деталь 2)',
            'Шаг 3. Собрать и приклеить уши (2.1—2.8)',
            'Шаг 4. Приклеить белые детали (3.1—3.4, 2.9, 2.10)',
            'Шаг 5. Собрать морду (3.5, 3.8) и нос (3.9)',
            'Шаг 6. Готово: вставить резинку']
    for i in range(6):
        col = i % 2
        row = i // 2
        x = 18 + col * 88
        y = 252 - row * 84
        img = steps[i]
        if os.path.exists(img):
            c.drawImage(img, x * mm, (y - 58) * mm, width=74 * mm, height=58 * mm,
                        preserveAspectRatio=True, anchor='c', mask='auto')
        c.setFillColor(HexColor('#1a1a1a'))
        c.setFont(FONT, 8.5)
        c.drawCentredString((x + 37) * mm, (y - 65) * mm, caps[i])
    c.setFont(FONT, 7.5)
    c.setFillColor(HexColor('#555555'))
    c.drawString(18 * mm, 12 * mm,
                 'Масштаб 1:1 · бумага 160—200 г/м² · клеевые клапаны подгибаются внутрь · резинка 5—7 мм крепится к боковым клапанам')
    c.showPage()
    c.save()
    print('PDF OK')


if __name__ == '__main__':
    build()
