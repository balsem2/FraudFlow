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
                run_id = control_simulation("start").splitlines()[-1]
                st.session_state["simulation_run_id"] = run_id
                st.session_state["latest_predictions_snapshot"] = []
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
                status = control_simulation("status").splitlines()
                active = status[0] == "active"
                st.session_state["simulation_status"] = "En cours" if active else "Arrêtée"
                if len(status) > 1:
                    run_id = status[1]
                    if st.session_state.get("simulation_run_id") != run_id:
                        st.session_state["latest_predictions_snapshot"] = None
                    st.session_state["simulation_run_id"] = run_id
            except Exception as error:
                st.error("Impossible de vérifier le statut AWS.")
                st.caption(f"Détail technique : {type(error).__name__}")
        st.caption(f"Statut : {st.session_state.get('simulation_status', 'À vérifier')}")
    if st.button("Actualiser les données", icon=":material/refresh:", width="stretch"):
        latest_transactions.clear()
    st.caption("Le tableau avance transaction par transaction pendant la simulation.")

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

@st.fragment(run_every="1s")
def render_latest_predictions():
    st.subheader("Dernières prédictions")
    simulation_running = st.session_state.get("simulation_status") == "En cours"
    run_id = st.session_state.get("simulation_run_id")
    should_load = (
        simulation_running
        or "latest_predictions_snapshot" not in st.session_state
        or st.session_state["latest_predictions_snapshot"] is None
    )
    if should_load:
        try:
            loaded = latest_transactions() if run_id else []
            current_records = [
                record for record in loaded
                if str(record.get("transaction_id", "")).startswith(f"{run_id}:")
            ] if run_id else []
            st.session_state["latest_predictions_snapshot"] = current_records
        except Exception as error:
            st.error("Impossible d’actualiser les dernières prédictions AWS.")
            st.caption(f"Détail technique : {type(error).__name__}")
            return
    else:
        current_records = st.session_state["latest_predictions_snapshot"]

    if not run_id:
        with st.container(horizontal=True):
            st.metric("Prédictions de la simulation", "0 / 1 000", border=True)
            st.metric("Alertes de la simulation", 0, border=True)
            st.metric("Clients concernés", 0, border=True)
            st.metric("Score de fraude moyen", "—", border=True)
        st.info("Aucune simulation lancée. Démarre la simulation pour suivre les prédictions de 0 à 1 000.")
        return

    prediction_count = min(len(current_records), 1000)
    if simulation_running and prediction_count >= 1000:
        st.session_state["simulation_status"] = "Terminée"
        st.rerun()

    if current_records:
        frame = pd.DataFrame(current_records)
        scores = pd.to_numeric(frame.get("risk_score", pd.Series(dtype=float)), errors="coerce").dropna()
        alerts = sum(record.get("alert") is True for record in current_records)
        customers = {record.get("customer") for record in current_records if record.get("customer")}
        with st.container(horizontal=True):
            st.metric("Prédictions de la simulation", f"{prediction_count} / 1 000", border=True)
            st.metric("Alertes de la simulation", alerts, border=True)
            st.metric("Clients concernés", len(customers), border=True)
            st.metric("Score de fraude moyen", f"{scores.mean():.1%}" if not scores.empty else "—", border=True)
        st.caption(f"Dernière transaction : {current_records[0].get('created_at', 'horodatage indisponible')}")
        export = frame.drop(columns=["investigation", "investigation_indicators"], errors="ignore")
        compact = pd.DataFrame({
            "ID client": [record.get("customer", "—") for record in current_records],
            "Statut": ["Alerte" if record.get("alert") is True else "Normal" for record in current_records],
            "Score de fraude": pd.to_numeric(frame.get("risk_score"), errors="coerce"),
            "Heure": [record.get("created_at", "—") for record in current_records],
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
        with st.container(horizontal=True):
            st.metric("Prédictions de la simulation", "0 / 1 000", border=True)
            st.metric("Alertes de la simulation", 0, border=True)
            st.metric("Clients concernés", 0, border=True)
            st.metric("Score de fraude moyen", "—", border=True)
        st.info("En attente des premières prédictions AWS pour cette simulation.")


with overview_tab:
    render_latest_predictions()

with analytics_tab:
    render_analytics(records)

with alerts_tab:
    render_alert_center(records)

with customer_tab:
    render_customer_risk_ranking(records)
    st.divider()
    render_customer_investigation(records)

