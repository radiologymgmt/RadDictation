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
    auto_viewport_ocr: bool = False
    us_vendor: Optional[str] = None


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
    # --- Universal GE LOGIQ E10 Ultrasound Template Suite (All US Exams) ---
    ClinicalTemplateDef(
        template_id="us_abdomen_complete",
        name="US Abdomen Complete",
        modality="US",
        loinc_code="24556-3",
        indication_default="Abdominal pain; complete abdominal ultrasound evaluation.",
        technique_default="Real-time grayscale and color Doppler ultrasound of the complete abdomen performed on GE LOGIQ E10.",
        auto_viewport_ocr=True,
        us_vendor="GE_LOGIQ_E10",
        fields=(
            ClinicalFieldDef("pancreas", "PANCREAS", "Visualized portions of the pancreas are unremarkable without focal mass or ductal dilatation.", Laterality.MIDLINE, ("pancrea", "pancreatic")),
            ClinicalFieldDef("aorta_ivc", "AORTA & IVC", "Abdominal aorta is normal in caliber without aneurysm. IVC is normal in caliber.", Laterality.MIDLINE, ("aorta", "aortic", "ivc", "aneurysm", "atherosclero")),
            ClinicalFieldDef("liver", "LIVER", "Liver is normal in size and echogenicity without focal hepatic mass. Main portal vein demonstrates hepatopetal flow. No intrahepatic biliary ductal dilatation.", Laterality.RIGHT, ("liver", "hepatic", "portal vein", "steatosis", "echogen", "fatty", "hemangioma", "cirrhosis")),
            ClinicalFieldDef("gallbladder_cbd", "GALLBLADDER & CBD", "Gallbladder is normal without cholelithiasis, wall thickening, or pericholecystic fluid. Sonographic Murphy sign is negative. Common bile duct is normal in caliber.", Laterality.RIGHT, ("gallbladder", "gb", "cbd", "common bile", "cholelithiasis", "gallstone", "sludge", "murphy", "biliary")),
            ClinicalFieldDef("right_kidney", "RIGHT KIDNEY", "Right kidney is normal in size and cortical echogenicity without hydronephrosis, shadowing calculus, or solid renal mass.", Laterality.RIGHT, ("right kidney", "right renal", "rt renal", "rk", "hydronephrosis", "stone", "calculus", "cyst")),
            ClinicalFieldDef("left_kidney", "LEFT KIDNEY", "Left kidney is normal in size and cortical echogenicity without hydronephrosis, shadowing calculus, or solid renal mass.", Laterality.LEFT, ("left kidney", "left renal", "lt renal", "lk", "hydronephrosis", "stone", "calculus", "cyst")),
            ClinicalFieldDef("spleen", "SPLEEN", "Spleen is normal in size and homogeneous in echotexture without focal lesion.", Laterality.LEFT, ("spleen", "splenic", "splenomegaly", "splenectomy")),
            ClinicalFieldDef("fluid_status", "FLUID STATUS", "No free intraperitoneal fluid (ascites) or pleural effusion.", Laterality.MIDLINE, ("ascites", "free fluid", "pleural effusion", "fluid")),
            ClinicalFieldDef("impression", "IMPRESSION", "No acute abdominal sonographic abnormality.", Laterality.UNSPECIFIED, ("impression",)),
        ),
    ),
    ClinicalTemplateDef(
        template_id="us_abdomen_limited",
        name="US Abdomen Limited (RUQ)",
        modality="US",
        loinc_code="24557-1",
        indication_default="Right upper quadrant pain; limited abdominal ultrasound.",
        technique_default="Real-time grayscale and color Doppler ultrasound of the right upper quadrant performed on GE LOGIQ E10.",
        auto_viewport_ocr=True,
        us_vendor="GE_LOGIQ_E10",
        fields=(
            ClinicalFieldDef("liver", "LIVER", "Liver is normal in size and echogenicity without focal lesion or intrahepatic biliary dilatation.", Laterality.RIGHT, ("liver", "hepatic", "steatosis", "echogen", "portal vein")),
            ClinicalFieldDef("gallbladder_cbd", "GALLBLADDER & CBD", "Gallbladder is normal without gallstones, sludge, wall thickening, or pericholecystic fluid. Common bile duct is normal in caliber.", Laterality.RIGHT, ("gallbladder", "gb", "cbd", "cholelithiasis", "sludge", "murphy", "biliary")),
            ClinicalFieldDef("pancreas", "PANCREAS", "Visualized pancreatic head and body are unremarkable.", Laterality.MIDLINE, ("pancrea",)),
            ClinicalFieldDef("right_kidney", "RIGHT KIDNEY", "Right kidney is normal in size without hydronephrosis.", Laterality.RIGHT, ("right kidney", "right renal", "rt renal", "hydronephrosis", "stone")),
            ClinicalFieldDef("fluid_status", "FREE FLUID", "No free fluid in Morison pouch.", Laterality.RIGHT, ("fluid", "ascites", "morison")),
            ClinicalFieldDef("impression", "IMPRESSION", "No acute right upper quadrant abnormality.", Laterality.UNSPECIFIED, ("impression",)),
        ),
    ),
    ClinicalTemplateDef(
        template_id="us_renal_bladder",
        name="US Renal & Bladder (Retroperitoneal)",
        modality="US",
        loinc_code="24790-8",
        indication_default="Flank pain / hematuria / urinary retention; renal and bladder ultrasound.",
        technique_default="Real-time grayscale and color Doppler ultrasound of the kidneys and urinary bladder (pre- and post-void) performed on GE LOGIQ E10.",
        auto_viewport_ocr=True,
        us_vendor="GE_LOGIQ_E10",
        fields=(
            ClinicalFieldDef("right_kidney", "RIGHT KIDNEY", "Right kidney is normal in size and echogenicity without hydronephrosis, shadowing stone, or mass.", Laterality.RIGHT, ("right kidney", "right renal", "rt renal", "hydronephrosis", "stone", "calculus", "cyst")),
            ClinicalFieldDef("left_kidney", "LEFT KIDNEY", "Left kidney is normal in size and echogenicity without hydronephrosis, shadowing stone, or mass.", Laterality.LEFT, ("left kidney", "left renal", "lt renal", "hydronephrosis", "stone", "calculus", "cyst")),
            ClinicalFieldDef("bladder", "URINARY BLADDER & PVR", "Urinary bladder is well distended without wall thickening, intraluminal mass, or calculus. Bilateral ureteral jets are present. Minimal post-void residual volume.", Laterality.MIDLINE, ("bladder", "pvr", "post-void", "pre-void", "residual", "ureteral jet", "wall")),
            ClinicalFieldDef("impression", "IMPRESSION", "No hydronephrosis, nephrolithiasis, or urinary bladder abnormality.", Laterality.UNSPECIFIED, ("impression",)),
        ),
    ),
    ClinicalTemplateDef(
        template_id="us_pelvis_complete",
        name="US Pelvis Complete (Transabdominal / Transvaginal)",
        modality="US",
        loinc_code="24867-4",
        indication_default="Pelvic pain / abnormal uterine bleeding; pelvic ultrasound.",
        technique_default="Transabdominal and transvaginal grayscale and color Doppler pelvic ultrasound performed on GE LOGIQ E10.",
        auto_viewport_ocr=True,
        us_vendor="GE_LOGIQ_E10",
        fields=(
            ClinicalFieldDef("uterus", "UTERUS", "Uterus is normal in size, anteverted, and homogeneous in myometrial echotexture without discrete fibroid.", Laterality.MIDLINE, ("uterus", "uterine", "myometr", "fibroid", "leiomyoma", "adenomyosis", "retroverted", "anteverted")),
            ClinicalFieldDef("endometrium", "ENDOMETRIUM", "Endometrial stripe is normal in thickness and homogeneous without focal endometrial mass or polyp.", Laterality.MIDLINE, ("endometr", "stripe", "ems", "polyp", "iud")),
            ClinicalFieldDef("right_ovary", "RIGHT OVARY", "Right ovary is normal in size and morphology with preserved arterial and venous Doppler flow. No suspicious adnexal mass.", Laterality.RIGHT, ("right ovary", "right ovarian", "rt ov", "right adnexa", "follicle", "cyst")),
            ClinicalFieldDef("left_ovary", "LEFT OVARY", "Left ovary is normal in size and morphology with preserved arterial and venous Doppler flow. No suspicious adnexal mass.", Laterality.LEFT, ("left ovary", "left ovarian", "lt ov", "left adnexa", "follicle", "cyst")),
            ClinicalFieldDef("cul_de_sac", "CUL-DE-SAC & FREE FLUID", "No free fluid in the cul-de-sac.", Laterality.MIDLINE, ("cul-de-sac", "free fluid", "fluid", "pelvic fluid")),
            ClinicalFieldDef("impression", "IMPRESSION", "No acute pelvic sonographic abnormality.", Laterality.UNSPECIFIED, ("impression",)),
        ),
    ),
    ClinicalTemplateDef(
        template_id="us_thyroid",
        name="US Thyroid & Neck",
        modality="US",
        loinc_code="24967-2",
        indication_default="Thyroid nodule evaluation / palpable neck abnormality.",
        technique_default="High-resolution grayscale and color Doppler ultrasound of the thyroid gland and neck performed on GE LOGIQ E10.",
        auto_viewport_ocr=True,
        us_vendor="GE_LOGIQ_E10",
        fields=(
            ClinicalFieldDef("right_lobe", "RIGHT THYROID LOBE", "Right thyroid lobe is normal in size, homogeneous in echotexture, and normal in vascularity without suspicious nodule.", Laterality.RIGHT, ("right lobe", "right thyroid", "rt thy", "rt lobe", "nodule")),
            ClinicalFieldDef("left_lobe", "LEFT THYROID LOBE", "Left thyroid lobe is normal in size, homogeneous in echotexture, and normal in vascularity without suspicious nodule.", Laterality.LEFT, ("left lobe", "left thyroid", "lt thy", "lt lobe", "nodule")),
            ClinicalFieldDef("isthmus", "ISTHMUS", "Thyroid isthmus is normal in AP thickness without discrete nodule.", Laterality.MIDLINE, ("isthmus",)),
            ClinicalFieldDef("nodules", "THYROID NODULES (TI-RADS)", "No discrete thyroid nodule requiring TI-RADS categorization.", Laterality.BILATERAL, ("nodule", "ti-rads", "tirads", "calcific", "spongiform", "cystic")),
            ClinicalFieldDef("lymph_nodes", "CERVICAL LYMPH NODES", "No pathologically enlarged or morphologically suspicious cervical lymph nodes.", Laterality.BILATERAL, ("lymph", "node", "adenopathy", "neck")),
            ClinicalFieldDef("impression", "IMPRESSION", "Normal thyroid ultrasound without suspicious nodule or cervical lymphadenopathy.", Laterality.UNSPECIFIED, ("impression",)),
        ),
    ),
    ClinicalTemplateDef(
        template_id="us_carotid_doppler",
        name="US Carotid Duplex Doppler Bilateral",
        modality="US",
        loinc_code="24594-4",
        indication_default="TIA / bruit / carotid artery stenosis screening.",
        technique_default="Bilateral carotid grayscale, color, and spectral Duplex Doppler ultrasound performed on GE LOGIQ E10.",
        auto_viewport_ocr=True,
        us_vendor="GE_LOGIQ_E10",
        fields=(
            ClinicalFieldDef("right_carotid", "RIGHT CAROTID SYSTEM", "Right CCA, ICA, and ECA are patent with normal waveforms and velocities. No hemodynamically significant plaque or stenosis (< 50% ICA stenosis).", Laterality.RIGHT, ("right carotid", "right ica", "right cca", "right eca", "rt ica", "rt cca", "psv", "edv", "stenosis", "plaque")),
            ClinicalFieldDef("left_carotid", "LEFT CAROTID SYSTEM", "Left CCA, ICA, and ECA are patent with normal waveforms and velocities. No hemodynamically significant plaque or stenosis (< 50% ICA stenosis).", Laterality.LEFT, ("left carotid", "left ica", "left cca", "left eca", "lt ica", "lt cca", "psv", "edv", "stenosis", "plaque")),
            ClinicalFieldDef("vertebral_arteries", "VERTEBRAL ARTERIES", "Bilateral vertebral arteries demonstrate normal antegrade (cephalad) flow.", Laterality.BILATERAL, ("vertebral", "antegrade", "retrograde", "subclavian steal")),
            ClinicalFieldDef("impression", "IMPRESSION", "No hemodynamically significant internal carotid artery stenosis bilaterally. Antegrade bilateral vertebral artery flow.", Laterality.UNSPECIFIED, ("impression",)),
        ),
    ),
    ClinicalTemplateDef(
        template_id="us_venous_dvt",
        name="US Extremity Venous Doppler (DVT)",
        modality="US",
        loinc_code="24802-1",
        indication_default="Extremity swelling / pain; evaluate for deep venous thrombosis.",
        technique_default="Grayscale compression, color, and spectral Doppler ultrasound of the deep venous system performed on GE LOGIQ E10.",
        auto_viewport_ocr=True,
        us_vendor="GE_LOGIQ_E10",
        fields=(
            ClinicalFieldDef("right_venous", "RIGHT DEEP VENOUS SYSTEM", "Right CFV, femoral vein (proximal, mid, distal), profunda femoris origin, and popliteal vein are fully compressible with normal spontaneous phasic flow and augmentation. No DVT.", Laterality.RIGHT, ("right cfv", "right femoral", "right popliteal", "right dvt", "right venous", "thrombus")),
            ClinicalFieldDef("left_venous", "LEFT DEEP VENOUS SYSTEM", "Left CFV, femoral vein (proximal, mid, distal), profunda femoris origin, and popliteal vein are fully compressible with normal spontaneous phasic flow and augmentation. No DVT.", Laterality.LEFT, ("left cfv", "left femoral", "left popliteal", "left dvt", "left venous", "thrombus")),
            ClinicalFieldDef("superficial_soft_tissues", "SUPERFICIAL VEINS & SOFT TISSUES", "No superficial thrombophlebitis, Baker cyst, or soft tissue fluid collection.", Laterality.BILATERAL, ("gsv", "ssv", "superficial", "baker", "hematoma", "edema")),
            ClinicalFieldDef("impression", "IMPRESSION", "No evidence of acute deep venous thrombosis.", Laterality.UNSPECIFIED, ("impression",)),
        ),
    ),
    ClinicalTemplateDef(
        template_id="us_scrotal",
        name="US Scrotal / Testicular with Doppler",
        modality="US",
        loinc_code="24912-8",
        indication_default="Scrotal pain or swelling; evaluate for torsion, epididymo-orchitis, or mass.",
        technique_default="Grayscale and color/spectral Doppler ultrasound of the scrotum performed on GE LOGIQ E10.",
        auto_viewport_ocr=True,
        us_vendor="GE_LOGIQ_E10",
        fields=(
            ClinicalFieldDef("right_testis", "RIGHT TESTIS & EPIDIDYMIS", "Right testis is normal in size and echotexture with symmetric arterial and venous Doppler flow. Right epididymis is normal without hyperemia or mass.", Laterality.RIGHT, ("right testis", "right testic", "rt test", "right epididym", "torsion")),
            ClinicalFieldDef("left_testis", "LEFT TESTIS & EPIDIDYMIS", "Left testis is normal in size and echotexture with symmetric arterial and venous Doppler flow. Left epididymis is normal without hyperemia or mass.", Laterality.LEFT, ("left testis", "left testic", "lt test", "left epididym", "torsion")),
            ClinicalFieldDef("scrotal_sac", "SCROTAL SAC & VARICOCELE", "No significant hydrocele, varicocele, or scrotal wall thickening.", Laterality.BILATERAL, ("hydrocele", "varicocele", "spermatocele", "scrotal")),
            ClinicalFieldDef("impression", "IMPRESSION", "Normal scrotal ultrasound with symmetric testicular perfusion; no evidence of torsion or mass.", Laterality.UNSPECIFIED, ("impression",)),
        ),
    ),
    ClinicalTemplateDef(
        template_id="us_ob_biometry",
        name="US OB 2nd/3rd Trimester Biometry",
        modality="US",
        loinc_code="11525-3",
        indication_default="Fetal growth and biophysical ultrasound evaluation.",
        technique_default="Obstetric grayscale and Doppler ultrasound biometry performed on GE LOGIQ E10.",
        auto_viewport_ocr=True,
        us_vendor="GE_LOGIQ_E10",
        fields=(
            ClinicalFieldDef("fetal_biometry", "FETAL BIOMETRY & EFW", "Single live intrauterine gestation. Fetal biometry (BPD, HC, AC, FL) and estimated fetal weight are concordant with gestational age.", Laterality.MIDLINE, ("bpd", "hc", "ac", "fl", "efw", "biometry", "fetal", "gestation")),
            ClinicalFieldDef("cardiac_activity", "FETAL HEART RATE & PRESENTATION", "Normal fetal cardiac activity and movement. Cephalic presentation.", Laterality.MIDLINE, ("fhr", "heart rate", "bpm", "cephalic", "breech", "presentation")),
            ClinicalFieldDef("placenta_fluid", "PLACENTA, AFI & CERVIX", "Placenta is normal without previa. Amniotic fluid volume (AFI/MVP) is normal. Cervix is closed and normal in length.", Laterality.MIDLINE, ("placenta", "afi", "mvp", "amniotic", "cervix", "cervical length", "previa")),
            ClinicalFieldDef("impression", "IMPRESSION", "Single live intrauterine gestation with interval growth appropriate for gestational age and normal amniotic fluid.", Laterality.UNSPECIFIED, ("impression",)),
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
    ClinicalVoiceMacro(
        macro_id="macro_us_steatosis",
        trigger_phrase="fatty liver",
        label="Diffuse Hepatic Steatosis (US)",
        field_id="liver",
        text="Diffusely increased hepatic echogenicity consistent with hepatic steatosis. No discrete focal hepatic mass. Patent main portal vein with hepatopetal flow.",
        laterality=Laterality.RIGHT,
        is_abnormal=True,
        modalities=["US"],
    ),
    ClinicalVoiceMacro(
        macro_id="macro_us_gallstones",
        trigger_phrase="gallstones no cholecystitis",
        label="Cholelithiasis w/o Cholecystitis (US)",
        field_id="gallbladder_cbd",
        text="Mobile shadowing gallstones within the gallbladder without wall thickening, pericholecystic fluid, or sonographic Murphy sign. Common bile duct is normal in caliber.",
        laterality=Laterality.RIGHT,
        is_abnormal=True,
        modalities=["US"],
    ),
    ClinicalVoiceMacro(
        macro_id="macro_us_splenomegaly",
        trigger_phrase="splenomegaly",
        label="Mild Splenomegaly (US)",
        field_id="spleen",
        text="Mildly enlarged spleen with homogeneous echotexture and no focal splenic lesion.",
        laterality=Laterality.LEFT,
        is_abnormal=True,
        modalities=["US", "CT_CAP", "CT", "MRI"],
    ),
    ClinicalVoiceMacro(
        macro_id="macro_us_no_dvt",
        trigger_phrase="no dvt",
        label="Negative for Acute DVT (US)",
        field_id="right_venous",
        text="Full compressibility, normal phasic flow, and augmentation throughout the deep venous system without evidence of acute DVT.",
        laterality=Laterality.BILATERAL,
        is_abnormal=False,
        modalities=["US"],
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
    if m == "US" or re.search(r"\bus\b", n) or "ultrasound" in n or "sonogram" in n or "doppler" in n:
        if "carotid" in n:
            return "us_carotid_doppler"
        if "thyroid" in n or "parathyroid" in n or "neck" in n:
            return "us_thyroid"
        if "dvt" in n or "venous" in n or "lower ext" in n or "upper ext" in n:
            return "us_venous_dvt"
        if "scrot" in n or "testic" in n:
            return "us_scrotal"
        if "ob" in n or "obstet" in n or "biometry" in n or "fetal" in n or "pregnan" in n:
            return "us_ob_biometry"
        if "pelv" in n or "transvag" in n or "uter" in n or "ovar" in n:
            return "us_pelvis_complete"
        if "renal" in n or "kidney" in n or "bladder" in n or "retroperit" in n:
            return "us_renal_bladder"
        if "limited" in n or "ruq" in n or "right upper" in n:
            return "us_abdomen_limited"
        return "us_abdomen_complete"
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
