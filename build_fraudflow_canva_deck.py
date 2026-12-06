from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN, MSO_AUTO_SIZE
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "FraudFlow_presentation_Canva.pptx"

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)

NAVY = RGBColor(13, 30, 48)
BLUE = RGBColor(41, 112, 171)
CYAN = RGBColor(43, 181, 190)
TEAL = RGBColor(36, 143, 125)
AMBER = RGBColor(232, 161, 57)
CORAL = RGBColor(211, 82, 88)
INK = RGBColor(32, 47, 62)
MUTED = RGBColor(93, 110, 125)
PALE = RGBColor(243, 247, 250)
PALE_BLUE = RGBColor(231, 242, 249)
PALE_TEAL = RGBColor(229, 245, 241)
PALE_AMBER = RGBColor(252, 244, 229)
PALE_RED = RGBColor(251, 236, 237)
WHITE = RGBColor(255, 255, 255)


def add_text(slide, value, x, y, w, h, size=18, color=INK, bold=False,
             align=PP_ALIGN.LEFT, font="Aptos", margin=0.07):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    frame.margin_left = Inches(margin)
    frame.margin_right = Inches(margin)
    frame.margin_top = Inches(0.03)
    frame.margin_bottom = Inches(0.03)
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    paragraph = frame.paragraphs[0]
    paragraph.alignment = align
    run = paragraph.add_run()
    run.text = value
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    return shape


def add_rect(slide, x, y, w, h, fill, rounded=True, outline=None):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.color.rgb = outline or fill
    return shape


def add_card(slide, x, y, w, h, title, body, accent=BLUE, fill=PALE,
             title_size=17, body_size=13):
    add_rect(slide, x, y, w, h, fill, True, RGBColor(221, 230, 237))
    add_rect(slide, x, y, 0.075, h, accent, False, accent)
    add_text(slide, title, x + 0.22, y + 0.12, w - 0.4, 0.34,
             title_size, accent, True)
    add_text(slide, body, x + 0.22, y + 0.5, w - 0.42, h - 0.6,
             body_size, INK)


def add_pill(slide, label, x, y, w, fill, color=WHITE, size=10):
    add_rect(slide, x, y, w, 0.34, fill, True, fill)
    add_text(slide, label, x + 0.06, y + 0.015, w - 0.12, 0.29,
             size, color, True, PP_ALIGN.CENTER)


def add_flow_box(slide, title, subtitle, x, y, w, accent=BLUE, fill=WHITE):
    add_rect(slide, x, y, w, 0.94, fill, True, RGBColor(216, 226, 234))
    add_rect(slide, x, y, 0.07, 0.94, accent, False, accent)
    add_text(slide, title, x + 0.14, y + 0.11, w - 0.23, 0.35,
             14, INK, True, PP_ALIGN.CENTER)
    add_text(slide, subtitle, x + 0.13, y + 0.5, w - 0.22, 0.33,
             10, MUTED, False, PP_ALIGN.CENTER)


def add_notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


def content_slide(title, section, number, minutes):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = WHITE
    add_rect(slide, 0, 0, 13.333, 0.12, CYAN, False, CYAN)
    add_text(slide, section.upper(), 0.65, 0.34, 5.2, 0.24, 9, CYAN, True)
    add_text(slide, title, 0.65, 0.64, 12.0, 0.62, 26, NAVY, True)
    add_text(slide, f"{number:02d}  •  {minutes}", 10.8, 7.08, 1.9, 0.22,
             9, MUTED, False, PP_ALIGN.RIGHT)
    return slide


def add_arrow(slide, x, y, w=0.34, color=CYAN):
    add_text(slide, "→", x, y, w, 0.38, 22, color, True, PP_ALIGN.CENTER)


# 1. Title
slide = prs.slides.add_slide(prs.slide_layouts[6])
slide.background.fill.solid()
slide.background.fill.fore_color.rgb = NAVY
add_rect(slide, 0, 0, 13.333, 0.18, CYAN, False, CYAN)
add_pill(slide, "PROJET PÉDAGOGIQUE  •  DÉCEMBRE 2026", 0.82, 0.82, 3.35, BLUE)
add_text(slide, "FraudFlow", 0.82, 1.62, 7.5, 0.9, 46, WHITE, True)
add_text(slide, "Détecter les transactions suspectes,\nexpliquer les alertes, suivre le parcours AWS.",
         0.88, 2.62, 8.9, 1.0, 25, RGBColor(178, 226, 231), True)
add_text(slide, "Machine Learning  •  Agent d’investigation  •  Architecture cloud",
         0.9, 3.83, 8.8, 0.44, 16, WHITE)
for i, (label, accent) in enumerate([
        ("TRANSACTION", CYAN), ("SCORE XGBOOST", BLUE),
        ("INVESTIGATION", TEAL), ("ALERTE", AMBER)]):
    x = 0.9 + i * 2.85
    add_rect(slide, x, 5.55, 2.3, 0.65, RGBColor(24, 52, 74), True, accent)
    add_text(slide, label, x + 0.12, 5.66, 2.06, 0.4, 11, WHITE, True, PP_ALIGN.CENTER)
    if i < 3:
        add_arrow(slide, x + 2.37, 5.7, 0.38, RGBColor(122, 216, 220))
add_text(slide, "Une alerte est une demande d’examen — pas une fraude confirmée.",
         0.9, 6.55, 9.7, 0.32, 13, RGBColor(194, 210, 221))
add_notes(slide, "Durée : 30 secondes. Présenter le projet en une phrase : FraudFlow reçoit "
          "des transactions BankSim, calcule un risque, puis peut demander une investigation "
          "pour expliquer les cas signalés. Annoncer le fil : modèle, architecture, preuves et limites.")

# 2. Problem
slide = content_slide("Pourquoi la fraude est difficile à détecter", "01 • Le problème", 2, "1 min")
add_rect(slide, 0.78, 1.62, 3.0, 3.7, NAVY, True, NAVY)
add_text(slide, "1,21 %", 1.0, 2.0, 2.55, 0.86, 39, WHITE, True, PP_ALIGN.CENTER)
add_text(slide, "des transactions du dataset\nsont frauduleuses", 1.0, 2.92, 2.55, 0.72,
         16, RGBColor(190, 225, 228), False, PP_ALIGN.CENTER)
add_rect(slide, 1.08, 4.12, 2.38, 0.28, RGBColor(75, 96, 116), True)
add_rect(slide, 1.08, 4.12, 0.029, 0.28, CORAL, True)
add_text(slide, "classe rare", 1.08, 4.55, 2.38, 0.3, 12, WHITE, True, PP_ALIGN.CENTER)
add_card(slide, 4.25, 1.62, 3.75, 1.55, "Déséquilibre",
         "Un modèle peut afficher une forte accuracy en prédisant presque toujours « normal ».",
         BLUE, PALE_BLUE)
add_card(slide, 8.3, 1.62, 4.15, 1.55, "Faux positifs",
         "Trop d’alertes surcharge les équipes et réduit la confiance.",
         AMBER, PALE_AMBER)
add_card(slide, 4.25, 3.48, 3.75, 1.55, "Fraudes manquées",
         "Un seuil trop élevé laisse passer davantage de transactions frauduleuses.",
         CORAL, PALE_RED)
add_card(slide, 8.3, 3.48, 4.15, 1.55, "Notre objectif",
         "Trouver un compromis mesurable entre précision et rappel, puis expliquer les alertes.",
         TEAL, PALE_TEAL)
add_text(slide, "C’est pourquoi nous regardons surtout le F1, la précision et le rappel — pas seulement l’accuracy.",
         0.9, 5.78, 11.6, 0.6, 17, NAVY, True, PP_ALIGN.CENTER)
add_notes(slide, "Durée : 1 minute. Insister sur le faible taux de fraude : une accuracy élevée "
          "ne garantit pas qu’on détecte les cas importants. Expliquer simplement les deux erreurs : "
          "faux positif et fraude manquée. Transition : regardons le dataset et comment on évite de "
          "mélanger passé et futur.")

# 3. Dataset
slide = content_slide("BankSim : les données utilisées", "02 • Les données", 3, "1 min")
stats = [("594 643", "transactions"), ("180", "étapes temporelles"),
         ("9", "variables d’entrée"), ("1,21 %", "fraudes")]
for i, (value, label) in enumerate(stats):
    x = 0.82 + i * 3.12
    add_rect(slide, x, 1.62, 2.65, 1.25, PALE, True, RGBColor(222, 230, 237))
    add_text(slide, value, x + 0.12, 1.82, 2.4, 0.46, 24, BLUE, True, PP_ALIGN.CENTER)
    add_text(slide, label, x + 0.12, 2.32, 2.4, 0.3, 13, MUTED, False, PP_ALIGN.CENTER)
add_text(slide, "Exemples de variables", 0.95, 3.28, 4.0, 0.38, 19, NAVY, True)
add_text(slide, "Montant  •  client  •  commerçant  •  catégorie  •  âge  •  étape",
         0.95, 3.75, 11.25, 0.48, 18, INK)
add_rect(slide, 0.92, 4.62, 11.55, 0.92, PALE_TEAL, True, RGBColor(190, 226, 215))
add_text(slide, "Le label « fraud » sert à l’entraînement et à l’évaluation ; il n’est jamais transmis comme variable de prédiction.",
         1.17, 4.83, 11.0, 0.48, 15, TEAL, True, PP_ALIGN.CENTER)
add_text(slide, "Source : BankSim • dataset synthétique, pas de transactions bancaires réelles.",
         0.95, 6.2, 11.25, 0.35, 12, MUTED)
add_notes(slide, "Durée : 1 minute. BankSim est synthétique. Le modèle reçoit neuf champs et "
          "n’utilise pas le label fraud comme entrée. Présenter cela comme un prototype pédagogique "
          "et non un système bancaire prêt à décider automatiquement.")

# 4. Evaluation method
slide = content_slide("Une séparation temporelle pour simuler le futur", "03 • Méthode", 4, "1 min")
segments = [
    (0.95, 2.55, 3.55, BLUE, "ENTRAÎNEMENT • 60 %", "332 592 lignes"),
    (4.8, 2.55, 3.1, TEAL, "VALIDATION • 20 %", "128 820 lignes"),
    (8.2, 2.55, 3.8, AMBER, "TEST • 20 %", "133 231 lignes"),
]
for x, y, w, color, title, count in segments:
    add_rect(slide, x, y, w, 1.0, color, True, color)
    add_text(slide, title, x + 0.12, y + 0.15, w - 0.24, 0.3, 13, WHITE, True, PP_ALIGN.CENTER)
    add_text(slide, count, x + 0.12, y + 0.54, w - 0.24, 0.25, 12, WHITE, False, PP_ALIGN.CENTER)
add_arrow(slide, 4.51, 2.86, 0.25)
add_arrow(slide, 7.89, 2.86, 0.25)
add_text(slide, "Passé", 0.98, 3.72, 1.3, 0.28, 12, MUTED, True)
add_text(slide, "Futur", 10.9, 3.72, 1.2, 0.28, 12, MUTED, True, PP_ALIGN.RIGHT)
add_card(slide, 1.0, 4.35, 5.25, 1.35, "Entraînement",
         "Apprendre les paramètres du prétraitement et du modèle.",
         BLUE, PALE_BLUE)
add_card(slide, 7.0, 4.35, 5.25, 1.35, "Validation",
         "Choisir le seuil sans le régler sur les résultats du test.",
         TEAL, PALE_TEAL)
add_pill(slide, "TEST : ÉVALUATION FINALE", 4.25, 6.15, 4.5, AMBER, WHITE, 11)
add_notes(slide, "Durée : 1 minute. Les steps distincts sont ordonnés chronologiquement : "
          "60 % pour entraîner, 20 % pour valider, 20 % pour tester. Le seuil est réglé sur la "
          "validation. Important : le test a été consulté lors d’expériences précédentes ; les chiffres "
          "sont donc exploratoires, pas une mesure totalement indépendante.")

# 5. Model and results
slide = content_slide("Le compromis retenu : XGBoost + seuil validé", "04 • Résultats", 5, "1 min 30")
metrics = [
    ("89,99 %", "Précision", BLUE),
    ("78,68 %", "Rappel", TEAL),
    ("83,96 %", "F1-score", NAVY),
    ("92,70 %", "Average precision", AMBER),
]
for i, (value, label, color) in enumerate(metrics):
    x = 0.78 + i * 3.12
    add_rect(slide, x, 1.55, 2.7, 1.42, PALE, True, RGBColor(220, 229, 236))
    add_text(slide, value, x + 0.12, 1.78, 2.46, 0.48, 25, color, True, PP_ALIGN.CENTER)
    add_text(slide, label, x + 0.12, 2.33, 2.46, 0.32, 12, MUTED, False, PP_ALIGN.CENTER)
add_text(slide, "Sur la période de test", 0.95, 3.38, 4.2, 0.4, 18, NAVY, True)
add_card(slide, 0.95, 3.92, 3.55, 1.2, "1 133 fraudes détectées",
         "sur 1 440 fraudes présentes", TEAL, PALE_TEAL, 15, 12)
add_card(slide, 4.85, 3.92, 3.55, 1.2, "307 fraudes manquées",
         "restent à améliorer", CORAL, PALE_RED, 15, 12)
add_card(slide, 8.75, 3.92, 3.55, 1.2, "126 fausses alertes",
         "transactions normales signalées", AMBER, PALE_AMBER, 15, 12)
add_pill(slide, "SEUIL CHOISI SUR VALIDATION : 0,340403", 3.2, 5.58, 6.95, NAVY, WHITE, 12)
add_text(slide, "Limite à dire clairement : la période de test a déjà été consultée pendant des expériences antérieures.",
         1.0, 6.25, 11.3, 0.36, 11, CORAL, True, PP_ALIGN.CENTER)
add_notes(slide, "Durée : 1 minute 30. Présenter précision, rappel et F1. Au seuil 0,340403, "
          "le modèle détecte 1 133 des 1 440 fraudes du test, manque 307 et produit 126 fausses alertes. "
          "Ne pas présenter l’accuracy seule. Dire explicitement que le jeu de test a déjà été consulté "
          "pendant les expériences : résultats exploratoires, nouvelle période aveugle nécessaire.")

# 6. Decision and explanation
slide = content_slide("Le modèle décide ; l’agent explique", "05 • Explicabilité", 6, "1 min")
add_flow_box(slide, "Transaction", "9 champs BankSim", 0.85, 2.0, 2.0, BLUE, PALE_BLUE)
add_arrow(slide, 2.92, 2.27)
add_flow_box(slide, "XGBoost", "score de risque", 3.32, 2.0, 2.0, BLUE, WHITE)
add_arrow(slide, 5.39, 2.27)
add_flow_box(slide, "Seuil", "0,340403", 5.79, 2.0, 1.65, AMBER, PALE_AMBER)
add_arrow(slide, 7.55, 2.27)
add_flow_box(slide, "Décision", "normal / alerte", 7.95, 2.0, 2.0, CORAL, PALE_RED)
add_text(slide, "Si alerte", 10.0, 2.3, 0.95, 0.28, 12, CORAL, True, PP_ALIGN.CENTER)
add_flow_box(slide, "Agent Groq", "historique + explication", 10.72, 2.0, 1.85, TEAL, PALE_TEAL)
add_card(slide, 1.02, 4.02, 5.2, 1.42, "XGBoost",
         "Produit le score et la décision principale selon le seuil.",
         BLUE, PALE_BLUE, 17, 14)
add_card(slide, 7.05, 4.02, 5.2, 1.42, "Investigation Groq",
         "Aide à résumer le contexte et à proposer une explication.",
         TEAL, PALE_TEAL, 17, 14)
add_text(slide, "L’investigation ne change ni le score, ni le seuil, ni la décision du détecteur.",
         1.2, 6.0, 10.9, 0.48, 17, NAVY, True, PP_ALIGN.CENTER)
add_notes(slide, "Durée : 1 minute. Séparer clairement prédiction et explication. XGBoost "
          "calcule le score et la décision. L’agent intervient ensuite pour contextualiser une alerte. "
          "Le LLM ne tranche pas si la transaction est frauduleuse et ne modifie jamais le score.")

# 7. AWS architecture: detection path
slide = content_slide("Architecture AWS — du fichier au score", "06 • Architecture", 7, "1 min 30")
add_pill(slide, "FLUX DE DÉTECTION", 0.85, 1.42, 2.25, BLUE)
flow = [
    ("Amazon S3", "BankSim", AMBER),
    ("Amazon EC2", "producteur Python", BLUE),
    ("Amazon SQS", "file transactions", AMBER),
    ("AWS Lambda", "validation + appel", BLUE),
    ("SageMaker", "prétraitement + XGBoost", BLUE),
    ("DynamoDB", "score + historique", TEAL),
]
start, width, gap, y = 0.68, 1.75, 0.34, 2.05
for i, (title, subtitle, accent) in enumerate(flow):
    x = start + i * (width + gap)
    add_flow_box(slide, title, subtitle, x, y, width, accent)
    if i < len(flow) - 1:
        add_arrow(slide, x + width + 0.015, y + 0.27, 0.31)
add_rect(slide, 1.25, 4.05, 10.85, 1.05, PALE_TEAL, True, RGBColor(192, 226, 217))
add_text(slide, "Dashboard Streamlit sur ECS / Fargate", 1.55, 4.23, 5.2, 0.32,
         18, TEAL, True)
add_text(slide, "Mode AWS : consulte les scores et l’historique via SageMaker et DynamoDB.",
         1.55, 4.64, 9.8, 0.27, 13, INK)
add_pill(slide, "EC2 : SSM, pas de port entrant", 1.3, 5.65, 3.3, NAVY)
add_pill(slide, "Replay : 1 transaction / seconde", 4.98, 5.65, 3.5, BLUE)
add_pill(slide, "Données persistées : DynamoDB", 8.88, 5.65, 3.15, TEAL)
add_notes(slide, "Durée : 1 minute 30. Suivre la transaction de gauche à droite : BankSim "
          "est stocké dans S3, le producteur EC2 alimente SQS, Lambda valide et appelle SageMaker, "
          "puis le score est stocké dans DynamoDB. Le dashboard tourne sur ECS/Fargate et lit le "
          "backend AWS. EC2 est administré via SSM, sans port entrant.")

# 8. AWS architecture: alerts and monitoring
slide = content_slide("Architecture AWS — investigation et supervision", "06 • Architecture", 8, "1 min")
add_pill(slide, "SI LE SCORE DÉPASSE LE SEUIL", 0.9, 1.5, 3.45, CORAL)
alert_flow = [
    ("Alerte", "SQS FIFO", AMBER),
    ("Investigation", "Lambda", BLUE),
    ("Explication", "Groq API", TEAL),
    ("Résultat", "DynamoDB", TEAL),
]
for i, (title, subtitle, accent) in enumerate(alert_flow):
    x = 0.95 + i * 3.0
    add_flow_box(slide, title, subtitle, x, 2.0, 2.25, accent)
    if i < 3:
        add_arrow(slide, x + 2.35, 2.28, 0.42)
add_text(slide, "Deux DLQ séparées", 0.98, 3.47, 2.4, 0.34, 18, NAVY, True)
monitor = [
    ("DLQ transactions", 0.95, CORAL),
    ("DLQ investigation", 3.3, CORAL),
    ("CloudWatch", 6.15, BLUE),
    ("SNS", 8.55, AMBER),
    ("Email", 10.65, TEAL),
]
for i, (label, x, accent) in enumerate(monitor):
    w = 1.85 if i < 2 else 1.55
    add_rect(slide, x, 4.02, w, 0.65, PALE, True, accent)
    add_text(slide, label, x + 0.08, 4.16, w - 0.16, 0.32,
             12, INK, True, PP_ALIGN.CENTER)
for x in [2.85, 5.35, 7.75, 10.15]:
    add_arrow(slide, x, 4.17, 0.35)
add_rect(slide, 1.2, 5.35, 10.75, 0.72, PALE_AMBER, True, RGBColor(239, 218, 180))
add_text(slide, "Groq est utilisé dans le chemin validé. Bedrock reste désactivé : l’appel a été refusé par les permissions AWS.",
         1.45, 5.53, 10.25, 0.34, 13, INK, True, PP_ALIGN.CENTER)
add_notes(slide, "Durée : 1 minute. Une alerte part dans une FIFO vers une Lambda d’investigation "
          "qui appelle Groq et persiste l’explication. Les deux DLQ sont surveillées par CloudWatch, "
          "avec SNS comme canal d’alerte email. Bedrock n’est pas opérationnel dans ce compte, donc "
          "il n’est pas présenté comme un composant actif.")

# 9. End-to-end AWS proof
slide = content_slide("Un parcours automatique validé sur AWS", "07 • Vérification", 9, "1 min 30")
add_pill(slide, "TEST CIBLÉ • 30 NOVEMBRE 2026", 0.95, 1.5, 3.7, TEAL)
path = ["SQS entrée", "Lambda détection", "SageMaker", "DynamoDB",
        "SQS alerte", "Lambda investigation", "Groq", "DynamoDB"]
for i, label in enumerate(path):
    x = 0.65 + i * 1.58
    add_rect(slide, x, 2.22, 1.3, 0.78, PALE_TEAL if i in (0, 7) else PALE,
             True, TEAL if i in (0, 7) else RGBColor(216, 226, 234))
    add_text(slide, label, x + 0.08, 2.36, 1.14, 0.46, 10, INK, True, PP_ALIGN.CENTER)
    if i < len(path) - 1:
        add_arrow(slide, x + 1.32, 2.41, 0.24)
add_card(slide, 0.95, 3.62, 3.6, 1.25, "Score : 0,8365",
         "Au-dessus du seuil 0,3404", BLUE, PALE_BLUE, 17, 13)
add_card(slide, 4.85, 3.62, 3.6, 1.25, "Investigation : terminée",
         "Backend : Groq • réponse finale", TEAL, PALE_TEAL, 16, 13)
add_card(slide, 8.75, 3.62, 3.6, 1.25, "5 outils consultés",
         "Dans ce scénario d’alerte", AMBER, PALE_AMBER, 16, 13)
add_text(slide, "Cette preuve porte sur un scénario automatique — pas sur la charge, les quotas ou tous les cas possibles.",
         1.0, 5.55, 11.35, 0.46, 14, CORAL, True, PP_ALIGN.CENTER)
add_notes(slide, "Durée : 1 minute 30. Le 30 novembre, une transaction d’alerte envoyée "
          "uniquement à la queue d’entrée a suivi toute la chaîne jusqu’à l’investigation Groq "
          "et au stockage. Le score était 0,8365, au-dessus du seuil 0,3404 ; statut completed, "
          "réponse finale et cinq outils consultés. C’est une preuve ciblée d’intégration, pas un "
          "test de charge ni de résistance aux quotas.")

# 10. DLQ proof
slide = content_slide("L’alerte DLQ : le chemin CloudWatch → SNS", "07 • Vérification", 10, "1 min 30")
steps = [
    ("01", "Message test", "placé directement dans la DLQ transactions", CORAL),
    ("02", "CloudWatch", "voit 1 message visible et passe en ALARM", AMBER),
    ("03", "SNS", "publication de l’alerte réussie", BLUE),
    ("04", "Nettoyage", "message retiré, DLQ vide, alarme revenue à OK", TEAL),
]
for i, (num, title, body, accent) in enumerate(steps):
    x = 0.83 + i * 3.12
    add_pill(slide, num, x, 1.72, 0.56, accent, WHITE, 11)
    add_card(slide, x, 2.18, 2.7, 1.65, title, body, accent,
             PALE_RED if i == 0 else PALE, 15, 12)
    if i < 3:
        add_arrow(slide, x + 2.76, 2.75, 0.3)
add_rect(slide, 1.05, 4.45, 11.15, 1.06, PALE_AMBER, True, RGBColor(239, 218, 180))
add_text(slide, "À ne pas surinterpréter", 1.35, 4.62, 2.5, 0.32, 14, AMBER, True)
add_text(slide, "Le test valide la métrique et la publication SNS ; il ne valide pas les retries/redrive depuis la queue source. La réception réelle de l’email n’a pas été confirmée.",
         3.7, 4.57, 8.15, 0.56, 12, INK)
add_notes(slide, "Durée : 1 minute 30. Expliquer honnêtement le test : un message sentinelle "
          "a été ajouté directement dans la DLQ, CloudWatch a déclenché ALARM et SNS a confirmé "
          "la publication ; le message a ensuite été supprimé et la file vérifiée vide. Ce n’était "
          "pas un message qui a échoué puis a été redirigé après retries. La publication SNS a réussi, "
          "mais l’utilisateur n’a pas confirmé la réception effective dans sa boîte email.")

# 11. Limits and next steps
slide = content_slide("Ce qui fonctionne — et ce qu’il reste à prouver", "08 • Transparence", 11, "1 min 30")
add_card(slide, 0.85, 1.55, 5.65, 1.42, "Validé dans le projet",
         "Pipeline AWS automatique sur un scénario • Dashboard ECS/Fargate déployé • Alertes CloudWatch → SNS testées",
         TEAL, PALE_TEAL, 17, 13)
add_card(slide, 6.82, 1.55, 5.65, 1.42, "Pas encore démontré",
         "Charge élevée • redrive complet après échecs réels • robustesse aux quotas • mesure sur un test resté aveugle",
         AMBER, PALE_AMBER, 17, 13)
add_text(slide, "Sécurité et coûts à expliquer", 0.95, 3.42, 5.0, 0.4, 18, NAVY, True)
add_card(slide, 0.95, 3.95, 3.55, 1.48, "Accès dashboard",
         "HTTP sans TLS ni authentification ; ingress limité à une IPv4 /32.",
         CORAL, PALE_RED, 15, 12)
add_card(slide, 4.85, 3.95, 3.55, 1.48, "Ressources facturables",
         "Endpoint SageMaker, tâche Fargate et rejeu EC2 génèrent des coûts tant qu’ils tournent.",
         AMBER, PALE_AMBER, 15, 12)
add_card(slide, 8.75, 3.95, 3.55, 1.48, "LLM externe",
         "Groq dépend d’un service externe et de quotas ; Bedrock n’est pas autorisé.",
         BLUE, PALE_BLUE, 15, 12)
add_text(slide, "Prochaines étapes : nouvelle période d’évaluation • test de charge contrôlé • TLS/authentification • automatiser le déploiement",
         1.0, 6.0, 11.35, 0.5, 14, NAVY, True, PP_ALIGN.CENTER)
add_notes(slide, "Durée : 1 minute 30. Distinguer déploiement et preuve complète. "
          "L’architecture est déployée et une intégration complète a été testée sur un cas, "
          "mais le modèle nécessite une période de test réellement aveugle. Mentionner les risques "
          "du dashboard HTTP sans TLS/authentification, même si le réseau est limité au /32, "
          "et les coûts SageMaker, Fargate, EC2. Le LLM est Groq ; Bedrock reste refusé.")

# 12. Closing
slide = prs.slides.add_slide(prs.slide_layouts[6])
slide.background.fill.solid()
slide.background.fill.fore_color.rgb = NAVY
add_rect(slide, 0, 0, 13.333, 0.18, CYAN, False, CYAN)
add_pill(slide, "EN RÉSUMÉ", 0.9, 0.82, 1.55, TEAL)
add_text(slide, "FraudFlow relie\nun score à une action compréhensible.",
         0.9, 1.45, 10.5, 1.45, 34, WHITE, True)
closing = [
    ("01", "Détecter", "XGBoost et seuil réglé sur validation", CYAN),
    ("02", "Expliquer", "Investigation Groq après une alerte", TEAL),
    ("03", "Surveiller", "DLQ, CloudWatch et notifications SNS", AMBER),
]
for i, (num, title, desc, accent) in enumerate(closing):
    y = 3.55 + i * 0.86
    add_pill(slide, num, 1.0, y, 0.62, accent)
    add_text(slide, title, 1.85, y - 0.02, 2.0, 0.35, 18, WHITE, True)
    add_text(slide, desc, 4.05, y - 0.02, 6.7, 0.35, 15, RGBColor(195, 216, 225))
add_text(slide, "Merci — questions ?", 0.92, 6.45, 5.8, 0.54, 25, CYAN, True)
add_notes(slide, "Durée : 30 secondes, puis questions. Conclure par les trois verbes : "
          "détecter, expliquer, surveiller. Rappeler que l’alerte est une aide à la revue humaine, "
          "pas une confirmation juridique ou financière de fraude.")

prs.save(OUT)
print(OUT)
