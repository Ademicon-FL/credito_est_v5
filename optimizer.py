"""
optimizer.py — Monta carteira com menor TIR. Gera fluxo mensal.
"""

import numpy as np
import pandas as pd
from dataclasses import dataclass, field
from typing import List, Tuple, Optional
from datetime import datetime, date
from dateutil.relativedelta import relativedelta

from financial import irr
from engine import ajustar_incc


@dataclass
class LinhaCarteira:
    grupo:               int
    credito:             float
    prazo_original:      int
    prazo_atual:         int
    parcela_lancamento:  float
    lance_total_R:       float
    lance_embutido_R:    float
    lance_livre_R:       float
    lance_pct:           float
    qtde_cotas:          int
    ss_novo_cota:        float
    fidc_fee_cota:       float
    credito_liq_cota:    float
    credito_liq_total:   float
    nova_parcela:        float
    custo_mensal:        float
    tranche:             int      # mês de contemplação
    modo_lance:          str
    contemp_ll_mes:      float
    lance_med_p:         float


@dataclass
class ResultadoOtimizacao:
    carteira:            List[LinhaCarteira]
    credito_liq_total:   float
    credito_bruto_total: float
    fidc_fee_total:      float
    parcela_pre_total:   float   # pré-contemplação (somando todas as cotas)
    parcela_pos_total:   float   # pós-contemplação (parcela final estabilizada)
    tir_mensal:          float
    tir_anual:           float
    tir_estatica:        float   # taxa estática = média ponderada
    num_cotas:           int
    meses_tranche:       List[int]
    fidc_pct:            float
    incc:                float
    m_jan:               int
    credito_1t:          float
    prazo_medio:         float   # prazo médio ponderado pelo crédito
    data_base:           datetime


def _montar(row, qtde, tranche):
    return LinhaCarteira(
        grupo=int(row['grupo']),
        credito=row['credito'],
        prazo_original=int(row['prazo_original']),
        prazo_atual=int(row['prazo_atual']),
        parcela_lancamento=row['parcela_lancamento'],
        lance_total_R=row['lance_total_R'],
        lance_embutido_R=row['lance_embutido_R'],
        lance_livre_R=row['lance_livre_R'],
        lance_pct=row['lance_pct'],
        qtde_cotas=qtde,
        ss_novo_cota=row['ss_novo'],
        fidc_fee_cota=row['fidc_fee'],
        credito_liq_cota=row['credito_liquido'],
        credito_liq_total=row['credito_liquido'] * qtde,
        nova_parcela=row['nova_parcela'],
        custo_mensal=row['custo_mensal'],
        tranche=tranche,
        modo_lance=str(row.get('modo_lance', 'Lance Livre')),
        contemp_ll_mes=float(row.get('contemp_ll_mes', 0)),
        lance_med_p=float(row.get('lance_med_p', 0) or 0),
    )


def _preencher(df, alvo, max_cotas, tranches, cotas_grp, idx=0):
    cart, acum = [], 0.0
    n = len(tranches)
    for _, row in df.iterrows():
        if acum >= alvo:
            break
        g = int(row['grupo'])
        disp = max_cotas - cotas_grp.get(g, 0)
        if disp <= 0:
            continue
        faltando = alvo - acum
        qtde = min(max(1, int(np.ceil(faltando / row['credito_liquido']))), disp)
        l = _montar(row, qtde, tranches[idx % n])
        cart.append(l)
        acum += l.credito_liq_total
        cotas_grp[g] = cotas_grp.get(g, 0) + qtde
        idx += 1
    return cart, acum, cotas_grp


def otimizar(
    df: pd.DataFrame,
    credito_alvo: float,
    fidc_pct: float = 0.05,
    incc: float = 0.0,
    m_jan: int = 12,
    meses_tranche: List[int] = None,
    max_cotas_grp: int = 5,
    credito_1t: float = 0.0,
    data_base: datetime = None,
) -> ResultadoOtimizacao:
    if not meses_tranche:
        meses_tranche = [1, 2, 3, 4]
    meses_tranche = sorted(set(meses_tranche))
    if data_base is None:
        data_base = datetime.today()

    df = df[df['credito_liquido'] > 0].copy()
    df = df.sort_values(['custo_mensal', 'contemp_ll_mes'],
                        ascending=[True, False]).reset_index(drop=True)

    if df.empty:
        raise ValueError("Nenhum grupo elegível.")

    t1 = meses_tranche[0]
    resto = meses_tranche[1:] if len(meses_tranche) > 1 else meses_tranche
    cotas_grp: dict = {}
    carteira: List[LinhaCarteira] = []

    if credito_1t > 0 and credito_1t < credito_alvo:
        l1, a1, cotas_grp = _preencher(df, credito_1t, max_cotas_grp, [t1], cotas_grp)
        for l in l1:
            l.tranche = t1
        carteira.extend(l1)
        l2, _, cotas_grp = _preencher(df, credito_alvo - a1, max_cotas_grp,
                                       resto, cotas_grp)
        carteira.extend(l2)
    else:
        linhas, _, _ = _preencher(df, credito_alvo, max_cotas_grp,
                                   meses_tranche, cotas_grp)
        carteira.extend(linhas)

    if not carteira:
        raise ValueError("Não foi possível montar a carteira.")

    cred_liq   = sum(l.credito_liq_total for l in carteira)
    cred_brt   = sum(l.ss_novo_cota * l.qtde_cotas for l in carteira)
    fidc_tot   = sum(l.fidc_fee_cota * l.qtde_cotas for l in carteira)
    n_cotas    = sum(l.qtde_cotas for l in carteira)
    parc_pre   = sum(l.parcela_lancamento * l.qtde_cotas for l in carteira)
    parc_pos   = sum(l.nova_parcela * l.qtde_cotas for l in carteira)

    # Prazo médio ponderado pelo crédito líquido
    prazo_medio = sum(l.prazo_atual * l.credito_liq_total for l in carteira) / cred_liq

    tir_m, tir_a = _calcular_tir(carteira, incc, m_jan)
    tir_est      = _taxa_estatica(carteira, cred_liq)

    return ResultadoOtimizacao(
        carteira=carteira,
        credito_liq_total=cred_liq, credito_bruto_total=cred_brt,
        fidc_fee_total=fidc_tot,
        parcela_pre_total=parc_pre, parcela_pos_total=parc_pos,
        tir_mensal=tir_m, tir_anual=tir_a, tir_estatica=tir_est,
        num_cotas=n_cotas, meses_tranche=meses_tranche,
        fidc_pct=fidc_pct, incc=incc, m_jan=m_jan,
        credito_1t=credito_1t, prazo_medio=round(prazo_medio, 1),
        data_base=data_base,
    )


def _calcular_tir(carteira, incc=0.0, m_jan=12):
    max_t = max(l.tranche for l in carteira)
    prazo = max(l.prazo_atual for l in carteira) + max_t + 2
    cfs = [0.0] * prazo
    for l in carteira:
        t = l.tranche
        for m in range(t + 1):
            if m < prazo:
                cfs[m] -= ajustar_incc(l.parcela_lancamento, m, incc, m_jan) * l.qtde_cotas
        if t < prazo:
            cfs[t] += l.credito_liq_total
        for i in range(l.prazo_atual):
            m = t + 1 + i
            if m < prazo:
                cfs[m] -= ajustar_incc(l.nova_parcela, m, incc, m_jan) * l.qtde_cotas
    while cfs and cfs[-1] == 0:
        cfs.pop()
    if len(cfs) < 2:
        return 0.01, (1.01**12 - 1)
    try:
        t = irr(cfs)
        if np.isnan(t) or t < 0:
            t = 0.01
    except Exception:
        t = 0.01
    return float(t), float((1 + t)**12 - 1)


def _taxa_estatica(carteira, cred_liq_total):
    """Média ponderada das TIRs individuais pelo crédito líquido."""
    if cred_liq_total <= 0:
        return 0.0
    return sum(l.custo_mensal * l.credito_liq_total for l in carteira) / cred_liq_total


def gerar_fluxo(
    carteira: List[LinhaCarteira],
    data_base: datetime,
    incc: float = 0.0,
    m_jan: int = 12,
    n_meses: Optional[int] = None,
) -> pd.DataFrame:
    """
    Retorna fluxo mensal com datas reais.
    Inclui: Data, Cotas contempladas, Parcela mensal, Crédito liberado, Crédito acumulado.
    """
    max_t = max(l.tranche for l in carteira)
    prazo = max(l.prazo_atual for l in carteira)
    total = n_meses or (max_t + prazo + 2)

    linhas, acum = [], 0.0
    for mes in range(1, total + 1):
        data_mes = data_base + relativedelta(months=mes)
        cotas_mes = [l for l in carteira if l.tranche == mes]
        contemp   = sum(l.qtde_cotas for l in cotas_mes)
        cred_mes  = sum(l.credito_liq_total for l in cotas_mes)
        acum     += cred_mes

        paga = 0.0
        for l in carteira:
            m = mes - 1
            if mes <= l.tranche:
                paga += ajustar_incc(l.parcela_lancamento, m, incc, m_jan) * l.qtde_cotas
            else:
                paga += ajustar_incc(l.nova_parcela, m, incc, m_jan) * l.qtde_cotas

        linhas.append({
            'data':         data_mes,
            'mes':          mes,
            'contempladas': contemp if contemp > 0 else 0,
            'parcela':      paga,
            'cred_lib':     cred_mes,
            'cred_acum':    acum,
            'caixa':        cred_mes - paga,
        })

        if n_meses is None and mes > max_t + 3 and cred_mes == 0:
            if mes > max_t + min(l.prazo_atual for l in carteira):
                break

    return pd.DataFrame(linhas)
