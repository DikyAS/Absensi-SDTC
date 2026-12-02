"""Grafik SVG sederhana tanpa pustaka tambahan."""
import math
from html import escape

WARNA = ["#2E75B6", "#70AD47", "#FFC000", "#ED7D31", "#C00000", "#7030A0"]

def pie(items, ukuran=220):
    """items: [(label, nilai)]. Label pada irisan hanya persen; nama ada di legenda."""
    total = sum(v for _, v in items)
    r = ukuran / 2 - 6; cx = cy = ukuran / 2
    if total <= 0: return f'<svg viewBox="0 0 {ukuran} {ukuran}" width="{ukuran}" height="{ukuran}"><circle cx="{cx}" cy="{cy}" r="{r}" fill="#eee"/><text x="{cx}" y="{cy}" text-anchor="middle" font-size="12" fill="#777">Belum ada data</text></svg>'
    sudut, bagian, leg = -math.pi / 2, [], []
    for i, (lab, v) in enumerate(items):
        w = WARNA[i % len(WARNA)]
        if v > 0:
            a2 = sudut + 2 * math.pi * v / total
            if v == total: bagian.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{w}"/>')
            else:
                x1, y1, x2, y2 = cx + r * math.cos(sudut), cy + r * math.sin(sudut), cx + r * math.cos(a2), cy + r * math.sin(a2)
                bagian.append(f'<path d="M{cx},{cy} L{x1:.1f},{y1:.1f} A{r},{r} 0 {1 if a2 - sudut > math.pi else 0} 1 {x2:.1f},{y2:.1f} Z" fill="{w}"/>')
            if v / total >= 0.04:
                m = (sudut + a2) / 2; bagian.append(f'<text x="{cx + r * 0.62 * math.cos(m):.1f}" y="{cy + r * 0.62 * math.sin(m) + 4:.1f}" text-anchor="middle" font-size="12" font-weight="bold" fill="#fff">{v / total * 100:.0f}%</text>')
            sudut = a2
        leg.append(f'<span class="leg"><i style="background:{w}"></i>{escape(lab)}</span>')
    return f'<div class="pie"><svg viewBox="0 0 {ukuran} {ukuran}" width="{ukuran}" height="{ukuran}">{"".join(bagian)}</svg><div class="legenda">{"".join(leg)}</div></div>'

def batang(nilai, label, tinggi=180, lebar=520):
    """nilai 0..1 per label; label di atas batang berupa persen."""
    n = len(nilai); kiri, bawah, atas = 34, 24, 14; area_w = lebar - kiri - 8; area_h = tinggi - bawah - atas; lb = area_w / n
    s = [f'<svg viewBox="0 0 {lebar} {tinggi}" width="100%" style="max-width:{lebar}px">']
    for g in (0, .25, .5, .75, 1):
        y = atas + area_h * (1 - g); s.append(f'<line x1="{kiri}" y1="{y:.1f}" x2="{lebar - 8}" y2="{y:.1f}" stroke="#ddd"/><text x="{kiri - 4}" y="{y + 4:.1f}" text-anchor="end" font-size="9" fill="#666">{int(g * 100)}%</text>')
    for i, v in enumerate(nilai):
        h = area_h * v; x = kiri + i * lb + lb * 0.15; w = lb * 0.7
        s.append(f'<rect x="{x:.1f}" y="{atas + area_h - h:.1f}" width="{w:.1f}" height="{h:.1f}" fill="#2E75B6"/>')
        if v > 0: s.append(f'<text x="{x + w / 2:.1f}" y="{atas + area_h - h - 3:.1f}" text-anchor="middle" font-size="8.5" fill="#333">{v * 100:.0f}</text>')
        s.append(f'<text x="{x + w / 2:.1f}" y="{tinggi - 8}" text-anchor="middle" font-size="9.5" fill="#444">{escape(label[i])}</text>')
    s.append("</svg>"); return "".join(s)
