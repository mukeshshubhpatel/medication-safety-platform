"""Drug-class side-effect rules (clinician-curated) and name normalisation.

Ported from the T2DM medication-safety screening project (ade_utils.py), without
the Streamlit / SIDER code. Each rule lists a drug class's common and important
adverse effects; the check-in engine turns them into patient questions.
"""
from __future__ import annotations

import re

ADVERSE_EFFECT_RULES = [
    {
        "match": ("metformin",), "class_match": ("biguanide",),
        "label": "Metformin",
        "common":    ["Nausea", "Diarrhea", "Abdominal discomfort", "Decreased appetite"],
        "important": ["Vitamin B12 deficiency with long-term use", "Lactic acidosis risk in renal failure"],
    },
    {
        "match": ("novolog", "humalog", "apidra", "fiasp", "afrezza", "insulin aspart", "insulin lispro",
                  "insulin glulisine", "insulin glargine", "insulin detemir",
                  "insulin degludec", "basaglar", "lantus", "levemir", "tresiba",
                  "toujeo", "insulin"),
        "class_match": ("insulin",),
        "label": "Insulin",
        "common":    ["Hypoglycemia", "Weight gain", "Injection-site irritation"],
        "important": ["Severe hypoglycemia", "Hypokalemia", "Dosing errors can cause serious events"],
    },
    {
        "match": ("glipizide", "glyburide", "glibenclamide", "glimepiride"), "class_match": ("sulfonylure",),
        "label": "Sulfonylureas",
        "common":    ["Hypoglycemia", "Weight gain", "Nausea"],
        "important": ["Prolonged or severe hypoglycemia, especially in older adults"],
    },
    {
        "match": ("semaglutide", "liraglutide", "dulaglutide", "exenatide", "ozempic",
                  "victoza", "trulicity", "byetta"),
        "class_match": ("glp-1", "glucagon-like peptide"),
        "label": "GLP-1 receptor agonists",
        "common":    ["Nausea", "Vomiting", "Diarrhea", "Constipation"],
        "important": ["Pancreatitis warning symptoms", "Gallbladder disease", "Dehydration"],
    },
    {
        "match": ("empagliflozin", "dapagliflozin", "canagliflozin", "ertugliflozin",
                  "jardiance", "farxiga", "invokana"),
        "class_match": ("sglt2",),
        "label": "SGLT2 inhibitors",
        "common":    ["Increased urination", "Genital yeast infections", "Thirst"],
        "important": ["Volume depletion", "Euglycemic ketoacidosis", "Urinary tract infections"],
    },
    {
        "match": ("sitagliptin", "linagliptin", "alogliptin", "saxagliptin",
                  "januvia", "tradjenta", "nesina", "onglyza"),
        "class_match": ("dpp-4",),
        "label": "DPP-4 inhibitors",
        "common":    ["Headache", "Upper respiratory symptoms", "Mild GI upset"],
        "important": ["Pancreatitis warning symptoms", "Severe joint pain"],
    },
    {
        "match": ("pioglitazone", "actos"), "class_match": ("thiazolidinedione",),
        "label": "Pioglitazone",
        "common":    ["Weight gain", "Edema", "Fracture risk"],
        "important": ["Worsening heart failure", "Liver injury"],
    },
    {
        "match": ("levothyroxine", "synthroid", "levoxyl", "tirosint", "unithroid"),
        "class_match": ("thyroid",),
        "label": "Levothyroxine",
        "common":    ["Palpitations", "Weight loss", "Insomnia", "Tremors"],
        "important": ["Chest pain or rapid heart rate (overdose)", "Bone loss with long-term overuse"],
    },
    {
        "match": ("lisinopril", "enalapril", "ramipril", "benazepril", "captopril"),
        "class_match": ("ace inhibitor",),
        "label": "ACE inhibitors",
        "common":    ["Dry cough", "Dizziness", "Fatigue"],
        "important": ["Angioedema (swelling of face/throat)", "Hyperkalemia", "Kidney function changes"],
    },
    {
        "match": ("amlodipine", "norvasc", "nifedipine", "felodipine", "nicardipine"),
        "class_match": ("dihydropyridine",),
        "label": "Calcium channel blockers (dihydropyridine)",
        "common":    ["Ankle swelling", "Flushing", "Headache", "Dizziness"],
        "important": [],
    },
    {
        "match": ("diltiazem", "verapamil", "cardizem"),
        "class_match": ("non-dihydropyridine",),
        "label": "Calcium channel blockers (non-dihydropyridine)",
        "common":    ["Constipation", "Dizziness", "Ankle swelling"],
        "important": ["Slow heart rate", "Worsening heart failure"],
    },
    {
        "match": ("atorvastatin", "rosuvastatin", "simvastatin", "pravastatin",
                  "lovastatin", "lipitor", "crestor", "zocor"),
        "class_match": ("statin",),
        "label": "Statins",
        "common":    ["Muscle aches", "Headache", "Nausea", "Joint pain", "Myopathy"],
        "important": ["Rhabdomyolysis (severe muscle breakdown)", "Liver enzyme elevation"],
    },
    {
        "match": ("acarbose",), "class_match": ("alpha-glucosidase",),
        "label": "Acarbose",
        "common":    ["Flatulence", "Bloating", "Diarrhea"],
        "important": ["Elevated liver enzymes", "Hypoglycemia when combined with other agents"],
    },
    {
        "match": ("glucagon", "baqsimi", "gvoke"), "class_match": ("glucagon",),
        "label": "Glucagon rescue therapy",
        "common":    ["Nausea", "Vomiting", "Headache"],
        "important": [],
    },
    {
        "match": ("aspirin",), "class_match": ("salicylate", "nsaid"),
        "label": "Aspirin",
        "common":    ["Stomach upset", "Easy bruising"],
        "important": ["Stomach bleeding (black or bloody stools)", "Unusual bleeding that won't stop"],
    },
    {
        "match": ("tramadol", "ultram"), "class_match": (),
        "label": "Tramadol",
        "common":    ["Nausea", "Dizziness", "Constipation", "Drowsiness"],
        "important": ["Serotonin syndrome when combined with antidepressants",
                      "Severe drowsiness affecting breathing", "Falls or unsteadiness"],
    },
    {
        "match": ("fluoxetine", "prozac", "sertraline", "zoloft", "paroxetine", "paxil",
                  "citalopram", "celexa", "escitalopram", "lexapro", "fluvoxamine"),
        "class_match": ("ssri",),
        "label": "SSRIs",
        "common":    ["Nausea", "Trouble sleeping", "Feeling nervous or restless", "Diarrhea"],
        "important": ["Serious mood changes or thoughts of harming yourself",
                      "Low sodium (confusion, nausea, falls)",
                      "Serotonin syndrome when combined with other serotonergic drugs",
                      "Falls or unsteadiness"],
    },
    {
        "match": ("hydrochlorothiazide", "hctz", "chlorthalidone", "indapamide"), "class_match": ("thiazide",),
        "label": "Thiazide diuretics",
        "common":    ["Increased urination", "Dizziness", "Muscle cramps"],
        "important": ["Signs of low sodium or potassium (confusion, severe weakness)",
                      "Gout flare (sudden joint pain, often in the big toe)"],
    },
    {
        "match": ("gabapentin", "neurontin", "pregabalin", "lyrica"), "class_match": ("gabapentinoid",),
        "label": "Gabapentin",
        "common":    ["Drowsiness", "Dizziness", "Swelling in hands or feet"],
        "important": ["Severe drowsiness affecting breathing", "Falls or unsteadiness", "Mood or behavior changes"],
    },

    # ── High-risk drug classes in older adults (AGS Beers Criteria classes,
    #    FDA label boxed/major warnings). Class-level, not case-specific. ──
    {
        "match": ("lorazepam", "alprazolam", "diazepam", "clonazepam", "temazepam", "ativan", "xanax", "valium"),
        "class_match": ("benzodiazepine",), "label": "Benzodiazepines",
        "common":    ["Drowsiness", "Dizziness"],
        "important": ["Falls or unsteadiness", "Confusion or memory problems",
                      "Severe drowsiness affecting breathing (especially with opioids)"],
    },
    {
        "match": ("zolpidem", "eszopiclone", "zaleplon", "ambien", "lunesta"),
        "class_match": ("hypnotic",), "label": "Sleep medicines (Z-drugs)",
        "common":    ["Drowsiness", "Dizziness"],
        "important": ["Falls or unsteadiness", "Confusion or memory problems"],
    },
    {
        "match": ("oxybutynin", "tolterodine", "solifenacin", "darifenacin", "trospium", "ditropan"),
        "class_match": ("antimuscarinic",), "label": "Bladder antimuscarinics",
        "common":    ["Dry mouth", "Constipation"],
        "important": ["Confusion or memory problems", "Falls or unsteadiness"],
    },
    {
        "match": ("diphenhydramine", "hydroxyzine", "chlorpheniramine", "doxylamine", "benadryl"),
        "class_match": ("first-generation antihistamine",), "label": "Sedating antihistamines",
        "common":    ["Drowsiness", "Dry mouth", "Constipation"],
        "important": ["Confusion or memory problems", "Falls or unsteadiness"],
    },
    {
        "match": ("amitriptyline", "nortriptyline", "imipramine", "doxepin", "clomipramine"),
        "class_match": ("tricyclic",), "label": "Tricyclic antidepressants",
        "common":    ["Dry mouth", "Constipation", "Drowsiness", "Dizziness"],
        "important": ["Confusion or memory problems", "Falls or unsteadiness", "Palpitations"],
    },
    {
        "match": ("oxycodone", "hydrocodone", "morphine", "hydromorphone", "fentanyl", "codeine",
                  "oxycontin", "percocet", "norco"),
        "class_match": ("opioid",), "label": "Opioids",
        "common":    ["Constipation", "Drowsiness", "Nausea", "Dizziness"],
        "important": ["Severe drowsiness affecting breathing", "Falls or unsteadiness",
                      "Confusion or memory problems"],
    },
    {
        "match": ("ibuprofen", "naproxen", "diclofenac", "meloxicam", "celecoxib", "ketorolac",
                  "indomethacin", "advil", "motrin", "aleve", "nsaid"),
        "class_match": ("nsaid",), "label": "NSAIDs",
        "common":    ["Stomach upset", "Ankle swelling"],
        "important": ["Stomach bleeding (black or bloody stools)", "Kidney injury",
                      "High potassium (hyperkalemia)", "Worsening heart failure"],
    },
    {
        "match": ("warfarin", "coumadin", "apixaban", "eliquis", "rivaroxaban", "xarelto",
                  "dabigatran", "edoxaban"),
        "class_match": ("anticoagulant",), "label": "Anticoagulants",
        "common":    ["Easy bruising"],
        "important": ["Unusual bleeding that won't stop", "Stomach bleeding (black or bloody stools)"],
    },
    {
        "match": ("digoxin", "lanoxin"), "class_match": ("cardiac glycoside",), "label": "Digoxin",
        "common":    ["Nausea", "Decreased appetite"],
        "important": ["Slow heart rate", "Vision changes (yellow or blurred vision)",
                      "Confusion or memory problems"],
    },
    {
        "match": ("omeprazole", "pantoprazole", "esomeprazole", "lansoprazole", "rabeprazole",
                  "prilosec", "nexium", "protonix"),
        "class_match": ("proton pump",), "label": "Proton pump inhibitors",
        "common":    ["Headache", "Diarrhea"],
        "important": ["Low magnesium with long-term use (muscle cramps, tremor, palpitations)",
                      "Vitamin B12 deficiency with long-term use",
                      "Bone loss with long-term use"],
    },
    {
        "match": ("furosemide", "bumetanide", "torsemide", "lasix"),
        "class_match": ("loop diuretic",), "label": "Loop diuretics",
        "common":    ["Increased urination", "Dizziness", "Muscle cramps"],
        "important": ["Dehydration", "Low sodium or potassium (confusion, severe weakness)",
                      "Kidney function changes", "Falls or unsteadiness"],
    },
    {
        "match": ("spironolactone", "eplerenone", "amiloride", "triamterene", "aldactone"),
        "class_match": ("potassium-sparing",), "label": "Potassium-sparing diuretics",
        "common":    ["Dizziness", "Increased urination"],
        "important": ["High potassium (hyperkalemia)", "Kidney function changes"],
    },
    {
        "match": ("losartan", "valsartan", "irbesartan", "olmesartan", "candesartan", "telmisartan"),
        "class_match": ("angiotensin receptor",), "label": "ARBs",
        "common":    ["Dizziness", "Fatigue"],
        "important": ["Hyperkalemia", "Kidney function changes"],
    },
    {
        "match": ("metoprolol", "carvedilol", "atenolol", "bisoprolol", "propranolol", "nebivolol"),
        "class_match": ("beta blocker", "beta-blocker"), "label": "Beta-blockers",
        "common":    ["Fatigue", "Dizziness"],
        "important": ["Slow heart rate"],
    },
    {
        "match": ("metoclopramide", "prochlorperazine", "promethazine", "haloperidol", "reglan", "compazine"),
        "class_match": ("dopamine antagonist",), "label": "Dopamine-blocking antiemetics/antipsychotics",
        "common":    ["Drowsiness", "Feeling nervous or restless"],
        "important": ["Tremor, stiffness or slow movement (parkinsonism)", "Falls or unsteadiness"],
    },
    {
        "match": ("donepezil", "rivastigmine", "galantamine", "aricept"),
        "class_match": ("cholinesterase inhibitor",), "label": "Cholinesterase inhibitors",
        "common":    ["Nausea", "Diarrhea", "Trouble sleeping"],
        "important": ["Urinary urgency or incontinence", "Slow heart rate"],
    },
    {
        "match": ("prednisone", "prednisolone", "methylprednisolone", "dexamethasone", "hydrocortisone"),
        "class_match": ("corticosteroid",), "label": "Corticosteroids (oral)",
        "common":    ["Trouble sleeping", "Feeling nervous or restless", "Weight gain"],
        "important": ["High blood sugar (hyperglycemia)", "Mood or behavior changes",
                      "Bone loss with long-term use", "Tendon pain or rupture (with fluoroquinolones)"],
    },
    {
        "match": ("ciprofloxacin", "levofloxacin", "moxifloxacin", "ofloxacin", "cipro", "levaquin"),
        "class_match": ("fluoroquinolone",), "label": "Fluoroquinolones",
        "common":    ["Nausea", "Diarrhea", "Dizziness"],
        "important": ["Tendon pain or rupture", "Numbness or tingling (nerve damage)",
                      "Confusion or memory problems"],
    },
    {
        "match": ("clarithromycin", "erythromycin", "azithromycin"),
        "class_match": ("macrolide",), "label": "Macrolide antibiotics",
        "common":    ["Nausea", "Diarrhea", "Abdominal discomfort"],
        "important": [],
    },
    {
        "match": ("trimethoprim", "sulfamethoxazole", "bactrim", "septra"),
        "class_match": ("sulfonamide",), "label": "Trimethoprim-sulfamethoxazole",
        "common":    ["Nausea"],
        "important": ["High potassium (hyperkalemia)", "Unusual bleeding when taken with warfarin"],
    },
    {
        "match": ("amiodarone", "pacerone", "cordarone"), "class_match": ("antiarrhythmic",),
        "label": "Amiodarone",
        "common":    ["Nausea", "Tremor"],
        "important": ["Lung damage (new cough or shortness of breath)", "Slow heart rate",
                      "Liver injury", "Vision changes"],
    },
    {
        "match": ("nitrofurantoin", "macrobid", "macrodantin"), "class_match": (),
        "label": "Nitrofurantoin",
        "common":    ["Nausea", "Headache"],
        "important": ["Lung damage (new cough or shortness of breath)",
                      "Numbness or tingling (nerve damage)", "Liver injury"],
    },
    {
        "match": ("tamsulosin", "doxazosin", "terazosin", "prazosin", "alfuzosin", "flomax"),
        "class_match": ("alpha blocker", "alpha-blocker"), "label": "Alpha-blockers",
        "common":    ["Dizziness"],
        "important": ["Falls or unsteadiness"],
    },
    {
        "match": ("tiotropium", "ipratropium", "umeclidinium", "spiriva"),
        "class_match": ("inhaled anticholinergic",), "label": "Inhaled anticholinergics",
        "common":    ["Dry mouth", "Constipation"],
        "important": [],
    },
    {
        "match": ("alendronate", "risedronate", "ibandronate", "fosamax"),
        "class_match": ("bisphosphonate",), "label": "Bisphosphonates",
        "common":    ["Stomach upset", "Muscle aches"],
        "important": [],
    },
    {
        "match": ("acetaminophen", "paracetamol", "tylenol"), "class_match": (),
        "label": "Acetaminophen",
        "common":    [],
        "important": ["Liver injury at high doses"],
    },
    # keep last: plain "potassium" also appears in salt names like "losartan potassium"
    {
        "match": ("potassium chloride", "klor-con", "k-dur", "potassium"),
        "class_match": ("potassium supplement",), "label": "Potassium supplements",
        "common":    ["Stomach upset"],
        "important": ["High potassium (hyperkalemia)"],
    },
]


# ── String normalization ───────────────────────────────────────────────────────


def normalize_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def normalize_compact(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").lower()).strip()


def match_rule(drug_name: str) -> dict | None:
    """The rule whose match terms appear in the drug name, if any."""
    name_lower = drug_name.lower()
    for rule in ADVERSE_EFFECT_RULES:
        if any(token in name_lower for token in rule["match"]):
            return rule
    return None
