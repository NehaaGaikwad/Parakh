"""Where every number used for planning comes from. Figures are restated, not reproduced text."""

from __future__ import annotations

SOURCES = {
    "nin_rda_2020": {
        "title": "Nutrient Requirements for Indians: Recommended Dietary Allowances and Estimated Average Requirements (2020), brief note",
        "organisation": "ICMR-National Institute of Nutrition", "url": "https://www.nin.res.in/rdabook/brief_note.pdf",
        "used_for": "Energy per kg of body weight by activity; protein 0.83 g per kg per day.", "accessed": "2027-01-02",
    },
    "nin_plate": {
        "title": "My Plate for the Day", "organisation": "ICMR-National Institute of Nutrition",
        "url": "https://www.nin.res.in/downloads/My%20plate%20for%20the%20day%20A4.pdf",
        "used_for": "Food-group amounts for a day of about 2000 kcal.", "accessed": "2027-01-02",
    },
    "nin_dgi_2024": {
        "title": "Dietary Guidelines for Indians (2024)", "organisation": "ICMR-National Institute of Nutrition",
        "url": "https://www.nin.res.in/dietaryguidelines/pdfjs/locale/DGI24thJune2024fin.pdf",
        "used_for": "Reference reading. Copyright NIN: its text is not reproduced here.", "accessed": "2027-01-02",
    },
    "who_healthy_diet": {
        "title": "Healthy diet (fact sheet)", "organisation": "World Health Organization",
        "url": "https://www.who.int/news-room/fact-sheets/detail/healthy-diet",
        "used_for": "Limits for salt, free sugars and fats; at least 400 g of vegetables and fruit; 25 g of fibre.", "accessed": "2027-01-02",
    },
    "niddk_nafld": {
        "title": "Eating, Diet & Nutrition for NAFLD & NASH", "organisation": "US National Institute of Diabetes and Digestive and Kidney Diseases",
        "url": "https://www.niddk.nih.gov/health-information/liver-disease/nafld-nash/eating-diet-nutrition",
        "used_for": "Fatty liver: less saturated and trans fat, few simple sugars, little alcohol.", "accessed": "2027-01-02",
    },
    "nhs_pregnancy": {
        "title": "Foods to avoid in pregnancy", "organisation": "NHS (England)", "url": "https://www.nhs.uk/pregnancy/keeping-well/foods-to-avoid/",
        "used_for": "Raw or undercooked egg, meat and fish, unpasteurised dairy, caffeine and alcohol.", "accessed": "2027-01-02",
    },
    "who_sodium": {
        "title": "Sodium reduction (fact sheet)", "organisation": "World Health Organization",
        "url": "https://www.who.int/news-room/fact-sheets/detail/sodium-reduction",
        "used_for": "Under 2000 mg sodium (5 g salt) a day.", "accessed": "2027-01-02",
    },
    "acsm_2016": {
        "title": "Nutrition and Athletic Performance (joint position statement, 2016)", "organisation": "Academy of Nutrition and Dietetics, Dietitians of Canada, American College of Sports Medicine",
        "url": "https://pubmed.ncbi.nlm.nih.gov/26920240/", "used_for": "Protein of 1.2 to 2.0 g per kg for people training to build muscle.", "accessed": "2027-01-02",
    },
    "usda_sr": {
        "title": "FoodData Central, SR Legacy (April 2018)", "organisation": "US Department of Agriculture",
        "url": "https://fdc.nal.usda.gov/", "used_for": "Nutrient values of ingredients. Public domain.", "accessed": "2027-01-02",
    },
}

# (kcal per day, reference body weight in kg), ICMR-NIN 2020.
ENERGY = {
    "male": {"sedentary": (2110, 65), "moderate": (2710, 65), "heavy": (3470, 65)},
    "female": {"sedentary": (1660, 55), "moderate": (2130, 55), "heavy": (2720, 55)},
}
PROTEIN_G_PER_KG = 0.83
GOAL_PROTEIN_G_PER_KG = {"muscle": 1.4}
# "My Plate for the Day", grams at about 2000 kcal.
PLATE_2000 = {"Vegetables": 400, "Fruit": 100, "Cereals and millets": 250, "Pulses, eggs or flesh foods": 85, "Milk or curd (ml)": 300, "Nuts and seeds": 35, "Fats and oils": 27}
# ICMR-NIN 2020 additions: (kcal, protein g) on top of the pre-pregnancy figures.
PREGNANCY_EXTRA = {1: (0, 0), 2: (350, 9.5), 3: (350, 22)}
LACTATION_EXTRA = {"0-6": (600, 16.9), "7-12": (520, 13.6)}
# What each plan does, and who says so.
CARE = {
    "diabetes": ("who_healthy_diet", ["No sweets, dried-fruit snacks or sweetened milk drinks.", "Free sugars kept under 5% of energy.", "Pulses, whole grains, vegetables and whole fruit for fibre.", "Recipes use half the salt."]),
    "hypertension": ("who_sodium", ["Recipes use half the salt.", "Aim under 2000 mg sodium (5 g salt) a day, counting pickles, papad and packaged food.", "Fruit and vegetables every day."]),
    "heart": ("who_healthy_diet", ["Saturated fat under 10% of energy and trans fat under 1%.", "Recipes use half the salt.", "Fruit, vegetables, pulses and whole grains."]),
    "fatty_liver": ("niddk_nafld", ["No sweets or sweetened drinks.", "Less saturated and trans fat.", "Avoid or limit alcohol.", "Recipes use half the salt."]),
    "pregnancy": ("nhs_pregnancy", ["Extra energy and protein by trimester (ICMR-NIN).", "No raw sprouts, and no coffee or tea in the plan. Caffeine under 200 mg a day.", "Cook eggs, meat and fish thoroughly. Only pasteurised milk. No alcohol.", "Recipes use half the salt."]),
    "breastfeeding": ("nin_rda_2020", ["Extra energy and protein for milk (ICMR-NIN).", "Recipes use half the salt."]),
}
HEALTHY_BMI_TOP = 23.0  # upper end of the healthy range commonly used for Asian adults

REVIEW_NOTICE = (
    "Not reviewed by a doctor or dietitian. This plan is assembled by fixed rules from public guidance and is "
    "general information, not medical advice."
)
