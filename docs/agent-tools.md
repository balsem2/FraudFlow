# Agent d'investigation avec outils

Les modes `groq` et `bedrock_agent` activent une boucle LLM native de tool calling.
Le LLM choisit les outils, recoit leurs resultats et peut demander un autre outil
avant de conclure. XGBoost reste seul responsable du score et de l'alerte.
Les modes historiques `mock` et `bedrock` restent compatibles et ne sont pas
des boucles agentiques. Le mode par defaut reste mock sans cle ni cout reseau.

## Outils disponibles

| Outil | Lecture autorisee |
| --- | --- |
| get_customer_history | Moyenne, ratio de montant, nombre de transactions, nouvelle categorie |
| get_merchant_history | Historique DU CLIENT chez ce marchand, pas de recherche bancaire globale |
| check_device_history | Nouveaute appareil/IP/pays, echecs d'authentification disponibles |
| compute_transaction_velocity | Nombre de transactions precedentes dans l'heure, ou inconnu |
| get_model_factors | Importances globales XGBoost, non causales |

Les outils sont lies a la transaction courante et n'acceptent aucun argument.
Le LLM ne peut pas choisir un autre client, soumettre du SQL ou modifier une base.
Sur saisie locale, la premiere demande d'historique appelle paresseusement
`LocalHistory.context_for` (SQLite, au plus 100 transactions des jours precedents,
selon la requete existante). Sur JSONL, les outils consultent le contexte lie fourni.
Sur Lambda, DynamoDB fournit actuellement un snapshot limite a 100 observations
avant la boucle. Les outils n'ont pas acces a d'autres donnees AWS.
Les informations de securite absentes restent nulles, jamais inventees.

Seuls des nombres, booleens et noms de facteurs autorises sortent vers le LLM :
aucun identifiant client/marchand, IP, appareil brut, label fraud ou investigation_cause.
Le contexte synthetique et les heures simulees sont marques explicitement.

## Limites et validation

Maximum 6 tours LLM et 5 outils distincts ; 12 secondes par appel reseau au plus,
les outils deja consultes sont retires des choix proposes. Une fois le budget
outils atteint (ou au dernier tour), la boucle demande une conclusion sur les
resultats existants ; Groq recoit explicitement `tool_choice=none`.
budget logique de 45 secondes verifie entre appels. Ce budget n'est pas une
interruption forcee du processus : les delais SDK/HTTP et lectures locales peuvent
ajouter de la latence. Pas de retries automatiques Groq, une tentative Bedrock.
Les outils inconnus, arguments non vides, repetitions et conclusions sans preuves
consultees sont rejetes. Les causes finales doivent respecter les garde-fous
numeriques existants sur les indicateurs effectivement lus ET cites.
Le choix des outils est autonome, les permissions et limites ne le sont pas.
Une explication generative peut encore etre imparfaite : relecture humaine requise.
Confiance qualitative non calibree. Pas de blocage automatique ni de decision financiere.

Les echecs donnent `status=degraded`, cause indeterminee et examen manuel.
Ils ne sont PAS remplaces silencieusement par un faux succes mock.
`tool_trace` conserve les outils et resultats agreges ; pas les raisonnements
internes, messages fournisseur ou secrets. Le dashboard affiche cette trace.

## Tester Groq sans telecharger de modele

Configurer GROQ_API_KEY dans l'environnement local (jamais dans Git ou le chat).
Choisir un modele accessible supportant le tool calling dans la console Groq.
Le projet ne garantit ni disponibilite ni quota gratuit illimite.

```powershell
$env:FRAUDFLOW_LLM_MODE = 'groq'
$env:FRAUDFLOW_GROQ_MODEL = '<identifiant du modele choisi>'
.\.venv\Scripts\python.exe -m fraudflow.check_agent --index 66
.\.venv\Scripts\python.exe -m streamlit run app.py
```

La commande de test effectue de vrais appels API sur UNE alerte, sans ecrire en base.
Le dashboard doit etre lance depuis le meme environnement. Redemarrer le processus
apres changement de cle. Aucun modele ni nouvelle dependance Groq a telecharger.
Compose conserve son mode mock explicite ; il faut transmettre les variables au
conteneur pour un test distant (ne pas enregistrer la cle dans compose.yaml).

Pour AWS : mode `bedrock_agent`, modele supportant tool use, region et permissions
Bedrock. Le code Lambda accepte ce mode et le module est inclus dans l'archive
Terraform. Aucun apply, activation de consommateur ou appel AWS n'est fait par ce
changement ; l'environnement Lambda doit etre configure explicitement avant usage.

References : [Groq local tool calling](https://console.groq.com/docs/tool-use/local-tool-calling)
et [Bedrock client-side tools](https://docs.aws.amazon.com/bedrock/latest/userguide/tool-use-client-side.html).
