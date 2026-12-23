import type { ClinicalTemplate, ClinicalVoiceMacro, FieldState, PatientContext, StyleProfile } from "./types";

export const DEFAULT_VOICE_MACROS: ClinicalVoiceMacro[] = [
  { macro_id: "macro_hepatic_steatosis", trigger_phrase: "hepatic steatosis", label: "Mild Hepatic Steatosis", field_id: "liver", text: "The liver is normal in morphology. Mild hepatic steatosis without focal suspicious hepatic lesion. The portal veins are patent. Patent hepatic veins.", laterality: "right", is_abnormal: true, modalities: ["MRI", "CT_CAP", "CT"] },
  { macro_id: "macro_cholelithiasis", trigger_phrase: "cholelithiasis", label: "Uncomplicated Cholelithiasis", field_id: "biliary_system", text: "Cholelithiasis. No intrahepatic biliary ductal dilatation. The common duct is normal in caliber.", laterality: "right", is_abnormal: true, modalities: ["MRI", "CT_CAP", "CT"] },
  { macro_id: "macro_simple_renal_cyst", trigger_phrase: "simple renal cyst", label: "Simple / Bosniak I-II Renal Cyst", field_id: "kidneys", text: "No hydronephrosis. Nephrograms are symmetric. No enhancing renal lesion. Simple/proteinaceous renal cyst (Bosniak I/II), benign.", laterality: "bilateral", is_abnormal: true, modalities: ["MRI", "CT_CAP", "CT"] },
  { macro_id: "macro_renal_aml", trigger_phrase: "angiomyolipoma", label: "Renal Angiomyolipoma", field_id: "kidneys", text: "No hydronephrosis. Nephrograms are symmetric. No enhancing renal lesion. Fat-containing renal angiomyolipoma noted.", laterality: "bilateral", is_abnormal: true, modalities: ["MRI", "CT_CAP", "CT"] },
  { macro_id: "macro_side_branch_ipmn", trigger_phrase: "side branch ipmn", label: "Side-Branch IPMN", field_id: "pancreas", text: "The pancreas is normal in signal. Subcentimeter pancreatic cyst without suspicious features, likely a side branch IPMN. No main pancreatic ductal dilatation.", laterality: "left", is_abnormal: true, modalities: ["MRI", "CT_CAP", "CT"] },
  { macro_id: "macro_splenectomy", trigger_phrase: "splenectomy", label: "Prior Splenectomy", field_id: "spleen", text: "Splenectomy.", laterality: "left", is_abnormal: true, modalities: ["MRI", "CT_CAP", "CT"] },
  { macro_id: "macro_retroverted_uterus", trigger_phrase: "retroverted uterus", label: "Retroverted Uterus", field_id: "reproductive", text: "Retroverted uterus. No suspicious adnexal mass.", laterality: "midline", is_abnormal: false, modalities: ["MRI", "CT_CAP", "CT"] },
  { macro_id: "macro_adrenal_adenoma", trigger_phrase: "adrenal adenoma", label: "Lipid-Rich Adrenal Adenoma", field_id: "adrenals", text: "Benign-appearing lipid-rich adrenal adenoma measuring <= 10 HU; no further follow-up required.", laterality: "bilateral", is_abnormal: true, modalities: ["MRI", "CT_CAP", "CT"] },
  { macro_id: "macro_hepatic_hemangioma", trigger_phrase: "hepatic hemangioma", label: "Hepatic Hemangioma", field_id: "liver", text: "Benign hepatic hemangioma demonstrating peripheral nodular discontinuous enhancement with progressive centripetal fill-in.", laterality: "right", is_abnormal: true, modalities: ["MRI", "CT_CAP", "CT"] },
  { macro_id: "macro_diverticulosis", trigger_phrase: "diverticulosis", label: "Uncomplicated Diverticulosis", field_id: "bowel_peritoneum", text: "Scattered colonic diverticulosis without wall thickening, pericolonic stranding, or evidence of acute diverticulitis.", laterality: "midline", is_abnormal: true, modalities: ["CT_CAP", "CT"] },
  { macro_id: "macro_normal_appendix", trigger_phrase: "normal appendix", label: "Normal Appendix", field_id: "bowel_appendix", text: "The appendix is visualized, normal in caliber (< 6 mm), air-filled, and without surrounding inflammatory stranding.", laterality: "right", is_abnormal: false, modalities: ["CT", "CT_CAP"] },
  { macro_id: "macro_no_pe", trigger_phrase: "negative for pe", label: "Negative for Pulmonary Embolism", field_id: "pulmonary_arteries", text: "No filling defect within the central, lobar, segmental, or subsegmental pulmonary arteries to suggest pulmonary embolism.", laterality: "bilateral", is_abnormal: false, modalities: ["CT", "CT_CAP"] },
  { macro_id: "macro_chronic_microvascular", trigger_phrase: "microvascular", label: "Chronic Small Vessel Ischemic Change", field_id: "parenchyma_dwi", text: "Mild scattered periventricular and subcortical white matter T2/FLAIR hyperintensities consistent with chronic small vessel ischemic change; no acute infarct.", laterality: "bilateral", is_abnormal: true, modalities: ["MRI"] },
  { macro_id: "macro_no_acute_stroke", trigger_phrase: "no acute infarct", label: "Negative for Acute Infarct / Bleed", field_id: "parenchyma_dwi", text: "No restricted diffusion to suggest acute territorial ischemia. No intracranial hemorrhage, mass effect, or midline shift.", laterality: "bilateral", is_abnormal: false, modalities: ["MRI"] },
  { macro_id: "macro_normal_cxr", trigger_phrase: "clear lungs", label: "Clear Lungs / No Acute Cardiopulmonary", field_id: "lungs_pleura", text: "Lungs are well expanded and clear without focal consolidation, pleural effusion, pulmonary edema, or pneumothorax.", laterality: "bilateral", is_abnormal: false, modalities: ["XR"] },
  { macro_id: "macro_degenerative_spine", trigger_phrase: "degenerative spine", label: "Mild Degenerative Spine", field_id: "bones_soft_tissues", text: "Mild multilevel thoracolumbar degenerative disc disease and facet arthropathy without suspicious lytic or blastic osseous lesion.", laterality: "midline", is_abnormal: true, modalities: ["CT_CAP", "CT", "MRI", "XR"] },
  { macro_id: "macro_us_steatosis", trigger_phrase: "fatty liver", label: "Diffuse Hepatic Steatosis (US)", field_id: "liver", text: "Diffusely increased hepatic echogenicity consistent with hepatic steatosis. No discrete focal hepatic mass. Patent main portal vein with hepatopetal flow.", laterality: "right", is_abnormal: true, modalities: ["US"] },
  { macro_id: "macro_us_gallstones", trigger_phrase: "gallstones no cholecystitis", label: "Cholelithiasis w/o Cholecystitis (US)", field_id: "gallbladder_cbd", text: "Mobile shadowing gallstones within the gallbladder without wall thickening, pericholecystic fluid, or sonographic Murphy sign. Common bile duct is normal in caliber.", laterality: "right", is_abnormal: true, modalities: ["US"] },
  { macro_id: "macro_us_splenomegaly", trigger_phrase: "splenomegaly", label: "Mild Splenomegaly (US)", field_id: "spleen", text: "Mildly enlarged spleen with homogeneous echotexture and no focal splenic lesion.", laterality: "left", is_abnormal: true, modalities: ["US", "CT_CAP", "CT", "MRI"] },
  { macro_id: "macro_us_no_dvt", trigger_phrase: "no dvt", label: "Negative for Acute DVT (US)", field_id: "right_venous", text: "Full compressibility, normal phasic flow, and augmentation throughout the deep venous system without evidence of acute DVT.", laterality: "bilateral", is_abnormal: false, modalities: ["US"] },
];

export const CLINICAL_TEMPLATES: ClinicalTemplate[] = [
  {
    template_id: "mri_abdomen_pelvis",
    name: "MRI OF THE ABDOMEN AND PELVIS WITHOUT/WITH CONTRAST",
    modality: "MRI",
    loinc_code: "24558-9",
    indication_default: "Abdominal and pelvic evaluation.",
    technique_default: "Multiplanar, multisequence MRI of the abdomen and pelvis was performed, from the dome of diaphragm through the pubic symphysis, before and after the uneventful administration of Gadavist intravenous contrast.",
    fields: [
      { field_id: "liver", label: "LIVER", default_normal: "The liver is normal in morphology. Normal hepatic signal intensity. No evidence for fat or iron deposition. The parenchyma enhances homogeneously without suspicious focal lesion. The portal veins are patent. Patent hepatic veins.", anatomy_side: "right" },
      { field_id: "biliary_system", label: "BILIARY SYSTEM", default_normal: "No intrahepatic biliary ductal dilatation. The common duct is normal in caliber.", anatomy_side: "right" },
      { field_id: "spleen", label: "SPLEEN", default_normal: "The spleen is normal in size. No focal suspicious splenic lesion. Patent splenic vein.", anatomy_side: "left" },
      { field_id: "pancreas", label: "PANCREAS", default_normal: "The pancreas is normal in signal. No main pancreatic ductal dilatation.", anatomy_side: "left" },
      { field_id: "adrenals", label: "ADRENAL GLANDS", default_normal: "No adrenal gland mass.", anatomy_side: "bilateral" },
      { field_id: "kidneys", label: "KIDNEYS", default_normal: "No hydronephrosis. Nephrograms are symmetric. No enhancing renal lesion.", anatomy_side: "bilateral" },
      { field_id: "lymph_nodes_peritoneum", label: "LYMPH NODES/PERITONEUM", default_normal: "No abdominal lymphadenopathy or ascites.", anatomy_side: "midline" },
      { field_id: "gi", label: "GI", default_normal: "No bowel obstruction.", anatomy_side: "midline" },
      { field_id: "vessels", label: "VESSELS", default_normal: "No abdominal aortic aneurysm. Normal caliber abdominal aorta.", anatomy_side: "midline" },
      { field_id: "abdominal_wall", label: "ABDOMINAL WALL", default_normal: "Intact abdominal wall without hernia.", anatomy_side: "midline" },
      { field_id: "reproductive", label: "REPRODUCTIVE", default_normal: "Unremarkable pelvic reproductive organs without suspicious adnexal mass.", anatomy_side: "midline" },
      { field_id: "pelvic_sidewalls_groin", label: "PELVIC SIDE WALLS AND GROIN", default_normal: "No lymphadenopathy.", anatomy_side: "bilateral" },
      { field_id: "bladder", label: "BLADDER", default_normal: "Unremarkable.", anatomy_side: "midline" },
      { field_id: "msk", label: "MSK", default_normal: "No suspicious osseous lesion.", anatomy_side: "unspecified" },
      { field_id: "impression", label: "IMPRESSION", default_normal: "No acute abnormality in the abdomen or pelvis.", anatomy_side: "unspecified" },
    ],
  },
  {
    template_id: "ct_cap_default",
    name: "CT Chest, Abdomen, and Pelvis with Contrast",
    modality: "CT_CAP",
    loinc_code: "79103-8",
    indication_default: "Oncologic staging and longitudinal surveillance.",
    technique_default: "Helical CT of the chest, abdomen, and pelvis with intravenous contrast.",
    fields: [
      { field_id: "lungs_airways", label: "Lungs and Airways", default_normal: "Lungs are clear without focal consolidation, pulmonary nodule, or pneumothorax.", anatomy_side: "bilateral" },
      { field_id: "mediastinum_hilum", label: "Mediastinum and Hilum", default_normal: "No mediastinal or hilar lymphadenopathy. Heart size is normal without pericardial effusion.", anatomy_side: "midline" },
      { field_id: "liver_biliary", label: "Liver and Biliary Tree", default_normal: "Liver is normal in size and attenuation without focal hepatic lesion. No biliary ductal dilatation.", anatomy_side: "right" },
      { field_id: "spleen_pancreas", label: "Spleen and Pancreas", default_normal: "Spleen and pancreas are unremarkable without focal mass or ductal dilatation.", anatomy_side: "left" },
      { field_id: "adrenals", label: "Adrenal Glands", default_normal: "Adrenal glands are normal bilaterally without nodule.", anatomy_side: "bilateral" },
      { field_id: "kidneys_ureters", label: "Kidneys and Ureters", default_normal: "Kidneys enhance symmetrically without hydronephrosis, obstructing calculus, or solid renal mass.", anatomy_side: "bilateral" },
      { field_id: "bowel_peritoneum", label: "Bowel and Peritoneum", default_normal: "Bowel loops are normal in caliber without obstruction, free air, or free fluid.", anatomy_side: "midline" },
      { field_id: "pelvis_reproductive", label: "Pelvis and Reproductive Organs", default_normal: "Urinary bladder and pelvic organs are unremarkable without pelvic mass or free fluid.", anatomy_side: "midline" },
      { field_id: "bones_soft_tissues", label: "Bones and Soft Tissues", default_normal: "No suspicious lytic or blastic osseous lesion. Visualized soft tissues are unremarkable.", anatomy_side: "unspecified" },
      { field_id: "impression", label: "Impression", default_normal: "No acute cardiopulmonary, abdominal, or pelvic abnormality.", anatomy_side: "unspecified" },
    ],
  },
  {
    template_id: "ct_chest_pe",
    name: "CT Pulmonary Angiography (Chest PE Protocol)",
    modality: "CT",
    loinc_code: "42272-5",
    indication_default: "Acute dyspnea and pleuritic chest pain; evaluate for pulmonary embolism.",
    technique_default: "Contrast-enhanced CT pulmonary angiography of the chest.",
    fields: [
      { field_id: "pulmonary_arteries", label: "Pulmonary Arteries", default_normal: "Main, lobar, segmental, and subsegmental pulmonary arteries are patent without filling defect.", anatomy_side: "bilateral" },
      { field_id: "heart_mediastinum", label: "Heart and Mediastinum", default_normal: "Normal cardiac chamber size without right heart strain (RV/LV ratio normal). No pericardial effusion.", anatomy_side: "midline" },
      { field_id: "lungs_pleura", label: "Lungs and Pleura", default_normal: "Lungs are clear without consolidation, pulmonary nodule, pneumothorax, or pleural effusion.", anatomy_side: "bilateral" },
      { field_id: "upper_abdomen_bones", label: "Upper Abdomen and Osseous Structures", default_normal: "Visualized upper abdomen and thoracic osseous structures are unremarkable.", anatomy_side: "unspecified" },
      { field_id: "impression", label: "Impression", default_normal: "No pulmonary embolism or acute intrathoracic abnormality.", anatomy_side: "unspecified" },
    ],
  },
  {
    template_id: "mri_brain",
    name: "MRI Brain without and with Contrast",
    modality: "MRI",
    loinc_code: "24590-2",
    indication_default: "Headache and focal neurologic deficit; evaluate for acute ischemia or mass.",
    technique_default: "Multiplanar T1, T2, FLAIR, DWI/ADC, SWI, and post-contrast T1 MRI of the brain.",
    fields: [
      { field_id: "parenchyma_dwi", label: "Brain Parenchyma and Diffusion", default_normal: "No acute territorial infarct, restricted diffusion, mass, or abnormal parenchymal enhancement.", anatomy_side: "bilateral" },
      { field_id: "hemorrhage_extraaxial", label: "Hemorrhage and Extra-Axial Spaces", default_normal: "No intracranial hemorrhage, subdural/epidural collection, or midline shift.", anatomy_side: "midline" },
      { field_id: "ventricles_cisterns", label: "Ventricles and Basal Cisterns", default_normal: "Ventricles and sulci are normal in size and configuration without hydrocephalus.", anatomy_side: "midline" },
      { field_id: "vessels_sinuses", label: "Intracranial Vessels and Paranasal Sinuses", default_normal: "Major intracranial flow voids are preserved. Paranasal sinuses and mastoid air cells are clear.", anatomy_side: "unspecified" },
      { field_id: "impression", label: "Impression", default_normal: "No acute intracranial abnormality.", anatomy_side: "unspecified" },
    ],
  },
  {
    template_id: "ct_abdomen_pelvis",
    name: "CT Abdomen and Pelvis with Contrast",
    modality: "CT",
    loinc_code: "44136-0",
    indication_default: "Right lower quadrant abdominal pain.",
    technique_default: "Helical CT of the abdomen and pelvis with intravenous contrast.",
    fields: [
      { field_id: "liver_biliary", label: "Liver and Biliary Tree", default_normal: "Liver and gallbladder are unremarkable without focal lesion or biliary dilatation.", anatomy_side: "right" },
      { field_id: "spleen_pancreas_adrenals", label: "Spleen, Pancreas, and Adrenals", default_normal: "Spleen, pancreas, and adrenal glands are unremarkable.", anatomy_side: "bilateral" },
      { field_id: "kidneys_ureters", label: "Kidneys and Ureters", default_normal: "No hydronephrosis, renal mass, or obstructing urolithiasis.", anatomy_side: "bilateral" },
      { field_id: "bowel_appendix", label: "Bowel and Appendix", default_normal: "Appendix is normal in caliber without inflammatory stranding. No bowel obstruction or free air.", anatomy_side: "right" },
      { field_id: "pelvis_bones", label: "Pelvis and Osseous Structures", default_normal: "Pelvic organs and visualized osseous structures are unremarkable.", anatomy_side: "midline" },
      { field_id: "impression", label: "Impression", default_normal: "No acute intra-abdominal or pelvic abnormality.", anatomy_side: "unspecified" },
    ],
  },
  {
    template_id: "chest_xray",
    name: "Chest Radiograph (PA and Lateral)",
    modality: "XR",
    loinc_code: "36643-5",
    indication_default: "Cough and fever; evaluate for pneumonia.",
    technique_default: "Frontal PA and lateral views of the chest.",
    fields: [
      { field_id: "lungs_pleura", label: "Lungs and Pleura", default_normal: "Lungs are clear without focal consolidation, pulmonary nodule, pleural effusion, or pneumothorax.", anatomy_side: "bilateral" },
      { field_id: "cardiomediastinum", label: "Cardiomediastinal Silhouette", default_normal: "Cardiomediastinal silhouette is normal in size and contour.", anatomy_side: "midline" },
      { field_id: "bones_lines", label: "Osseous Structures and Support Devices", default_normal: "Visualized osseous structures are intact. No acute fracture.", anatomy_side: "unspecified" },
      { field_id: "impression", label: "Impression", default_normal: "No acute cardiopulmonary process.", anatomy_side: "unspecified" },
    ],
  },
  // --- Universal GE LOGIQ E10 Ultrasound Template Suite (All US Exams) ---
  {
    template_id: "us_abdomen_complete",
    name: "US Abdomen Complete",
    modality: "US",
    loinc_code: "24556-3",
    indication_default: "Abdominal pain; complete abdominal ultrasound evaluation.",
    technique_default: "Real-time grayscale and color Doppler ultrasound of the complete abdomen performed on GE LOGIQ E10.",
    auto_viewport_ocr: true,
    us_vendor: "GE_LOGIQ_E10",
    fields: [
      { field_id: "pancreas", label: "PANCREAS", default_normal: "Visualized portions of the pancreas are unremarkable without focal mass or ductal dilatation.", anatomy_side: "midline" },
      { field_id: "aorta_ivc", label: "AORTA & IVC", default_normal: "Abdominal aorta is normal in caliber without aneurysm. IVC is normal in caliber.", anatomy_side: "midline" },
      { field_id: "liver", label: "LIVER", default_normal: "Liver is normal in size and echogenicity without focal hepatic mass. Main portal vein demonstrates hepatopetal flow. No intrahepatic biliary ductal dilatation.", anatomy_side: "right" },
      { field_id: "gallbladder_cbd", label: "GALLBLADDER & CBD", default_normal: "Gallbladder is normal without cholelithiasis, wall thickening, or pericholecystic fluid. Sonographic Murphy sign is negative. Common bile duct is normal in caliber.", anatomy_side: "right" },
      { field_id: "right_kidney", label: "RIGHT KIDNEY", default_normal: "Right kidney is normal in size and cortical echogenicity without hydronephrosis, shadowing calculus, or solid renal mass.", anatomy_side: "right" },
      { field_id: "left_kidney", label: "LEFT KIDNEY", default_normal: "Left kidney is normal in size and cortical echogenicity without hydronephrosis, shadowing calculus, or solid renal mass.", anatomy_side: "left" },
      { field_id: "spleen", label: "SPLEEN", default_normal: "Spleen is normal in size and homogeneous in echotexture without focal lesion.", anatomy_side: "left" },
      { field_id: "fluid_status", label: "FLUID STATUS", default_normal: "No free intraperitoneal fluid (ascites) or pleural effusion.", anatomy_side: "midline" },
      { field_id: "impression", label: "IMPRESSION", default_normal: "No acute abdominal sonographic abnormality.", anatomy_side: "unspecified" },
    ],
  },
  {
    template_id: "us_abdomen_limited",
    name: "US Abdomen Limited (RUQ)",
    modality: "US",
    loinc_code: "24557-1",
    indication_default: "Right upper quadrant pain; limited abdominal ultrasound.",
    technique_default: "Real-time grayscale and color Doppler ultrasound of the right upper quadrant performed on GE LOGIQ E10.",
    auto_viewport_ocr: true,
    us_vendor: "GE_LOGIQ_E10",
    fields: [
      { field_id: "liver", label: "LIVER", default_normal: "Liver is normal in size and echogenicity without focal lesion or intrahepatic biliary dilatation.", anatomy_side: "right" },
      { field_id: "gallbladder_cbd", label: "GALLBLADDER & CBD", default_normal: "Gallbladder is normal without gallstones, sludge, wall thickening, or pericholecystic fluid. Common bile duct is normal in caliber.", anatomy_side: "right" },
      { field_id: "pancreas", label: "PANCREAS", default_normal: "Visualized pancreatic head and body are unremarkable.", anatomy_side: "midline" },
      { field_id: "right_kidney", label: "RIGHT KIDNEY", default_normal: "Right kidney is normal in size without hydronephrosis.", anatomy_side: "right" },
      { field_id: "fluid_status", label: "FREE FLUID", default_normal: "No free fluid in Morison pouch.", anatomy_side: "right" },
      { field_id: "impression", label: "IMPRESSION", default_normal: "No acute right upper quadrant abnormality.", anatomy_side: "unspecified" },
    ],
  },
  {
    template_id: "us_renal_bladder",
    name: "US Renal & Bladder (Retroperitoneal)",
    modality: "US",
    loinc_code: "24790-8",
    indication_default: "Flank pain / hematuria / urinary retention; renal and bladder ultrasound.",
    technique_default: "Real-time grayscale and color Doppler ultrasound of the kidneys and urinary bladder (pre- and post-void) performed on GE LOGIQ E10.",
    auto_viewport_ocr: true,
    us_vendor: "GE_LOGIQ_E10",
    fields: [
      { field_id: "right_kidney", label: "RIGHT KIDNEY", default_normal: "Right kidney is normal in size and echogenicity without hydronephrosis, shadowing stone, or mass.", anatomy_side: "right" },
      { field_id: "left_kidney", label: "LEFT KIDNEY", default_normal: "Left kidney is normal in size and echogenicity without hydronephrosis, shadowing stone, or mass.", anatomy_side: "left" },
      { field_id: "bladder", label: "URINARY BLADDER & PVR", default_normal: "Urinary bladder is well distended without wall thickening, intraluminal mass, or calculus. Bilateral ureteral jets are present. Minimal post-void residual volume.", anatomy_side: "midline" },
      { field_id: "impression", label: "IMPRESSION", default_normal: "No hydronephrosis, nephrolithiasis, or urinary bladder abnormality.", anatomy_side: "unspecified" },
    ],
  },
  {
    template_id: "us_pelvis_complete",
    name: "US Pelvis Complete (Transabdominal / Transvaginal)",
    modality: "US",
    loinc_code: "24867-4",
    indication_default: "Pelvic pain / abnormal uterine bleeding; pelvic ultrasound.",
    technique_default: "Transabdominal and transvaginal grayscale and color Doppler pelvic ultrasound performed on GE LOGIQ E10.",
    auto_viewport_ocr: true,
    us_vendor: "GE_LOGIQ_E10",
    fields: [
      { field_id: "uterus", label: "UTERUS", default_normal: "Uterus is normal in size, anteverted, and homogeneous in myometrial echotexture without discrete fibroid.", anatomy_side: "midline" },
      { field_id: "endometrium", label: "ENDOMETRIUM", default_normal: "Endometrial stripe is normal in thickness and homogeneous without focal endometrial mass or polyp.", anatomy_side: "midline" },
      { field_id: "right_ovary", label: "RIGHT OVARY", default_normal: "Right ovary is normal in size and morphology with preserved arterial and venous Doppler flow. No suspicious adnexal mass.", anatomy_side: "right" },
      { field_id: "left_ovary", label: "LEFT OVARY", default_normal: "Left ovary is normal in size and morphology with preserved arterial and venous Doppler flow. No suspicious adnexal mass.", anatomy_side: "left" },
      { field_id: "cul_de_sac", label: "CUL-DE-SAC & FREE FLUID", default_normal: "No free fluid in the cul-de-sac.", anatomy_side: "midline" },
      { field_id: "impression", label: "IMPRESSION", default_normal: "No acute pelvic sonographic abnormality.", anatomy_side: "unspecified" },
    ],
  },
  {
    template_id: "us_thyroid",
    name: "US Thyroid & Neck",
    modality: "US",
    loinc_code: "24967-2",
    indication_default: "Thyroid nodule evaluation / palpable neck abnormality.",
    technique_default: "High-resolution grayscale and color Doppler ultrasound of the thyroid gland and neck performed on GE LOGIQ E10.",
    auto_viewport_ocr: true,
    us_vendor: "GE_LOGIQ_E10",
    fields: [
      { field_id: "right_lobe", label: "RIGHT THYROID LOBE", default_normal: "Right thyroid lobe is normal in size, homogeneous in echotexture, and normal in vascularity without suspicious nodule.", anatomy_side: "right" },
      { field_id: "left_lobe", label: "LEFT THYROID LOBE", default_normal: "Left thyroid lobe is normal in size, homogeneous in echotexture, and normal in vascularity without suspicious nodule.", anatomy_side: "left" },
      { field_id: "isthmus", label: "ISTHMUS", default_normal: "Thyroid isthmus is normal in AP thickness without discrete nodule.", anatomy_side: "midline" },
      { field_id: "nodules", label: "THYROID NODULES (TI-RADS)", default_normal: "No discrete thyroid nodule requiring TI-RADS categorization.", anatomy_side: "bilateral" },
      { field_id: "lymph_nodes", label: "CERVICAL LYMPH NODES", default_normal: "No pathologically enlarged or morphologically suspicious cervical lymph nodes.", anatomy_side: "bilateral" },
      { field_id: "impression", label: "IMPRESSION", default_normal: "Normal thyroid ultrasound without suspicious nodule or cervical lymphadenopathy.", anatomy_side: "unspecified" },
    ],
  },
  {
    template_id: "us_carotid_doppler",
    name: "US Carotid Duplex Doppler Bilateral",
    modality: "US",
    loinc_code: "24594-4",
    indication_default: "TIA / bruit / carotid artery stenosis screening.",
    technique_default: "Bilateral carotid grayscale, color, and spectral Duplex Doppler ultrasound performed on GE LOGIQ E10.",
    auto_viewport_ocr: true,
    us_vendor: "GE_LOGIQ_E10",
    fields: [
      { field_id: "right_carotid", label: "RIGHT CAROTID SYSTEM", default_normal: "Right CCA, ICA, and ECA are patent with normal waveforms and velocities. No hemodynamically significant plaque or stenosis (< 50% ICA stenosis).", anatomy_side: "right" },
      { field_id: "left_carotid", label: "LEFT CAROTID SYSTEM", default_normal: "Left CCA, ICA, and ECA are patent with normal waveforms and velocities. No hemodynamically significant plaque or stenosis (< 50% ICA stenosis).", anatomy_side: "left" },
      { field_id: "vertebral_arteries", label: "VERTEBRAL ARTERIES", default_normal: "Bilateral vertebral arteries demonstrate normal antegrade (cephalad) flow.", anatomy_side: "bilateral" },
      { field_id: "impression", label: "IMPRESSION", default_normal: "No hemodynamically significant internal carotid artery stenosis bilaterally. Antegrade bilateral vertebral artery flow.", anatomy_side: "unspecified" },
    ],
  },
  {
    template_id: "us_venous_dvt",
    name: "US Extremity Venous Doppler (DVT)",
    modality: "US",
    loinc_code: "24802-1",
    indication_default: "Extremity swelling / pain; evaluate for deep venous thrombosis.",
    technique_default: "Grayscale compression, color, and spectral Doppler ultrasound of the deep venous system performed on GE LOGIQ E10.",
    auto_viewport_ocr: true,
    us_vendor: "GE_LOGIQ_E10",
    fields: [
      { field_id: "right_venous", label: "RIGHT DEEP VENOUS SYSTEM", default_normal: "Right CFV, femoral vein (proximal, mid, distal), profunda femoris origin, and popliteal vein are fully compressible with normal spontaneous phasic flow and augmentation. No DVT.", anatomy_side: "right" },
      { field_id: "left_venous", label: "LEFT DEEP VENOUS SYSTEM", default_normal: "Left CFV, femoral vein (proximal, mid, distal), profunda femoris origin, and popliteal vein are fully compressible with normal spontaneous phasic flow and augmentation. No DVT.", anatomy_side: "left" },
      { field_id: "superficial_soft_tissues", label: "SUPERFICIAL VEINS & SOFT TISSUES", default_normal: "No superficial thrombophlebitis, Baker cyst, or soft tissue fluid collection.", anatomy_side: "bilateral" },
      { field_id: "impression", label: "IMPRESSION", default_normal: "No evidence of acute deep venous thrombosis.", anatomy_side: "unspecified" },
    ],
  },
  {
    template_id: "us_scrotal",
    name: "US Scrotal / Testicular with Doppler",
    modality: "US",
    loinc_code: "24912-8",
    indication_default: "Scrotal pain or swelling; evaluate for torsion, epididymo-orchitis, or mass.",
    technique_default: "Grayscale and color/spectral Doppler ultrasound of the scrotum performed on GE LOGIQ E10.",
    auto_viewport_ocr: true,
    us_vendor: "GE_LOGIQ_E10",
    fields: [
      { field_id: "right_testis", label: "RIGHT TESTIS & EPIDIDYMIS", default_normal: "Right testis is normal in size and echotexture with symmetric arterial and venous Doppler flow. Right epididymis is normal without hyperemia or mass.", anatomy_side: "right" },
      { field_id: "left_testis", label: "LEFT TESTIS & EPIDIDYMIS", default_normal: "Left testis is normal in size and echotexture with symmetric arterial and venous Doppler flow. Left epididymis is normal without hyperemia or mass.", anatomy_side: "left" },
      { field_id: "scrotal_sac", label: "SCROTAL SAC & VARICOCELE", default_normal: "No significant hydrocele, varicocele, or scrotal wall thickening.", anatomy_side: "bilateral" },
      { field_id: "impression", label: "IMPRESSION", default_normal: "Normal scrotal ultrasound with symmetric testicular perfusion; no evidence of torsion or mass.", anatomy_side: "unspecified" },
    ],
  },
  {
    template_id: "us_ob_biometry",
    name: "US OB 2nd/3rd Trimester Biometry",
    modality: "US",
    loinc_code: "11525-3",
    indication_default: "Fetal growth and biophysical ultrasound evaluation.",
    technique_default: "Obstetric grayscale and Doppler ultrasound biometry performed on GE LOGIQ E10.",
    auto_viewport_ocr: true,
    us_vendor: "GE_LOGIQ_E10",
    fields: [
      { field_id: "fetal_biometry", label: "FETAL BIOMETRY & EFW", default_normal: "Single live intrauterine gestation. Fetal biometry (BPD, HC, AC, FL) and estimated fetal weight are concordant with gestational age.", anatomy_side: "midline" },
      { field_id: "cardiac_activity", label: "FETAL HEART RATE & PRESENTATION", default_normal: "Normal fetal cardiac activity and movement. Cephalic presentation.", anatomy_side: "midline" },
      { field_id: "placenta_fluid", label: "PLACENTA, AFI & CERVIX", default_normal: "Placenta is normal without previa. Amniotic fluid volume (AFI/MVP) is normal. Cervix is closed and normal in length.", anatomy_side: "midline" },
      { field_id: "impression", label: "IMPRESSION", default_normal: "Single live intrauterine gestation with interval growth appropriate for gestational age and normal amniotic fluid.", anatomy_side: "unspecified" },
    ],
  },
];

export const DEFAULT_STYLE_PROFILE: StyleProfile = {
  profile_id: "style_default_v3",
  radiologist_name: "Attending Radiologist",
  modality: "ALL",
  unit_rule: "mm_under_10_cm_over",
  impression_format: "numbered",
  section_header_case: "UPPER",
  phrasing_rules: [
    "Use concise telegraphic radiology prose without filler words.",
    "Report linear measurements < 10 mm in mm and >= 10 mm in cm unless caliper provenance dictates mm.",
    "Include explicit Series and Image citations for every index lesion.",
  ],
  few_shot_examples: [
    {
      narrative: "Right upper lobe nodule measures 18.4 mm",
      field_id: "lungs_airways",
      formatted_value: "1.8 cm (18.4 mm) solid pulmonary nodule in the right upper lobe.",
    },
  ],
};

export interface DemoDictationScript {
  id: string;
  title: string;
  template_id: string;
  utterances: string[];
}

export const DEMO_DICTATION_SCRIPTS: DemoDictationScript[] = [
  {
    id: "script_ct_cap",
    title: "CT CAP — RUL Nodule + Prior Compare + Adrenal",
    template_id: "ct_cap_default",
    utterances: [
      "Right upper lobe solid pulmonary nodule measures 18.4 mm.",
      "compare to prior",
      "Left adrenal nodule measuring 12 mm with attenuation 6 HU.",
      "macro steatosis",
      "draft impression",
    ],
  },
  {
    id: "script_ct_pe",
    title: "CT Chest PE — Acute Saddle PE (Critical Alert)",
    template_id: "ct_chest_pe",
    utterances: [
      "Acute saddle pulmonary embolism extending into bilateral main pulmonary arteries.",
      "Mild enlargement of the right ventricle with RV to LV ratio 1.3.",
      "draft impression",
    ],
  },
  {
    id: "script_mri_abdomen",
    title: "MRI Abdomen & Pelvis — Hepatic Cyst + Renal Cyst",
    template_id: "mri_abdomen_pelvis",
    utterances: [
      "Segment VII hepatic cyst measuring 21 mm without nodular enhancement.",
      "Simple left cortical renal cyst measuring 9 mm.",
      "draft impression",
    ],
  },
];

export const SAMPLE_PRIOR_REPORTS = `Patient: Jane Doe
MRN: 8821942
DOB: 04/12/1968
Accession: RAD-2025-44012
Phone: 555-321-9876
FINDINGS:
Lungs: 14.2 mm solid pulmonary nodule in the right upper lobe (Series 4, Image 112). No pneumothorax.
Liver: 21.4 mm simple hepatic cyst in segment VII.
IMPRESSION:
1. 14.2 mm right upper lobe solid pulmonary nodule; follow-up recommended.
2. Benign 21.4 mm segment VII hepatic cyst.
---
Patient: Robert Alvarez
MRN: 7742091
DOB: 11/03/1955
Email: ralvarez@example.org
FINDINGS:
Lungs: 7 mm left lower lobe subpleural pulmonary nodule.
Adrenals: 11 mm left adrenal nodule measuring 5 HU.
IMPRESSION:
1. 7 mm left lower lobe pulmonary nodule.
2. Lipid-rich left adrenal adenoma (5 HU).`;

export function buildDefaultFields(tpl: ClinicalTemplate): Record<string, FieldState> {
  const out: Record<string, FieldState> = {};
  for (const f of tpl.fields) {
    out[f.field_id] = {
      field_id: f.field_id,
      text: f.default_normal,
      is_abnormal: false,
      is_modified: false,
      laterality: f.anatomy_side,
      measurements: [],
      source_utterance_ids: [],
    };
  }
  return out;
}

export function createDefaultPatientContext(templateId: string): PatientContext {
  const tpl = CLINICAL_TEMPLATES.find((t) => t.template_id === templateId) || CLINICAL_TEMPLATES[0];
  return {
    accession_number: "RAD-2026-10482",
    patient_sex: "F",
    patient_age: 62,
    comparison_enabled: true,
    indication_override: tpl.indication_default,
    prior_study: {
      study_date: "2025-06-14",
      modality: tpl.modality,
      summary: "Prior CT CAP showed 14.2 mm RUL pulmonary nodule and 21.4 mm Segment VII hepatic cyst.",
      tracked_lesions: [
        { lesion_id: "lesion_rul_nodule", label: "RUL pulmonary nodule", field_id: "lungs_airways", size_mm: 14.2, laterality: "right", prior_marking_id: "pm_rul_01" },
        { lesion_id: "lesion_liver_cyst", label: "Segment VII hepatic cyst", field_id: "liver_biliary", size_mm: 21.4, laterality: "right", prior_marking_id: "pm_liver_02" },
      ],
    },
  };
}
