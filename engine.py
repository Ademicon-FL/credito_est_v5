"""
engine.py — Calcula TIR e indicadores por linha (grupo, modo_lance).
"""

import numpy as np
import pandas as pd
from dataclasses import dataclass
from typing import Optional
from datetime import datetime
from financial import irr as _irr


@dataclass
class ResultadoLinha:
    grupo:             int
    credito:           float
    prazo_original:    int
    prazo_atual:       int
    taxa_adm:          float
    parcela_lancamento:float
    lance_total_R:     float
    lance_embutido_R:  float
    lance_livre_R:     float
    lance_pct:         float
    ss_novo:           float
    nova_parcela:      float
    fidc_fee:          float
    credito_liquido:   float
    fidc_pct:          float
    custo_mensal:      float
    custo_anual:       float
    modo_lance:        str
    contemp_ll_mes:    float
    lance_min_p:       float
    lance_med_p:       float
    lance_max_p:       float


def meses_ate_janeiro(data: datetime) -> int:
    return 12 if data.month == 1 else 13 - data.month


def ajustar_incc(p: float, mes: int, incc: float, m_jan: int = 12) -> float:
    if incc <= 0 or mes < m_jan:
        return p
    return p * ((1 + incc) ** (1 + (mes - m_jan) // 12))


def calcular_linha(row: dict, fidc_pct: float, incc: float = 0.0,
                   m_jan: int = 12) -> Optional[ResultadoLinha]:
    credito    = float(row['credito'])
    prazo_at   = int(row['prazo_atual'])
    prazo_orig = int(row['prazo_original'])
    taxa_adm   = float(row['taxa_adm'])
    parc_lance = float(row['parcela_lancamento'])
    lance_r    = float(row['lance_total_R'])
    lance_emb  = float(row['lance_embutido_R'])
    lance_liv  = float(row['lance_livre_R'])
    ss_novo    = float(row['ss_novo'])
    nova_p     = float(row['nova_parcela'])
    modo       = str(row['modo_lance'])

    if credito <= 0 or prazo_at <= 0 or lance_r <= 0 or lance_r >= credito:
        return None

    fidc_fee   = lance_liv * fidc_pct
    cred_liq   = ss_novo - fidc_fee
    if cred_liq <= 0:
        return None

    cfs = [cred_liq] + [
        -ajustar_incc(nova_p, i, incc, m_jan)
        for i in range(prazo_at)
    ]
    try:
        tir = _irr(cfs)
        if np.isnan(tir) or tir <= 0:
            tir = 0.015
    except Exception:
        tir = 0.015

    return ResultadoLinha(
        grupo=int(row['grupo']), credito=credito,
        prazo_original=prazo_orig, prazo_atual=prazo_at,
        taxa_adm=taxa_adm, parcela_lancamento=parc_lance,
        lance_total_R=lance_r, lance_embutido_R=lance_emb,
        lance_livre_R=lance_liv, lance_pct=lance_r / credito,
        ss_novo=ss_novo, nova_parcela=nova_p,
        fidc_fee=fidc_fee, credito_liquido=cred_liq,
        fidc_pct=fidc_pct, custo_mensal=tir,
        custo_anual=(1 + tir) ** 12 - 1,
        modo_lance=modo,
        contemp_ll_mes=float(row.get('contemp_ll_mes', 0)),
        lance_min_p=float(row.get('lance_min_p', 0) or 0),
        lance_med_p=float(row.get('lance_med_p', 0) or 0),
        lance_max_p=float(row.get('lance_max_p', 0) or 0),
    )


def processar_linhas(
    df: pd.DataFrame,
    fidc_pct: float = 0.05,
    incc: float = 0.0,
    m_jan: int = 12,
    credito_map: dict = None,
    prazo_max: int = None,
    grupos_sel: list = None,
    apenas_ll: bool = False,
) -> pd.DataFrame:
    resultados = []
    for _, row in df.iterrows():
        g = int(row['grupo'])
        if grupos_sel and g not in grupos_sel:
            continue
        if apenas_ll and row['modo_lance'] != 'Lance Livre':
            continue

        row = row.to_dict()

        if credito_map and g in credito_map and credito_map[g] > 0:
            fator = credito_map[g] / float(row['credito']) if float(row['credito']) > 0 else 1
            row['credito']         = credito_map[g]
            row['lance_total_R']   = row['lance_total_R']   * fator
            row['lance_embutido_R']= row['lance_embutido_R']* fator
            row['lance_livre_R']   = row['lance_livre_R']   * fator
            row['parcela_lancamento'] = row['parcela_lancamento'] * fator
            cred = row['credito']; lance = row['lance_total_R']
            row['ss_novo']      = cred - lance
            row['nova_parcela'] = (row['ss_novo'] + cred * row['taxa_adm']) / row['prazo_atual']

        if prazo_max and int(row['prazo_atual']) > prazo_max:
            continue

        r = calcular_linha(row, fidc_pct, incc, m_jan)
        if r:
            resultados.append(r.__dict__)

    if not resultados:
        return pd.DataFrame()
    return pd.DataFrame(resultados).sort_values('custo_mensal').reset_index(drop=True)
