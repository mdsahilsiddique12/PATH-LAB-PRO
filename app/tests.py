from dataclasses import dataclass, field


@dataclass
class SectionDef:
    title: str
    rows: list  # list of (label, key, ref)
    extra_lines: list = field(default_factory=list)


@dataclass
class TestDef:
    name: str
    header: str
    investigation_line: str
    sections: list


TESTS = {}


def _add(test: TestDef):
    TESTS[test.name] = test


_add(
    TestDef(
        name="BG",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:",
        sections=[
            SectionDef(
                "IMMUNO-HEMATOLOGY",
                [("BLOOD GROUP", "BG", ""), ("Rh TYPING", "RH_TYPING", "")],
            )
        ],
    )
)

_add(
    TestDef(
        name="RBS",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:     RESULT                  LAB REFERENCE",
        sections=[SectionDef("", [("Random Blood Sugar", "RBS", "70 - 140 mg/dl")])],
    )
)

_add(
    TestDef(
        name="HB",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:                     RESULT                    LAB REFERENCE",
        sections=[
            SectionDef(
                "HEMATOLOGY",
                [
                    ("HAEMOGLBIN", "HB", "12 - 15 mg/dl"),
                    ("HAEMOGLOBIN %", "HB_PERCENT", ""),
                ],
            )
        ],
    )
)

_add(
    TestDef(
        name="BG+HB+RBS",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:         RESULT    LAB REFERENCE",
        sections=[
            SectionDef(
                "IMMUNO-HEMATOLOGY",
                [("BLOOD GROUP", "BG", ""), ("Rh TYPING", "RH_TYPING", "")],
            ),
            SectionDef(
                "HAEMATOLOGY",
                [
                    ("HAEMOGLBIN", "HB", "12 - 15 mg/dl"),
                    ("HAEMOGLOBIN %", "HB_PERCENT", ""),
                ],
            ),
            SectionDef("", [("Random Blood Sugar", "RBS", "70 - 140 mg/dl")]),
        ],
    )
)

_add(
    TestDef(
        name="CRP",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:   RESULT            LAB REFERENCE",
        sections=[
            SectionDef(
                "SEROLOGICAL TEST",
                [("C- REACTIVE PROTEIN", "CRP", "0 - 6 mg/dl"), ("", "CRP_N_P", "")],
            )
        ],
    )
)

_add(
    TestDef(
        name="ESR",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:   RESULT            LAB REFERENCE",
        sections=[
            SectionDef(
                "HAEMATOLOGY(EDTA)",
                [
                    ("ESR", "ESR", "0 - 20 mm/hr"),
                    ("Erythrocyte Sedimentation Rate", "", ""),
                    ("(SAMPLE TYPE: SERUM)", "", ""),
                ],
            )
        ],
    )
)

_add(
    TestDef(
        name="CRP+ESR",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:   RESULT            LAB REFERENCE",
        sections=[
            SectionDef(
                "SEROLOGICAL TEST",
                [("C- REACTIVE PROTEIN", "CRP", "0 - 6 mg/dl"), ("", "CRP_N_P", "")],
            ),
            SectionDef(
                "HAEMATOLOGY(EDTA)",
                [
                    ("ESR", "ESR", "0 - 20 mm/hr"),
                    ("Erythrocyte Sedimentation Rate", "", ""),
                    ("(SAMPLE TYPE: SERUM)", "", ""),
                ],
            ),
        ],
    )
)

_add(
    TestDef(
        name="CBC",
        header="HAEMOGRAM",
        investigation_line="INVESTIATION:             RESULT                        LAB  REFERENCE",
        sections=[
            SectionDef(
                "SPECIMEN- BLOOD",
                [
                    ("RBC Count", "RBC", "3.80 - 5.10 Mill/µL"),
                    ("TLc Count", "TLC", "4,000 - 11,000 /µL"),
                    ("Platelet Count", "PLATELET", "1.50 - 4.50 Lakhs/µL"),
                    ("Haemoglobin", "HAEMOGLOBIN", "12.0 - 15.0 g/dl"),
                    ("14.5 = 100%", "HB_100", ""),
                ],
            ),
            SectionDef(
                "",
                [
                    ("HCT (PCV)", "HCT", "35.0 - 47.0 ml."),
                    ("MCV", "MCV", "80.0 - 98.0 fl."),
                    ("MCH", "MCH", "27.0 - 32.0 pg."),
                    ("MCHC", "MCHC", "30.0 - 35.0 %"),
                ],
            ),
            SectionDef(
                "DIFFERENTIAL COUNT: RESULTLAB  REFERENCE",
                [
                    ("Neutrophil", "NEUTROPHIL", "60.0 - 70.0 /µL"),
                    ("Lymphocyte", "LYMPHOCYTE", "20.0 - 40.0 /µL"),
                    ("Eosinophil", "EOSINOPHIL", "1 - 6 /µL"),
                    ("Monocyte", "MONOCYTE", "1 - 10 /µL"),
                    ("Basophil", "BASOPHIL", "0 - 1 /µL"),
                ],
            ),
        ],
    )
)

_add(
    TestDef(
        name="CBC+CRP+ESR",
        header="HAEMOGRAM",
        investigation_line="INVESTIATION:             RESULT                        LAB  REFERENCE",
        sections=TESTS["CBC"].sections
        + [
            SectionDef(
                "SEROLOGICAL TEST",
                [("C- REACTIVE PROTEIN", "CRP", "0 - 6 mg/dl"), ("", "CRP_N_P", "")],
            ),
            SectionDef(
                "HAEMATOLOGY(EDTA)",
                [
                    ("ESR", "ESR", "0 - 20 mm/hr"),
                    ("Erythrocyte Sedimentation Rate", "", ""),
                    ("(SAMPLE TYPE: SERUM)", "", ""),
                ],
            ),
        ],
    )
)

_add(
    TestDef(
        name="ELECTROLYTE",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:   RESULT                    LAB REFERENCE",
        sections=[
            SectionDef(
                "BIOCHEMISTRY",
                [
                    ("ELECTROLYTE", "", ""),
                    ("SERUM SODIUM", "SODI", "136 - 145 mmol/L"),
                    ("SERUM POTASSIUM", "POTA", "3.5 - 5.1 mmol/L"),
                    ("SERUM CHLORIDE", "CHLO", "98 - 106 mmol/L"),
                ],
            )
        ],
    )
)

_add(
    TestDef(
        name="KFT",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:      RESULT                LAB REFERENCE",
        sections=[
            SectionDef(
                "BIO-CHEMISTRY (KFT)",
                [
                    ("SERUM UREA", "SE_UR", "18 - 55 mg/dl"),
                    ("SERUM CREATNINE", "SE_CR", "0.6 - 1.4 mg/dl"),
                    ("SERUM URIC ACID", "SE_UA", "3 - 7.2 mg/dl"),
                    ("PHOSPHATE(INORGANIC)", "PHOS", "2.5 - 4.5 mg/dl"),
                    ("SERUM SODIUM", "SE_SO", "136 - 145 mmol/L"),
                    ("SERUM POTASSIUM", "SE_PO", "3.5 - 5.1 mmol/L"),
                    ("SERUM CALCIUM", "SE_CA", "8.8 - 10.2 mg/dl"),
                ],
            )
        ],
    )
)

_add(
    TestDef(
        name="KFT+CL",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:      RESULT                LAB REFERENCE",
        sections=[
            SectionDef(
                "BIO-CHEMISTRY (KFT)",
                [
                    ("SERUM UREA", "SE_UR", "18 - 55 mg/dl"),
                    ("SERUM CREATNINE", "SE_CR", "0.6 - 1.4 mg/dl"),
                    ("SERUM URIC ACID", "SE_UA", "3 - 7.2 mg/dl"),
                    ("PHOSPHATE(INORGANIC)", "PHOS", "2.5 - 4.5 mg/dl"),
                    ("SERUM SODIUM", "SE_SO", "136 - 145 mmol/L"),
                    ("SERUM POTASSIUM", "SE_PO", "3.5 - 5.1 mmol/L"),
                    ("SERUM CHLORIDE", "SE_CL", "98 - 106 mmol/L"),
                    ("SERUM CALCIUM", "SE_CA", "8.8 - 10.2 mg/dl"),
                ],
            )
        ],
    )
)

_add(
    TestDef(
        name="LFT",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:      RESULT                LAB REFERENCE",
        sections=[
            SectionDef(
                "BIO-CHEMISTRY (LFT)",
                [
                    ("TOTAL BILIRUBIN", "TO_BI", "0.1 - 1.2 mg/dl"),
                    ("DIRECT BILIRUBIN", "DI_BI", "0.1 - 0.4 mg/dl"),
                    ("INDIRECT BILIRUBIN", "IN_BI", "0.1 - 0.8 mg/dl"),
                    ("ALKALINE PHOSPHATE", "AL_PHOS", "45 - 125 U/L"),
                    ("ALT (SGPT)", "SGPT", "0 - 45 U/L"),
                    ("AST (SGOT)", "SGOT", "0 - 46 U/L"),
                    ("TOTAL PROTEIN", "TO_PR", "6.2 - 8 g/dl"),
                    ("ALBUMIN", "ALBU", "3.5 - 4.6 g/dl"),
                ],
                extra_lines=[
                    "REFERANCE INTERVAL FOR ALKALINE PHOSPHATASE",
                    "20-50 yrs: Male:- 53-128 Female:-42-98",
                    ">60 yrs: Male:- 56-119 Female:-53-141",
                    "4-15 yrs. Male:- 54-369 Female:-54-369",
                ],
            )
        ],
    )
)

_add(
    TestDef(
        name="LIPID PROFILE",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:      RESULT                LAB REFERENCE",
        sections=[
            SectionDef(
                "BIO-CHEMISTRY (Lipid Profile)",
                [
                    ("TOTAL CHOLESTEROL", "CHL", "< 200 mg/dl"),
                    ("TRIGLYCERIDES", "TRI", "< 150 mg/dl"),
                    ("HDL", "HDL", "40 - 60 mg/dl"),
                    ("VLDL", "VLDL", "2.0 - 30 mg/dl"),
                    ("LDL", "LDL", "100 - 129 mg/dl"),
                    ("CHOLESTEROL/ HDL RATIO", "CHL_HDL", "< 4.5 mg/dl"),
                    ("LDL/ HDL RATIO", "LDL_HDL", "< 3 mg/dl"),
                ],
            )
        ],
    )
)

_add(
    TestDef(
        name="CALCIUM",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:          RESULT   LAB REFERENCE",
        sections=[
            SectionDef(
                "BIO-CHEMISTRY",
                [
                    ("SERUM PHOSPHORUS", "SEPH", "3.2 - 6 mg/dl"),
                    ("SERUM ALKALINE PHOSPHATE", "SEAPH", "45 - 129 U/L"),
                    ("SERUM  CALCIUM", "SERCAL", "8.8 - 10.2 mg/dl"),
                ],
            )
        ],
    )
)

_add(
    TestDef(
        name="TSH",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:          RESULT   LAB REFERENCE",
        sections=[
            SectionDef(
                "BIO-CHEMISTRY",
                [
                    ("FT3", "FT3", "3.5 - 6.5 pmol/L"),
                    ("FT4", "FT4", "11.5 - 22.7 pmol/L"),
                    ("TSH", "TSH", "0.35 - 5.5 µIU/mL"),
                ],
            )
        ],
    )
)

_add(
    TestDef(
        name="PT/INR",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:   RESULT            LAB REFERENCE",
        sections=[SectionDef("", [("PT", "PT", "< 14 seconds"), ("INR", "INR", "0.8 - 1 Sec")])],
    )
)

_add(
    TestDef(
        name="BT/CT",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:   RESULT            LAB REFERENCE",
        sections=[
            SectionDef(
                "HAEMATOLOGY",
                [("Bleeding Time", "BT", "1 to 5 minutes"), ("Clotting Time", "CT", "3 to 6 minutes")],
            )
        ],
    )
)

_add(
    TestDef(
        name="UA",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:       RESULT    LAB REFERENCE",
        sections=[SectionDef("HAEMATOLGY", [("URIC ACID", "UA_A", "")])],
    )
)

_add(
    TestDef(
        name="VRL",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:RESULT",
        sections=[
            SectionDef(
                "VIROLOGY",
                [
                    ("HUMAN IMMUNODEFICIENCY VIRUS", "", ""),
                    ("HIV-  1 & 2   (RAPID METHOD)", "HIV", ""),
                    ("(SAMPLE TYPE- SERUM)", "", ""),
                    ("AUSTRALIAN ANTIGEN", "", ""),
                    ("HBsAg   (RAPID METHOD)", "HBS", ""),
                    ("(SAMPLE TYPE- SERUM)", "", ""),
                    ("ANTI HCV   (RAPID METHOD)", "ANTIHCV", ""),
                    ("(SAMPLE TYPE- SERUM)", "", ""),
                ],
            )
        ],
    )
)

_add(
    TestDef(
        name="VRL+HBS",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:RESULT",
        sections=TESTS["VRL"].sections
        + [SectionDef("", [("Haemoglbin", "HB", "12 - 15 mg/dl"), ("Haemoglobin %", "HB_PERCENT", "")])],
    )
)

_add(
    TestDef(
        name="VRL+RBS",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:RESULT",
        sections=TESTS["VRL"].sections
        + [SectionDef("", [("Random Blood Sugar", "RBS", "70 - 140 mg/dl")])],
    )
)

_add(
    TestDef(
        name="VRL+RBS+HBS",
        header="BLOOD EXAMINATION",
        investigation_line="INVESTIATION:RESULT",
        sections=TESTS["VRL"].sections
        + [
            SectionDef(
                "",
                [
                    ("Random Blood Sugar", "RBS", "70 - 140 mg/dl"),
                    ("Haemoglbin", "HB", "12 - 15 mg/dl"),
                    ("Haemoglobin %", "HB_PERCENT", ""),
                ],
            )
        ],
    )
)

_add(
    TestDef(
        name="FAST",
        header="DIABETIC PROFILE",
        investigation_line="INVESTIATION:   RESULT            LAB REFERENCE",
        sections=[SectionDef("PLASMA GLUCOSE(PLASMA)", [("Fasting", "FAST", "70-110 mg/dl")])],
    )
)

_add(
    TestDef(
        name="PP",
        header="DIABETIC PROFILE",
        investigation_line="INVESTIATION:   RESULT            LAB REFERENCE",
        sections=[SectionDef("PLASMA GLUCOSE(PLASMA)", [("After 2 Hours of meal", "PP", ">140 mg/dl")])],
    )
)

_add(
    TestDef(
        name="F+PP",
        header="DIABETIC PROFILE",
        investigation_line="INVESTIATION:   RESULT            LAB REFERENCE",
        sections=[
            SectionDef(
                "PLASMA GLUCOSE(PLASMA)",
                [("Fasting", "FAST", "70-110 mg/dl"), ("After 2 Hours of meal", "PP", ">140 mg/dl")],
            )
        ],
    )
)

_add(
    TestDef(
        name="HbA1c",
        header="DIABETIC PROFILE",
        investigation_line="INVESTIGATION:   RESULT            LAB REFERENCE",
        sections=[
            SectionDef(
                "GLYCATED HEMOGLOBIN",
                [("HbA1c", "HBA1C", "< 5.7 % (Prediabetes: 5.7 - 6.4, Diabetes: >= 6.5)")],
            )
        ],
    )
)

_add(
    TestDef(
        name="CREATININE",
        header="KIDNEY PROFILE",
        investigation_line="INVESTIGATION:   RESULT            LAB REFERENCE",
        sections=[SectionDef("BIOCHEMISTRY", [("Serum Creatinine", "SE_CR", "Male: 0.7 - 1.3 mg/dL | Female: 0.6 - 1.1 mg/dL")])],
    )
)

_add(
    TestDef(
        name="ROUTINE",
        header="URINE ROUTINE EXAMINATION",
        investigation_line="INVESTIGATION:   RESULT            LAB REFERENCE",
        sections=[
            SectionDef(
                "PHYSICAL EXAMINATION",
                [
                    ("Colour", "U_COLOR", ""),
                    ("Appearance", "U_APPEARANCE", ""),
                    ("Specific Gravity", "U_SP_GR", "1.005 - 1.030"),
                    ("pH", "U_PH", "4.5 - 8.0"),
                ],
            ),
            SectionDef(
                "CHEMICAL EXAMINATION",
                [
                    ("Sugar", "U_SUGAR", "Negative"),
                    ("Protein", "U_PROTEIN", "Negative"),
                    ("Ketones", "U_KETONES", "Negative"),
                    ("Blood", "U_BLOOD", "Negative"),
                    ("Bilirubin", "U_BILIRUBIN", "Negative"),
                    ("Urobilinogen", "U_URO", "Normal"),
                ],
            ),
            SectionDef(
                "MICROSCOPIC EXAMINATION",
                [
                    ("Pus Cells", "U_PUS", ""),
                    ("RBC", "U_RBC", ""),
                    ("Epithelial Cells", "U_EPI", ""),
                    ("Casts", "U_CASTS", ""),
                    ("Crystals", "U_CRYSTALS", ""),
                    ("Bacteria", "U_BACT", ""),
                    ("Yeast Cells", "U_YEAST", ""),
                ],
            ),
        ],
    )
)

_add(
    TestDef(
        name="Dengue Panel",
        header="INFECTIOUS DISEASE PANEL",
        investigation_line="INVESTIGATION:   RESULT            LAB REFERENCE",
        sections=[
            SectionDef(
                "SEROLOGY",
                [
                    ("NS1 Antigen", "DENGUE_NS1", "Negative"),
                    ("Dengue IgM", "DENGUE_IGM", "Negative"),
                    ("Dengue IgG", "DENGUE_IGG", "Negative"),
                ],
            )
        ],
    )
)

_add(
    TestDef(
        name="Malaria Test",
        header="INFECTIOUS DISEASE PANEL",
        investigation_line="INVESTIGATION:   RESULT            LAB REFERENCE",
        sections=[
            SectionDef(
                "MALARIA",
                [
                    ("MP (Peripheral Smear)", "MP_PERIPHERAL_SMEAR", "Negative"),
                    ("Malaria Antigen (Pf/Pv)", "MALARIA_ANTIGEN_PF_PV", "Negative"),
                ],
            )
        ],
    )
)

_add(
    TestDef(
        name="Widal Test",
        header="INFECTIOUS DISEASE PANEL",
        investigation_line="INVESTIGATION:   RESULT            LAB REFERENCE",
        sections=[
            SectionDef(
                "WIDAL (TYPHOID)",
                [("S. Typhi O", "S_TYPHI_O", "< 1:80 titer"), ("S. Typhi H", "S_TYPHI_H", "< 1:80 titer")],
            )
        ],
    )
)

_add(
    TestDef(
        name="RA Factor",
        header="SEROLOGICAL TEST",
        investigation_line="INVESTIGATION:   RESULT            LAB REFERENCE",
        sections=[
            SectionDef(
                "RHEUMATOLOGY",
                [("Rheumatoid Factor (RA)", "RH_FA", "< 14 IU/mL")],
            )
        ],
    )
)

_add(
    TestDef(
        name="Troponin I",
        header="CARDIAC MARKERS",
        investigation_line="INVESTIGATION:   RESULT            LAB REFERENCE",
        sections=[SectionDef("CARDIAC", [("Troponin I", "TROPONIN_I", "< 0.04 ng/mL")])],
    )
)

_add(
    TestDef(
        name="Thyroid Profile",
        header="HORMONE PROFILE",
        investigation_line="INVESTIGATION:   RESULT            LAB REFERENCE",
        sections=[
            SectionDef(
                "THYROID",
                [
                    ("TSH", "TSH_PROFILE", "0.4 - 4.0 mIU/L"),
                    ("T3", "T3_PROFILE", "80 - 200 ng/dL"),
                    ("T4", "T4_PROFILE", "5 - 12 ug/dL"),
                ],
            )
        ],
    )
)

_add(
    TestDef(
        name="Vitamin D3",
        header="VITAMIN PROFILE",
        investigation_line="INVESTIGATION:   RESULT            LAB REFERENCE",
        sections=[SectionDef("VITAMIN", [("Vitamin D (25-OH)", "VITAMIN_D_25_OH", "20 - 50 ng/mL")])],
    )
)

_add(
    TestDef(
        name="Vitamin B12",
        header="VITAMIN PROFILE",
        investigation_line="INVESTIGATION:   RESULT            LAB REFERENCE",
        sections=[SectionDef("VITAMIN", [("Vitamin B12", "VITAMIN_B12", "200 - 900 pg/mL")])],
    )
)

_add(
    TestDef(
        name="Uric Acid",
        header="KIDNEY PROFILE",
        investigation_line="INVESTIGATION:   RESULT            LAB REFERENCE",
        sections=[
            SectionDef(
                "BIOCHEMISTRY",
                [("Uric Acid", "URIC_ACID", "Male: 3.4 - 7.0 mg/dL | Female: 2.4 - 6.0 mg/dL")],
            )
        ],
    )
)

_add(
    TestDef(
        name="Iron Profile",
        header="DEFICIENCY PROFILE",
        investigation_line="INVESTIGATION:   RESULT            LAB REFERENCE",
        sections=[
            SectionDef(
                "IRON STUDIES",
                [
                    ("Serum Iron", "SERUM_IRON", "60 - 170 ug/dL"),
                    ("TIBC", "TIBC", "240 - 450 ug/dL"),
                    ("Ferritin", "FERRITIN", "20 - 250 ng/mL"),
                ],
            )
        ],
    )
)

_add(
    TestDef(
        name="APTT",
        header="COAGULATION PROFILE",
        investigation_line="INVESTIGATION:   RESULT            LAB REFERENCE",
        sections=[SectionDef("COAGULATION", [("APTT", "APTT", "25 - 35 seconds")])],
    )
)

_add(
    TestDef(
        name="Procalcitonin",
        header="INFECTION MARKER",
        investigation_line="INVESTIGATION:   RESULT            LAB REFERENCE",
        sections=[SectionDef("INFECTION MARKER", [("Procalcitonin", "PROCALCITONIN", "< 0.1 ng/mL")])],
    )
)

ALIASES = {
    "LPD": "LIPID PROFILE",
    "PT_INR": "PT/INR",
    "BT_CT": "BT/CT",
    "CRP_ESR": "CRP+ESR",
    "CBC_CRP_ESR": "CBC+CRP+ESR",
    "VRL_HBS": "VRL+HBS",
    "VRL_RBS": "VRL+RBS",
    "VRL_RBS_HBS": "VRL+RBS+HBS",
    "F_PP": "F+PP",
}
