"""
extractor.py — Lê a planilha BASE GRUPOS atualizada.

Lance Livre:    direto da planilha (LANCE MEDIO, MIN, MAX, LANCE MÉDIO R$)
Lance Fixo:     inferido — 60 parcelas (PRAZO_ORIG=240) ou 44 parcelas (demais)
Lance Limitado: inferido — 100 parcelas (PRAZO_ORIG=240) ou 88 parcelas (demais)

Confirmado pelo histograma de Março/2026.
"""

import pandas as pd
import numpy as np
from openpyxl import load_workbook

# Regras de lance embutido (validadas contra histograma)
LANCE_FIXO_P_240   = 60    # parcelas — grupos com prazo original 240m
LANCE_FIXO_P_OUTROS = 44   # parcelas — demais grupos
LANCE_LIM_P_240    = 100
LANCE_LIM_P_OUTROS  = 88


def ler_base_grupos(path: str) -> pd.DataFrame:
    """
    Retorna DataFrame com uma linha por (grupo, modo_lance).
    Modos: 'Lance Livre', 'Lance Fixo', 'Lance Limitado'.
    Colunas: grupo, credito, prazo_original, prazo_atual, taxa_adm,
             parcela_lancamento, lance_total_R, lance_embutido_R, lance_livre_R,
             lance_pct, nova_parcela, ss_novo, modo_lance, contemp_ll_mes.
    """
    wb = load_workbook(path, data_only=True)
    ws = wb['BASE GRUPOS']

    # Mapa de colunas
    col_idx = {}
    for cell in ws[4]:
        if cell.value is not None:
            col_idx[str(cell.value).strip()] = cell.column

    def get_col(names):
        for n in names:
            for k, v in col_idx.items():
                if k.upper().startswith(n.upper()):
                    return v
        return None

    C_GRUPO   = get_col(['GRUPO'])
    C_CONTEMP = get_col(['# CONTEMPL'])
    C_CRED    = get_col(['CRÉD'])
    C_PRAZO_O = get_col(['PRAZO ORIG'])
    C_PRAZO_A = get_col(['PRAZO AT'])
    C_TAXA    = get_col(['TAXA'])
    C_PARC_L  = get_col(['PARCELA/LANCE'])
    C_LAN_MIN = get_col(['LANCE MIN'])
    C_LAN_MED = get_col(['LANCE MEDIO'])
    C_LAN_MAX = get_col(['LANCE MAXIMO'])
    C_LAN_R   = get_col(['LANCE MÉDIO'])   # R$
    C_SS_NOVO = get_col(['$$ NOVO'])
    C_NOVA_P  = get_col(["NOVA PARCELA"])

    linhas = []

    for row in ws.iter_rows(min_row=5):
        g_val = row[C_GRUPO - 1].value if C_GRUPO else None
        if g_val is None:
            continue
        try:
            grupo = int(float(str(g_val)))
        except (ValueError, TypeError):
            continue

        def v(col):
            if col is None:
                return np.nan
            val = row[col - 1].value
            if val is None:
                return np.nan
            try:
                return float(val)
            except (TypeError, ValueError):
                return np.nan

        credito       = v(C_CRED)
        prazo_orig    = v(C_PRAZO_O)
        prazo_at      = v(C_PRAZO_A)
        taxa_adm      = v(C_TAXA)
        parc_lance    = v(C_PARC_L)
        lance_min_p   = v(C_LAN_MIN)
        lance_med_p   = v(C_LAN_MED)
        lance_max_p   = v(C_LAN_MAX)
        lance_r       = v(C_LAN_R)
        ss_novo_ref   = v(C_SS_NOVO)
        nova_p_ref    = v(C_NOVA_P)
        contemp_ll    = v(C_CONTEMP)

        # Pular grupos sem crédito ou prazo
        if np.isnan(credito) or np.isnan(prazo_orig) or np.isnan(parc_lance):
            continue
        if credito <= 0 or prazo_orig <= 0 or parc_lance <= 0:
            continue

        prazo_at = prazo_at if not np.isnan(prazo_at) else prazo_orig
        taxa_adm = taxa_adm if not np.isnan(taxa_adm) else 0.24
        contemp_ll = contemp_ll if not np.isnan(contemp_ll) else 0.0

        # ── Lance Livre ───────────────────────────────────────────────────────
        if not np.isnan(lance_med_p) and lance_med_p > 0:
            ll_r = lance_r if not np.isnan(lance_r) else lance_med_p * parc_lance
            if ll_r < credito:
                ss  = credito - ll_r
                nova_p = nova_p_ref if not np.isnan(nova_p_ref) else (ss + credito * taxa_adm) / prazo_at
                linhas.append(_linha(grupo, credito, prazo_orig, prazo_at, taxa_adm,
                                     parc_lance, ll_r, 0.0, ll_r,
                                     ss, nova_p, 'Lance Livre', contemp_ll,
                                     lance_min_p, lance_med_p, lance_max_p))

        # ── Lance Fixo (embutido, sem FIDC) ──────────────────────────────────
        fx_p = LANCE_FIXO_P_240 if prazo_orig == 240 else LANCE_FIXO_P_OUTROS
        fx_r = fx_p * parc_lance
        if fx_r < credito:
            ss  = credito - fx_r
            nova_p = (ss + credito * taxa_adm) / prazo_at
            linhas.append(_linha(grupo, credito, prazo_orig, prazo_at, taxa_adm,
                                 parc_lance, fx_r, fx_r, 0.0,
                                 ss, nova_p, 'Lance Fixo', contemp_ll,
                                 fx_p, fx_p, fx_p))

        # ── Lance Limitado (embutido, sem FIDC) ──────────────────────────────
        fl_p = LANCE_LIM_P_240 if prazo_orig == 240 else LANCE_LIM_P_OUTROS
        fl_r = fl_p * parc_lance
        if fl_r < credito:
            ss  = credito - fl_r
            nova_p = (ss + credito * taxa_adm) / prazo_at
            linhas.append(_linha(grupo, credito, prazo_orig, prazo_at, taxa_adm,
                                 parc_lance, fl_r, fl_r, 0.0,
                                 ss, nova_p, 'Lance Limitado', contemp_ll,
                                 fl_p, fl_p, fl_p))

    return pd.DataFrame(linhas) if linhas else pd.DataFrame()


def _linha(grupo, credito, prazo_orig, prazo_at, taxa_adm, parc_lance,
           lance_r, lance_emb_r, lance_liv_r, ss_novo, nova_p, modo,
           contemp_ll, lance_min_p, lance_med_p, lance_max_p):
    return {
        'grupo':              grupo,
        'credito':            credito,
        'prazo_original':     int(prazo_orig),
        'prazo_atual':        int(prazo_at),
        'taxa_adm':           taxa_adm,
        'parcela_lancamento': parc_lance,
        'lance_total_R':      round(lance_r, 2),
        'lance_embutido_R':   round(lance_emb_r, 2),
        'lance_livre_R':      round(lance_liv_r, 2),
        'lance_pct':          round(lance_r / credito, 4) if credito > 0 else 0,
        'ss_novo':            round(ss_novo, 2),
        'nova_parcela':       round(nova_p, 6),
        'modo_lance':         modo,
        'contemp_ll_mes':     round(contemp_ll, 2),
        'lance_min_p':        lance_min_p,
        'lance_med_p':        lance_med_p,
        'lance_max_p':        lance_max_p,
    }
