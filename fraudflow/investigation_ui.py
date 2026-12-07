"""Read and present recent FraudFlow transactions from DynamoDB."""

import os

import pandas as pd
import streamlit as st


@st.cache_resource
def dashboard_history():
    from fraudflow.aws_adapters import DynamoHistory

    return DynamoHistory()


@st.cache_data(ttl=1)
def latest_transactions():
    """Fetch the latest persisted transactions; refresh the cache every second."""
    return dashboard_history().recent(limit=1000)


def render_analytics(records):
    st.subheader("Distribution des scores")
    if not records:
        st.info("Aucune prédiction enregistrée pour le moment.")
        return

    frame = pd.DataFrame(records)
    if "risk_score" not in frame:
        st.info("Les prédictions chargées ne contiennent pas de scores.")
        return

    frame["risk_score"] = pd.to_numeric(frame["risk_score"], errors="coerce")
    frame = frame.dropna(subset=["risk_score"])
    if frame.empty:
        st.info("Aucun score numérique exploitable.")
        return
    if "alert" not in frame:
        frame["alert"] = False
    frame["alert"] = frame["alert"].fillna(False).astype(bool)

    left, right = st.columns(2)
    with left:
        bins = [i / 10 for i in range(11)]
        labels = [f"{i / 10:.1f}–{(i + 1) / 10:.1f}" for i in range(10)]
        score_ranges = pd.cut(
            frame["risk_score"].clip(0, 1),
            bins=bins,
            labels=labels,
            include_lowest=True,
        )
        distribution = score_ranges.value_counts(sort=False).rename_axis("Score range")
        st.bar_chart(distribution, alt="Nombre de transactions par tranche de score de risque")
    with right:
        by_status = frame.assign(status=frame["alert"].map({True: "Alerte", False: "Normal"}))
        # Streamlit 1.68 has no st.box_chart. Use its native bar chart to show
        # score-band counts split by the model's alert decision.
        status_distribution = pd.crosstab(
            score_ranges.astype("string"), by_status["status"]
        ).reindex(labels, fill_value=0)
        st.bar_chart(
            status_distribution,
            alt="Nombre de scores par tranche, séparés entre alertes et transactions normales",
        )

    if "created_at" in frame:
        timestamps = pd.to_datetime(frame["created_at"], utc=True, errors="coerce")
        trend = frame.assign(timestamp=timestamps).dropna(subset=["timestamp"])
        if not trend.empty:
            st.subheader("Scores au fil du temps")
            trend = trend.set_index("timestamp").sort_index()
            st.line_chart(trend["risk_score"], alt="Évolution des scores de risque dans le temps")


def render_alert_center(records):
    st.subheader("Centre des alertes", icon=":material/notifications_active:")
    alerts = [record for record in records if record.get("alert") is True]
    if not alerts:
        st.info("Aucune alerte dans les transactions récentes chargées.")
        return

    frame = pd.DataFrame(alerts)
    columns = [
        name for name in ["created_at", "transaction_id", "customer", "category", "amount", "risk_score", "threshold", "investigation_status", "email_notification_status"]
        if name in frame
    ]
    st.dataframe(frame[columns], hide_index=True, width="stretch", alt="Transactions signalées par le modèle pour examen")
    st.caption("Chaque nouvelle alerte reçoit une investigation et un email résumé. Sélectionne une alerte pour voir ici l’analyse détaillée et les indicateurs vérifiés.")
    options = {
        f"{row.get('transaction_id', 'ID inconnu')} · score {float(row.get('risk_score', 0)):.3f}": row
        for row in alerts
    }
    selected_label = st.selectbox("Choisir une alerte à analyser", list(options), key="manual_alert_analysis")
    selected = options[selected_label]
    notification_status = selected.get("email_notification_status")
    if notification_status == "sent":
        st.success("Analyse terminée ; le résultat a déjà été envoyé par email.")
    elif notification_status in {"requested", "sending"}:
        st.info("Investigation en cours. Un seul email résumé sera envoyé quand l’analyse sera prête.")
    elif st.button("Lancer l’analyse et m’envoyer le résultat", icon=":material/manage_search:", key="start_manual_analysis"):
        try:
            dashboard_history().request_manual_investigation(str(selected["transaction_id"]))
            latest_transactions.clear()
            st.success("Analyse lancée. Tu recevras un seul email quand le résultat sera prêt.")
            st.rerun()
        except Exception as error:
            st.error("Impossible de lancer l’analyse. Actualise les données puis réessaie.")
            st.caption(f"Détail technique : {type(error).__name__}")
    if selected.get("investigation"):
        render_investigation(selected)
    export = frame.drop(columns=["investigation", "investigation_indicators"], errors="ignore")
    st.download_button(
        "Télécharger les alertes en CSV",
        export.to_csv(index=False).encode("utf-8-sig"),
        "fraudflow-alerts.csv",
        "text/csv",
        icon=":material/download:",
    )


def render_customer_risk_ranking(records):
    st.subheader("Classement du risque par client", icon=":material/groups:")
    if not records:
        st.info("Aucune transaction disponible pour établir le classement.")
        return

    frame = pd.DataFrame(records)
    if "customer" not in frame or "risk_score" not in frame:
        st.info("Les transactions ne contiennent pas les champs client et score nécessaires.")
        return
    frame["risk_score"] = pd.to_numeric(frame["risk_score"], errors="coerce")
    frame = frame.dropna(subset=["customer", "risk_score"])
    if frame.empty:
        st.info("Aucun score client exploitable.")
        return
    if "alert" not in frame:
        frame["alert"] = False

    ranking = frame.groupby("customer", as_index=False).agg(
        predictions=("risk_score", "size"),
        max_score=("risk_score", "max"),
        average_score=("risk_score", "mean"),
        alerts=("alert", "sum"),
    ).sort_values(["max_score", "alerts"], ascending=False)
    ranking = ranking.rename(columns={
        "customer": "Client (identifiant masqué)",
        "predictions": "Prédictions",
        "max_score": "Score max",
        "average_score": "Score moyen",
        "alerts": "Alertes",
    })
    st.caption("AWS masque les identifiants clients dans DynamoDB ; le classement utilise ces identifiants pseudonymisés.")
    st.dataframe(ranking, hide_index=True, width="stretch", alt="Classement des clients par score de risque")


def render_customer_investigation(records):
    st.subheader("Investigation client", icon=":material/person_search:")
    customers = sorted({str(row.get("customer")) for row in records if row.get("customer")})
    if not customers:
        st.info("Les profils apparaîtront après réception de transactions AWS.")
        return

    customer = st.selectbox("Sélectionner un client (identifiant masqué)", customers, key="customer_investigation")
    customer_records = [row for row in records if str(row.get("customer")) == customer]
    customer_alerts = [row for row in customer_records if row.get("alert") is True]
    latest = customer_records[0]
    with st.container(horizontal=True):
        st.metric("Dernier score", f"{float(latest.get('risk_score', 0)):.4f}", border=True)
        st.metric("Prédictions", len(customer_records), border=True)
        st.metric("Alertes", len(customer_alerts), border=True)

    if customer_alerts:
        st.warning("Client signalé : examinez les alertes. Un score élevé indique un risque, pas une fraude confirmée.")
        options = {str(row.get("transaction_id") or row.get("id")): row for row in customer_alerts}
        transaction_id = st.selectbox("Alerte à examiner", list(options), key="customer_alert_detail")
        render_investigation(options[transaction_id])
    else:
        st.success("Aucune alerte enregistrée pour ce client dans les transactions récentes.")

    st.subheader("Transactions récentes du client")
    frame = pd.DataFrame(customer_records)
    columns = [name for name in ["created_at", "transaction_id", "category", "amount", "risk_score", "threshold", "alert", "investigation_status"] if name in frame]
    st.dataframe(frame[columns], hide_index=True, width="stretch", alt="Transactions récentes du client sélectionné")


def render_investigation(record):
    investigation = record.get("investigation")
    if not investigation:
        status = record.get("investigation_status")
        if record.get("email_notification_status") in {"requested", "sending"}:
            st.info("Analyse demandée ; consulte le centre des alertes pour son état.")
        elif status == "pending":
            st.info("Analyse non lancée. Lance-la manuellement depuis le centre des alertes.")
        elif status == "processing":
            st.info("Investigation en cours.")
        else:
            st.caption("Investigation indisponible ou non déclenchée pour cette transaction.")
        return

    st.subheader("Investigation détaillée après alerte")
    if investigation.get("orchestration") == "llm_tool_loop":
        st.caption(f"Agent avec outils · {investigation.get('turns', 0)} tours · {investigation.get('stop_reason', '')}")
        if investigation.get("status") != "completed":
            st.warning("Le LLM n’a pas terminé l’analyse. Une explication de secours peut être affichée; vérification humaine requise.")
        with st.expander("Outils consultés et constats"):
            st.json(investigation.get("tool_trace", []))

    cause = investigation.get("probable_cause")
    normalized_cause = str(cause or "").casefold().replace("é", "e").replace("è", "e")
    if not cause or "indetermin" in normalized_cause:
        cause = "Score au-dessus du seuil ; aucun facteur causal confirmé par les données disponibles"
    st.write(f"Cause probable : {cause}")
    st.write(f"Confiance : {investigation.get('confidence', 'faible')} · appréciation non calibrée")
    st.markdown("**Analyse détaillée**")
    st.text(investigation.get("explanation", "Aucune explication enregistrée."))
    st.write(f"Action recommandée : {investigation.get('recommendation', 'Examen manuel.')}")
    st.caption(
        f"Mode : {investigation.get('backend', 'indisponible')} · État : {investigation.get('status')} · "
        f"Contexte : {investigation.get('context_source', 'inconnu')}. Aucune action exécutée automatiquement."
    )
    if investigation.get("timestamp_source") == "simulated_intraday":
        st.info("La vitesse horaire utilise des horaires simulés, pas des heures observées dans BankSim.")
    if investigation.get("indicators"):
        values = investigation["indicators"]
        labels = {
            "history_count": "Transactions antérieures comparées",
            "mean_amount": "Montant moyen antérieur",
            "amount_ratio": "Montant / moyenne antérieure",
            "merchant_history_count": "Transactions antérieures chez ce commerçant",
            "merchant_mean_amount": "Montant moyen chez ce commerçant",
            "prior_mean_risk": "Score moyen antérieur",
            "prior_high_risk_rate_at_0_5": "Part des scores antérieurs ≥ 0,5",
            "merchant_mean_risk": "Score moyen antérieur chez ce commerçant",
            "transactions_last_hour": "Transactions dans la dernière heure",
            "auth_failures_24h": "Échecs d’authentification (24 h)",
            "new_merchant": "Commerçant jamais vu auparavant",
            "new_category": "Catégorie jamais vue auparavant",
            "unknown_device": "Appareil jamais vu auparavant",
            "unknown_ip": "Adresse IP jamais vue auparavant",
            "geographic_anomaly": "Localisation inhabituelle",
        }
        security_fields = {"unknown_device", "unknown_ip", "geographic_anomaly", "auth_failures_24h"}
        rows = []
        for field, label in labels.items():
            value = values.get(field)
            if value is None:
                if field in security_fields:
                    display = "Non disponible : signal absent du flux reçu"
                else:
                    continue
            elif isinstance(value, bool):
                display = "Oui" if value else "Non"
            elif isinstance(value, (int, float)):
                display = f"{value:.2f}" if isinstance(value, float) else str(value)
                if field == "amount_ratio":
                    display += "×"
            else:
                display = str(value)
            rows.append({"Indicateur vérifié": label, "Valeur observée": display})
        if rows:
            st.dataframe(
                pd.DataFrame(rows),
                hide_index=True,
                width="stretch",
                alt="Valeurs observées et indicateurs examinés pour cette alerte",
            )
    if investigation.get("context_source") == "synthetic":
        st.info("Les signaux IP, appareil et localisation de ce scénario sont simulés pour la démonstration, pas observés sur une vraie connexion.")
    if investigation.get("model_factors"):
        st.caption("Importances globales XGBoost : elles ne représentent ni contributions SHAP ni preuve de causalité.")
        st.dataframe(
            investigation["model_factors"],
            hide_index=True,
            alt="Variables les plus importantes selon les importances globales du modèle",
        )
