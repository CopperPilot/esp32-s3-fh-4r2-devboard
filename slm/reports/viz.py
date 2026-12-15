"""Tiny dependency-free HTML/SVG report helpers (tables, bar charts, line charts).

Colours are the validated default categorical palette of the dataviz guidelines
(fixed slot order, light + dark steps); text always uses text tokens; every mark
has a hover tooltip; every chart has a table next to it in the report.
"""
from __future__ import annotations

import html

SERIES_L = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
SERIES_D = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#0ca30c", "#9085e9", "#e66767"]

CSS = """
:root{color-scheme:light dark}
.viz-root{--surface:#fcfcfb;--surface2:#f4f3f0;--text:#0b0b0b;--text2:#52514e;--muted:#8a897f;--grid:#e4e3de;
%s font:15px/1.55 system-ui,-apple-system,Segoe UI,sans-serif;color:var(--text);background:var(--surface);
 max-width:1020px;margin:0 auto;padding:28px 22px 60px}
@media (prefers-color-scheme:dark){.viz-root{--surface:#1a1a19;--surface2:#242422;--text:#f0efec;--text2:#c3c2b7;
 --muted:#8f8e85;--grid:#383835;%s}}
body{margin:0;background:#fcfcfb}@media (prefers-color-scheme:dark){body{background:#1a1a19}}
h1{font-size:27px;margin:0 0 4px}h2{font-size:20px;margin:38px 0 8px;padding-top:14px;border-top:1px solid var(--grid)}
h3{font-size:16px;margin:22px 0 6px}p,li{color:var(--text2)}b,strong{color:var(--text)}
.sub{color:var(--muted);margin:0 0 18px}
table{border-collapse:collapse;width:100%%;font-size:13.5px;margin:10px 0 16px}
th,td{text-align:left;padding:6px 9px;border-bottom:1px solid var(--grid);vertical-align:top}
th{color:var(--text2);font-weight:600;background:var(--surface2)}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:14px 0}
.tile{background:var(--surface2);border-radius:8px;padding:12px 14px}.tile .v{font-size:24px;font-weight:650}
.tile .l{font-size:12.5px;color:var(--text2)}
.fig{margin:12px 0 6px}.fig .t{font-weight:600;font-size:14px;margin-bottom:2px}.fig .c{font-size:12.5px;color:var(--muted)}
svg text{fill:var(--text2);font:11.5px system-ui,sans-serif}svg .ax{stroke:var(--grid);stroke-width:1}
svg .val{fill:var(--text)}
.legend{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:12.5px;color:var(--text2);margin:4px 0}
.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px}
code,pre{font:12.5px ui-monospace,Menlo,monospace;background:var(--surface2);border-radius:4px}code{padding:1px 4px}
pre{padding:10px 12px;overflow-x:auto;color:var(--text)}
.chat{background:var(--surface2);border-radius:8px;padding:8px 12px;margin:6px 0;font-size:13.5px}
.chat .q{color:var(--text);font-weight:600}.chat .a{color:var(--text2)}
.ok{color:#0ca30c;font-weight:600}.bad{color:#d03b3b;font-weight:600}
.note{border-left:3px solid var(--s1);background:var(--surface2);padding:8px 12px;border-radius:0 6px 6px 0;margin:12px 0}
""" % ("".join(f"--s{i + 1}:{c};" for i, c in enumerate(SERIES_L)),
       "".join(f"--s{i + 1}:{c};" for i, c in enumerate(SERIES_D)))


def esc(s) -> str:
    return html.escape(str(s))


def page(title: str, subtitle: str, body: str) -> str:
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' "
            f"content='width=device-width,initial-scale=1'><title>{esc(title)}</title><style>{CSS}</style></head>"
            f"<body><div class='viz-root'><h1>{esc(title)}</h1><p class='sub'>{esc(subtitle)}</p>{body}</div></body></html>")


def tiles(items) -> str:
    return "<div class='tiles'>" + "".join(
        f"<div class='tile'><div class='v'>{esc(v)}</div><div class='l'>{esc(l)}</div></div>" for l, v in items) + "</div>"


def table(headers, rows, num_cols=()) -> str:
    h = "".join(f"<th class='{'n' if i in num_cols else ''}'>{esc(c)}</th>" for i, c in enumerate(headers))
    b = "".join("<tr>" + "".join(
        f"<td class='{'n' if i in num_cols else ''}'>{c if isinstance(c, Raw) else esc(c)}</td>"
        for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f"<table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>"


class Raw(str):
    """Marks a table cell as trusted HTML."""


def _fig(title, caption, svg, legend="") -> str:
    return (f"<div class='fig'><div class='t'>{esc(title)}</div>{legend}{svg}"
            f"<div class='c'>{esc(caption)}</div></div>")


def hbar(title, caption, labels, values, fmt="{:.0f}", vmax=None, width=760, slot=1) -> str:
    """Horizontal bars, one series (magnitude). Value is direct-labelled at the bar end."""
    lw, bh, gap = 190, 16, 6
    vmax = vmax or max(values) * 1.12 or 1
    H = len(labels) * (bh + gap) + 8
    pw = width - lw - 60
    parts = [f"<svg viewBox='0 0 {width} {H}' width='100%' role='img' aria-label='{esc(title)}'>",
             f"<line class='ax' x1='{lw}' y1='0' x2='{lw}' y2='{H}'/>"]
    for i, (l, v) in enumerate(zip(labels, values)):
        y = 4 + i * (bh + gap)
        w = max(1.5, pw * v / vmax)
        parts.append(f"<text x='{lw - 8}' y='{y + bh - 4}' text-anchor='end'>{esc(l)}</text>"
                     f"<rect x='{lw}' y='{y}' width='{w:.1f}' height='{bh}' rx='3' fill='var(--s{slot})'>"
                     f"<title>{esc(l)}: {fmt.format(v)}</title></rect>"
                     f"<text class='val' x='{lw + w + 6:.1f}' y='{y + bh - 4}'>{fmt.format(v)}</text>")
    parts.append("</svg>")
    return _fig(title, caption, "".join(parts))


def gbar(title, caption, labels, series: dict, fmt="{:.2f}", vmax=1.0, width=760) -> str:
    """Grouped horizontal bars: a few series (identity by fixed colour slot + legend)."""
    names = list(series)
    lw, bh, gap = 190, 11, 9
    gh = len(names) * (bh + 2)
    H = len(labels) * (gh + gap) + 8
    pw = width - lw - 60
    leg = "<div class='legend'>" + "".join(
        f"<span><i style='background:var(--s{j + 1})'></i>{esc(n)}</span>" for j, n in enumerate(names)) + "</div>"
    parts = [f"<svg viewBox='0 0 {width} {H}' width='100%' role='img' aria-label='{esc(title)}'>",
             f"<line class='ax' x1='{lw}' y1='0' x2='{lw}' y2='{H}'/>"]
    for i, l in enumerate(labels):
        y0 = 4 + i * (gh + gap)
        parts.append(f"<text x='{lw - 8}' y='{y0 + gh / 2 + 4:.0f}' text-anchor='end'>{esc(l)}</text>")
        for j, n in enumerate(names):
            v = series[n][i]
            y = y0 + j * (bh + 2)
            w = max(1.5, pw * v / vmax)
            parts.append(f"<rect x='{lw}' y='{y}' width='{w:.1f}' height='{bh}' rx='3' fill='var(--s{j + 1})'>"
                         f"<title>{esc(l)} / {esc(n)}: {fmt.format(v)}</title></rect>"
                         f"<text class='val' x='{lw + w + 5:.1f}' y='{y + bh - 1}'>{fmt.format(v)}</text>")
    parts.append("</svg>")
    return _fig(title, caption, "".join(parts), leg)


def line(title, caption, series: dict, xlabel="", ylabel="", ymin=None, ymax=None, fmt="{:.2f}",
         width=760, height=300) -> str:
    """Line chart, one y axis. series: name -> [(x, y)]. Legend + end-of-line direct labels (<=4 series)."""
    names = list(series)[:8]
    xs = [x for n in names for x, _ in series[n]]
    ys = [y for n in names for _, y in series[n]]
    x0, x1 = min(xs), max(xs)
    y0 = min(ys) if ymin is None else ymin
    y1 = max(ys) if ymax is None else ymax
    if y1 == y0:
        y1 = y0 + 1
    L, R, T, B = 48, 230 if len(names) <= 4 else 20, 10, 34
    pw, ph = width - L - R, height - T - B
    X = lambda x: L + pw * (x - x0) / max(1e-9, x1 - x0)
    Y = lambda y: T + ph * (1 - (y - y0) / (y1 - y0))
    parts = [f"<svg viewBox='0 0 {width} {height}' width='100%' role='img' aria-label='{esc(title)}'>"]
    for k in range(5):
        yv = y0 + (y1 - y0) * k / 4
        parts.append(f"<line class='ax' x1='{L}' y1='{Y(yv):.1f}' x2='{L + pw}' y2='{Y(yv):.1f}'/>"
                     f"<text x='{L - 6}' y='{Y(yv) + 4:.1f}' text-anchor='end'>{fmt.format(yv)}</text>")
    for k in range(5):
        xv = x0 + (x1 - x0) * k / 4
        parts.append(f"<text x='{X(xv):.1f}' y='{height - 14}' text-anchor='middle'>{xv:,.0f}</text>")
    parts.append(f"<text x='{L + pw / 2}' y='{height - 1}' text-anchor='middle'>{esc(xlabel)}</text>")
    ends = []
    for j, n in enumerate(names):
        pts = sorted(series[n])
        pts = [(x, min(max(y, y0), y1)) for x, y in pts]      # keep marks inside the plot area
        d = " ".join(f"{'M' if i == 0 else 'L'}{X(x):.1f},{Y(y):.1f}" for i, (x, y) in enumerate(pts))
        parts.append(f"<path d='{d}' fill='none' stroke='var(--s{j + 1})' stroke-width='2' stroke-linejoin='round'/>")
        for x, y in pts:
            parts.append(f"<circle cx='{X(x):.1f}' cy='{Y(y):.1f}' r='7' fill='transparent'>"
                         f"<title>{esc(n)} @ {x:,.0f}: {fmt.format(y)}</title></circle>")
        ends.append((Y(pts[-1][1]), n))
    if len(names) <= 4:
        ends.sort()
        last = -99
        for yy, n in ends:
            yy = max(yy, last + 13)
            last = yy
            parts.append(f"<text x='{L + pw + 6}' y='{yy + 4:.1f}'>{esc(n)}</text>")
    parts.append("</svg>")
    leg = "<div class='legend'>" + "".join(
        f"<span><i style='background:var(--s{j + 1})'></i>{esc(n)}</span>" for j, n in enumerate(names)) + "</div>"
    return _fig(title + (f" ({ylabel})" if ylabel else ""), caption, "".join(parts), leg if len(names) > 1 else "")


def chat(q, a, note="") -> str:
    return (f"<div class='chat'><div class='q'>&gt; {esc(q)}</div><div class='a'>{esc(a)}"
            f"{' <span class=c>' + note + '</span>' if note else ''}</div></div>")
