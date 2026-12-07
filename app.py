import pandas as pd
import streamlit as st

from fraudflow.investigation_ui import (
    latest_transactions,
    render_alert_center,
    render_analytics,
    render_customer_investigation,
    render_customer_risk_ranking,
)
from fraudflow.simulation_control import control_simulation

st.set_page_config(
    page_title="FraudFlow | Détection de fraude",
    page_icon=":material/security:",
    layout="wide",
)

st.title("FraudFlow | Détection et investigation")
st.caption("Prédictions et alertes récentes du pipeline AWS")

with st.sidebar:
    st.subheader("Flux de transactions")
    st.caption("Démarre une simulation à la demande. Chaque lancement traite au plus 1 000 transactions, sans boucle.")
    with st.container(border=True):
        st.markdown("**Simulation en direct**")
        if st.button("Démarrer la simulation", icon=":material/play_arrow:", type="primary", width="stretch"):
            try:
                control_simulation("start")
                st.session_state["simulation_status"] = "En cours"
            except Exception as error:
                st.error("Impossible de démarrer la simulation AWS.")
                st.caption(f"Détail technique : {type(error).__name__}")
        if st.button("Arrêter la simulation", icon=":material/stop:", width="stretch"):
            try:
                control_simulation("stop")
                st.session_state["simulation_status"] = "Arrêtée"
                st.success("La simulation est arrêtée. Les transactions déjà envoyées continuent leur traitement.")
            except Exception as error:
                st.error("Impossible d’arrêter la simulation AWS.")
                st.caption(f"Détail technique : {type(error).__name__}")
        if st.button("Vérifier le statut", icon=":material/refresh:", width="stretch"):
            try:
                active = control_simulation("status")
                st.session_state["simulation_status"] = "En cours" if active == "active" else "Arrêtée"
            except Exception as error:
                st.error("Impossible de vérifier le statut AWS.")
                st.caption(f"Détail technique : {type(error).__name__}")
        st.caption(f"Statut : {st.session_state.get('simulation_status', 'À vérifier')}")
    if st.button("Actualiser les données", icon=":material/refresh:", width="stretch"):
        latest_transactions.clear()
    st.caption("Les données sont actualisées manuellement ; le cache expire après 10 secondes.")

try:
    records = latest_transactions()
    load_error = None
except Exception as error:
    records = []
    load_error = error

if load_error:
    st.error("Impossible de charger les transactions AWS. Vérifiez la connexion DynamoDB du dashboard.")
    st.caption(f"Détail technique : {type(load_error).__name__}")

overview_tab, analytics_tab, alerts_tab, customer_tab = st.tabs(
    ["Overview", "Analytics", "Alerts center", "Customer investigation"],
    on_change="rerun",
)

with overview_tab:
    st.subheader("Dernières prédictions")
    if records:
        frame = pd.DataFrame(records)
        scores = pd.to_numeric(frame.get("risk_score", pd.Series(dtype=float)), errors="coerce").dropna()
        alerts = sum(record.get("alert") is True for record in records)
        customers = {record.get("customer") for record in records if record.get("customer")}
        with st.container(horizontal=True):
            st.metric("Prédictions chargées", len(records), border=True)
            st.metric("Alertes", alerts, border=True)
            st.metric("Clients concernés", len(customers), border=True)
            st.metric("Score de fraude moyen", f"{scores.mean():.1%}" if not scores.empty else "—", border=True)
        st.caption(f"Dernière transaction : {records[0].get('created_at', 'horodatage indisponible')}")
        export = frame.drop(columns=["investigation", "investigation_indicators"], errors="ignore")
        compact = pd.DataFrame({
            "ID client": [record.get("customer", "—") for record in records],
            "Statut": ["Alerte" if record.get("alert") is True else "Normal" for record in records],
            "Score de fraude": pd.to_numeric(frame.get("risk_score"), errors="coerce"),
            "Heure": [record.get("created_at", "—") for record in records],
        })
        st.dataframe(
            compact,
            hide_index=True,
            width="stretch",
            alt="Dernières prédictions : statut, score de fraude et heure",
            column_config={
                "Score de fraude": st.column_config.NumberColumn(format="%.4f"),
            },
        )
        st.download_button(
            "Télécharger les prédictions récentes en CSV",
            export.to_csv(index=False).encode("utf-8-sig"),
            "fraudflow-predictions.csv",
            "text/csv",
            icon=":material/download:",
        )
    else:
        st.info("Aucune prédiction récente. Le tableau se remplira dès que le producteur enverra des transactions.")

with analytics_tab:
    render_analytics(records)

with alerts_tab:
    render_alert_center(records)

with customer_tab:
    render_customer_risk_ranking(records)
    st.divider()
    render_customer_investigation(records)

