"""
pdf_proposta.py — Proposta de Crédito Estruturado.
Layout fiel à aba "Proposta Visual" da planilha modelo.
"""

import io
from datetime import datetime
from typing import List, Optional

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib.colors import HexColor, white, black
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, KeepTogether,
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT, TA_JUSTIFY

from optimizer import ResultadoOtimizacao, LinhaCarteira

AZUL       = HexColor("#1F3864")
AZUL_MED   = HexColor("#2F75B6")
AZUL_CLAR  = HexColor("#D6E4F0")
VERDE_CLAR = HexColor("#E2EFDA")
CINZA      = HexColor("#F5F5F5")
CINZA_B    = HexColor("#CCCCCC")
TEXTO      = HexColor("#2C2C2C")

W_PAGE = A4[0] - 4 * cm


def _r(v, d=2):
    try:
        f = float(v)
        s = f"{f:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return f"R$ {s}"
    except Exception:
        return "—"

def _pct(v, d=2):
    try:
        return f"{float(v)*100:.{d}f}%".replace(".", ",")
    except Exception:
        return "—"

def _n(v):
    try:
        return str(int(v))
    except Exception:
        return "—"

def _dt(v, full=False):
    try:
        return v.strftime("%d/%m/%Y") if full else v.strftime("%m/%Y")
    except Exception:
        return str(v)[:7]


def _estilos():
    b = getSampleStyleSheet()
    def p(name, **kw):
        return ParagraphStyle(name, parent=b["Normal"], **kw)
    return {
        "titulo":    p("T",  fontName="Helvetica-Bold", fontSize=20,
                        textColor=white, alignment=TA_CENTER, leading=26),
        "secao":     p("S",  fontName="Helvetica-Bold", fontSize=10,
                        textColor=AZUL, spaceBefore=10, spaceAfter=4),
        "label":     p("L",  fontName="Helvetica-Bold", fontSize=9,
                        textColor=AZUL),
        "corpo":     p("C",  fontName="Helvetica", fontSize=9,
                        textColor=TEXTO, leading=13),
        "rodape":    p("R",  fontName="Helvetica", fontSize=7.5,
                        textColor=HexColor("#888888"), alignment=TA_CENTER, leading=11),
        "disc":      p("D",  fontName="Helvetica-Oblique", fontSize=7.5,
                        textColor=HexColor("#777777"), leading=11, alignment=TA_JUSTIFY),
        "dir":       p("DR", fontName="Helvetica", fontSize=9,
                        textColor=TEXTO, alignment=TA_RIGHT),
        "centro":    p("CE", fontName="Helvetica", fontSize=9,
                        textColor=TEXTO, alignment=TA_CENTER),
        "intro":     p("I",  fontName="Helvetica-Oblique", fontSize=9,
                        textColor=TEXTO, leading=14, alignment=TA_JUSTIFY),
    }


def _th():
    return [
        ("BACKGROUND", (0, 0), (-1, 0), AZUL),
        ("TEXTCOLOR",  (0, 0), (-1, 0), white),
        ("FONTNAME",   (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE",   (0, 0), (-1, 0), 7.5),
        ("ALIGN",      (0, 0), (-1, 0), "CENTER"),
    ]

def _tb():
    return [
        ("FONTSIZE",   (0, 1), (-1, -1), 7.5),
        ("BOX",        (0, 0), (-1, -1), 0.4, CINZA_B),
        ("INNERGRID",  (0, 0), (-1, -1), 0.2, CINZA_B),
        ("ROWPADDING", (0, 0), (-1, -1), (5, 3, 5, 3)),
        ("VALIGN",     (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, CINZA]),
    ]

def _tot(row):
    return [
        ("BACKGROUND", (0, row), (-1, row), AZUL_CLAR),
        ("FONTNAME",   (0, row), (-1, row), "Helvetica-Bold"),
        ("TEXTCOLOR",  (0, row), (-1, row), AZUL),
    ]


def gerar_pdf(
    res: ResultadoOtimizacao,
    df_fluxo,
    nome_cliente: str = "",
    consultor: str = "Julio Cesar Santos",
    email_consultor: str = "",
    versao: str = "1",
    fidc_pct_display: float = 0.0,
    mostrar_carteira: bool = True,
    mostrar_fidc: bool = True,
) -> bytes:

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=2*cm, rightMargin=2*cm,
                            topMargin=1.5*cm, bottomMargin=2*cm,
                            title="Proposta de Crédito Estruturado")

    E     = _estilos()
    story = []
    data  = res.data_base

    # ── CABEÇALHO ─────────────────────────────────────────────────────────────
    cab = Table([[Paragraph("PROPOSTA DE CRÉDITO ESTRUTURADO", E["titulo"])]],
                colWidths=[W_PAGE])
    cab.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), AZUL),
        ("ROWPADDING", (0, 0), (-1, -1), (0, 16, 0, 16)),
    ]))
    story.append(cab)
    story.append(Spacer(1, 0.3*cm))

    # ── INFO ──────────────────────────────────────────────────────────────────
    info_data = [
        [Paragraph(f"<b>CLIENTE:</b>  {nome_cliente or '—'}", E["corpo"]),
         Paragraph(f"<b>DATA:</b>  {_dt(data)}", E["dir"])],
        [Paragraph(f"<b>CONSULTOR:</b>  {consultor}", E["corpo"]),
         Paragraph(f"<b>VERSÃO:</b>  {versao}", E["dir"])],
    ]
    if email_consultor:
        info_data.append([
            Paragraph(f"<b>CONTATO:</b>  {email_consultor}", E["corpo"]), Paragraph("", E["dir"])
        ])

    t_info = Table(info_data, colWidths=[W_PAGE * 0.65, W_PAGE * 0.35])
    t_info.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CINZA),
        ("BOX",        (0, 0), (-1, -1), 0.4, CINZA_B),
        ("ROWPADDING", (0, 0), (-1, -1), (8, 5, 8, 5)),
    ]))
    story.append(t_info)
    story.append(Spacer(1, 0.3*cm))

    # ── INTRO ─────────────────────────────────────────────────────────────────
    story.append(Paragraph(
        "A presente proposta tem como objetivo apresentar um modelo de Crédito Estruturado "
        "por meio de Consórcio Imobiliário Ademicon, baseado na seleção estratégica de grupos "
        "que atendem a critérios de menor custo efetivo total (TIR) e maior recorrência de contemplação.",
        E["intro"],
    ))
    story.append(Spacer(1, 0.3*cm))

    # ── RESUMO EXECUTIVO ──────────────────────────────────────────────────────
    story.append(Paragraph("Resumo Executivo", E["secao"]))
    story.append(HRFlowable(width=W_PAGE, thickness=1.5, color=AZUL, spaceAfter=6))

    n_fx = sum(l.qtde_cotas for l in res.carteira if "Fixo" in l.modo_lance)
    n_ll = sum(l.qtde_cotas for l in res.carteira if l.modo_lance == "Lance Livre")
    n_fl = sum(l.qtde_cotas for l in res.carteira if "Limitado" in l.modo_lance)
    tipo_lance_txt = []
    if n_ll: tipo_lance_txt.append(f"Lance Livre: {n_ll}")
    if n_fx: tipo_lance_txt.append(f"Lance Fixo: {n_fx}")
    if n_fl: tipo_lance_txt.append(f"Lance Limitado: {n_fl}")

    resumo = [
        ["INDICADOR", "VALOR", "INDICADOR", "VALOR"],
        ["Crédito Líquido", _r(res.credito_liq_total, 2),
         "Quantidade de Cotas", _n(res.num_cotas)],
        ["Prazo Médio (meses)", _n(res.prazo_medio),
         "Distribuição de Tranches", f"meses {res.meses_tranche}"],
        ["Parcela Inicial (pré)", _r(res.parcela_pre_total, 2),
         "Parcela Final (pós)", _r(res.parcela_pos_total, 2)],
        ["Taxa Estática Mensal", _pct(res.tir_estatica, 4),
         "TIR Mensal", _pct(res.tir_mensal, 4)],
        ["TIR Anual", _pct(res.tir_anual, 2),
         "Tipo de Lance", " · ".join(tipo_lance_txt) if tipo_lance_txt else "—"],
    ]
    if fidc_pct_display > 0:
        resumo.append(["Fee FIDC", _r(res.fidc_fee_total, 2),
                        f"Taxa FIDC ({_pct(fidc_pct_display, 0)})", "sobre o lance livre"])

    cw = [W_PAGE * 0.28, W_PAGE * 0.22, W_PAGE * 0.28, W_PAGE * 0.22]
    t_res = Table(resumo, colWidths=cw, repeatRows=1)
    t_res.setStyle(TableStyle(_th() + _tb() + [
        ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 1), (2, -1), "Helvetica-Bold"),
        ("TEXTCOLOR", (0, 1), (0, -1), AZUL),
        ("TEXTCOLOR", (2, 1), (2, -1), AZUL),
        ("ALIGN", (1, 1), (1, -1), "RIGHT"),
        ("ALIGN", (3, 1), (3, -1), "RIGHT"),
    ]))
    story.append(t_res)
    story.append(Spacer(1, 0.35*cm))

    # ── FLUXO DAS CONTEMPLAÇÕES ───────────────────────────────────────────────
    story.append(Paragraph("Fluxo das Contemplações", E["secao"]))
    story.append(HRFlowable(width=W_PAGE, thickness=1.5, color=AZUL, spaceAfter=6))

    fl_h = ["Mês", "Parcela Mensal", "Contemplações", "Crédito Líquido", "Crédito Acumulado"]
    fl_rows = [fl_h]

    for _, row in df_fluxo.iterrows():
        cred = row['cred_lib']
        acum = row['cred_acum']
        contemp = int(row['contempladas'])
        fl_rows.append([
            _dt(row['data']),
            _r(row['parcela'], 2),
            _n(contemp) if contemp > 0 else "—",
            _r(cred, 2) if cred > 0 else "—",
            _r(acum, 2) if acum > 0 else "—",
        ])

    cw_fl = [W_PAGE * 0.16, W_PAGE * 0.22, W_PAGE * 0.14, W_PAGE * 0.24, W_PAGE * 0.24]
    fl_style = _th() + _tb() + [
        ("ALIGN", (0, 1), (2, -1), "CENTER"),
        ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
    ]
    # Destacar meses com contemplação em verde
    for i, row_d in enumerate(fl_rows[1:], 1):
        if row_d[2] not in ("—", "0", ""):
            fl_style.append(("BACKGROUND", (0, i), (-1, i), VERDE_CLAR))

    t_fl = Table(fl_rows, colWidths=cw_fl, repeatRows=1)
    t_fl.setStyle(TableStyle(fl_style))
    story.append(KeepTogether(t_fl))
    story.append(Spacer(1, 0.35*cm))

    # ── CARTEIRA (opcional) ────────────────────────────────────────────────────
    if mostrar_carteira:
        story.append(Paragraph("Carteira de Grupos", E["secao"]))
        story.append(HRFlowable(width=W_PAGE, thickness=1.5, color=AZUL, spaceAfter=6))

        cart_h = ["Grupo", "Modo", "Cotas", "Crédito", "Prazo",
                  "Lance (R$)", "Créd. Liq./cota", "Créd. Liq. Total",
                  "Parcela Pós", "TIR"]
        if fidc_pct_display > 0:
            cart_h.insert(6, "FIDC/cota")

        cart_rows = [cart_h]
        for l in res.carteira:
            r = [
                str(l.grupo), l.modo_lance, _n(l.qtde_cotas),
                _r(l.credito, 0), f"{l.prazo_atual}m",
                _r(l.lance_total_R, 0),
            ]
            if fidc_pct_display > 0:
                r.append(_r(l.fidc_fee_cota, 0))
            r += [
                _r(l.credito_liq_cota, 0),
                _r(l.credito_liq_total, 0),
                _r(l.nova_parcela, 2),
                _pct(l.custo_mensal, 4),
            ]
            cart_rows.append(r)

        # Linha de total
        tot = ["TOTAL", "", _n(res.num_cotas), "", "",
               _r(sum(l.lance_total_R * l.qtde_cotas for l in res.carteira), 0)]
        if fidc_pct_display > 0:
            tot.append(_r(res.fidc_fee_total, 0))
        tot += ["", _r(res.credito_liq_total, 0), "", ""]
        cart_rows.append(tot)
        last = len(cart_rows) - 1

        n_cols = len(cart_h)
        unit = W_PAGE / n_cols
        cw_c = [unit] * n_cols

        t_c = Table(cart_rows, colWidths=cw_c, repeatRows=1)
        t_c.setStyle(TableStyle(_th() + _tb() + _tot(last) + [
            ("FONTSIZE", (0, 0), (-1, -1), 7),
        ]))
        story.append(KeepTogether(t_c))
        story.append(Spacer(1, 0.35*cm))

    # ── TEXTO FIDC ────────────────────────────────────────────────────────────
    if mostrar_fidc and fidc_pct_display > 0:
        story.append(HRFlowable(width=W_PAGE, thickness=0.4, color=CINZA_B, spaceAfter=6))
        story.append(Paragraph(
            f"O Crédito Líquido apresentado nesta proposta considera a utilização de um FIDC "
            f"parceiro para o financiamento do lance ({_pct(fidc_pct_display, 0)} sobre o lance livre). "
            f"O fee total do FIDC é de {_r(res.fidc_fee_total, 2)}, já descontado do crédito líquido apresentado. "
            f"Grupos com Lance Fixo ou Limitado (embutido) não utilizam FIDC.",
            E["intro"],
        ))
        story.append(Spacer(1, 0.3*cm))

    # ── DISCLAIMER ────────────────────────────────────────────────────────────
    story.append(HRFlowable(width=W_PAGE, thickness=0.4, color=CINZA_B, spaceAfter=8))
    story.append(Paragraph(
        "As simulações contidas nesta proposta foram elaboradas com base nas condições de mercado "
        "e na disponibilidade de grupos vigentes na data de sua geração, podendo apresentar "
        "variações no momento da contratação. As contemplações projetadas têm como base médias "
        "históricas de desempenho e estratégias de lance, <b>sem configurar garantia ou promessa "
        "de contemplação</b>. Trata-se de material ilustrativo, não vinculante.",
        E["disc"],
    ))
    story.append(Spacer(1, 0.5*cm))

    # ── ASSINATURA ────────────────────────────────────────────────────────────
    ass = Table([
        ["", Paragraph(f"<b>{consultor}</b><br/>Gerente de Crédito Estruturado<br/>Ademicon Faria Lima",
                       E["centro"])],
        ["", Paragraph(f"____________________________<br/>Gerado em {_dt(data, full=True)}", E["rodape"])],
    ], colWidths=[W_PAGE * 0.5, W_PAGE * 0.5])
    ass.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                              ("ROWPADDING", (0, 0), (-1, -1), (0, 4, 0, 4))]))
    story.append(ass)

    doc.build(story)
    buf.seek(0)
    return buf.getvalue()
