"""One report definition, three outputs: a designed Excel workbook, a branded PDF and a plain CSV.

A Report holds KPI tiles, tables and chart specs. Builders live in report_data.py; the web and the app
both download through core.export_views. Everything carries the CircularAI logo and tagline."""

import csv
import io
import os
import re
from dataclasses import dataclass, field
from datetime import date, datetime

from django.conf import settings
from django.http import HttpResponse

BRAND = 'CircularAI'
TAGLINE = 'Turn waste into value'
# Palette (same family as the website): deep green, teal, gold.
DK, GREEN, TEAL, GOLD = '0B2A22', '0F3D33', '17C3B2', 'E9B23B'
BAND, INK, MUTED, LINE = 'EEF5F2', '10231D', '5B6B66', 'C9D8D2'
GOOD, WARN, BAD = ('D8F3E4', '1E7B4A'), ('FFF1CC', '8A6100'), ('FADADA', '9B2C2C')
STATUS_GOOD = {'paid', 'received', 'retained', 'success', 'delivered', 'collected', 'resolved', 'complete', 'completed', 'active', 'approved', 'verified', 'installed'}
STATUS_WARN = {'owed', 'pending', 'open', 'requested', 'in progress', 'processing', 'on hold', 'assigned'}
STATUS_BAD = {'failed', 'cancelled', 'canceled', 'critical', 'error', 'refused', 'rejected', 'suspended', 'broken', 'overdue'}


@dataclass
class Table:
    title: str
    cols: list  # (header, kind, width) kind: text int money kg pct date datetime status
    rows: list
    totals: tuple = ()  # indexes of columns that get a SUM row
    sheet: str = ''


@dataclass
class Chart:
    kind: str  # bar hbar donut line
    title: str
    table: int = 0
    label: int = 0
    value: int = 1
    rows: int = 10


@dataclass
class Report:
    key: str
    title: str
    subtitle: str = ''
    kpis: list = field(default_factory=list)  # (label, value, kind, note)
    tables: list = field(default_factory=list)
    charts: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    by: str = ''


def _logo():
    for p in (os.path.join(settings.BASE_DIR, 'static', 'img', 'icon-192.png'),):
        if os.path.exists(p):
            return p
    return None


def _clean(v):
    if isinstance(v, datetime) and v.tzinfo is not None:
        from django.utils import timezone

        v = timezone.localtime(v).replace(tzinfo=None)
    return v


def human(kind, v):
    """Text for a value in PDF and on the page."""
    v = _clean(v)
    if v is None or v == '':
        return ''
    try:
        if kind == 'money':
            return f'KES {float(v):,.0f}'
        if kind == 'kg':
            return f'{float(v):,.1f}'
        if kind == 'int':
            return f'{int(round(float(v))):,}'
        if kind == 'pct':
            return f'{float(v):.1f}%'
        if kind == 'date' and hasattr(v, 'strftime'):
            return v.strftime('%d %b %Y')
        if kind == 'datetime' and hasattr(v, 'strftime'):
            return v.strftime('%d %b %Y %H:%M')
    except (TypeError, ValueError):
        pass
    return str(v)


def _status_colors(v):
    s = str(v).strip().lower()
    if s in STATUS_GOOD:
        return GOOD
    if s in STATUS_BAD:
        return BAD
    if s in STATUS_WARN:
        return WARN
    return None


def stamp(rep, user=None):
    from django.utils import timezone

    return f"Generated {timezone.localtime().strftime('%d %b %Y, %H:%M')}" + (f' by {rep.by}' if rep.by else '')


# --------------------------------------------------------------------------------------------- CSV
def to_csv(rep, which=0):
    out = io.StringIO()
    out.write('\ufeff')  # lets Excel read UTF-8 correctly
    w = csv.writer(out)
    if not rep.tables:
        w.writerow(['metric', 'value'])
        for k in rep.kpis:
            w.writerow([k[0], k[1]])
    else:
        t = rep.tables[min(which, len(rep.tables) - 1)]
        w.writerow([c[0] for c in t.cols])
        for r in t.rows:
            w.writerow([_clean(x) if not isinstance(_clean(x), datetime) else _clean(x).isoformat(timespec='seconds') for x in r])
    return out.getvalue().encode('utf-8')


# ------------------------------------------------------------------------------------------- Excel
def to_xlsx(rep):
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, DoughnutChart, LineChart, Reference
    from openpyxl.chart.label import DataLabelList
    from openpyxl.drawing.image import Image as XLImage
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    fill = lambda c: PatternFill('solid', fgColor=c)
    thin = Side(style='thin', color=LINE)
    wb = Workbook()
    ws = wb.active
    ws.title = 'Summary'
    logo = _logo()
    NCOL = 12

    def banner(sh, ncols, title, sub):
        for r in range(1, 6):
            sh.row_dimensions[r].height = 22
            for c in range(1, ncols + 1):
                sh.cell(r, c).fill = fill(DK)
        for c in range(1, ncols + 1):  # thin gold rule under the banner
            sh.cell(6, c).fill = fill(GOLD)
        sh.row_dimensions[6].height = 4
        if logo:
            img = XLImage(logo)
            img.width = img.height = 74
            sh.add_image(img, 'A1')
        sh.cell(1, 3, BRAND).font = Font(name='Calibri', size=22, bold=True, color='FFFFFF')
        sh.cell(2, 3, TAGLINE).font = Font(name='Calibri', size=11, italic=True, color=GOLD)
        t = sh.cell(4, 3, title.upper())
        t.font = Font(name='Calibri', size=18, bold=True, color='FFFFFF')
        s = sh.cell(5, 3, sub)
        s.font = Font(name='Calibri', size=10, color='BFD8CF')
        g = sh.cell(1, ncols, stamp(rep))
        g.font = Font(name='Calibri', size=9, color='BFD8CF')
        g.alignment = Alignment(horizontal='right')

    def footer(sh, row, ncols):
        for c in range(1, ncols + 1):
            sh.cell(row, c).fill = fill(DK)
            sh.cell(row + 1, c).fill = fill(DK)
        sh.row_dimensions[row].height = 20
        sh.row_dimensions[row + 1].height = 20
        sh.merge_cells(start_row=row, start_column=1, end_row=row + 1, end_column=ncols)
        c = sh.cell(row, 1, f'Thank you for working with {BRAND}   ·   {TAGLINE}')
        c.font = Font(name='Calibri', size=11, bold=True, color='FFFFFF')
        c.alignment = Alignment(horizontal='center', vertical='center')

    def page(sh, title_rows=None):
        sh.sheet_view.showGridLines = False
        sh.page_setup.orientation = 'landscape'
        sh.page_setup.paperSize = 9
        sh.sheet_properties.pageSetUpPr.fitToPage = True
        sh.page_setup.fitToWidth = 1
        sh.page_setup.fitToHeight = 0
        sh.print_options.horizontalCentered = True
        if title_rows:
            sh.print_title_rows = title_rows
        sh.oddFooter.left.text = f'{BRAND}  ·  {TAGLINE}'
        sh.oddFooter.center.text = rep.title
        sh.oddFooter.right.text = 'Page &P of &N'

    # ---- data sheets first (charts point at them), summary is moved to the front afterwards
    sheets = []
    for i, t in enumerate(rep.tables):
        name = re.sub(r'[\[\]\\/*?:]', '', t.sheet or t.title)[:28] or f'Data {i + 1}'
        sh = wb.create_sheet(name)
        ncols = max(len(t.cols), 6)
        banner(sh, ncols, t.title, rep.subtitle or rep.title)
        HR = 8
        sh.row_dimensions[7].height = 8
        sh.row_dimensions[HR].height = 26
        for j, (h, kind, w) in enumerate(t.cols, start=1):
            sh.column_dimensions[chr(64 + j) if j < 27 else 'Z'].width = w
            c = sh.cell(HR, j, h)
            c.font = Font(name='Calibri', size=11, bold=True, color='FFFFFF')
            c.fill = fill(GREEN)
            c.alignment = Alignment(horizontal='left' if kind in ('text', 'status') else 'right', vertical='center', wrap_text=True)
            c.border = Border(bottom=Side(style='thick', color=GOLD))
        fmts = {'money': '"KES" #,##0', 'kg': '#,##0.0', 'int': '#,##0', 'pct': '0.0"%"', 'date': 'dd mmm yyyy', 'datetime': 'dd mmm yyyy hh:mm'}
        for r, row in enumerate(t.rows, start=HR + 1):
            band = BAND if (r - HR) % 2 == 0 else 'FFFFFF'
            for j, (h, kind, w) in enumerate(t.cols, start=1):
                v = _clean(row[j - 1])
                c = sh.cell(r, j, v)
                c.font = Font(name='Calibri', size=10, color=INK)
                c.fill = fill(band)
                c.border = Border(bottom=thin)
                if kind in fmts:
                    c.number_format = fmts[kind]
                    c.alignment = Alignment(horizontal='right')
                else:
                    c.alignment = Alignment(horizontal='left', vertical='top', indent=1, wrap_text=(kind == 'text' and w >= 40))
                if kind == 'status':
                    col = _status_colors(v)
                    if col:
                        c.fill, c.font = fill(col[0]), Font(name='Calibri', size=10, bold=True, color=col[1])
                    c.alignment = Alignment(horizontal='center')
        last = HR + len(t.rows)
        nxt = last + 1
        if t.totals and t.rows:
            for j in range(1, len(t.cols) + 1):
                c = sh.cell(nxt, j)
                c.fill = fill(BAND)
                c.border = Border(top=Side(style='medium', color=GREEN))
                c.font = Font(name='Calibri', size=11, bold=True, color=INK)
            sh.cell(nxt, 1, 'Total')
            for j in t.totals:
                L = chr(64 + j + 1)
                c = sh.cell(nxt, j + 1, f'=SUM({L}{HR + 1}:{L}{last})')
                c.number_format = fmts.get(t.cols[j][1], '#,##0')
                c.alignment = Alignment(horizontal='right')
            nxt += 1
        if not t.rows:
            sh.cell(HR + 1, 1, 'No records for this report yet.').font = Font(italic=True, color=MUTED)
            nxt = HR + 2
        sh.freeze_panes = sh.cell(HR + 1, 1)
        if t.rows:
            sh.auto_filter.ref = f'A{HR}:{chr(64 + len(t.cols))}{last}'
        footer(sh, nxt + 2, ncols)
        page(sh, f'{HR}:{HR}')
        sheets.append((sh, HR, len(t.rows)))

    # ---- summary
    banner(ws, NCOL, rep.title, rep.subtitle or 'Summary')
    for c in range(1, NCOL + 1):
        ws.column_dimensions[chr(64 + c)].width = 12.5
    ws.row_dimensions[7].height = 10
    row = 8
    if rep.kpis:
        per = NCOL // min(len(rep.kpis), 4)
        for i, k in enumerate(rep.kpis[:4]):
            c0 = 1 + i * per
            for rr in (row, row + 1, row + 2):
                for cc in range(c0, c0 + per - 0):
                    ws.cell(rr, cc).fill = fill(BAND)
            for cc in range(c0, c0 + per):
                ws.cell(row, cc).border = Border(top=Side(style='thick', color=GOLD))
            ws.merge_cells(start_row=row, start_column=c0, end_row=row, end_column=c0 + per - 1)
            ws.merge_cells(start_row=row + 1, start_column=c0, end_row=row + 1, end_column=c0 + per - 1)
            ws.merge_cells(start_row=row + 2, start_column=c0, end_row=row + 2, end_column=c0 + per - 1)
            a = ws.cell(row, c0, str(k[0]).upper())
            a.font = Font(name='Calibri', size=9, bold=True, color=MUTED)
            a.alignment = Alignment(horizontal='left', indent=1, vertical='center')
            b = ws.cell(row + 1, c0, human(k[2], k[1]) if k[2] in ('money', 'pct') else k[1])
            b.font = Font(name='Calibri', size=22, bold=True, color=GREEN)
            b.alignment = Alignment(horizontal='left', indent=1, vertical='center')
            if k[2] in ('int', 'kg'):
                b.number_format = '#,##0.0' if k[2] == 'kg' else '#,##0'
            n = ws.cell(row + 2, c0, k[3] if len(k) > 3 else '')
            n.font = Font(name='Calibri', size=9, color=MUTED)
            n.alignment = Alignment(horizontal='left', indent=1, vertical='center')
        ws.row_dimensions[row].height = 20
        ws.row_dimensions[row + 1].height = 34
        ws.row_dimensions[row + 2].height = 18
        row += 4
    ci = 0
    for ch in rep.charts[:6]:
        sh, HR, n = sheets[ch.table]
        if n == 0:
            continue
        m = min(n, ch.rows)
        cats = Reference(sh, min_col=ch.label + 1, min_row=HR + 1, max_row=HR + m)
        vals = Reference(sh, min_col=ch.value + 1, min_row=HR, max_row=HR + m)
        if ch.kind == 'donut':
            c = DoughnutChart()
            c.holeSize = 55
            c.dataLabels = DataLabelList()
            c.dataLabels.showPercent = True
            c.dataLabels.showVal = False
            c.dataLabels.showCatName = False
            c.dataLabels.showSerName = False
            c.dataLabels.showLegendKey = False
        elif ch.kind == 'line':
            c = LineChart()
        else:
            c = BarChart()
            c.type = 'bar' if ch.kind == 'hbar' else 'col'
            c.legend = None
        c.add_data(vals, titles_from_data=True)
        c.set_categories(cats)
        c.title = ch.title
        c.roundedCorners = False
        c.width, c.height = 15.2, 7.6
        if ch.kind not in ('donut',):
            s = c.series[0]
            s.graphicalProperties.solidFill = TEAL if ch.kind != 'line' else GOLD
            s.graphicalProperties.line.solidFill = TEAL if ch.kind != 'line' else GOLD
            c.y_axis.delete = False
            c.x_axis.delete = False
            c.y_axis.majorGridlines.spPr = None
        else:
            from openpyxl.chart.series import DataPoint

            pal = [TEAL, GOLD, GREEN, '3B82F6', 'D9534F', '7C5CBF', '22A36B', 'F59E0B', '64748B', 'EC4899']
            for idx in range(m):
                pt = DataPoint(idx=idx)
                pt.graphicalProperties.solidFill = pal[idx % len(pal)]
                c.series[0].dPt.append(pt)
            if c.legend:
                c.legend.overlay = False
        if c.title is not None and hasattr(c.title, 'overlay'):
            c.title.overlay = False
        ws.add_chart(c, f'{"A" if ci % 2 == 0 else "G"}{row}')
        ci += 1
        if ci % 2 == 0:
            row += 17
    if ci % 2 == 1:
        row += 17
    if rep.notes:
        ws.cell(row, 1, 'NOTES').font = Font(name='Calibri', size=10, bold=True, color=GREEN)
        for i, n in enumerate(rep.notes, start=1):
            ws.merge_cells(start_row=row + i, start_column=1, end_row=row + i, end_column=NCOL)
            c = ws.cell(row + i, 1, n)
            c.font = Font(name='Calibri', size=10, color=MUTED)
            c.alignment = Alignment(wrap_text=True, vertical='top')
            ws.row_dimensions[row + i].height = 28
        row += len(rep.notes) + 2
    footer(ws, row + 1, NCOL)
    page(ws)
    ws.sheet_properties.tabColor = GOLD
    wb.properties.title = rep.title
    wb.properties.creator = BRAND
    wb.properties.subject = TAGLINE
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# -------------------------------------------------------------------------------------------- PDF
def to_pdf(rep):
    from reportlab.graphics.charts.barcharts import HorizontalBarChart, VerticalBarChart
    from reportlab.graphics.charts.piecharts import Pie
    from reportlab.graphics.shapes import Drawing
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas as cv
    from reportlab.platypus import BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, Table as RT, TableStyle

    hx = lambda s: colors.HexColor('#' + s)
    wide = any(len(t.cols) > 6 for t in rep.tables)
    size = landscape(A4) if wide else A4
    W, H = size
    logo = _logo()

    class Numbered(cv.Canvas):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._pages = []

        def showPage(self):
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            n = len(self._pages)
            for st in self._pages:
                self.__dict__.update(st)
                self.setFont('Helvetica', 8)
                self.setFillColor(hx(MUTED))
                self.drawRightString(W - 14 * mm, 9 * mm, f'Page {self._pageNumber} of {n}')
                super().showPage()
            super().save()

    def decorate(c, doc):
        c.saveState()
        c.setFillColor(hx(DK))
        c.rect(0, H - 30 * mm, W, 30 * mm, stroke=0, fill=1)
        c.setFillColor(hx(GOLD))
        c.rect(0, H - 31.2 * mm, W, 1.2 * mm, stroke=0, fill=1)
        if logo:
            c.drawImage(logo, 14 * mm, H - 26 * mm, 20 * mm, 20 * mm, mask='auto')
        c.setFillColor(colors.white)
        c.setFont('Helvetica-Bold', 18)
        c.drawString(38 * mm, H - 14 * mm, BRAND)
        c.setFillColor(hx(GOLD))
        c.setFont('Helvetica-Oblique', 9)
        c.drawString(38 * mm, H - 20 * mm, TAGLINE)
        c.setFillColor(colors.white)
        c.setFont('Helvetica-Bold', 13)
        c.drawRightString(W - 14 * mm, H - 14 * mm, rep.title.upper())
        c.setFillColor(hx('BFD8CF'))
        c.setFont('Helvetica', 8)
        c.drawRightString(W - 14 * mm, H - 20 * mm, stamp(rep))
        c.setStrokeColor(hx(LINE))
        c.line(14 * mm, 14 * mm, W - 14 * mm, 14 * mm)
        c.setFillColor(hx(MUTED))
        c.setFont('Helvetica', 8)
        c.drawString(14 * mm, 9 * mm, f'{BRAND}  ·  {TAGLINE}')
        c.restoreState()

    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=size, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=36 * mm, bottomMargin=18 * mm,
                          title=rep.title, author=BRAND, subject=TAGLINE)
    doc.addPageTemplates([PageTemplate(id='p', frames=[Frame(14 * mm, 18 * mm, W - 28 * mm, H - 54 * mm, id='f', leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)], onPage=decorate)])
    usable = W - 28 * mm
    h2 = ParagraphStyle('h2', fontName='Helvetica-Bold', fontSize=12, textColor=hx(GREEN), spaceBefore=10, spaceAfter=5)
    sub = ParagraphStyle('sub', fontName='Helvetica', fontSize=9, textColor=hx(MUTED), spaceAfter=6)
    cell = ParagraphStyle('cell', fontName='Helvetica', fontSize=8, leading=10, textColor=hx(INK))
    story = []
    if rep.subtitle:
        story.append(Paragraph(rep.subtitle, sub))
    if rep.kpis:
        ks = rep.kpis[:4]
        w = usable / len(ks)
        lab = ParagraphStyle('kl', fontName='Helvetica-Bold', fontSize=7.5, textColor=hx(MUTED))
        val = ParagraphStyle('kv', fontName='Helvetica-Bold', fontSize=14, leading=17, textColor=hx(GREEN))
        nt = ParagraphStyle('kn', fontName='Helvetica', fontSize=7.5, textColor=hx(MUTED))
        cells = [[[Paragraph(str(k[0]).upper(), lab), Paragraph(human(k[2], k[1]), val), Paragraph(k[3] if len(k) > 3 else '', nt)] for k in ks]]
        t = RT(cells, colWidths=[w] * len(ks))
        t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), hx(BAND)), ('LINEABOVE', (0, 0), (-1, 0), 2.2, hx(GOLD)), ('LINEAFTER', (0, 0), (-2, -1), 3, colors.white),
                               ('LEFTPADDING', (0, 0), (-1, -1), 9), ('TOPPADDING', (0, 0), (-1, -1), 7), ('BOTTOMPADDING', (0, 0), (-1, -1), 8), ('VALIGN', (0, 0), (-1, -1), 'TOP')]))
        story += [t, Spacer(1, 6)]
    pal = [hx(TEAL), hx(GOLD), hx(GREEN), hx('3B82F6'), hx('D9534F'), hx('7C5CBF'), hx('22A36B'), hx('F59E0B'), hx('64748B'), hx('EC4899')]
    drawings = []
    for ch in rep.charts[:6]:
        t = rep.tables[ch.table]
        rows = t.rows[: ch.rows]
        if not rows:
            continue
        d = Drawing(usable / 2 - 4, 150)
        labels = [str(r[ch.label])[:14] for r in rows]
        data = [float(r[ch.value] or 0) for r in rows]
        if ch.kind == 'donut':
            p = Pie()
            p.x, p.y, p.width, p.height = 20, 15, 115, 115
            p.data, p.labels = data, [f'{l}' for l in labels]
            p.labels = None
            p.slices.strokeColor = colors.white
            for i in range(len(data)):
                p.slices[i].fillColor = pal[i % len(pal)]
            d.add(p)
            from reportlab.graphics.charts.legends import Legend

            lg = Legend()
            lg.x, lg.y, lg.alignment = 150, 120, 'right'
            lg.fontSize, lg.dy, lg.dx, lg.deltay = 7, 6, 6, 3
            tot_ = sum(data) or 1
            lg.colorNamePairs = [(pal[i % len(pal)], f'{labels[i]}  {data[i] / tot_ * 100:.0f}%') for i in range(len(data))]
            d.add(lg)
        else:
            b = HorizontalBarChart() if ch.kind == 'hbar' else VerticalBarChart()
            b.x, b.y, b.width, b.height = 38, 26, usable / 2 - 60, 100
            b.data = [data]
            b.bars[0].fillColor = hx(TEAL)
            b.bars.strokeColor = None
            (b.valueAxis if ch.kind != 'hbar' else b.valueAxis).labels.fontSize = 6
            b.categoryAxis.categoryNames = labels
            b.categoryAxis.labels.fontSize = 6
            b.categoryAxis.labels.angle = 0 if ch.kind == 'hbar' else 30
            b.categoryAxis.labels.boxAnchor = 'e' if ch.kind == 'hbar' else 'ne'
            b.valueAxis.valueMin = 0
            d.add(b)
        drawings.append([Paragraph(ch.title, h2), d])
    for i in range(0, len(drawings), 2):
        pair = drawings[i:i + 2]
        cells = [[[x for x in item] for item in pair]]
        t = RT(cells, colWidths=[usable / 2] * len(pair))
        t.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0)]))
        story.append(t)
    for t in rep.tables:
        story.append(Paragraph(t.title, h2))
        if not t.rows:
            story.append(Paragraph('No records for this report yet.', sub))
            continue
        tot = sum(c[2] for c in t.cols) or 1
        widths = [usable * c[2] / tot for c in t.cols]
        data = [[Paragraph(f'<font color="white"><b>{c[0]}</b></font>', cell) for c in t.cols]]
        style = [('BACKGROUND', (0, 0), (-1, 0), hx(GREEN)), ('LINEBELOW', (0, 0), (-1, 0), 1.6, hx(GOLD)), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                 ('TOPPADDING', (0, 0), (-1, -1), 3.5), ('BOTTOMPADDING', (0, 0), (-1, -1), 3.5), ('LINEBELOW', (0, 1), (-1, -1), 0.3, hx(LINE))]
        for i, r in enumerate(t.rows, start=1):
            line = []
            for j, (h, kind, w) in enumerate(t.cols):
                txt = human(kind, r[j]).replace('&', '&amp;').replace('<', '&lt;')
                if kind in ('money', 'kg', 'int', 'pct', 'date', 'datetime'):
                    line.append(Paragraph(txt, ParagraphStyle('r', parent=cell, alignment=2)))
                else:
                    line.append(Paragraph(txt, cell))
                if kind == 'status':
                    col = _status_colors(r[j])
                    if col:
                        style.append(('BACKGROUND', (j, i), (j, i), hx(col[0])))
            if i % 2 == 0:
                style.append(('BACKGROUND', (0, i), (-1, i), hx(BAND)))
            data.append(line)
        if t.totals:
            tr = ['Total'] + [''] * (len(t.cols) - 1)
            for j in t.totals:
                tr[j] = human(t.cols[j][1], sum(float(r[j] or 0) for r in t.rows))
            data.append([Paragraph(f'<b>{x}</b>', ParagraphStyle('t', parent=cell, alignment=2 if k in t.totals else 0)) for k, x in enumerate(tr)])
            style += [('LINEABOVE', (0, -1), (-1, -1), 1.2, hx(GREEN)), ('BACKGROUND', (0, -1), (-1, -1), hx(BAND))]
        tb = RT(data, colWidths=widths, repeatRows=1)
        tb.setStyle(TableStyle(style))
        story.append(tb)
    for n in rep.notes:
        story.append(Paragraph(n, sub))
    story += [Spacer(1, 10), Paragraph(f'<b>Thank you for working with {BRAND}</b>  ·  {TAGLINE}', ParagraphStyle('end', parent=sub, alignment=1, textColor=hx(GREEN)))]
    doc.build(story, canvasmaker=Numbered)
    return buf.getvalue()


def respond(rep, fmt, filename=None):
    """HttpResponse for the chosen format: xlsx (default), pdf or csv."""
    from django.utils import timezone

    base = (filename or rep.key) + '-' + timezone.localdate().strftime('%Y-%m-%d')
    if fmt == 'pdf':
        body, ctype, ext = to_pdf(rep), 'application/pdf', 'pdf'
    elif fmt == 'csv':
        body, ctype, ext = to_csv(rep), 'text/csv; charset=utf-8', 'csv'
    else:
        body, ctype, ext = to_xlsx(rep), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'xlsx'
    r = HttpResponse(body, content_type=ctype)
    r['Content-Disposition'] = f'attachment; filename="CircularAI-{base}.{ext}"'
    r['Cache-Control'] = 'no-store'
    return r
