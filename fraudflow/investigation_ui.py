"""Presentation only. No scoring, history access or LLM calls here."""
import streamlit as st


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
