"""
app.py — Simulador de Crédito Estruturado
Entrada: planilha BASE GRUPOS atualizada (upload mensal).
"""

import streamlit as st
import pandas as pd
import tempfile, os, traceback
from datetime import datetime

st.set_page_config(
    page_title="Crédito Estruturado — Ademicon",
    page_icon="🏠", layout="wide", initial_sidebar_state="expanded",
)

st.markdown("""<style>
.metric-card{background:#f0f4ff;border-left:4px solid #1F3864;border-radius:6px;
             padding:12px 16px;margin-bottom:8px}
.metric-label{font-size:12px;color:#555;font-weight:500}
.metric-value{font-size:22px;color:#1F3864;font-weight:700}
.metric-sub{font-size:11px;color:#888}
.secao{font-size:15px;font-weight:700;color:#1F3864;border-bottom:2px solid #1F3864;
       padding-bottom:4px;margin:16px 0 10px 0}
.hint{background:#e8f4ff;border-left:3px solid #2F75B6;padding:8px 12px;
      border-radius:4px;font-size:12px;color:#1F3864;margin:6px 0}
.verde{color:#2d6a2d;font-weight:600}
.azul{color:#1F3864;font-weight:600}
</style>""", unsafe_allow_html=True)

try:
    from extractor import ler_base_grupos
    from engine import processar_linhas, meses_ate_janeiro
    from optimizer import otimizar, gerar_fluxo
    from pdf_proposta import gerar_pdf
    OK = True
except ImportError as e:
    OK = False
    st.error(f"Módulo não encontrado: {e}")


def _tmp(f):
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as t:
        t.write(f.read()); return t.name


def card(col, label, valor, sub=""):
    col.markdown(
        f'<div class="metric-card">'
        f'<div class="metric-label">{label}</div>'
        f'<div class="metric-value">{valor}</div>'
        f'<div class="metric-sub">{sub}</div>'
        f'</div>', unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# SIDEBAR
# ─────────────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## ⚙️ Configuração")

    st.markdown("**Proposta**")
    nome_cliente  = st.text_input("Cliente", placeholder="Nome do cliente")
    consultor     = st.text_input("Consultor", value="Julio Cesar Santos")
    email_cons    = st.text_input("E-mail consultor", value="julio.santos@ademiconfarialima.com.br")
    versao        = st.text_input("Versão", value="1")
    data_base     = st.date_input("Data de referência", value=datetime.today())

    st.markdown("---")
    st.markdown("**Crédito**")
    credito_alvo  = st.number_input("Crédito líquido alvo (R$)",
                                     50_000.0, 50_000_000.0, 2_000_000.0,
                                     50_000.0, format="%.0f")
    credito_1t    = st.number_input("Crédito 1ª tranche (R$)",
                                     0.0, 50_000_000.0, 0.0, 50_000.0, format="%.0f",
                                     help="0 = distribuição uniforme")
    if credito_1t > 0:
        st.caption(f"1ª tranche: R$ {credito_1t:,.0f}")

    st.markdown("**Tranches**")
    meses_str = st.text_input("Meses (vírgula)", value="1, 2, 3, 4",
                               help="Ex: '1,2,3,4' ou '1,3,6'")
    try:
        meses_tranche = sorted(set(
            int(m.strip()) for m in meses_str.split(",") if m.strip().isdigit()))
        if not meses_tranche:
            meses_tranche = [1, 2, 3, 4]
    except Exception:
        meses_tranche = [1, 2, 3, 4]
    st.caption(f"Tranches: meses {meses_tranche}")

    max_cotas = st.slider("Máx. cotas por grupo (total)", 1, 10, 3)

    st.markdown("---")
    st.markdown("**Filtros**")
    prazo_max   = st.slider("Prazo máximo (meses)", 60, 240, 200, 10)
    apenas_ll   = st.checkbox("Apenas Lance Livre", False)
    meses_fluxo = st.slider("Meses no fluxo da proposta", 6, 36, 12)

    st.markdown("---")
    st.markdown("**FIDC**")
    usar_fidc = st.toggle("Usar FIDC para o lance", True)
    fidc_pct  = st.slider("Taxa FIDC (%)", 1, 15, 5) / 100.0 if usar_fidc else 0.0
    if usar_fidc:
        st.caption(f"FIDC {fidc_pct:.0%} sobre o lance livre · Lance Fixo/Limitado: sem FIDC")
    else:
        st.caption("Capital próprio — sem FIDC")

    st.markdown("---")
    st.markdown("**INCC**")
    incc_pct  = st.number_input("INCC anual (%)", 0.0, 30.0, 0.0, 0.5, format="%.2f")
    incc      = incc_pct / 100.0

    st.markdown("---")
    st.markdown("**PDF**")
    mostrar_carteira_pdf = st.toggle("Incluir carteira na proposta", True)
    mostrar_fidc_pdf = st.toggle("Incluir nota sobre FIDC", True) if usar_fidc else False


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────
st.title("🏠 Simulador de Crédito Estruturado")
st.caption("Consórcio imobiliário com lance estruturado · Ademicon Faria Lima")

if not OK:
    st.stop()

data_dt   = datetime.combine(data_base, datetime.min.time())
m_ate_jan = meses_ate_janeiro(data_dt)

# ── Upload ───────────────────────────────────────────────────────────────────
st.markdown('<div class="secao">1 · Upload da BASE GRUPOS</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="hint">💡 Faça o upload da planilha BASE GRUPOS atualizada. '
    'A planilha é lida uma única vez e fica em cache — nenhuma releitura durante a sessão.</div>',
    unsafe_allow_html=True)

base_file = st.file_uploader("BASE GRUPOS (.xlsx)", type=["xlsx"], key="base",
                              label_visibility="collapsed")
if base_file:
    st.success(f"✓ {base_file.name}")
else:
    st.info("Faça o upload da planilha BASE GRUPOS para começar.")
    st.stop()

# Cache
fkey = f"{base_file.name}_{base_file.size}"
if st.session_state.get("fkey") != fkey:
    with st.spinner("Lendo planilha..."):
        try:
            p = _tmp(base_file)
            df_raw = ler_base_grupos(p)
            os.unlink(p)
            if df_raw.empty:
                st.error("Nenhum grupo encontrado."); st.stop()
            st.session_state.update({"df_raw": df_raw, "fkey": fkey})
            st.session_state.pop("resultado", None)
        except Exception as e:
            st.error(f"Erro: {e}"); st.code(traceback.format_exc()); st.stop()

df_raw = st.session_state["df_raw"]
grupos_unicos = df_raw["grupo"].nunique()
modos_c = df_raw.groupby("modo_lance").size().to_dict()
st.success(f"✓ {grupos_unicos} grupos · "
           + " · ".join(f"{v} {k}" for k, v in sorted(modos_c.items())))

# ── Seleção de grupos ─────────────────────────────────────────────────────────
st.markdown('<div class="secao">2 · Selecione os grupos disponíveis</div>',
            unsafe_allow_html=True)

grupos_no_prazo = sorted(
    df_raw[df_raw["prazo_atual"] <= prazo_max]["grupo"].unique().tolist()
)
sel_ant = st.session_state.get("grupos_sel_ms", grupos_no_prazo)
sel_ant = [g for g in sel_ant if g in grupos_no_prazo]

def _label(g):
    sub = df_raw[df_raw["grupo"] == g]
    prazo = int(sub["prazo_atual"].iloc[0])
    cll   = float(sub["contemp_ll_mes"].iloc[0])
    modos = sorted(sub["modo_lance"].unique())
    return f"{g}  (prazo {prazo}m · {cll:.1f} LL/mês · {', '.join(modos)})"

st.markdown("**Desmarque grupos sem vagas disponíveis:**")
grupos_sel = st.multiselect(
    "Grupos", options=grupos_no_prazo, default=sel_ant,
    format_func=_label, label_visibility="collapsed",
    key="ms_grupos",
)
st.session_state["grupos_sel_ms"] = grupos_sel

c1, c2, c3 = st.columns(3)
c1.caption(f"✓ {len(grupos_sel)} selecionados")
c2.caption(f"⊘ {len(grupos_no_prazo) - len(grupos_sel)} desmarcados")
c3.caption(f"⊘ {df_raw['grupo'].nunique() - len(grupos_no_prazo)} fora do prazo ({prazo_max}m)")

if not grupos_sel:
    st.warning("Selecione ao menos um grupo."); st.stop()

# Tabela informativa dos grupos selecionados
with st.expander("Ver grupos selecionados"):
    df_show = df_raw[
        (df_raw["grupo"].isin(grupos_sel)) &
        (df_raw["modo_lance"] == "Lance Livre")
    ][["grupo", "prazo_atual", "contemp_ll_mes", "credito",
       "lance_med_p", "lance_min_p", "lance_max_p"]].copy()
    df_show.columns = ["Grupo", "Prazo atual", "LL/mês", "Crédito (R$)",
                        "Média (parc.)", "Mín (parc.)", "Máx (parc.)"]
    st.dataframe(df_show.set_index("Grupo"), use_container_width=True,
                 column_config={
                     "Crédito (R$)": st.column_config.NumberColumn(format="R$ %.2f"),
                 })

# ── Calcular ──────────────────────────────────────────────────────────────────
st.markdown('<div class="secao">3 · Calcular carteira</div>', unsafe_allow_html=True)

col_btn, col_inf = st.columns([1, 3])
with col_btn:
    gerar = st.button("⚡ Calcular melhor carteira", type="primary",
                      use_container_width=True)
with col_inf:
    st.caption(f"{len(grupos_sel)} grupos · tranches {meses_tranche} · "
               f"prazo ≤ {prazo_max}m · FIDC {fidc_pct:.0%}"
               + (f" · INCC {incc_pct:.1f}%a.a." if incc else ""))

if gerar or "resultado" in st.session_state:
    if gerar:
        with st.spinner("Calculando a melhor carteira..."):
            try:
                df_calc = processar_linhas(
                    df_raw, fidc_pct=fidc_pct, incc=incc, m_jan=m_ate_jan,
                    prazo_max=prazo_max, grupos_sel=grupos_sel, apenas_ll=apenas_ll,
                )
                if df_calc.empty:
                    st.error("Nenhum grupo elegível."); st.stop()

                res = otimizar(
                    df_calc, credito_alvo=credito_alvo,
                    fidc_pct=fidc_pct, incc=incc, m_jan=m_ate_jan,
                    meses_tranche=meses_tranche, max_cotas_grp=max_cotas,
                    credito_1t=credito_1t, data_base=data_dt,
                )
                df_fl = gerar_fluxo(res.carteira, data_dt, incc, m_ate_jan,
                                    n_meses=meses_fluxo)
                st.session_state.update({"resultado": res, "df_fl": df_fl,
                                         "df_calc": df_calc})
            except Exception as e:
                st.error(f"Erro: {e}"); st.code(traceback.format_exc()); st.stop()

    res    = st.session_state.get("resultado")
    df_fl  = st.session_state.get("df_fl")
    df_calc= st.session_state.get("df_calc", pd.DataFrame())
    if not res:
        st.stop()

    # ── Métricas ──────────────────────────────────────────────────────────────
    st.markdown("#### Resultado")
    m1, m2, m3, m4 = st.columns(4)
    card(m1, "Crédito líquido total",
         f"R$ {res.credito_liq_total:,.0f}", f"Alvo: R$ {credito_alvo:,.0f}")
    card(m2, "TIR anual",
         f"{res.tir_anual:.2%}", f"Mensal: {res.tir_mensal:.4%} · Estática: {res.tir_estatica:.4%}")
    card(m3, "Parcela pós",
         f"R$ {res.parcela_pos_total:,.0f}/mês",
         f"Pré: R$ {res.parcela_pre_total:,.0f}/mês")
    n_fx = sum(l.qtde_cotas for l in res.carteira if "Fixo" in l.modo_lance)
    n_ll = sum(l.qtde_cotas for l in res.carteira if l.modo_lance == "Lance Livre")
    n_fl = sum(l.qtde_cotas for l in res.carteira if "Limitado" in l.modo_lance)
    if fidc_pct > 0:
        card(m4, f"Fee FIDC ({fidc_pct:.0%})", f"R$ {res.fidc_fee_total:,.0f}",
             f"FX:{n_fx} FL:{n_fl} LL:{n_ll} cotas · {res.num_cotas} total")
    else:
        card(m4, "Cotas", f"{res.num_cotas}",
             f"Fixo:{n_fx} · Limitado:{n_fl} · Livre:{n_ll}")

    # ── Carteira ──────────────────────────────────────────────────────────────
    st.markdown("#### Carteira")
    rows = []
    for l in res.carteira:
        rows.append({
            "Grupo": l.grupo, "Modo": l.modo_lance, "Tranche": l.tranche,
            "Cotas": l.qtde_cotas, "Crédito (R$)": l.credito,
            "Lance (R$)": l.lance_total_R, "FIDC/cota (R$)": l.fidc_fee_cota,
            "Créd.liq./cota (R$)": l.credito_liq_cota,
            "Créd.liq.total (R$)": l.credito_liq_total,
            "Parc.pré (R$)": l.parcela_lancamento, "Prazo pós": l.prazo_atual,
            "Nova parc. (R$)": l.nova_parcela, "TIR": l.custo_mensal,
        })
    cfg = {k: st.column_config.NumberColumn(format="R$ %.0f")
           for k in ["Lance (R$)", "FIDC/cota (R$)", "Créd.liq./cota (R$)",
                     "Créd.liq.total (R$)", "Crédito (R$)"]}
    cfg.update({
        "Parc.pré (R$)":  st.column_config.NumberColumn(format="R$ %.2f"),
        "Nova parc. (R$)":st.column_config.NumberColumn(format="R$ %.2f"),
        "TIR":            st.column_config.NumberColumn(format="%.4f%%"),
    })
    st.dataframe(pd.DataFrame(rows), hide_index=True,
                 use_container_width=True, column_config=cfg)

    # ── Fluxo ─────────────────────────────────────────────────────────────────
    st.markdown(f"#### Fluxo — primeiros {meses_fluxo} meses")
    df_fl_show = df_fl.copy()
    df_fl_show["data"] = df_fl_show["data"].dt.strftime("%m/%Y")
    df_fl_show = df_fl_show.rename(columns={
        "data": "Mês", "contempladas": "Cotas contempl.",
        "parcela": "Parcela (R$)", "cred_lib": "Crédito lib. (R$)",
        "cred_acum": "Crédito acum. (R$)", "caixa": "Caixa (R$)",
    }).drop(columns=["mes"])
    st.dataframe(df_fl_show, hide_index=True, use_container_width=True,
                 column_config={
                     "Parcela (R$)":       st.column_config.NumberColumn(format="R$ %.2f"),
                     "Crédito lib. (R$)":  st.column_config.NumberColumn(format="R$ %.2f"),
                     "Crédito acum. (R$)": st.column_config.NumberColumn(format="R$ %.2f"),
                     "Caixa (R$)":         st.column_config.NumberColumn(format="R$ %.2f"),
                 })

    # ── Download PDF ──────────────────────────────────────────────────────────
    st.markdown("---")
    cx, ci = st.columns([1, 3])
    with cx:
        try:
            pdf = gerar_pdf(
                res, df_fl,
                nome_cliente=nome_cliente or "—",
                consultor=consultor,
                email_consultor=email_cons,
                versao=versao,
                fidc_pct_display=fidc_pct,
                mostrar_carteira=mostrar_carteira_pdf,
                mostrar_fidc=mostrar_fidc_pdf,
            )
            slug = (nome_cliente or "Proposta").replace(" ", "_")
            ds   = datetime.today().strftime("%Y%m%d")
            st.download_button(
                "📄 Baixar Proposta PDF", data=pdf,
                file_name=f"Proposta_{slug}_{ds}.pdf",
                mime="application/pdf",
                type="primary", use_container_width=True,
            )
        except Exception as e:
            st.error(f"Erro PDF: {e}"); st.code(traceback.format_exc())

    with ci:
        st.markdown(
            f"**Proposta gerada para:** {nome_cliente or '—'}  \n"
            f"**Estrutura:** {res.num_cotas} cotas · {len(meses_tranche)} tranches · "
            f"prazo médio {res.prazo_medio:.0f}m"
        )
        st.markdown(
            '<p style="font-size:11px;color:#888;font-style:italic">'
            'Simulação sujeita à disponibilidade de grupos. '
            'Não configura promessa ou garantia de contemplação.</p>',
            unsafe_allow_html=True)
