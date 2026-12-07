import pandas as pd
import streamlit as st

from fraudflow.investigation_ui import (
    latest_transactions,
    render_alert_center,
    render_analytics,
    render_customer_investigation,
    render_customer_risk_ranking,
)

st.set_page_config(
    page_title="FraudFlow | Détection de fraude",
    page_icon=":material/security:",
    layout="wide",
)

st.title("FraudFlow | Détection et investigation")
st.caption("Prédictions et alertes récentes du pipeline AWS")

with st.sidebar:
    st.subheader("Flux de transactions")
    st.caption("La simulation est pilotée par le producteur EC2 configuré dans AWS.")
    if st.button("Actualiser les données", icon=":material/refresh:", width="stretch"):
        latest_transactions.clear()
    st.caption("Actualisation manuelle disponible ; les données mises en cache expirent après 10 secondes.")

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
            st.metric("Score moyen", f"{scores.mean():.1%}" if not scores.empty else "—", border=True)
        st.caption(f"Dernière transaction : {records[0].get('created_at', 'horodatage indisponible')}")
        export = frame.drop(columns=["investigation", "investigation_indicators"], errors="ignore")
        st.dataframe(export, hide_index=True, width="stretch", alt="Dernières transactions analysées par FraudFlow")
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

