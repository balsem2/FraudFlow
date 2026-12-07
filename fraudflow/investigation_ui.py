"""Presentation only. No scoring, history access or LLM calls here."""
import streamlit as st
import os


@st.cache_resource
def investigation_history():
    from fraudflow.aws_adapters import DynamoHistory

    return DynamoHistory()


def render_investigation_center():
    st.subheader('Centre d’investigation', icon=':material/troubleshoot:')
    st.caption('Alertes et investigations enregistrées dans AWS. Les scores simulés de l’onglet Scoring ne déclenchent pas d’investigation.')
    if os.getenv('FRAUDFLOW_BACKEND') != 'aws':
        st.info('Connectez le dashboard au backend AWS pour consulter les investigations.')
        return
    st.button('Actualiser les investigations', key='refresh_investigations')
    try:
        records = investigation_history().recent(limit=1000)
    except Exception:
        st.error('Impossible de charger les investigations depuis AWS. Vérifiez la connexion et les droits DynamoDB, puis actualisez.')
        return
    alerts = {str(row.get('transaction_id') or row.get('id')): row
              for row in records if row.get('alert') is True}
    if not alerts:
        st.info('Aucune alerte parmi les 1 000 dernières transactions. Les investigations apparaîtront après le traitement des alertes par le pipeline AWS.')
        return
    selected = st.selectbox(
        'Alerte à examiner', list(alerts), key='investigation_alert',
        format_func=lambda key: f"{key} · {alerts[key].get('category', '—')} · {alerts[key].get('investigation_status', 'disponible' if alerts[key].get('investigation') else 'indisponible')}",
    )
    record = alerts[selected]
    with st.container(horizontal=True):
        st.metric('Score de risque', f"{float(record.get('risk_score', 0)):.4f}")
        st.metric('Seuil appliqué', f"{float(record.get('threshold', 0)):.4f}")
        st.metric('Montant', f"{float(record.get('amount', 0)):,.2f}")
    render_investigation(record)


def render_investigation(record):
    investigation = record.get('investigation')
    if not investigation:
        if record.get('investigation_status') == 'pending':
            st.info('Investigation en attente de traitement.')
            return
        if record.get('investigation_status') == 'processing':
            st.info('Investigation en cours.')
            return
        st.caption('Investigation non déclenchée ou indisponible pour cette ancienne analyse.')
        return
    st.subheader('Investigation après alerte')
    if investigation.get('orchestration') == 'llm_tool_loop':
        st.caption(f"Agent avec outils · {investigation.get('turns', 0)} tours · {investigation.get('stop_reason', '')}")
        if investigation.get('status') != 'completed':
            st.warning('Investigation incomplete : la decision XGBoost reste conservee. Examen humain requis.')
        with st.expander('Outils consultes et constats'):
            st.json(investigation.get('tool_trace', []))
    st.write(f"Cause probable : {investigation.get('probable_cause', 'indéterminée')}")
    st.write(f"Confiance : {investigation.get('confidence', 'faible')} — appréciation non calibrée")
    st.text(investigation.get('explanation', ''))
    st.write('Action recommandée : ' + investigation.get('recommendation', 'Examen manuel.'))
    st.caption(f"Mode : {investigation.get('backend', 'indisponible')} · État : {investigation.get('status')} · "
               f"Contexte : {investigation.get('context_source', 'inconnu')}. Aucune action exécutée automatiquement.")
    if investigation.get('timestamp_source') == 'simulated_intraday':
        st.info('Vitesse horaire calculee sur des horaires simules, pas sur des heures observees dans BankSim.')
    if investigation.get('indicators'):
        with st.expander('Indicateurs calculés sur l’historique antérieur'):
            st.json(investigation['indicators'])
    if investigation.get('model_factors'):
        st.caption('Importances globales XGBoost : ni contributions locales SHAP ni preuve de causalité.')
        st.dataframe(investigation['model_factors'], hide_index=True,
                     alt='Principales variables selon les importances globales du modèle')
