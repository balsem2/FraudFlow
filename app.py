import streamlit as st
import uuid
import time
from datetime import datetime
from typing import Generator
from fraudflow.investigation_ui import render_investigation_center


st.set_page_config(
    page_title="ML Scoring Dashboard",
    page_icon=":material/analytics:",
    layout="wide",
    initial_sidebar_state="expanded",
)


def init_session_state():
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "chats" not in st.session_state:
        st.session_state.chats = {}
    if "chat_id" not in st.session_state:
        st.session_state.chat_id = uuid.uuid4().hex
    if "score_history" not in st.session_state:
        st.session_state.score_history = []
    if "input_text" not in st.session_state:
        st.session_state.input_text = ""
    if "model_provider" not in st.session_state:
        st.session_state.model_provider = "OpenAI"
    if "temperature" not in st.session_state:
        st.session_state.temperature = 0.7
    if "max_tokens" not in st.session_state:
        st.session_state.max_tokens = 1000


def get_llm_response(prompt: str) -> Generator[str, None, None]:
    """Simulate streaming LLM response."""
    responses = [
        "I understand you're asking about ",
        "the ML scoring system. ",
        "Based on the data, ",
        "the SageMaker model calculates scores ",
        "in real-time using XGBoost ",
        "with feature engineering. ",
        "The results are stored in ",
        "DynamoDB for historical tracking. ",
        "Would you like me to elaborate ",
        "on any specific aspect?"
    ]
    for chunk in responses:
        yield chunk
        time.sleep(0.05)


def add_message(role: str, content: str, chat_id: str = None):
    """Add a message to the current chat."""
    msg_id = uuid.uuid4().hex
    message = {
        "id": msg_id,
        "role": role,
        "content": content,
        "timestamp": datetime.now().strftime("%H:%M"),
    }
    if chat_id is None:
        chat_id = st.session_state.chat_id
    if chat_id not in st.session_state.chats:
        st.session_state.chats[chat_id] = []
    st.session_state.chats[chat_id].append(message)


def new_chat():
    """Start a new chat conversation."""
    if st.session_state.chats.get(st.session_state.chat_id):
        st.session_state.chat_id = uuid.uuid4().hex
        st.session_state.messages = []
        st.rerun()


def open_chat(chat_id: str):
    """Switch to a different chat."""
    st.session_state.chat_id = chat_id
    st.session_state.messages = st.session_state.chats.get(chat_id, [])
    st.rerun()


def simulate_scoring(input_text: str) -> dict:
    """Simulate ML scoring (replace with actual SageMaker call)."""
    import random
    score = round(random.uniform(0.1, 0.95), 4)
    return {
        "score": score,
        "confidence": round(random.uniform(0.7, 0.99), 2),
        "model_version": "xgboost-v2.3.1",
        "features_used": 47,
        "latency_ms": random.randint(45, 120),
    }


init_session_state()

with st.sidebar:
    st.logo(":material/analytics:", size="large")
    
    st.markdown("### Assistant IA")
    st.caption("Posez vos questions sur le scoring")
    
    with st.container(border=True, gap="small"):
        for msg in st.session_state.chats.get(st.session_state.chat_id, []):
            with st.chat_message(msg["role"], avatar=":material/robot:" if msg["role"] == "assistant" else ":material/person:"):
                st.markdown(msg["content"])
                st.caption(msg["timestamp"])
    
    if prompt := st.chat_input("Demandez-moi...", key="sidebar_chat", submit_mode="disable"):
        add_message("user", prompt)
        with st.chat_message("user", avatar=":material/person:"):
            st.markdown(prompt)
            st.caption(datetime.now().strftime("%H:%M"))
        
        with st.chat_message("assistant", avatar=":material/robot:"):
            with st.status(":shimmer[Analyse en cours]", type="compact") as status:
                response = st.write_stream(get_llm_response(prompt))
                status.update(label="Réponse générée", state="complete")
            st.caption(datetime.now().strftime("%H:%M"))
        
        add_message("assistant", response)
        st.rerun()
    
    st.divider()
    
    st.markdown("### Conversations récentes")
    col1, col2 = st.columns([3, 1])
    with col1:
        st.button(
            "Nouveau chat",
            icon=":material/add:",
            width="stretch",
            on_click=new_chat,
            type="primary",
        )
    with col2:
        st.badge(str(len(st.session_state.chats)), color="blue")
    
    with st.container(gap=None):
        for chat_id, chat in reversed(list(st.session_state.chats.items())):
            if not chat:
                continue
            label = chat[0]["content"][:35] + ("..." if len(chat[0]["content"]) > 35 else "")
            is_active = chat_id == st.session_state.chat_id
            st.button(
                f"**{label}**" if is_active else label,
                type="tertiary" if not is_active else "secondary",
                wrap=False,
                key=f"chat_{chat_id}",
                on_click=open_chat,
                args=(chat_id,),
                width="stretch",
            )
    
    st.divider()
    
    st.markdown("### Paramètres du modèle")
    
    with st.container(border=True, gap="small"):
        st.segmented_control(
            "Fournisseur",
            ["OpenAI", "Anthropic", "Mistral", "Local"],
            key="model_provider",
            default=st.session_state.model_provider,
        )
        
        st.slider(
            "Température",
            0.0,
            1.0,
            step=0.1,
            key="temperature",
            help="Contrôle la créativité des réponses",
        )
        
        st.slider(
            "Tokens max",
            100,
            4000,
            step=100,
            key="max_tokens",
            help="Longueur maximale de la réponse",
        )
        
        st.toggle("Mode streaming", value=True, key="streaming_mode")
        st.toggle("Historique activé", value=True, key="history_enabled")
    
    st.divider()
    
    st.markdown("### Filtres globaux")
    
    with st.container(border=True, gap="small"):
        st.date_input("Période", value=None, key="date_range")
        
        st.selectbox(
            "Environnement",
            ["Production", "Staging", "Development"],
            key="environment",
        )
        
        st.multiselect(
            "Modèles",
            ["xgboost-v2.3.1", "lightgbm-v1.2.0", "catboost-v1.1.0"],
            default=["xgboost-v2.3.1"],
            key="selected_models",
        )
    
    st.divider()
    
    st.caption("v2.3.1 • Mis à jour il y a 2h")
    st.caption(":material/copyright: 2024 ML Platform Team")


st.title("Tableau de bord de scoring ML", icon=":material/analytics:")

st.caption("Scoring en temps réel via SageMaker • Historique dans DynamoDB")

tab1, investigation_tab, tab2, tab3 = st.tabs([
    ":material/smart_toy: Scoring", 
    ":material/troubleshoot: Investigation",
    ":material/history: Historique", 
    ":material/settings: Configuration"
], on_change="rerun")

with investigation_tab:
    if investigation_tab.open:
        render_investigation_center()

with tab1:
    st.subheader("Nouveau scoring", icon=":material/play_arrow:")
    
    with st.container(border=True, gap="medium"):
        col_input, col_result = st.columns([2, 1], vertical_alignment="top")
        
        with col_input:
            st.markdown("#### Entrée")
            
            input_method = st.segmented_control(
                "Méthode",
                ["Saisie libre", "Fichier CSV", "Exemple"],
                default="Saisie libre",
                key="input_method",
            )
            
            if input_method == "Saisie libre":
                user_input = st.text_area(
                    "Données d'entrée (JSON)",
                    height=200,
                    placeholder='{\n  "customer_id": "CUST-12345",\n  "features": {\n    "age": 35,\n    "income": 75000,\n    "credit_score": 720\n  }\n}',
                    key="free_input",
                    label_visibility="collapsed",
                )
                
            elif input_method == "Fichier CSV":
                uploaded_file = st.file_uploader(
                    "Déposez votre fichier CSV",
                    type=["csv"],
                    key="csv_uploader",
                    label_visibility="collapsed",
                )
                if uploaded_file:
                    st.success(f"Fichier chargé : {uploaded_file.name}")
                    user_input = "CSV uploaded"
                else:
                    user_input = ""
                    
            else:
                example_data = {
                    "customer_id": "CUST-12345",
                    "features": {
                        "age": 35,
                        "income": 75000,
                        "credit_score": 720,
                        "employment_years": 5,
                        "debt_ratio": 0.3
                    }
                }
                import json
                user_input = st.text_area(
                    "Exemple de données",
                    value=json.dumps(example_data, indent=2),
                    height=200,
                    key="example_input",
                    label_visibility="collapsed",
                )
            
            col_btn1, col_btn2, col_btn3 = st.columns(3)
            with col_btn1:
                score_btn = st.button(
                    "Calculer le score",
                    icon=":material/bolt:",
                    type="primary",
                    width="stretch",
                    key="score_button",
                )
            with col_btn2:
                clear_btn = st.button(
                    "Effacer",
                    icon=":material/clear:",
                    width="stretch",
                    key="clear_button",
                )
            with col_btn3:
                batch_btn = st.button(
                    "Batch",
                    icon=":material/table_chart:",
                    width="stretch",
                    key="batch_button",
                )
        
        with col_result:
            st.markdown("#### Résultat")
            
            if score_btn and user_input:
                with st.status("Scoring en cours...", expanded=True) as status:
                    st.write("Appel SageMaker...")
                    time.sleep(0.5)
                    st.write("Traitement des features...")
                    time.sleep(0.3)
                    result = simulate_scoring(user_input)
                    st.write("Stockage dans DynamoDB...")
                    time.sleep(0.2)
                    status.update(label="Score calculé !", state="complete")
                
                st.session_state.score_history.insert(0, {
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "input": user_input[:100] + ("..." if len(user_input) > 100 else ""),
                    **result
                })
                
                st.toast(f"Score: {result['score']:.2%}", icon=":material/check_circle:")
            
            if st.session_state.score_history:
                latest = st.session_state.score_history[0]
                
                st.metric(
                    "Score de risque",
                    f"{latest['score']:.2%}",
                    delta=f"Confiance: {latest['confidence']:.0%}",
                    border=True,
                )
                
                with st.container(border=True, gap="small"):
                    st.caption("Détails techniques")
                    st.markdown(f"""
                    - **Modèle** : {latest['model_version']}
                    - **Features** : {latest['features_used']}
                    - **Latence** : {latest['latency_ms']} ms
                    - **Horodatage** : {latest['timestamp']}
                    """)
            else:
                st.info("Aucun scoring effectué", icon=":material/info:")
                st.caption("Cliquez sur 'Calculer le score' pour commencer")

with tab2:
    st.subheader("Historique des scorings", icon=":material/history:")
    
    if st.session_state.score_history:
        import pandas as pd
        df = pd.DataFrame(st.session_state.score_history)
        df["score"] = df["score"].apply(lambda x: f"{x:.2%}")
        df["confidence"] = df["confidence"].apply(lambda x: f"{x:.0%}")
        
        st.dataframe(
            df,
            width="stretch",
            hide_index=True,
            column_config={
                "timestamp": st.column_config.DatetimeColumn("Horodatage", format="DD/MM/YYYY HH:mm:ss"),
                "score": "Score",
                "confidence": "Confiance",
                "model_version": "Version",
                "features_used": "Features",
                "latency_ms": st.column_config.NumberColumn("Latence (ms)"),
                "input": st.column_config.TextColumn("Entrée", width="large"),
            },
        )
        
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Total scorings", len(df), border=True)
        with col2:
            avg_score = sum(float(s.strip('%'))/100 for s in df["score"]) / len(df)
            st.metric("Score moyen", f"{avg_score:.1%}", border=True)
        with col3:
            avg_latency = df["latency_ms"].mean()
            st.metric("Latence moy.", f"{avg_latency:.0f} ms", border=True)
    else:
        st.empty()
        st.markdown("""
        <div style="text-align: center; padding: 3rem; color: #64748b;">
            <span style="font-size: 3rem;">:material/history:</span>
            <h3 style="margin-top: 1rem;">Aucun historique</h3>
            <p>Les scorings apparaîtront ici après calcul</p>
        </div>
        """, unsafe_allow_html=True)
    
    with st.container(horizontal=True, horizontal_alignment="right", gap="small"):
        st.button("Exporter CSV", icon=":material/download:", key="export_csv")
        st.button("Vider l'historique", icon=":material/delete:", type="secondary", key="clear_history")

with tab3:
    st.subheader("Configuration", icon=":material/settings:")
    
    col1, col2 = st.columns(2)
    
    with col1:
        with st.container(border=True, gap="medium"):
            st.markdown("#### Connexion SageMaker")
            st.text_input("Endpoint name", value="xgboost-risk-scoring-v2", key="endpoint_name")
            st.text_input("Région AWS", value="eu-west-1", key="aws_region")
            st.text_input("Rôle IAM", value="arn:aws:iam::123456789:role/SageMakerExecution", key="iam_role")
            st.toggle("Auto-scaling activé", value=True, key="autoscaling")
    
    with col2:
        with st.container(border=True, gap="medium"):
            st.markdown("#### DynamoDB")
            st.text_input("Table name", value="ml-scoring-history", key="ddb_table")
            st.text_input("Partition key", value="customer_id", key="partition_key")
            st.text_input("Sort key", value="timestamp", key="sort_key")
            st.number_input("TTL (jours)", value=90, min_value=1, key="ttl_days")
    
    with st.container(border=True, gap="medium"):
        st.markdown("#### Monitoring & Alertes")
        col_a, col_b = st.columns(2)
        with col_a:
            st.toggle("CloudWatch métriques", value=True)
            st.toggle("Alertes latence > 200ms", value=True)
            st.toggle("Alertes drift features", value=False)
        with col_b:
            st.toggle("Logs structurés", value=True)
            st.selectbox("Niveau de log", ["INFO", "DEBUG", "WARNING", "ERROR"], index=0)
            st.number_input("Rétention logs (jours)", value=30, min_value=1)
    
    st.divider()
    
    with st.container(horizontal=True, horizontal_alignment="right", gap="small"):
        st.button("Tester la connexion", icon=":material/wifi:", key="test_connection")
        st.button("Sauvegarder", icon=":material/save:", type="primary", key="save_config")
