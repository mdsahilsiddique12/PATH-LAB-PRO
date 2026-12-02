import io
import time
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn

_TEMPLATE_CACHE = {}


def _build_mapping(patient, values):
    mapping = {}
    mapping["NAME"] = patient.get("name", "")
    mapping["AGE_GENDER"] = patient.get("age_gender", "")
    mapping["REFERRED"] = patient.get("referred_by", "")
    mapping["REFERRED_BY"] = patient.get("referred_by", "")
    mapping["REFFERED_BY"] = patient.get("referred_by", "")
    mapping["COLLECTION"] = patient.get("collection_date", "")
    mapping["COLLECTION_DATE"] = patient.get("collection_date", "")
    mapping["REPORTING"] = patient.get("reporting_date", "")
    mapping["REPORTING_DATE"] = patient.get("reporting_date", "")
    mapping["LAB_NUMBER"] = patient.get("lab_number", "")
    mapping["LAB NO."] = patient.get("lab_number", "")
    mapping["lab_number"] = patient.get("lab_number", "")
    comments_text = patient.get("comments", "").strip() or "***"
    mapping["COMMENTS"] = comments_text
    mapping["COMMENT"] = comments_text
    mapping["COMMENTS_TEXT"] = comments_text

    for key, value in values.items():
        mapping[key] = value

    # Normalize known key variants between UI, catalog, and templates
    if "CHLO" in mapping and "SE_CL" not in mapping:
        mapping["SE_CL"] = mapping["CHLO"]
    if "SE_CL" in mapping and "CHLO" not in mapping:
        mapping["CHLO"] = mapping["SE_CL"]
    if "Platelet" in mapping and "PLATELET" not in mapping:
        mapping["PLATELET"] = mapping["Platelet"]
    if "PLATELET" in mapping and "Platelet" not in mapping:
        mapping["Platelet"] = mapping["PLATELET"]
    if "Haemoglobin" in mapping and "HAEMOGLOBIN" not in mapping:
        mapping["HAEMOGLOBIN"] = mapping["Haemoglobin"]
    if "HAEMOGLOBIN" in mapping and "Haemoglobin" not in mapping:
        mapping["Haemoglobin"] = mapping["HAEMOGLOBIN"]

    # New template alias compatibility (exact placeholder bridging)
    if "DENGUE_NS1" in mapping and "NS" not in mapping:
        mapping["NS"] = mapping["DENGUE_NS1"]
    if "DENGUE_IGM" in mapping and "IGM" not in mapping:
        mapping["IGM"] = mapping["DENGUE_IGM"]
    if "DENGUE_IGG" in mapping and "IGG" not in mapping:
        mapping["IGG"] = mapping["DENGUE_IGG"]
    if "MP_PERIPHERAL_SMEAR" in mapping and "MP" not in mapping:
        mapping["MP"] = mapping["MP_PERIPHERAL_SMEAR"]
    if "MALARIA_ANTIGEN_PF_PV" in mapping and "MA" not in mapping:
        mapping["MA"] = mapping["MALARIA_ANTIGEN_PF_PV"]
    if "S_TYPHI_O" in mapping and "MA" not in mapping:
        mapping["MA"] = mapping["S_TYPHI_O"]
    if "S_TYPHI_H" in mapping and "MP" not in mapping:
        mapping["MP"] = mapping["S_TYPHI_H"]
    if "SERUM_IRON" in mapping and "SI" not in mapping:
        mapping["SI"] = mapping["SERUM_IRON"]
    if "FERRITIN" in mapping and "FERRI" not in mapping:
        mapping["FERRI"] = mapping["FERRITIN"]
    if "VITAMIN_B12" in mapping and "VB" not in mapping:
        mapping["VB"] = mapping["VITAMIN_B12"]
    if "VITAMIN_D_25_OH" in mapping and "VD" not in mapping:
        mapping["VD"] = mapping["VITAMIN_D_25_OH"]

    # ROUTINE placeholders
    routine_aliases = {
        "U_COLOR": "COLOR",
        "U_APPEARANCE": "APPEARANCE",
        "U_SP_GR": "SP_GR",
        "U_PH": "PH",
        "U_SUGAR": "SUGAR",
        "U_PROTEIN": "PROTEIN",
        "U_KETONES": "KETONES",
        "U_BLOOD": "BLOOD",
        "U_BILIRUBIN": "BILIRUBIN",
        "U_URO": "URO",
        "U_PUS": "PUS",
        "U_RBC": "RBC",
        "U_EPI": "EPI",
        "U_CASTS": "CASTS",
        "U_CRYSTALS": "CRYSTALS",
        "U_BACT": "BACT",
        "U_YEAST": "YEAST",
    }
    for src_key, dst_key in routine_aliases.items():
        if src_key in mapping and dst_key not in mapping:
            mapping[dst_key] = mapping[src_key]

    # Auto HB% if possible (14 g/dl = 100%)
    if "HB_PERCENT" not in mapping:
        try:
            hb_value = float(str(values.get("HB", "")).strip())
            mapping["HB_PERCENT"] = f"{(hb_value / 14) * 100:.1f}"
        except Exception:
            pass
    if "HB_PERCENT" in mapping:
        mapping["HB%"] = mapping.get("HB_PERCENT", "")
    mapping.setdefault("%", "14")
    mapping.setdefault("HB_100", "14")

    # UA lab reference by explicit gender
    if "LAB_REF" not in mapping:
        gender = str(patient.get("gender", "")).strip().lower()
        if gender == "female":
            mapping["LAB_REF"] = "F : 2.5 - 5.7 mg/dl"
        else:
            mapping["LAB_REF"] = "M : 3.4 - 7.0 mg/dl"
    if "SE_CR_LR" not in mapping:
        gender = str(patient.get("gender", "")).strip().lower()
        if gender == "female":
            mapping["SE_CR_LR"] = "0.6 - 1.1 mg/dL"
        else:
            mapping["SE_CR_LR"] = "0.7 - 1.3 mg/dL"
    return mapping


def _safe_path(path):
    path = Path(path)
    if not path.exists():
        return path
    try:
        path.unlink()
        return path
    except Exception:
        base = path.with_suffix("")
        suffix = path.suffix
        for idx in range(1, 100):
            candidate = Path(f"{base}_v{idx}{suffix}")
            if not candidate.exists():
                return candidate
        return Path(f"{base}_new{suffix}")


def cleanup_file_with_retry(path, retries=3, delay_sec=0.15):
    target = Path(path)
    if not target.exists():
        return True
    for _ in range(max(1, retries)):
        try:
            target.unlink()
            return True
        except Exception:
            time.sleep(delay_sec)
    return not target.exists()


def _template_bytes(template_path):
    template_path = Path(template_path)
    stat = template_path.stat()
    cache_key = str(template_path.resolve())
    cached = _TEMPLATE_CACHE.get(cache_key)
    if cached and cached["mtime"] == stat.st_mtime and cached["size"] == stat.st_size:
        return cached["bytes"]
    data = template_path.read_bytes()
    _TEMPLATE_CACHE[cache_key] = {"mtime": stat.st_mtime, "size": stat.st_size, "bytes": data}
    return data


def _replace_in_runs(runs, mapping, abnormal_keys=None):
    if not runs:
        return
    abnormal_keys = abnormal_keys or set()
    full_text = "".join(run.text for run in runs)
    replaced = full_text
    abnormal_hit = False
    for key, value in mapping.items():
        token = "{{" + key + "}}"
        if token in replaced and key in abnormal_keys:
            abnormal_hit = True
        replaced = replaced.replace(token, str(value))
    # Some templates use literal "***" in comments area instead of a placeholder.
    if replaced == full_text and mapping.get("COMMENTS_TEXT"):
        replaced = replaced.replace("***", str(mapping.get("COMMENTS_TEXT")))
    if replaced != full_text:
        for run in runs:
            run.text = ""
        runs[0].text = replaced
        if abnormal_hit:
            runs[0].bold = True


def render_docx(template_path, output_path, patient, values):
    template_path = Path(template_path)
    output_path = _safe_path(Path(output_path))
    mapping = _build_mapping(patient, values)

    doc = Document(io.BytesIO(_template_bytes(template_path)))
    abnormal_keys = set(patient.get("abnormal_keys", []) or [])
    for paragraph in doc.paragraphs:
        _replace_in_runs(paragraph.runs, mapping, abnormal_keys)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    _replace_in_runs(paragraph.runs, mapping, abnormal_keys)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
    return str(output_path)


def merge_docx(docx_paths, output_path):
    docx_paths = [Path(path) for path in docx_paths if path]
    if not docx_paths:
        return None
    def _starts_with_page_break(doc):
        for paragraph in doc.paragraphs[:4]:
            ppr = paragraph._p.pPr
            if ppr is not None and getattr(ppr, "pageBreakBefore", None) is not None:
                return True
            for br in paragraph._p.findall(".//w:br", paragraph._p.nsmap):
                br_type = br.get(qn("w:type"))
                if br_type in (None, "page"):
                    return True
            if paragraph.text.strip():
                return False
        return False

    def _ends_with_page_break(doc):
        for paragraph in reversed(doc.paragraphs[-4:]):
            ppr = paragraph._p.pPr
            if ppr is not None and getattr(ppr, "pageBreakBefore", None) is not None:
                return True
            for br in paragraph._p.findall(".//w:br", paragraph._p.nsmap):
                br_type = br.get(qn("w:type"))
                if br_type in (None, "page"):
                    return True
            if paragraph.text.strip():
                return False
        return False

    from docxcompose.composer import Composer

    master = Document(str(docx_paths[0]))
    composer = Composer(master)
    for path in docx_paths[1:]:
        append_doc = Document(str(path))
        # Add a page shift only when neither side already defines one.
        if not _ends_with_page_break(master) and not _starts_with_page_break(append_doc):
            master.add_page_break()
        composer.append(append_doc)
    output_path = _safe_path(Path(output_path))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    composer.save(str(output_path))
    return str(output_path)


def _merge_docx_word_com(docx_paths, output_path):
    try:
        import win32com.client  # type: ignore
    except Exception:
        return None

    word = None
    try:
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        word.ScreenUpdating = False

        final_doc = word.Documents.Add()
        selection = final_doc.Application.Selection
        for idx, file_path in enumerate(docx_paths):
            selection.InsertFile(str(file_path), "", False, False, False)
            if idx < len(docx_paths) - 1:
                selection.InsertBreak(Type=7)

        output_path = _safe_path(Path(output_path))
        output_path.parent.mkdir(parents=True, exist_ok=True)
        final_doc.SaveAs2(str(output_path), FileFormat=16)
        final_doc.Close(SaveChanges=False)
        return str(output_path)
    except Exception:
        return None
    finally:
        if word is not None:
            try:
                word.ScreenUpdating = True
            except Exception:
                pass
            try:
                word.Quit()
            except Exception:
                pass


def merge_docx_fast(docx_paths, output_path, prefer_com=False):
    docx_paths = [Path(path) for path in docx_paths if path]
    if not docx_paths:
        return None, "none"
    if len(docx_paths) == 1:
        return str(docx_paths[0]), "single"

    compose_error = None

    if prefer_com:
        merged = _merge_docx_word_com(docx_paths, output_path)
        if merged:
            return merged, "word_com"

    try:
        merged = merge_docx(docx_paths, output_path)
        if merged:
            return merged, "docxcompose"
    except Exception as exc:
        compose_error = exc

    # Runtime fallback when docxcompose package-data is missing in some builds.
    merged = _merge_docx_word_com(docx_paths, output_path)
    if merged:
        return merged, "word_com_fallback"

    if compose_error:
        raise compose_error
    raise RuntimeError("DOCX merge failed.")
