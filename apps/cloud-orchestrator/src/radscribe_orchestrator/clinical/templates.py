"""Unified multi-system structured clinical templates, default voice macros, and patient context."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Optional

from radscribe_schemas import (
    ClinicalVoiceMacro,
    FewShotStyleExample,
    FieldState,
    Laterality,
    PatientContext,
    PriorStudySummary,
    StyleProfile,
    TrackedPriorLesion,
)


@dataclass(frozen=True)
class ClinicalFieldDef:
    field_id: str
    label: str
    default_normal: str
    anatomy_side: Laterality = Laterality.UNSPECIFIED
    keywords: tuple[str, ...] = ()


@dataclass(frozen=True)
class ClinicalTemplateDef:
    template_id: str
    name: str
    modality: str
    loinc_code: str
    indication_default: str
    technique_default: str
    fields: tuple[ClinicalFieldDef, ...]


CLINICAL_TEMPLATES: list[ClinicalTemplateDef] = [
    ClinicalTemplateDef(
        template_id="mri_abdomen_pelvis",
        name="MRI OF THE ABDOMEN AND PELVIS WITHOUT/WITH CONTRAST",
        modality="MRI",
        loinc_code="24558-9",
        indication_default="Abdominal and pelvic evaluation.",
        technique_default="Multiplanar, multisequence MRI of the abdomen and pelvis was performed, from the dome of diaphragm through the pubic symphysis, before and after the uneventful administration of Gadavist intravenous contrast.",
        fields=(
            ClinicalFieldDef(
                "liver",
                "LIVER",
                "The liver is normal in morphology. Normal hepatic signal intensity. No evidence for fat or iron deposition. The parenchyma enhances homogeneously without suspicious focal lesion. The portal veins are patent. Patent hepatic veins.",
                Laterality.RIGHT,
                ("liver", "hepatic", "segment", "portal vein", "steatosis", "fatty", "hemangioma", "hcc", "washout", "capsular", "cirrhosis", "iron"),
            ),
            ClinicalFieldDef(
                "biliary_system",
                "BILIARY SYSTEM",
                "No intrahepatic biliary ductal dilatation. The common duct is normal in caliber.",
                Laterality.RIGHT,
                ("biliary", "bile duct", "common duct", "cbd", "gallbladder", "cholelithiasis", "gallstone", "cholecyst"),
            ),
            ClinicalFieldDef(
                "spleen",
                "SPLEEN",
                "The spleen is normal in size. No focal suspicious splenic lesion. Patent splenic vein.",
                Laterality.LEFT,
                ("spleen", "splenic", "splenectomy", "splenomegaly"),
            ),
            ClinicalFieldDef(
                "pancreas",
                "PANCREAS",
                "The pancreas is normal in signal. No main pancreatic ductal dilatation.",
                Laterality.LEFT,
                ("pancrea", "ipmn", "pancreatic duct", "side branch"),
            ),
            ClinicalFieldDef(
                "adrenals",
                "ADRENAL GLANDS",
                "No adrenal gland mass.",
                Laterality.BILATERAL,
                ("adrenal", "adenoma"),
            ),
            ClinicalFieldDef(
                "kidneys",
                "KIDNEYS",
                "No hydronephrosis. Nephrograms are symmetric. No enhancing renal lesion.",
                Laterality.BILATERAL,
                ("kidney", "renal", "nephrogram", "nephrectomy", "nephrostom", "hydronephrosis", "angiomyolipoma", "bosniak", "parapelvic", "proteinaceous", "rcc", "ureter"),
            ),
            ClinicalFieldDef(
                "lymph_nodes_peritoneum",
                "LYMPH NODES/PERITONEUM",
                "No abdominal lymphadenopathy or ascites.",
                Laterality.MIDLINE,
                ("lymph", "adenopathy", "ascites", "peritone", "retroperitone", "aortocaval", "para-aortic", "periceliac", "sma", "carcinomatosis", "mesenter", "nodularity"),
            ),
            ClinicalFieldDef(
                "gi",
                "GI",
                "No bowel obstruction.",
                Laterality.MIDLINE,
                ("bowel", "gi", "colon", "small bowel", "stomach", "gastric", "appendix", "appendic", "diverticul", "rectum", "sigmoid", "duoden"),
            ),
            ClinicalFieldDef(
                "vessels",
                "VESSELS",
                "No abdominal aortic aneurysm. Normal caliber abdominal aorta.",
                Laterality.MIDLINE,
                ("vessel", "aorta", "aortic", "aneurysm", "ivc", "iliac artery", "dissection", "thrombus", "atherosclero"),
            ),
            ClinicalFieldDef(
                "abdominal_wall",
                "ABDOMINAL WALL",
                "Intact abdominal wall without hernia.",
                Laterality.MIDLINE,
                ("abdominal wall", "diastasis", "hernia", "umbilical", "ventral", "incisional", "subcutaneous"),
            ),
            ClinicalFieldDef(
                "reproductive",
                "REPRODUCTIVE",
                "Unremarkable pelvic reproductive organs without suspicious adnexal mass.",
                Laterality.MIDLINE,
                ("reproductive", "uterus", "uterine", "retroverted", "fibroid", "endometri", "ovary", "ovarian", "adnexa", "cervix", "prostate", "seminal", "pelvic"),
            ),
            ClinicalFieldDef(
                "pelvic_sidewalls_groin",
                "PELVIC SIDE WALLS AND GROIN",
                "No lymphadenopathy.",
                Laterality.BILATERAL,
                ("pelvic side", "sidewall", "groin", "inguinal", "obturator", "external iliac"),
            ),
            ClinicalFieldDef(
                "bladder",
                "BLADDER",
                "Unremarkable.",
                Laterality.MIDLINE,
                ("bladder", "urinary bladder", "periureteral", "diverticulum", "cystoscopy", "foley"),
            ),
            ClinicalFieldDef(
                "msk",
                "MSK",
                "No suspicious osseous lesion.",
                Laterality.UNSPECIFIED,
                ("msk", "osseous", "bone", "spine", "vertebral", "marrow", "fracture", "rib", "sacr", "hip", "femur", "degenerative"),
            ),
            ClinicalFieldDef(
                "impression",
                "IMPRESSION",
                "No acute abnormality in the abdomen or pelvis.",
                Laterality.UNSPECIFIED,
                ("impression", "summary", "conclusion"),
            ),
        ),
    ),
    ClinicalTemplateDef(
        template_id="ct_cap_default",
        name="CT Chest, Abdomen, and Pelvis with Contrast",
        modality="CT_CAP",
        loinc_code="79103-8",
        indication_default="Oncologic staging and longitudinal surveillance.",
        technique_default="Helical CT of the chest, abdomen, and pelvis with intravenous contrast.",
        fields=(
            ClinicalFieldDef("lungs_airways", "Lungs and Airways", "Lungs are clear without focal consolidation, pulmonary nodule, or pneumothorax.", Laterality.BILATERAL, ("lung", "lobe", "nodule", "pleural", "pneumothorax", "effusion", "consolidat", "airway", "bronch", "rul", "rml", "rll", "lul", "lll")),
            ClinicalFieldDef("mediastinum_hilum", "Mediastinum and Hilum", "No mediastinal or hilar lymphadenopathy. Heart size is normal without pericardial effusion.", Laterality.MIDLINE, ("mediastin", "hil", "lymph node", "subcarinal", "pericard", "heart", "aorta", "embol")),
            ClinicalFieldDef("liver_biliary", "Liver and Biliary Tree", "Liver is normal in size and attenuation without focal hepatic lesion. No biliary ductal dilatation.", Laterality.RIGHT, ("liver", "hepatic", "segment", "gallbladder", "biliary", "steatosis")),
            ClinicalFieldDef("spleen_pancreas", "Spleen and Pancreas", "Spleen and pancreas are unremarkable without focal mass or ductal dilatation.", Laterality.LEFT, ("spleen", "splenic", "pancrea")),
            ClinicalFieldDef("adrenals", "Adrenal Glands", "Adrenal glands are normal bilaterally without nodule.", Laterality.BILATERAL, ("adrenal",)),
            ClinicalFieldDef("kidneys_ureters", "Kidneys and Ureters", "Kidneys enhance symmetrically without hydronephrosis, obstructing calculus, or solid renal mass.", Laterality.BILATERAL, ("kidney", "renal", "hydronephrosis", "ureter", "stone", "calculus", "cyst")),
            ClinicalFieldDef("bowel_peritoneum", "Bowel and Peritoneum", "Bowel loops are normal in caliber without obstruction, free air, or free fluid.", Laterality.MIDLINE, ("bowel", "colon", "appendix", "appendic", "peritone", "ascites", "pneumoperitoneum", "free air")),
            ClinicalFieldDef("pelvis_reproductive", "Pelvis and Reproductive Organs", "Urinary bladder and pelvic organs are unremarkable without pelvic mass or free fluid.", Laterality.MIDLINE, ("pelvi", "bladder", "uterus", "ovary", "ovarian", "prostate", "adnexa")),
            ClinicalFieldDef("bones_soft_tissues", "Bones and Soft Tissues", "No suspicious lytic or blastic osseous lesion. Visualized soft tissues are unremarkable.", Laterality.UNSPECIFIED, ("bone", "osseous", "spine", "fracture", "rib", "vertebral", "soft tissue")),
            ClinicalFieldDef("impression", "Impression", "No acute cardiopulmonary, abdominal, or pelvic abnormality.", Laterality.UNSPECIFIED, ("impression", "summary", "conclusion")),
        ),
    ),
    ClinicalTemplateDef(
        template_id="ct_chest_pe",
        name="CT Pulmonary Angiography (Chest PE Protocol)",
        modality="CT",
        loinc_code="42272-5",
        indication_default="Acute dyspnea and pleuritic chest pain; evaluate for pulmonary embolism.",
        technique_default="Contrast-enhanced CT pulmonary angiography of the chest.",
        fields=(
            ClinicalFieldDef("pulmonary_arteries", "Pulmonary Arteries", "Main, lobar, segmental, and subsegmental pulmonary arteries are patent without filling defect.", Laterality.BILATERAL, ("embol", "pe", "pulmonary arter", "filling defect", "saddle", "thrombus")),
            ClinicalFieldDef("heart_mediastinum", "Heart and Mediastinum", "Normal cardiac chamber size without right heart strain (RV/LV ratio normal). No pericardial effusion.", Laterality.MIDLINE, ("heart", "rv", "lv", "ventric", "mediastin", "aorta", "dissection", "pericard")),
            ClinicalFieldDef("lungs_pleura", "Lungs and Pleura", "Lungs are clear without consolidation, pulmonary nodule, pneumothorax, or pleural effusion.", Laterality.BILATERAL, ("lung", "lobe", "nodule", "pneumothorax", "effusion", "infarct", "consolidat")),
            ClinicalFieldDef("upper_abdomen_bones", "Upper Abdomen and Osseous Structures", "Visualized upper abdomen and thoracic osseous structures are unremarkable.", Laterality.UNSPECIFIED, ("bone", "rib", "spine", "liver", "adrenal")),
            ClinicalFieldDef("impression", "Impression", "No pulmonary embolism or acute intrathoracic abnormality.", Laterality.UNSPECIFIED, ("impression",)),
        ),
    ),
    ClinicalTemplateDef(
        template_id="mri_brain",
        name="MRI Brain without and with Contrast",
        modality="MRI",
        loinc_code="24590-2",
        indication_default="Headache and focal neurologic deficit; evaluate for acute ischemia or mass.",
        technique_default="Multiplanar T1, T2, FLAIR, DWI/ADC, SWI, and post-contrast T1 MRI of the brain.",
        fields=(
            ClinicalFieldDef("parenchyma_dwi", "Brain Parenchyma and Diffusion", "No acute territorial infarct, restricted diffusion, mass, or abnormal parenchymal enhancement.", Laterality.BILATERAL, ("infarct", "ischemi", "diffusion", "dwi", "mass", "glioma", "lobe", "frontal", "temporal", "parietal", "occipital", "cerebell")),
            ClinicalFieldDef("hemorrhage_extraaxial", "Hemorrhage and Extra-Axial Spaces", "No intracranial hemorrhage, subdural/epidural collection, or midline shift.", Laterality.MIDLINE, ("hemorrhage", "bleed", "subdural", "epidural", "subarachnoid", "midline shift", "herniat")),
            ClinicalFieldDef("ventricles_cisterns", "Ventricles and Basal Cisterns", "Ventricles and sulci are normal in size and configuration without hydrocephalus.", Laterality.MIDLINE, ("ventricle", "hydrocephalus", "cistern", "sulci")),
            ClinicalFieldDef("vessels_sinuses", "Intracranial Vessels and Paranasal Sinuses", "Major intracranial flow voids are preserved. Paranasal sinuses and mastoid air cells are clear.", Laterality.UNSPECIFIED, ("vessel", "aneurysm", "sinus", "mastoid", "flow void")),
            ClinicalFieldDef("impression", "Impression", "No acute intracranial abnormality.", Laterality.UNSPECIFIED, ("impression",)),
        ),
    ),
    ClinicalTemplateDef(
        template_id="ct_abdomen_pelvis",
        name="CT Abdomen and Pelvis with Contrast",
        modality="CT",
        loinc_code="44136-0",
        indication_default="Right lower quadrant abdominal pain.",
        technique_default="Helical CT of the abdomen and pelvis with intravenous contrast.",
        fields=(
            ClinicalFieldDef("liver_biliary", "Liver and Biliary Tree", "Liver and gallbladder are unremarkable without focal lesion or biliary dilatation.", Laterality.RIGHT, ("liver", "hepatic", "gallbladder", "biliary")),
            ClinicalFieldDef("spleen_pancreas_adrenals", "Spleen, Pancreas, and Adrenals", "Spleen, pancreas, and adrenal glands are unremarkable.", Laterality.BILATERAL, ("spleen", "pancrea", "adrenal")),
            ClinicalFieldDef("kidneys_ureters", "Kidneys and Ureters", "No hydronephrosis, renal mass, or obstructing urolithiasis.", Laterality.BILATERAL, ("kidney", "renal", "stone", "calculus", "hydronephrosis", "cyst")),
            ClinicalFieldDef("bowel_appendix", "Bowel and Appendix", "Appendix is normal in caliber without inflammatory stranding. No bowel obstruction or free air.", Laterality.RIGHT, ("appendix", "appendic", "bowel", "colon", "diverticul", "free air", "pneumoperitoneum")),
            ClinicalFieldDef("pelvis_bones", "Pelvis and Osseous Structures", "Pelvic organs and visualized osseous structures are unremarkable.", Laterality.MIDLINE, ("pelvi", "bladder", "uterus", "ovary", "prostate", "bone")),
            ClinicalFieldDef("impression", "Impression", "No acute intra-abdominal or pelvic abnormality.", Laterality.UNSPECIFIED, ("impression",)),
        ),
    ),
    ClinicalTemplateDef(
        template_id="chest_xray",
        name="Chest Radiograph (PA and Lateral)",
        modality="XR",
        loinc_code="36643-5",
        indication_default="Cough and fever; evaluate for pneumonia.",
        technique_default="Frontal PA and lateral views of the chest.",
        fields=(
            ClinicalFieldDef("lungs_pleura", "Lungs and Pleura", "Lungs are clear without focal consolidation, pulmonary nodule, pleural effusion, or pneumothorax.", Laterality.BILATERAL, ("lung", "lobe", "nodule", "pneumonia", "consolidat", "effusion", "pneumothorax", "edema")),
            ClinicalFieldDef("cardiomediastinum", "Cardiomediastinal Silhouette", "Cardiomediastinal silhouette is normal in size and contour.", Laterality.MIDLINE, ("heart", "cardio", "mediastin", "aorta", "hil")),
            ClinicalFieldDef("bones_lines", "Osseous Structures and Support Devices", "Visualized osseous structures are intact. No acute fracture.", Laterality.UNSPECIFIED, ("bone", "rib", "clavicle", "line", "tube", "ett", "picc", "fracture")),
            ClinicalFieldDef("impression", "Impression", "No acute cardiopulmonary process.", Laterality.UNSPECIFIED, ("impression",)),
        ),
    ),
]

TEMPLATES_BY_ID: dict[str, ClinicalTemplateDef] = {t.template_id: t for t in CLINICAL_TEMPLATES}


def get_clinical_template(template_id: str) -> ClinicalTemplateDef:
    # Support legacy alias ct_chest_abdomen_pelvis -> ct_cap_default
    if template_id == "ct_chest_abdomen_pelvis":
        return TEMPLATES_BY_ID["ct_cap_default"]
    return TEMPLATES_BY_ID.get(template_id, CLINICAL_TEMPLATES[0])


def build_default_fields(tpl: ClinicalTemplateDef) -> dict[str, FieldState]:
    return {
        f.field_id: FieldState(
            field_id=f.field_id,
            text=f.default_normal,
            is_abnormal=False,
            is_modified=False,
            laterality=f.anatomy_side,
            measurements=[],
            source_utterance_ids=[],
        )
        for f in tpl.fields
    }


DEFAULT_STYLE_PROFILE = StyleProfile(
    profile_id="style_default_v3",
    radiologist_name="Attending Radiologist",
    modality="ALL",
    unit_rule="mm_under_10_cm_over",
    impression_format="numbered",
    section_header_case="UPPER",
    phrasing_rules=[
        "Use concise telegraphic radiology prose without filler words.",
        "Report linear measurements < 10 mm in mm and >= 10 mm in cm unless caliper provenance dictates mm.",
        "Include explicit Series and Image citations for every index lesion.",
    ],
    few_shot_examples=[
        FewShotStyleExample(
            narrative="Right upper lobe nodule measures 18.4 mm",
            field_id="lungs_airways",
            formatted_value="1.8 cm (18.4 mm) solid pulmonary nodule in the right upper lobe.",
        ),
        FewShotStyleExample(
            narrative="No pneumothorax or pleural effusion",
            field_id="lungs_airways",
            formatted_value="No pneumothorax or pleural effusion.",
        ),
    ],
)


DEFAULT_VOICE_MACROS: list[ClinicalVoiceMacro] = [
    ClinicalVoiceMacro(
        macro_id="macro_hepatic_steatosis",
        trigger_phrase="hepatic steatosis",
        label="Mild Hepatic Steatosis",
        field_id="liver",
        text="The liver is normal in morphology. Mild hepatic steatosis without focal suspicious hepatic lesion. The portal veins are patent. Patent hepatic veins.",
        laterality=Laterality.RIGHT,
        is_abnormal=True,
        modalities=["CT_CAP", "CT", "MRI"],
    ),
    ClinicalVoiceMacro(
        macro_id="macro_simple_renal_cyst",
        trigger_phrase="simple renal cyst",
        label="Simple / Bosniak I-II Renal Cyst",
        field_id="kidneys",
        text="No hydronephrosis. Nephrograms are symmetric. No enhancing renal lesion. Simple/proteinaceous renal cyst (Bosniak I/II), benign.",
        laterality=Laterality.BILATERAL,
        is_abnormal=True,
        modalities=["CT_CAP", "CT", "MRI"],
    ),
    ClinicalVoiceMacro(
        macro_id="macro_cholelithiasis",
        trigger_phrase="cholelithiasis",
        label="Uncomplicated Cholelithiasis",
        field_id="biliary_system",
        text="Cholelithiasis. No intrahepatic biliary ductal dilatation. The common duct is normal in caliber.",
        laterality=Laterality.RIGHT,
        is_abnormal=True,
        modalities=["CT_CAP", "CT", "MRI"],
    ),
    ClinicalVoiceMacro(
        macro_id="macro_renal_aml",
        trigger_phrase="angiomyolipoma",
        label="Renal Angiomyolipoma",
        field_id="kidneys",
        text="No hydronephrosis. Nephrograms are symmetric. No enhancing renal lesion. Fat-containing renal angiomyolipoma noted.",
        laterality=Laterality.BILATERAL,
        is_abnormal=True,
        modalities=["MRI", "CT_CAP", "CT"],
    ),
    ClinicalVoiceMacro(
        macro_id="macro_side_branch_ipmn",
        trigger_phrase="side branch ipmn",
        label="Side-Branch IPMN",
        field_id="pancreas",
        text="The pancreas is normal in signal. Subcentimeter pancreatic cyst without suspicious features, likely a side branch IPMN. No main pancreatic ductal dilatation.",
        laterality=Laterality.LEFT,
        is_abnormal=True,
        modalities=["MRI", "CT_CAP", "CT"],
    ),
    ClinicalVoiceMacro(
        macro_id="macro_splenectomy",
        trigger_phrase="splenectomy",
        label="Prior Splenectomy",
        field_id="spleen",
        text="Splenectomy.",
        laterality=Laterality.LEFT,
        is_abnormal=True,
        modalities=["MRI", "CT_CAP", "CT"],
    ),
    ClinicalVoiceMacro(
        macro_id="macro_retroverted_uterus",
        trigger_phrase="retroverted uterus",
        label="Retroverted Uterus",
        field_id="reproductive",
        text="Retroverted uterus. No suspicious adnexal mass.",
        laterality=Laterality.MIDLINE,
        is_abnormal=False,
        modalities=["MRI", "CT_CAP", "CT"],
    ),
    ClinicalVoiceMacro(
        macro_id="macro_adrenal_adenoma",
        trigger_phrase="adrenal adenoma",
        label="Lipid-Rich Adrenal Adenoma",
        field_id="adrenals",
        text="Benign-appearing lipid-rich adrenal adenoma measuring <= 10 HU; no further follow-up required.",
        laterality=Laterality.BILATERAL,
        is_abnormal=True,
        modalities=["CT_CAP", "CT", "MRI"],
    ),
    ClinicalVoiceMacro(
        macro_id="macro_hepatic_hemangioma",
        trigger_phrase="hepatic hemangioma",
        label="Hepatic Hemangioma",
        field_id="liver",
        text="Benign hepatic hemangioma demonstrating peripheral nodular discontinuous enhancement with progressive centripetal fill-in.",
        laterality=Laterality.RIGHT,
        is_abnormal=True,
        modalities=["MRI", "CT_CAP", "CT"],
    ),
    ClinicalVoiceMacro(
        macro_id="macro_diverticulosis",
        trigger_phrase="diverticulosis",
        label="Uncomplicated Diverticulosis",
        field_id="bowel_peritoneum",
        text="Scattered colonic diverticulosis without wall thickening, pericolonic stranding, or evidence of acute diverticulitis.",
        laterality=Laterality.MIDLINE,
        is_abnormal=True,
        modalities=["CT_CAP", "CT"],
    ),
    ClinicalVoiceMacro(
        macro_id="macro_normal_appendix",
        trigger_phrase="normal appendix",
        label="Normal Appendix",
        field_id="bowel_appendix",
        text="The appendix is visualized, normal in caliber (< 6 mm), air-filled, and without surrounding inflammatory stranding.",
        laterality=Laterality.RIGHT,
        is_abnormal=False,
        modalities=["CT", "CT_CAP"],
    ),
    ClinicalVoiceMacro(
        macro_id="macro_no_pe",
        trigger_phrase="negative for pe",
        label="Negative for Pulmonary Embolism",
        field_id="pulmonary_arteries",
        text="No filling defect within the central, lobar, segmental, or subsegmental pulmonary arteries to suggest pulmonary embolism.",
        laterality=Laterality.BILATERAL,
        is_abnormal=False,
        modalities=["CT", "CT_CAP"],
    ),
    ClinicalVoiceMacro(
        macro_id="macro_chronic_microvascular",
        trigger_phrase="microvascular",
        label="Chronic Small Vessel Ischemic Change",
        field_id="parenchyma_dwi",
        text="Mild scattered periventricular and subcortical white matter T2/FLAIR hyperintensities consistent with chronic small vessel ischemic change; no acute infarct.",
        laterality=Laterality.BILATERAL,
        is_abnormal=True,
        modalities=["MRI"],
    ),
    ClinicalVoiceMacro(
        macro_id="macro_no_acute_stroke",
        trigger_phrase="no acute infarct",
        label="Negative for Acute Infarct / Bleed",
        field_id="parenchyma_dwi",
        text="No restricted diffusion to suggest acute territorial ischemia. No intracranial hemorrhage, mass effect, or midline shift.",
        laterality=Laterality.BILATERAL,
        is_abnormal=False,
        modalities=["MRI"],
    ),
    ClinicalVoiceMacro(
        macro_id="macro_normal_cxr",
        trigger_phrase="clear lungs",
        label="Clear Lungs / No Acute Cardiopulmonary",
        field_id="lungs_pleura",
        text="Lungs are well expanded and clear without focal consolidation, pleural effusion, pulmonary edema, or pneumothorax.",
        laterality=Laterality.BILATERAL,
        is_abnormal=False,
        modalities=["XR"],
    ),
    ClinicalVoiceMacro(
        macro_id="macro_degenerative_spine",
        trigger_phrase="degenerative spine",
        label="Mild Degenerative Spine",
        field_id="bones_soft_tissues",
        text="Mild multilevel thoracolumbar degenerative disc disease and facet arthropathy without suspicious lytic or blastic osseous lesion.",
        laterality=Laterality.MIDLINE,
        is_abnormal=True,
        modalities=["CT_CAP", "CT", "MRI", "XR"],
    ),
]


def create_default_patient_context(template_id: str) -> PatientContext:
    tpl = get_clinical_template(template_id)
    if tpl.template_id == "ct_cap_default":
        return PatientContext(
            accession_number="RAD-2026-10482",
            patient_sex="F",
            patient_age=62,
            comparison_enabled=True,
            indication_override=tpl.indication_default,
            prior_study=PriorStudySummary(
                study_date="2025-06-14",
                modality="CT_CAP",
                summary="Prior CT CAP showed 14.2 mm RUL pulmonary nodule and 21.4 mm Segment VII hepatic cyst.",
                tracked_lesions=[
                    TrackedPriorLesion(
                        lesion_id="lesion_rul_nodule",
                        label="RUL pulmonary nodule",
                        field_id="lungs_airways",
                        size_mm=14.2,
                        laterality=Laterality.RIGHT,
                        prior_marking_id="pm_rul_01",
                    ),
                    TrackedPriorLesion(
                        lesion_id="lesion_liver_cyst",
                        label="Segment VII hepatic cyst",
                        field_id="liver_biliary",
                        size_mm=21.4,
                        laterality=Laterality.RIGHT,
                        prior_marking_id="pm_liver_02",
                    ),
                ],
            ),
        )
    return PatientContext(
        accession_number="RAD-2026-10510",
        patient_sex="F",
        patient_age=54,
        comparison_enabled=True,
        indication_override=tpl.indication_default,
        prior_study=PriorStudySummary(
            study_date="2025-09-20",
            modality=tpl.modality,
            summary=f"Prior {tpl.name} available for longitudinal comparison.",
            tracked_lesions=[],
        ),
    )


def infer_template_id_for_exam(modality: str, exam_name: str) -> str:
    m = modality.upper().strip()
    n = exam_name.lower()
    if re.search(r"\bpe\b", n) or "pulmonary angiog" in n or "cta chest" in n:
        return "ct_chest_pe"
    if m == "MRI" and ("brain" in n or "head" in n):
        return "mri_brain"
    if m == "MRI" and ("abdomen" in n or "pelvis" in n or "liver" in n):
        return "mri_abdomen_pelvis"
    if m in ("XR", "CR", "DX") or "x-ray" in n or "radiograph" in n or re.search(r"\bcxr\b", n):
        return "chest_xray"
    if ("chest" in n and "abdomen" in n) or re.search(r"\bcap\b", n):
        return "ct_cap_default"
    if "abdomen" in n or "pelvis" in n:
        return "ct_abdomen_pelvis"
    return "ct_cap_default"
