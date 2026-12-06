from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt


OUT = Path(__file__).with_name("FraudFlow_presentation.pptx")
prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)

NAVY = RGBColor(15, 31, 51)
BLUE = RGBColor(27, 105, 166)
CYAN = RGBColor(52, 186, 190)
RED = RGBColor(205, 67, 67)
GREEN = RGBColor(44, 145, 105)
INK = RGBColor(31, 42, 55)
MUTED = RGBColor(91, 105, 120)
LIGHT = RGBColor(244, 247, 249)
WHITE = RGBColor(255, 255, 255)


def textbox(slide, text, x, y, w, h, size=20, color=INK, bold=False,
            align=PP_ALIGN.LEFT, font="Aptos"):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = Inches(0.08)
    frame.margin_right = Inches(0.08)
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = frame.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    return shape


def rect(slide, x, y, w, h, fill, radius=False, line=None):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.color.rgb = line or fill
    return shape


def base(title, number):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = WHITE
    rect(slide, 0, 0, 13.333, 0.18, CYAN)
    textbox(slide, title, 0.65, 0.45, 11.6, 0.6, 27, NAVY, True)
    textbox(slide, f"FraudFlow  |  {number:02d}", 10.9, 7.08, 1.8, 0.25, 9, MUTED, False, PP_ALIGN.RIGHT)
    return slide


def bullet_list(slide, items, x, y, w, line_h=0.48, size=18, color=INK):
    for index, item in enumerate(items):
        textbox(slide, "•", x, y + index * line_h, 0.25, 0.3, size, CYAN, True)
        textbox(slide, item, x + 0.3, y + index * line_h, w - 0.3, 0.38, size, color)


def flow_box(slide, label, x, y, w, fill=LIGHT, accent=BLUE, size=14):
    rect(slide, x, y, w, 0.8, fill, True, accent)
    rect(slide, x, y, 0.08, 0.8, accent)
    textbox(slide, label, x + 0.18, y + 0.08, w - 0.3, 0.62, size, INK, True, PP_ALIGN.CENTER)


# 1. Title
slide = prs.slides.add_slide(prs.slide_layouts[6])
slide.background.fill.solid()
slide.background.fill.fore_color.rgb = NAVY
rect(slide, 0, 0, 13.333, 0.22, CYAN)
textbox(slide, "FraudFlow", 0.85, 1.2, 6.2, 0.9, 42, WHITE, True)
textbox(slide, "Détection intelligente des transactions frauduleuses", 0.9, 2.15, 8.8, 0.7, 25, CYAN, True)
textbox(slide, "Machine Learning  •  Agent intelligent  •  LLM  •  AWS", 0.92, 3.05, 8.8, 0.45, 17, WHITE)
flow_box(slide, "Transaction", 1.0, 5.2, 2.0, RGBColor(29, 55, 78), CYAN, 15)
textbox(slide, "→", 3.15, 5.35, 0.45, 0.3, 23, CYAN, True, PP_ALIGN.CENTER)
flow_box(slide, "Agent", 3.7, 5.2, 2.0, RGBColor(29, 55, 78), CYAN, 15)
textbox(slide, "→", 5.85, 5.35, 0.45, 0.3, 23, CYAN, True, PP_ALIGN.CENTER)
flow_box(slide, "XGBoost + LLM", 6.4, 5.2, 2.5, RGBColor(29, 55, 78), CYAN, 15)
textbox(slide, "→", 9.05, 5.35, 0.45, 0.3, 23, CYAN, True, PP_ALIGN.CENTER)
flow_box(slide, "Alerte", 9.6, 5.2, 1.7, RGBColor(29, 55, 78), RED, 15)
textbox(slide, "Prototype local fonctionnel | Préparation du déploiement AWS", 0.92, 6.55, 9.6, 0.35, 13, RGBColor(190, 207, 220))

# 2. Objective
slide = base("Contexte et objectif", 2)
rect(slide, 0.7, 1.35, 5.7, 4.9, LIGHT, True, RGBColor(220, 228, 235))
textbox(slide, "Le problème", 1.05, 1.65, 4.8, 0.45, 22, BLUE, True)
bullet_list(slide, [
    "Les transactions frauduleuses sont rares.",
    "Une simple accuracy peut être trompeuse.",
    "Les alertes doivent limiter les faux positifs.",
], 1.05, 2.25, 4.9, size=18)
rect(slide, 6.85, 1.35, 5.75, 4.9, NAVY, True, NAVY)
textbox(slide, "Objectif FraudFlow", 7.25, 1.65, 4.8, 0.45, 22, CYAN, True)
bullet_list(slide, [
    "Calculer un score de risque.",
    "Détecter les transactions suspectes.",
    "Afficher une alerte explicable.",
    "Préparer une architecture cloud scalable.",
], 7.25, 2.25, 4.8, size=18, color=WHITE)

# 3. Data
slide = base("Données et contrôle qualité", 3)
stats = [("594 643", "transactions"), ("180", "étapes temporelles"), ("1,21 %", "taux de fraude"), ("0", "valeurs manquantes")]
for i, (value, label) in enumerate(stats):
    x = 0.75 + i * 3.1
    rect(slide, x, 1.45, 2.65, 1.45, LIGHT, True, RGBColor(220, 228, 235))
    textbox(slide, value, x + 0.15, 1.65, 2.35, 0.48, 25, BLUE, True, PP_ALIGN.CENTER)
    textbox(slide, label, x + 0.15, 2.2, 2.35, 0.3, 14, MUTED, False, PP_ALIGN.CENTER)
textbox(slide, "Vérifications réalisées", 0.9, 3.45, 4, 0.4, 22, NAVY, True)
bullet_list(slide, [
    "Labels fraud validés : 0 ou 1.",
    "Aucun doublon détecté.",
    "Montants et étapes contrôlés.",
    "Empreinte SHA-256 pour la traçabilité du dataset.",
], 0.95, 4.05, 11.2, size=18)

# 4. Method
slide = base("Méthodologie de Machine Learning", 4)
labels = ["Dataset", "Split temporel", "Prétraitement", "Entraînement", "Seuil", "Évaluation"]
for i, label in enumerate(labels):
    x = 0.65 + i * 2.12
    flow_box(slide, label, x, 2.0, 1.75, LIGHT, BLUE if i < 4 else CYAN, 14)
    if i < len(labels) - 1:
        textbox(slide, "→", x + 1.78, 2.23, 0.3, 0.3, 20, CYAN, True, PP_ALIGN.CENTER)
textbox(slide, "Train 60 %", 1.8, 3.65, 2.2, 0.45, 17, GREEN, True, PP_ALIGN.CENTER)
textbox(slide, "Validation 20 % : choix du seuil", 5.2, 3.65, 3.1, 0.45, 17, BLUE, True, PP_ALIGN.CENTER)
textbox(slide, "Test 20 % : évaluation finale", 9.1, 3.65, 2.8, 0.45, 17, RED, True, PP_ALIGN.CENTER)
textbox(slide, "Les variables catégorielles sont transformées avec One-Hot Encoding.", 2.2, 5.0, 8.9, 0.5, 19, NAVY, True, PP_ALIGN.CENTER)

# 5. Models
slide = base("Comparaison des modèles", 5)
headers = ["Modèle", "Paramètres", "Average Precision", "F1-score", "Recall"]
widths = [3.0, 2.3, 2.6, 1.8, 1.8]
x0, y0 = 0.8, 1.45
for i, header in enumerate(headers):
    x = x0 + sum(widths[:i])
    rect(slide, x, y0, widths[i], 0.6, NAVY, False, NAVY)
    textbox(slide, header, x + 0.05, y0 + 0.05, widths[i] - 0.1, 0.45, 13, WHITE, True, PP_ALIGN.CENTER)
rows = [
    ("Logistic Regression", "Sans arbres", "0,9176", "0,8246", "0,7674"),
    ("Random Forest", "500 arbres", "0,8566", "0,7975", "0,6958"),
    ("XGBoost", "500 arbres", "0,9270", "0,8396", "0,7868"),
]
for r, row in enumerate(rows):
    y = y0 + 0.62 + r * 0.65
    fill = RGBColor(226, 244, 238) if r == 2 else LIGHT
    for i, value in enumerate(row):
        x = x0 + sum(widths[:i])
        rect(slide, x, y, widths[i], 0.62, fill, False, WHITE)
        textbox(slide, value, x + 0.05, y + 0.05, widths[i] - 0.1, 0.45, 15, GREEN if r == 2 else INK, r == 2, PP_ALIGN.CENTER)
textbox(slide, "Décision : XGBClassifier avec n_estimators = 500", 2.0, 4.55, 9.2, 0.7, 25, GREEN, True, PP_ALIGN.CENTER)
textbox(slide, "Le choix est basé sur les performances mesurées sur la période de test.", 2.1, 5.45, 9.1, 0.4, 15, MUTED, False, PP_ALIGN.CENTER)

# 6. Local stack
slide = base("Pipeline local et état actuel", 6)
steps = ["BankSim CSV", "Producer / Replay", "LocalScorer", "XGBClassifier", "Score + alerte", "Streamlit + SQLite"]
for i, step in enumerate(steps):
    x = 0.55 + i * 2.12
    flow_box(slide, step, x, 1.95, 1.75, LIGHT, BLUE, 13)
    if i < len(steps) - 1:
        textbox(slide, "→", x + 1.78, 2.22, 0.28, 0.3, 18, CYAN, True, PP_ALIGN.CENTER)
textbox(slide, "Fonctionnel aujourd’hui", 0.9, 3.65, 3.4, 0.4, 22, GREEN, True)
bullet_list(slide, [
    "Modèle entraîné et sauvegardé dans artifacts/model.joblib.",
    "Seuil sélectionné sur la validation : 0,3404.",
    "Dashboard local opérationnel.",
    "13 tests automatisés réussis.",
], 0.9, 4.2, 11.2, size=17)

# 7. Agent and LLM
slide = base("Agent intelligent et LLM", 7)
parts = [("Transaction", BLUE), ("Agent", CYAN), ("XGBoost", GREEN), ("LLM", RGBColor(136, 91, 173)), ("Dashboard", RED)]
for i, (label, color) in enumerate(parts):
    x = 0.8 + i * 2.45
    flow_box(slide, label, x, 1.8, 1.85, LIGHT, color, 16)
    if i < len(parts) - 1:
        textbox(slide, "→", x + 1.9, 2.07, 0.35, 0.3, 21, CYAN, True, PP_ALIGN.CENTER)
textbox(slide, "Rôles", 0.95, 3.35, 2, 0.4, 22, NAVY, True)
bullet_list(slide, [
    "XGBoost produit le score et la décision principale.",
    "L’agent orchestre la validation, la prédiction et l’enregistrement.",
    "Le LLM transforme le résultat en explication compréhensible.",
    "Le LLM ne remplace pas le modèle de fraude.",
], 0.95, 3.9, 11.2, size=17)

# 8. AWS
slide = base("Déploiement AWS et prochaines étapes", 8)
aws = [("Kinesis", BLUE), ("Lambda / Agent", CYAN), ("SageMaker\nXGBoost", GREEN), ("Bedrock\nLLM", RGBColor(136, 91, 173)), ("DynamoDB", RED), ("Streamlit\nECS/Fargate", NAVY)]
for i, (label, color) in enumerate(aws):
    x = 0.45 + i * 2.15
    flow_box(slide, label, x, 1.7, 1.7, LIGHT, color, 13)
    if i < len(aws) - 1:
        textbox(slide, "→", x + 1.72, 1.97, 0.28, 0.3, 17, CYAN, True, PP_ALIGN.CENTER)
textbox(slide, "Prochaines étapes", 0.8, 3.35, 3.3, 0.4, 22, NAVY, True)
bullet_list(slide, [
    "Implémenter l’agent et l’intégration LLM.",
    "Remplacer SQLite par DynamoDB et les fichiers locaux par S3.",
    "Déployer le modèle, l’agent et le dashboard sur AWS.",
    "Automatiser les tests et le déploiement avec GitHub Actions.",
], 0.85, 3.9, 11.4, size=17)
textbox(slide, "Objectif : passer d’un prototype local à une solution cloud scalable et explicable.", 1.4, 6.15, 10.5, 0.45, 19, BLUE, True, PP_ALIGN.CENTER)

prs.save(OUT)
print(OUT)