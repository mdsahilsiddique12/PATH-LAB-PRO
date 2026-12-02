(function installWebApiBridgeIfNeeded() {
  if (!window.__PLP_WEB_SERVER__ || (window.pywebview && window.pywebview.api)) return;
  const WEB_TOKEN_KEY = "plp_web_session_token";
  const getToken = () => {
    try { return sessionStorage.getItem(WEB_TOKEN_KEY) || ""; } catch (_) { return ""; }
  };
  const setToken = (tok) => {
    try {
      if (tok) sessionStorage.setItem(WEB_TOKEN_KEY, tok);
      else sessionStorage.removeItem(WEB_TOKEN_KEY);
    } catch (_) {}
  };
  const triggerBrowserUrl = (url, filename, isPrint) => {
    if (!url) return;
    if (isPrint) {
      const win = window.open(url, "_blank", "noopener");
      if (win) {
        try {
          win.addEventListener("load", () => { try { win.print(); } catch (_) {} });
        } catch (_) {}
      } else {
        window.location.href = url;
      }
      return;
    }
    const a = document.createElement("a");
    a.href = url;
    if (filename) a.download = filename;
    a.target = "_blank";
    a.rel = "noopener";
    document.body.appendChild(a);
    a.click();
    a.remove();
  };

  window.pywebview = {
    api: new Proxy(
      {},
      {
        get(_target, methodName) {
          if (typeof methodName !== "string") return undefined;
          return async (...args) => {
            const headers = { "Content-Type": "application/json" };
            const tok = getToken();
            if (tok) headers["X-PLP-Token"] = tok;
            const res = await fetch(`/api/rpc/${encodeURIComponent(methodName)}`, {
              method: "POST",
              headers,
              credentials: "same-origin",
              body: JSON.stringify({ args }),
            });
            const data = await res.json().catch(() => ({
              ok: false,
              message: `Server error (${res.status})`,
            }));
            if (methodName === "login" && data && data.ok && data.token) {
              setToken(data.token);
            } else if (methodName === "logout") {
              setToken("");
            }
            if (data && data.ok && data.web_mode) {
              if (data.print_url) {
                triggerBrowserUrl(data.print_url, data.filename || "", true);
              } else if (data.download_url) {
                triggerBrowserUrl(data.download_url, data.filename || "", false);
              }
            }
            return data;
          };
        },
      }
    ),
  };
})();

let tabs = [];
let panels = [];
let pageTitle = null;
let testCards = null;
let fields = null;
let customList = null;
let genLog = null;
let testCommentList = null;
const navByKey = {};
let defsLoaded = false;
const THEME_FALLBACK = "aurora_luxe";
const ALLOWED_THEMES = new Set([
  "aurora_luxe",
  "pastel_classic",
  "clinical_blue",
  "emerald_professional",
  "dark_slate",
  "golden_royale",
]);

let testDefs = {};
let currentUser = null;
let currentLicense = null;
let authToken = null;
let monthlyChart = null;
let dailyChart = null;
let revTrendChart = null;
let revPaymentChart = null;
let sparkCharts = {};
let analyticsRevenueChart = null;
let analyticsTestChart = null;
let analyticsPaymentChart = null;
let analyticsTechChart = null;
let analyticsPatientChart = null;
let analyticsForecastChart = null;
let recentPage = 1;
let recentTotalPages = 1;
let recentPageSize = 10;
let driveActivityPage = 1;
let driveActivityTotalPages = 1;
let driveStatusLoading = false;
const recentDriveLinks = new Map();
const recentDriveUploadsInProgress = new Set();
let driveLatestLink = "";
let whatsappStatusCache = null;
let waFormDirty = false;
let revTestPage = 1;
let revTestTotalPages = 1;
let revRangeState = { range_key: "30d", start_date: "", end_date: "" };
let revSortState = { search: "", sort: "revenue_desc" };
let tmProfiles = [];
let tmCurrentProfile = "";
let wizardStep = 1;
let wizardActive = false;
let testMasterRows = [];
let testMasterRateMap = {};
let customExtractedFields = [];
let testPacks = [];
let packById = new Map();
let activePackId = null;
let packSearchValue = "";
let packAdminSearchValue = "";
let licenseCooldownUntil = 0;
let licenseCooldownTimer = null;
let lastGenerateOk = false;
const fallbackDefs = {
  "LFT": ["TO_BI","DI_BI","IN_BI","SGOT","SGPT","AL_PHOS","TO_PR","ALBU"],
  "KFT": ["SE_UR","SE_CR","SE_UA","PHOS","SE_SO","SE_PO","SE_CA"],
  "KFT+CL": ["SE_UR","SE_CR","SE_UA","PHOS","SE_SO","SE_PO","SE_CL","SE_CA"],
  "ELECTROLYTE": ["SODI","POTA","CHLO"],
  "CRP": ["CRP","CRP_N_P"],
  "RBS": ["RBS"],
  "HB": ["HB","HB%"],
  "BG": ["BG","RH_TYPING"],
  "BT/CT": ["BT","CT"],
  "PT/INR": ["PT","INR"],
  "TSH": ["FT3","FT4","TSH"],
  "FAST": ["FAST"],
  "PP": ["PP"],
  "F+PP": ["FAST","PP"],
  "CREATININE": ["SE_CR"],
  "ROUTINE": ["U_COLOR","U_APPEARANCE","U_SP_GR","U_PH","U_SUGAR","U_PROTEIN","U_KETONES","U_BLOOD","U_BILIRUBIN","U_URO","U_PUS","U_RBC","U_EPI","U_CASTS","U_CRYSTALS","U_BACT","U_YEAST"],
  "HbA1c": ["HBA1C"],
  "Dengue Panel": ["DENGUE_NS1","DENGUE_IGM","DENGUE_IGG"],
  "Malaria Test": ["MP_PERIPHERAL_SMEAR","MALARIA_ANTIGEN_PF_PV"],
  "Widal Test": ["S_TYPHI_O","S_TYPHI_H"],
  "RA Factor": ["RH_FA"],
  "Troponin I": ["TROPONIN_I"],
  "Thyroid Profile": ["TSH_PROFILE","T3_PROFILE","T4_PROFILE"],
  "Vitamin D3": ["VITAMIN_D_25_OH"],
  "Vitamin B12": ["VITAMIN_B12"],
  "Uric Acid": ["URIC_ACID"],
  "Iron Profile": ["SERUM_IRON","TIBC","FERRITIN"],
  "APTT": ["APTT"],
  "Procalcitonin": ["PROCALCITONIN"],
  "LIPID PROFILE": ["CHL","TRI","HDL","VLDL","LDL","CHL_HDL","LDL_HDL"],
  "BG+HB+RBS": ["BG","RH_TYPING","HB","HB%","RBS"],
  "CALCIUM": ["SEPH","SEAPH","SERCAL"],
  "UA": ["UA_A","LAB_REF"],
  "VRL": ["HIV","HBS","ANTIHCV"],
  "VRL+RBS": ["HIV","HBS","ANTIHCV","RBS"],
  "VRL+HBS": ["HIV","HBS","ANTIHCV","HB","HB%"],
  "VRL+RBS+HBS": ["HIV","HBS","ANTIHCV","RBS","HB","HB%"],
  "ESR": ["ESR"],
  "CRP+ESR": ["CRP","CRP_N_P","ESR"],
  "CBC": ["RBC","TLC","Platelet","Haemoglobin","HCT","MCV","MCH","MCHC","NEUTROPHIL","LYMPHOCYTE","EOSINOPHIL","MONOCYTE","BASOPHIL","%"],
  "CBC+CRP+ESR": ["RBC","TLC","Platelet","Haemoglobin","HCT","MCV","MCH","MCHC","NEUTROPHIL","LYMPHOCYTE","EOSINOPHIL","MONOCYTE","BASOPHIL","%","CRP","CRP_N_P","ESR"]
};

const labelMap = {
  "TO_BI": "TOTAL BILIRUBIN",
  "DI_BI": "DIRECT BILIRUBIN",
  "IN_BI": "INDIRECT BILIRUBIN",
  "SGOT": "AST (SGOT)",
  "SGPT": "ALT (SGPT)",
  "AL_PHOS": "ALKALINE PHOSPHATE",
  "TO_PR": "TOTAL PROTEIN",
  "ALBU": "ALBUMIN",
  "SE_UR": "SERUM UREA",
  "SE_CR": "SERUM CREATININE",
  "SE_UA": "SERUM URIC ACID",
  "PHOS": "PHOSPHATE (INORGANIC)",
  "SE_SO": "SERUM SODIUM",
  "SE_PO": "SERUM POTASSIUM",
  "SE_CL": "SERUM CHLORIDE",
  "SE_CA": "SERUM CALCIUM",
  "SODI": "SERUM SODIUM",
  "POTA": "SERUM POTASSIUM",
  "CHLO": "SERUM CHLORIDE",
  "CRP": "C-REACTIVE PROTEIN",
  "CRP_N_P": "CRP RESULT",
  "RBS": "RANDOM BLOOD SUGAR",
  "HB": "HAEMOGLOBIN",
  "HB%": "HAEMOGLOBIN %",
  "BG": "BLOOD GROUP",
  "RH_TYPING": "RH TYPING",
  "BT": "BLEEDING TIME",
  "CT": "CLOTTING TIME",
  "PT": "PT",
  "INR": "INR",
  "FT3": "FT3",
  "FT4": "FT4",
  "TSH": "TSH",
  "HBA1C": "HbA1c",
  "DENGUE_NS1": "NS1 ANTIGEN",
  "DENGUE_IGM": "DENGUE IgM",
  "DENGUE_IGG": "DENGUE IgG",
  "MP_PERIPHERAL_SMEAR": "MP (PERIPHERAL SMEAR)",
  "MALARIA_ANTIGEN_PF_PV": "MALARIA ANTIGEN (PF/PV)",
  "S_TYPHI_O": "S. TYPHI O",
  "S_TYPHI_H": "S. TYPHI H",
  "RH_FA": "RHEUMATOID FACTOR (RA)",
  "TROPONIN_I": "TROPONIN I",
  "TSH_PROFILE": "TSH",
  "T3_PROFILE": "T3",
  "T4_PROFILE": "T4",
  "VITAMIN_D_25_OH": "VITAMIN D (25-OH)",
  "VITAMIN_B12": "VITAMIN B12",
  "URIC_ACID": "URIC ACID",
  "SERUM_IRON": "SERUM IRON",
  "TIBC": "TIBC",
  "FERRITIN": "FERRITIN",
  "APTT": "APTT",
  "PROCALCITONIN": "PROCALCITONIN",
  "U_COLOR": "COLOUR",
  "U_APPEARANCE": "APPEARANCE",
  "U_SP_GR": "SPECIFIC GRAVITY",
  "U_PH": "pH",
  "U_SUGAR": "SUGAR",
  "U_PROTEIN": "PROTEIN",
  "U_KETONES": "KETONES",
  "U_BLOOD": "BLOOD",
  "U_BILIRUBIN": "BILIRUBIN",
  "U_URO": "UROBILINOGEN",
  "U_PUS": "PUS CELLS",
  "U_RBC": "RBC",
  "U_EPI": "EPITHELIAL CELLS",
  "U_CASTS": "CASTS",
  "U_CRYSTALS": "CRYSTALS",
  "U_BACT": "BACTERIA",
  "U_YEAST": "YEAST CELLS",
  "FAST": "FASTING",
  "PP": "POST PRANDIAL",
  "CHL": "TOTAL CHOLESTEROL",
  "TRI": "TRIGLYCERIDES",
  "HDL": "HDL",
  "VLDL": "VLDL",
  "LDL": "LDL",
  "CHL_HDL": "CHOLESTEROL/HDL RATIO",
  "LDL_HDL": "LDL/HDL RATIO",
  "SEPH": "SERUM PHOSPHORUS",
  "SEAPH": "SERUM ALK. PHOSPHATE",
  "SERCAL": "SERUM CALCIUM",
  "UA_A": "URIC ACID",
  "LAB_REF": "LAB REFERENCE",
  "HIV": "HIV",
  "HBS": "HBsAg",
  "ANTIHCV": "ANTI HCV",
  "ESR": "ESR",
  "RBC": "RBC COUNT",
  "TLC": "TLC COUNT",
  "Platelet": "PLATELET COUNT",
  "Haemoglobin": "HAEMOGLOBIN",
  "HCT": "HCT (PCV)",
  "MCV": "MCV",
  "MCH": "MCH",
  "MCHC": "MCHC",
  "NEUTROPHIL": "NEUTROPHIL",
  "LYMPHOCYTE": "LYMPHOCYTE",
  "EOSINOPHIL": "EOSINOPHIL",
  "MONOCYTE": "MONOCYTE",
  "BASOPHIL": "BASOPHIL",
  "%": "HB % (100%=14)"
};

const selectOptions = {
  "BG": ["A", "B", "AB", "O"],
  "RH_TYPING": ["Positive", "Negative"],
  "CRP_N_P": ["Negative", "Positive"],
  "HIV": ["Negative", "Positive"],
  "HBS": ["Negative", "Positive"],
  "ANTIHCV": ["Negative", "Positive"],
  "DENGUE_NS1": ["Negative", "Positive"],
  "DENGUE_IGM": ["Negative", "Positive"],
  "DENGUE_IGG": ["Negative", "Positive"],
  "MP_PERIPHERAL_SMEAR": ["Negative", "Positive"],
  "MALARIA_ANTIGEN_PF_PV": ["Negative", "Positive"],
  "S_TYPHI_O": ["Negative", "1:20", "1:40", "1:80", "1:160", "1:320"],
  "S_TYPHI_H": ["Negative", "1:20", "1:40", "1:80", "1:160", "1:320"],
  "U_COLOR": ["Pale Yellow", "Yellow", "Dark Yellow", "Amber", "Red"],
  "U_APPEARANCE": ["Clear", "Slightly Turbid", "Turbid", "Hazy"],
  "U_SUGAR": ["Negative", "Trace", "+", "++", "+++", "++++"],
  "U_PROTEIN": ["Negative", "Trace", "+", "++", "+++", "++++"],
  "U_KETONES": ["Negative", "Trace", "+", "++", "+++", "++++"],
  "U_BLOOD": ["Negative", "Trace", "+", "++", "+++", "++++"],
  "U_BILIRUBIN": ["Negative", "Trace", "+", "++", "+++", "++++"],
  "U_URO": ["Normal", "Increased", "Decreased", "Absent"],
  "U_CASTS": ["Nil", "Few", "Moderate", "Many"],
  "U_CRYSTALS": ["Nil", "Few", "Moderate", "Many"],
  "U_BACT": ["Nil", "Few", "Moderate", "Many"],
  "U_YEAST": ["Nil", "Few", "Moderate", "Many"]
};

const DEFAULT_LICENSE_FEATURES = {
  multi_user_enabled: false,
  drive_enabled: false,
  auto_sync_enabled: false,
  preview_enabled: false,
  whatsapp_enabled: false,
  email_enabled: false,
  advanced_analytics: false,
  export_enabled: false,
};

const PLAN_FEATURE_DEFAULTS = {
  basic: { ...DEFAULT_LICENSE_FEATURES },
  professional: {
    ...DEFAULT_LICENSE_FEATURES,
    multi_user_enabled: true,
    drive_enabled: true,
    auto_sync_enabled: true,
    preview_enabled: true,
    whatsapp_enabled: true,
    email_enabled: true,
    advanced_analytics: true,
    export_enabled: true,
  },
  enterprise: {
    ...DEFAULT_LICENSE_FEATURES,
    multi_user_enabled: true,
    drive_enabled: true,
    auto_sync_enabled: true,
    preview_enabled: true,
    whatsapp_enabled: true,
    email_enabled: true,
    advanced_analytics: true,
    export_enabled: true,
  },
};

function normalizeLicense(raw) {
  const lic = (raw && typeof raw === "object") ? raw : {};
  const rawPlan = String(lic.plan || "basic").toLowerCase();
  const plan = (rawPlan === "premium" || rawPlan === "pro") ? "professional" : rawPlan;
  const base = PLAN_FEATURE_DEFAULTS[plan] || PLAN_FEATURE_DEFAULTS.basic;
  const features = { ...base, ...(lic.features || {}) };
  return {
    ok: Boolean(lic.ok),
    plan,
    plan_name: lic.plan_name || (plan.charAt(0).toUpperCase() + plan.slice(1)),
    message: lic.message || "",
    expires_on: lic.expires_on || "-",
    days_left: (typeof lic.days_left === "number") ? lic.days_left : "-",
    features,
  };
}

function setHiddenByAccess(el, hide) {
  if (!el) return;
  el.classList.toggle("hidden-by-role", Boolean(hide));
}

function setTabHidden(tabKey, hide) {
  const nav = document.querySelector(`[data-tab="${tabKey}"]`);
  const panel = document.querySelector(`[data-tabpanel="${tabKey}"]`);
  setHiddenByAccess(nav, hide);
  setHiddenByAccess(panel, hide);
}

function applyLicenseUi() {
  const lic = normalizeLicense(currentLicense);
  const planName = document.getElementById("set-plan-name");
  const planExpiry = document.getElementById("set-plan-expiry");
  const planDays = document.getElementById("set-plan-days");
  if (planName) planName.textContent = lic.plan_name || "-";
  if (planExpiry) planExpiry.textContent = lic.expires_on || "-";
  if (planDays) planDays.textContent = String(lic.days_left ?? "-");

  const loginLicenseStatus = document.getElementById("license-status");
  const settingsLicenseStatus = document.getElementById("set-license-status");
  const msg = lic.ok
    ? `License active: ${lic.plan_name}`
    : (lic.message || "License not active.");
  if (loginLicenseStatus) loginLicenseStatus.textContent = msg;
  if (settingsLicenseStatus) settingsLicenseStatus.textContent = msg;
  updateLicenseCooldownUi();
}

function _parseRateLimitMeta(rawMsg) {
  const text = String(rawMsg || "").trim();
  if (!text) return { message: "Request failed.", retryAfter: 0 };
  try {
    const obj = JSON.parse(text);
    if (obj && typeof obj === "object") {
      const retry = Number(obj.retryAfter || 0);
      return {
        message: String(obj.message || obj.error || text),
        retryAfter: Number.isFinite(retry) ? Math.max(0, Math.floor(retry)) : 0,
      };
    }
  } catch (_) {}
  return { message: text, retryAfter: 0 };
}

function _formatCooldown(seconds) {
  const s = Math.max(0, Math.floor(Number(seconds || 0)));
  const mins = Math.floor(s / 60);
  const rem = s % 60;
  if (mins <= 0) return `${rem}s`;
  return `${mins}m ${rem}s`;
}

function setLicenseCooldown(seconds) {
  const secs = Math.max(0, Math.floor(Number(seconds || 0)));
  if (secs <= 0) {
    licenseCooldownUntil = 0;
    if (licenseCooldownTimer) {
      clearInterval(licenseCooldownTimer);
      licenseCooldownTimer = null;
    }
    updateLicenseCooldownUi();
    return;
  }
  licenseCooldownUntil = Date.now() + (secs * 1000);
  if (licenseCooldownTimer) clearInterval(licenseCooldownTimer);
  licenseCooldownTimer = setInterval(() => {
    if (Date.now() >= licenseCooldownUntil) {
      setLicenseCooldown(0);
      return;
    }
    updateLicenseCooldownUi();
  }, 1000);
  updateLicenseCooldownUi();
}

function updateLicenseCooldownUi() {
  const now = Date.now();
  const leftSec = Math.max(0, Math.ceil((licenseCooldownUntil - now) / 1000));
  const blocked = leftSec > 0;
  const btnLogin = document.getElementById("btn-activate-license");
  const btnSettings = document.getElementById("btn-set-activate-license");
  const keyLogin = document.getElementById("login-license-key");
  const keySettings = document.getElementById("set-license-key");
  if (btnLogin) btnLogin.disabled = blocked;
  if (btnSettings) btnSettings.disabled = blocked;
  if (keyLogin) keyLogin.disabled = blocked;
  if (keySettings) keySettings.disabled = blocked;
  if (blocked) {
    const msg = `Rate limited. Retry in ${_formatCooldown(leftSec)}.`;
    const s1 = document.getElementById("license-status");
    const s2 = document.getElementById("set-license-status");
    if (s1) s1.textContent = msg;
    if (s2) s2.textContent = msg;
  }
}

function applyPlanUi() {
  const lic = normalizeLicense(currentLicense);
  const features = lic.features || DEFAULT_LICENSE_FEATURES;
  const role = (currentUser && currentUser.role) ? currentUser.role : "viewer";

  const noMultiUser = !features.multi_user_enabled;
  const noDrive = !features.drive_enabled;
  const noPreview = !features.preview_enabled;
  const noWhatsApp = !features.whatsapp_enabled;
  const noEmail = !features.email_enabled;
  const noAdvanced = !features.advanced_analytics;
  const noExport = !features.export_enabled;

  setTabHidden("users", noMultiUser || role !== "admin");
  setTabHidden("drive", noDrive || role === "viewer");
  setTabHidden("whatsapp", (noWhatsApp && noEmail) || role === "viewer");
  setTabHidden("analytics", noAdvanced || role !== "admin");

  document.querySelectorAll(".plan-multiuser").forEach((el) => setHiddenByAccess(el, noMultiUser));
  document.querySelectorAll(".plan-advanced").forEach((el) => setHiddenByAccess(el, noAdvanced));
  document.querySelectorAll('[data-revtab="tech"], [data-revpanel="tech"]').forEach((el) => {
    setHiddenByAccess(el, noMultiUser || role === "viewer");
  });
  document.querySelectorAll('[data-revtab="export"], [data-revpanel="export"]').forEach((el) => {
    setHiddenByAccess(el, noExport || role !== "admin");
  });

  const previewPanel = document.getElementById("report-preview-panel");
  if (previewPanel && noPreview) {
    previewPanel.hidden = true;
  }
  const btnOpenReport = document.getElementById("btn-open-report");
  if (btnOpenReport) {
    btnOpenReport.textContent = noPreview ? "Open Report (Word)" : "Open Report (Word/Preview)";
  }
}

function parseRefRange(refText) {
  const text = String(refText || "").trim();
  if (!text) return null;
  const nums = text.match(/[-+]?\d*\.?\d+/g) || [];
  if (text.includes("<") && nums.length) return { type: "lt", value: Number(nums[0]) };
  if (text.includes(">") && nums.length) return { type: "gt", value: Number(nums[0]) };
  if (nums.length >= 2) return { type: "range", min: Number(nums[0]), max: Number(nums[1]) };
  return null;
}

function isAbnormalValue(value, refText) {
  const v = Number(String(value || "").trim());
  if (Number.isNaN(v)) return false;
  const ref = parseRefRange(refText);
  if (!ref) return false;
  if (ref.type === "lt") return v >= ref.value;
  if (ref.type === "gt") return v <= ref.value;
  return !(v >= ref.min && v <= ref.max);
}
const tests = [
  { key: "LFT", name: "Liver Function", count: "7 tests" },
  { key: "KFT", name: "Kidney Function", count: "6 tests" },
  { key: "CBC", name: "CBC", count: "14 Tests" },
  { key: "BG", name: "Blood Group", count: "1 Test" },
  { key: "ELECTROLYTE", name: "Electrolytes", count: "3 Tests" },
  { key: "TSH", name: "Thyroid (TSH)", count: "2 Tests" },
  { key: "LIPID PROFILE", name: "Lipid Profile", count: "8 Tests" },
  { key: "RBS", name: "Glucose (RBS)", count: "1 Test" },
  { key: "UA", name: "Uric Acid", count: "1 Test" },
  { key: "CALCIUM", name: "Calcium", count: "3 Tests" },
  { key: "HB", name: "Hemoglobin (HB)", count: "1 Test" },
  { key: "CRP", name: "CRP", count: "1 Test" },
  { key: "ESR", name: "ESR", count: "1 Test" },
  { key: "PT/INR", name: "PT/INR", count: "2 Tests" },
  { key: "BT/CT", name: "BT/CT", count: "2 Tests" },
  { key: "BG+HB+RBS", name: "BG+HB+RBS", count: "3 Tests" },
  { key: "CBC+CRP+ESR", name: "CBC+CRP+ESR", count: "3 Tests" },
  { key: "CRP+ESR", name: "CRP+ESR", count: "2 Tests" },
  { key: "KFT+CL", name: "KFT+CL", count: "8 Tests" },
  { key: "VRL", name: "VRL", count: "3 Tests" },
  { key: "VRL+HBS", name: "VRL+HBS", count: "4 Tests" },
  { key: "VRL+RBS", name: "VRL+RBS", count: "4 Tests" },
  { key: "VRL+RBS+HBS", name: "VRL+RBS+HBS", count: "5 Tests" },
  { key: "FAST", name: "FAST", count: "1 Test" },
  { key: "PP", name: "PP", count: "1 Test" },
  { key: "F+PP", name: "F+PP", count: "2 Tests" },
  { key: "CREATININE", name: "Creatinine", count: "1 Test" },
  { key: "ROUTINE", name: "Urine Routine", count: "17 Tests" },
  { key: "HbA1c", name: "HbA1c", count: "1 Test" },
  { key: "Dengue Panel", name: "Dengue Panel", count: "3 Tests" },
  { key: "Malaria Test", name: "Malaria Test", count: "2 Tests" },
  { key: "Widal Test", name: "Widal Test", count: "2 Tests" },
  { key: "Troponin I", name: "Troponin I", count: "1 Test" },
  { key: "Thyroid Profile", name: "Thyroid Profile", count: "3 Tests" },
  { key: "Vitamin D3", name: "Vitamin D3", count: "1 Test" },
  { key: "Vitamin B12", name: "Vitamin B12", count: "1 Test" },
  { key: "Uric Acid", name: "Uric Acid", count: "1 Test" },
  { key: "Iron Profile", name: "Iron Profile", count: "3 Tests" },
  { key: "APTT", name: "APTT", count: "1 Test" },
  { key: "Procalcitonin", name: "Procalcitonin", count: "1 Test" },
];

const TEST_SEARCH_SYNONYMS = {
  LFT: ["liver function", "liver function test", "liver function tests", "liver panel", "liver profile"],
  KFT: ["kidney function", "kidney function test", "kidney function tests", "renal function", "kidney profile"],
  CBC: ["complete blood count", "complete blood count test", "full blood count", "blood count", "cbp"],
  RBS: ["random blood sugar", "random glucose", "blood sugar random"],
  TSH: ["thyroid", "thyroid test"],
  "LIPID PROFILE": ["lipid", "cholesterol", "lipid panel", "cholesterol test", "lipid profile test"],
  ELECTROLYTE: ["electrolyte", "electrolytes", "na k cl", "sodium potassium chloride"],
  HB: ["hemoglobin", "haemoglobin", "hb percent", "hb%"],
  CRP: ["c reactive protein", "c-reactive protein"],
  ESR: ["erythrocyte sedimentation rate"],
  "PT/INR": ["prothrombin time", "inr", "pt inr"],
  "BT/CT": ["bleeding time", "clotting time"],
  UA: ["uric acid"],
  BG: ["blood group", "blood type"],
  CALCIUM: ["calcium test", "serum calcium"],
  FAST: ["fasting", "fasting blood sugar", "fbs"],
  PP: ["post prandial", "postprandial", "ppbs", "post meal"],
  "F+PP": ["fasting and pp", "fbs pp", "fasting + pp"],
  CREATININE: ["creatinine", "serum creatinine", "kidney creatinine"],
  ROUTINE: ["urine routine", "urine r/m", "urine examination", "urinalysis"],
  VRL: ["vdrl", "vrl"],
  "HbA1c": ["hba1c", "glycated hemoglobin", "glycosylated hemoglobin", "a1c"],
  "Dengue Panel": ["dengue", "ns1", "dengue igm", "dengue igg"],
  "Malaria Test": ["malaria", "mp", "peripheral smear", "pf", "pv"],
  "Widal Test": ["widal", "typhoid", "s typhi o", "s typhi h"],
  "Troponin I": ["troponin", "troponin i", "cardiac marker"],
  "Thyroid Profile": ["thyroid profile", "t3", "t4", "tsh profile"],
  "Vitamin D3": ["vitamin d", "vit d", "25 oh", "25-oh"],
  "Vitamin B12": ["vitamin b12", "vit b12", "b12"],
  "Uric Acid": ["uric acid", "urate"],
  "Iron Profile": ["iron profile", "serum iron", "tibc", "ferritin"],
  APTT: ["aptt", "coagulation", "activated partial thromboplastin time"],
  Procalcitonin: ["procalcitonin", "pct", "infection marker"],
};

const selected = new Set();
const selectedCounts = new Map();
const manualSelected = new Set();
const selectedPacks = new Set();
let toastTimer = null;
let generateState = "red"; // red | orange | green
let previewZoom = 0.9;
let previewPending = false;
let previewBlobUrl = null;
let previewLoadTimer = null;
let previewMode = "docx";
let previewRetryTimer = null;
let previewStatusPollTimer = null;
const PREVIEW_MIN_ZOOM = 0.6;
const PREVIEW_MAX_ZOOM = 1.4;
const PREVIEW_A4_WIDTH = 794;

function normalizeTheme(themeKey) {
  const value = String(themeKey || "").trim();
  return ALLOWED_THEMES.has(value) ? value : THEME_FALLBACK;
}

function getStoredTheme() {
  try {
    return normalizeTheme(localStorage.getItem("upl_theme"));
  } catch (_) {
    return THEME_FALLBACK;
  }
}

function storeTheme(theme) {
  try {
    localStorage.setItem("upl_theme", normalizeTheme(theme));
  } catch (_) {}
}

function getStoredLoginUser() {
  try {
    return String(localStorage.getItem("upl_login_user") || "");
  } catch (_) {
    return "";
  }
}

function storeLoginUser(value) {
  try {
    localStorage.setItem("upl_login_user", String(value || ""));
  } catch (_) {}
}

// Search functionality
function normalizeSearchText(text) {
  return String(text || "").toLowerCase().trim();
}

function normalizeSearchCompact(text) {
  return normalizeSearchText(text).replace(/[^a-z0-9]/g, "");
}

function getAliasesMap() {
  if (typeof ALIASES !== "undefined" && ALIASES) return ALIASES;
  if (typeof window !== "undefined" && window.ALIASES) return window.ALIASES;
  return {};
}

function levenshteinDistance(a, b, maxDistance = 2) {
  if (a === b) return 0;
  const aLen = a.length;
  const bLen = b.length;
  if (!aLen) return bLen;
  if (!bLen) return aLen;
  if (Math.abs(aLen - bLen) > maxDistance) return maxDistance + 1;

  const v0 = new Array(bLen + 1).fill(0);
  const v1 = new Array(bLen + 1).fill(0);
  for (let i = 0; i <= bLen; i += 1) v0[i] = i;

  for (let i = 0; i < aLen; i += 1) {
    v1[0] = i + 1;
    let rowMin = v1[0];
    for (let j = 0; j < bLen; j += 1) {
      const cost = a[i] === b[j] ? 0 : 1;
      const val = Math.min(v1[j] + 1, v0[j + 1] + 1, v0[j] + cost);
      v1[j + 1] = val;
      if (val < rowMin) rowMin = val;
    }
    if (rowMin > maxDistance) return maxDistance + 1;
    for (let j = 0; j <= bLen; j += 1) v0[j] = v1[j];
  }
  return v0[bLen];
}

function isFuzzyMatch(compactTerm, compactSearch) {
  if (!compactSearch || compactSearch.length < 4) return false;
  const maxDistance = compactSearch.length <= 6 ? 1 : 2;
  return levenshteinDistance(compactTerm, compactSearch, maxDistance) <= maxDistance;
}

function getTestSearchTerms(testKey) {
  const found = tests.find(t => t.key === testKey);
  if (!found) return [testKey.toLowerCase()];

  const terms = new Set();
  const baseName = found.name.toLowerCase();
  terms.add(baseName);
  terms.add(testKey.toLowerCase());
  terms.add(baseName.replace(/\s+/g, ""));
  terms.add(testKey.toLowerCase().replace(/\+/g, " "));
  baseName.split(" ").filter(Boolean).forEach((t) => terms.add(t));

  const synonyms = TEST_SEARCH_SYNONYMS[testKey] || [];
  synonyms.forEach((t) => terms.add(String(t || "").toLowerCase()));

  if (String(testKey).includes("+")) {
    String(testKey)
      .split("+")
      .map((t) => t.trim())
      .filter(Boolean)
      .forEach((part) => {
        const partSynonyms = TEST_SEARCH_SYNONYMS[part] || [];
        partSynonyms.forEach((t) => terms.add(String(t || "").toLowerCase()));
      });
  }

  // Add aliases from ALIASES if available
  const aliases = Object.entries(getAliasesMap()).filter(([key, value]) => value === testKey);
  aliases.forEach(([alias]) => {
    terms.add(alias.toLowerCase());
    terms.add(alias.toLowerCase().replace(/_/g, " "));
  });

  const def = testDefs[testKey] || {};
  const dynamicAliases = Array.isArray(def.aliases) ? def.aliases : [];
  dynamicAliases.forEach((a) => terms.add(String(a || "").toLowerCase()));
  const rows = Array.isArray(def.rows) ? def.rows : [];
  rows.forEach((r) => {
    if (r && r.key) terms.add(String(r.key).toLowerCase());
    if (r && r.label) terms.add(String(r.label).toLowerCase());
  });
  if (def.category) terms.add(String(def.category).toLowerCase());
  if (def.sample_type) terms.add(String(def.sample_type).toLowerCase());

  return Array.from(terms);
}

function filterTests(searchText) {
  if (!searchText) return tests;
  
  const normalizedSearch = normalizeSearchText(searchText);
  const compactSearch = normalizeSearchCompact(searchText);
  return tests.filter(test => {
    const terms = getTestSearchTerms(test.key);
    return terms.some(term => {
      const compactTerm = normalizeSearchCompact(term);
      return term.includes(normalizedSearch) ||
        normalizedSearch.includes(term) ||
        compactTerm.includes(compactSearch) ||
        compactSearch.includes(compactTerm) ||
        isFuzzyMatch(compactTerm, compactSearch);
    });
  });
}

function escapeRegExp(value) {
  return String(value || "").replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function addSelectedKey(key) {
  const k = String(key || "").trim();
  if (!k) return;
  const cur = selectedCounts.get(k) || 0;
  selectedCounts.set(k, cur + 1);
  selected.add(k);
}

function removeSelectedKey(key) {
  const k = String(key || "").trim();
  if (!k) return;
  const cur = selectedCounts.get(k) || 0;
  if (cur <= 1) {
    selectedCounts.delete(k);
    selected.delete(k);
  } else {
    selectedCounts.set(k, cur - 1);
  }
}

function selectManualTest(key) {
  if (manualSelected.has(key)) return;
  manualSelected.add(key);
  addSelectedKey(key);
}

function deselectManualTest(key) {
  if (!manualSelected.has(key)) return;
  manualSelected.delete(key);
  removeSelectedKey(key);
}

function selectPack(pack) {
  if (!pack || !pack.id || selectedPacks.has(pack.id)) return;
  selectedPacks.add(pack.id);
  (pack.tests || []).forEach((t) => addSelectedKey(t));
}

function deselectPack(pack) {
  if (!pack || !pack.id || !selectedPacks.has(pack.id)) return;
  selectedPacks.delete(pack.id);
  (pack.tests || []).forEach((t) => removeSelectedKey(t));
}

function refreshSelectionUi() {
  renderPackCards();
  renderCards(document.getElementById("test-search")?.value || "");
  renderFields();
  renderGenerateComments();
  updateGenerateAmount();
  updateStatuses();
  renderSelectedSummary();
}

function removeTestEverywhere(key) {
  if (manualSelected.has(key)) {
    deselectManualTest(key);
  }
  const packsToRemove = Array.from(selectedPacks)
    .map((id) => packById.get(id))
    .filter((p) => p && (p.tests || []).includes(key));
  packsToRemove.forEach((p) => deselectPack(p));
  refreshSelectionUi();
}

function clearAllSelected() {
  selected.clear();
  selectedCounts.clear();
  manualSelected.clear();
  selectedPacks.clear();
  refreshSelectionUi();
}

function showToast(message) {
  const toast = document.getElementById("toast");
  if (!toast) return;
  toast.textContent = message;
  toast.hidden = false;
  toast.classList.add("show");
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    toast.classList.remove("show");
    setTimeout(() => {
      toast.hidden = true;
    }, 200);
  }, 2200);
}

function renderCards(searchText = "") {
  if (!testCards) return;
  testCards.innerHTML = "";
  const filteredTests = filterTests(searchText);
  
  filteredTests.forEach((t) => {
    const card = document.createElement("div");
    card.className = "card";
    if (selected.has(t.key)) card.classList.add("active");
    
    // Add search highlight
    const showKey = t.key && t.key.length <= 6 && !t.name.toLowerCase().includes(t.key.toLowerCase());
    const baseName = showKey ? `${t.name} (${t.key})` : t.name;
    let displayName = baseName;
    if (searchText) {
      const safe = escapeRegExp(searchText);
      const regex = new RegExp(`(${safe})`, "gi");
      displayName = baseName.replace(regex, "<mark>$1</mark>");
    }
    
    card.innerHTML = `<div class="title">${displayName}</div><div class="subtitle">${t.count}</div>`;
    card.onclick = () => {
      if (manualSelected.has(t.key)) {
        deselectManualTest(t.key);
      } else {
        selectManualTest(t.key);
      }
      refreshSelectionUi();
    };
    testCards.appendChild(card);
  });
  
  // Show no results message
  if (filteredTests.length === 0 && searchText) {
    const noResults = document.createElement("div");
    noResults.className = "muted";
    noResults.style.padding = "20px";
    noResults.style.textAlign = "center";
    noResults.innerHTML = `No tests found for "${searchText}". Try searching for: LFT, Liver, CBC, Complete Blood Count, etc.`;
    testCards.appendChild(noResults);
  }
}

function applyTheme(themeKey) {
  const theme = normalizeTheme(themeKey);
  document.body.dataset.theme = theme;
}

const COMBO_PART_RATE_ALIASES = {
  HBS: "HB",
  F: "FAST",
};

function resolveTestPartRate(part) {
  const k = String(part || "").trim();
  if (!k) return 0;
  if (Object.prototype.hasOwnProperty.call(testMasterRateMap, k)) {
    return Number(testMasterRateMap[k] || 0);
  }
  const alias = COMBO_PART_RATE_ALIASES[k.toUpperCase()];
  if (alias && Object.prototype.hasOwnProperty.call(testMasterRateMap, alias)) {
    return Number(testMasterRateMap[alias] || 0);
  }
  return 0;
}

function computeAmountForKeys(keys) {
  let total = 0;
  (keys || []).forEach((t) => {
    const key = String(t || "").trim();
    if (!key) return;
    if (key.includes("+")) {
      key.split("+").map((x) => x.trim()).filter(Boolean).forEach((part) => {
        total += resolveTestPartRate(part);
      });
      return;
    }
    total += resolveTestPartRate(key);
  });
  return Number(total.toFixed(2));
}

function computeSelectedAmount() {
  return computeAmountForKeys(Array.from(selected));
}

function updateGenerateAmount() {
  const el = document.getElementById("gen-total-amount");
  if (!el) return;
  el.value = String(computeSelectedAmount());
}

function packMatchesSearch(pack, searchText) {
  if (!searchText) return true;
  const needle = normalizeSearchText(searchText);
  const name = normalizeSearchText(pack.name || "");
  const desc = normalizeSearchText(pack.description || "");
  return name.includes(needle) || desc.includes(needle);
}

function renderPackCards() {
  const wrap = document.getElementById("pack-cards");
  const empty = document.getElementById("pack-empty");
  if (!wrap) return;
  wrap.innerHTML = "";
  const filtered = (testPacks || []).filter((p) => packMatchesSearch(p, packSearchValue));
  if (!filtered.length) {
    if (empty) empty.hidden = false;
    return;
  }
  if (empty) empty.hidden = true;
  filtered.forEach((pack) => {
    const card = document.createElement("div");
    card.className = "pack-card";
    if (selectedPacks.has(pack.id)) card.classList.add("active");
    const priceLabel = pack.auto_price ? "Auto" : `₹${Number(pack.price || 0).toFixed(2)}`;
    const testCount = (pack.tests || []).length;
    card.innerHTML = `
      <div class="pack-title">${escapeHtml(pack.name || "Pack")}</div>
      <div class="pack-meta">${escapeHtml(pack.description || "")}</div>
      <div class="pack-foot">
        <span>${testCount} tests</span>
        <span>${priceLabel}</span>
      </div>
    `;
    card.onclick = () => {
      if (selectedPacks.has(pack.id)) {
        deselectPack(pack);
      } else {
        selectPack(pack);
      }
      refreshSelectionUi();
    };
    wrap.appendChild(card);
  });
}

function renderSelectedSummary() {
  const packsWrap = document.getElementById("selected-packs");
  const packsGroup = document.getElementById("selected-packs-group");
  const testsWrap = document.getElementById("selected-tests");
  const testsGroup = document.getElementById("selected-tests-group");
  if (!packsWrap || !testsWrap || !packsGroup || !testsGroup) return;
  packsWrap.innerHTML = "";
  testsWrap.innerHTML = "";

  const activeSubtab = getActiveTestsSubtab();
  const packItems = Array.from(selectedPacks)
    .map((id) => packById.get(id))
    .filter(Boolean);
  if (packItems.length) {
    packsGroup.hidden = false;
    packItems.forEach((pack) => {
      const chip = document.createElement("div");
      chip.className = "selected-chip";
      chip.innerHTML = `
        <span>${escapeHtml(pack.name || "Pack")}</span>
        <button class="chip-remove" title="Remove">×</button>
      `;
      chip.querySelector(".chip-remove").onclick = () => {
        deselectPack(pack);
        refreshSelectionUi();
      };
      packsWrap.appendChild(chip);
    });
  } else {
    packsGroup.hidden = true;
  }

  const testItems = Array.from(selected).sort();
  if (activeSubtab === "packs") {
    testsGroup.hidden = true;
  } else if (testItems.length) {
    testsGroup.hidden = false;
    testItems.forEach((key) => {
      const chip = document.createElement("div");
      chip.className = "selected-chip";
      chip.innerHTML = `
        <span>${escapeHtml(getTestDisplayName(key))}</span>
        <button class="chip-remove" title="Remove">×</button>
      `;
      chip.querySelector(".chip-remove").onclick = () => {
        if (manualSelected.has(key)) {
          deselectManualTest(key);
        }
        const packsToRemove = Array.from(selectedPacks)
          .map((id) => packById.get(id))
          .filter((p) => p && (p.tests || []).includes(key));
        packsToRemove.forEach((p) => deselectPack(p));
        refreshSelectionUi();
      };
      testsWrap.appendChild(chip);
    });
  } else {
    testsGroup.hidden = true;
  }
}

async function loadPacks(includeInactive = false) {
  if (!window.pywebview || !window.pywebview.api) {
    testPacks = [];
    packById = new Map();
    renderPackCards();
    renderSelectedSummary();
    return;
  }
  try {
    const res = await window.pywebview.api.get_test_packs(Boolean(includeInactive));
    if (res && res.ok) {
      testPacks = res.packs || [];
    } else {
      testPacks = [];
    }
  } catch (_) {
    testPacks = [];
  }
  packById = new Map((testPacks || []).map((p) => [p.id, p]));
  renderPackCards();
  renderSelectedSummary();
}

function renderPackAdminList() {
  const list = document.getElementById("pack-admin-list");
  if (!list) return;
  list.innerHTML = "";
  const filtered = (testPacks || []).filter((p) => packMatchesSearch(p, packAdminSearchValue));
  if (!filtered.length) {
    list.innerHTML = `<div class="muted">No packs found.</div>`;
    return;
  }
  filtered.forEach((pack) => {
    const row = document.createElement("div");
    row.className = "pack-admin-row";
    const status = pack.is_active ? "Active" : "Disabled";
    row.innerHTML = `
      <div class="pack-admin-name">${escapeHtml(pack.name || "")}</div>
      <div class="pack-admin-sub">${escapeHtml(pack.description || "")}</div>
      <div class="pack-admin-meta">${status}</div>
    `;
    row.onclick = () => setActivePack(pack);
    list.appendChild(row);
  });
}

function renderPackTestList(selectedTests = null) {
  const list = document.getElementById("pack-test-list");
  if (!list) return;
  const search = normalizeSearchText(document.getElementById("pack-test-search")?.value || "");
  const current = selectedTests || new Set(getSelectedPackTests());
  list.innerHTML = "";
  tests.forEach((t) => {
    const name = t.name || t.key;
    const hay = normalizeSearchText(`${name} ${t.key}`);
    if (search && !hay.includes(search)) return;
    const row = document.createElement("label");
    row.className = "pack-test-row";
    row.innerHTML = `<input type="checkbox" value="${escapeHtml(t.key)}" /> <span>${escapeHtml(name)} (${escapeHtml(t.key)})</span>`;
    const input = row.querySelector("input");
    if (input) input.checked = current.has(t.key);
    list.appendChild(row);
  });
}

function getSelectedPackTests() {
  const out = [];
  document.querySelectorAll("#pack-test-list input[type='checkbox']").forEach((el) => {
    if (el.checked) out.push(el.value);
  });
  return out;
}

function setActivePack(pack) {
  activePackId = pack ? pack.id : null;
  const name = document.getElementById("pack-name");
  const desc = document.getElementById("pack-desc");
  const autoPrice = document.getElementById("pack-auto-price");
  const price = document.getElementById("pack-price");
  if (name) name.value = pack ? (pack.name || "") : "";
  if (desc) desc.value = pack ? (pack.description || "") : "";
  if (autoPrice) autoPrice.checked = pack ? Boolean(pack.auto_price) : true;
  if (price) price.value = pack ? String(pack.price || 0) : "0";
  if (price && autoPrice) price.disabled = autoPrice.checked;
  const selectedTests = new Set((pack && pack.tests) || []);
  renderPackTestList(selectedTests);
  if (autoPrice && autoPrice.checked && price) {
    price.value = String(computeAmountForKeys(Array.from(selectedTests)));
  }
  const disableBtn = document.getElementById("pack-disable");
  if (disableBtn) disableBtn.disabled = !pack || !pack.id;
}

function updatePackPriceIfAuto() {
  const autoPrice = document.getElementById("pack-auto-price");
  const price = document.getElementById("pack-price");
  if (!autoPrice || !price) return;
  price.disabled = autoPrice.checked;
  if (!autoPrice.checked) return;
  price.value = String(computeAmountForKeys(getSelectedPackTests()));
}

async function savePackNow() {
  const status = document.getElementById("pack-status");
  if (!window.pywebview || !window.pywebview.api) {
    if (status) status.textContent = "Pack manager requires the desktop app.";
    return;
  }
  const name = document.getElementById("pack-name")?.value || "";
  if (!name.trim()) {
    if (status) status.textContent = "Pack name is required.";
    return;
  }
  const payload = {
    id: activePackId,
    name: name.trim(),
    description: document.getElementById("pack-desc")?.value || "",
    auto_price: document.getElementById("pack-auto-price")?.checked || false,
    price: Number(document.getElementById("pack-price")?.value || 0),
    tests: getSelectedPackTests(),
  };
  const res = await window.pywebview.api.save_test_pack(payload);
  if (status) status.textContent = res && res.ok ? "Pack saved." : ((res && res.message) || "Save failed.");
  await loadPacks(true);
  renderPackAdminList();
}

async function disablePackNow() {
  const status = document.getElementById("pack-status");
  if (!activePackId) {
    if (status) status.textContent = "Select a pack first.";
    return;
  }
  const res = await window.pywebview.api.disable_test_pack(activePackId);
  if (status) status.textContent = res && res.ok ? "Pack disabled." : ((res && res.message) || "Disable failed.");
  await loadPacks(true);
  renderPackAdminList();
  setActivePack(null);
}

async function openPackManager() {
  const modal = document.getElementById("pack-manager-modal");
  const status = document.getElementById("pack-status");
  if (!modal) return;
  const role = (currentUser && currentUser.role) ? currentUser.role : "viewer";
  if (role !== "admin") {
    if (status) status.textContent = "Admin access required.";
    return;
  }
  if (!window.pywebview || !window.pywebview.api) {
    if (status) status.textContent = "Pack manager is available in the desktop app only.";
    return;
  }
  await loadPacks(true);
  renderPackAdminList();
  setActivePack(null);
  if (status) status.textContent = "";
  modal.style.display = "flex";
}

function renderFields() {
  if (!fields) return;
  fields.innerHTML = "";
  const autoKeys = new Set(["HB%", "HB_PERCENT", "HB_100", "%", "LAB_REF", "SE_CR_LR"]);
  selected.forEach((t) => {
    const def = testDefs[t] || { rows: [] };
    const block = document.createElement("div");
    block.className = "test-field-block";
    block.innerHTML = `
      <div class="test-field-head">
        <div class="section-title test-title">${t}</div>
        <button class="test-remove-btn" title="Remove">×</button>
      </div>
    `;
    const removeBtn = block.querySelector(".test-remove-btn");
    if (removeBtn) {
      removeBtn.onclick = () => removeTestEverywhere(t);
    }
    if (def.rows && def.rows.length) {
      def.rows.forEach((row) => {
        if (!row || !row.key || autoKeys.has(row.key)) return;
        const wrap = document.createElement("div");
        wrap.className = "field-row";
        const label = row.label || row.key;
        const options = selectOptions[row.key];
        if (options) {
          const select = document.createElement("select");
          select.dataset.key = row.key;
          if (row.ref) select.dataset.ref = row.ref;
          options.forEach((opt) => {
            const o = document.createElement("option");
            o.value = opt;
            o.textContent = opt;
            select.appendChild(o);
          });
          wrap.innerHTML = `<label>${label}</label>`;
          const inputWrap = document.createElement("div");
          inputWrap.className = "field-input-wrap";
          const badge = document.createElement("span");
          badge.className = "abnormal-badge";
          badge.textContent = "!";
          badge.title = "Abnormal Value";
          select.addEventListener("change", () => {
            if (isAbnormalValue(select.value, row.ref || "")) badge.classList.add("show");
            else badge.classList.remove("show");
          });
          inputWrap.appendChild(select);
          inputWrap.appendChild(badge);
          wrap.appendChild(inputWrap);
        } else {
          wrap.innerHTML = `<label>${label}</label>
            <div class="field-input-wrap">
              <input data-key="${row.key}" data-ref="${row.ref || ""}" placeholder="${label}" />
              <span class="abnormal-badge" title="Abnormal Value">!</span>
            </div>`;
          const inp = wrap.querySelector("input[data-key]");
          const badge = wrap.querySelector(".abnormal-badge");
          if (inp && badge) {
            inp.addEventListener("input", () => {
              const needsNumeric = requiresNumericEntry(inp.dataset.key || "", inp.dataset.ref || "");
              if (needsNumeric) inp.classList.toggle("invalid", !isNumericValue(inp.value));
              else inp.classList.remove("invalid");
              if (isAbnormalValue(inp.value, inp.dataset.ref || "")) badge.classList.add("show");
              else badge.classList.remove("show");
            });
          }
        }
        block.appendChild(wrap);
      });
    } else {
      block.innerHTML += `<div class="muted">No fields available for ${t}.</div>`;
    }
    fields.appendChild(block);
  });
}

function getTestDisplayName(testKey) {
  const found = tests.find((t) => t.key === testKey);
  return found ? found.name : testKey;
}

function renderGenerateComments() {
  if (!testCommentList) return;
  const mode = document.querySelector('input[name="comment-mode"]:checked')?.value || "no";
  testCommentList.innerHTML = "";
  if (mode !== "yes") return;
  if (selected.size === 0) {
    const info = document.createElement("div");
    info.className = "muted";
    info.textContent = "Select at least one test first.";
    testCommentList.appendChild(info);
    return;
  }
  Array.from(selected).forEach((testKey) => {
    const row = document.createElement("div");
    row.className = "test-comment-row";
    row.innerHTML = `
      <div class="test-comment-label">${getTestDisplayName(testKey)} (${testKey})</div>
      <textarea data-test-comment="${testKey}" placeholder="Write comment for ${testKey}"></textarea>
    `;
    testCommentList.appendChild(row);
  });
}

function buildCommentsText() {
  const mode = document.querySelector('input[name="comment-mode"]:checked')?.value || "no";
  if (mode !== "yes") return "";
  const lines = [];
  document.querySelectorAll("[data-test-comment]").forEach((el) => {
    const text = (el.value || "").trim();
    if (!text) return;
    const key = el.dataset.testComment || "";
    lines.push(`${key}: ${text}`);
  });
  return lines.join("\n");
}

function buildTestCommentsMap() {
  const mode = document.querySelector('input[name="comment-mode"]:checked')?.value || "no";
  const out = {};
  if (mode !== "yes") return out;
  document.querySelectorAll("[data-test-comment]").forEach((el) => {
    const key = el.dataset.testComment || "";
    const text = (el.value || "").trim();
    if (key) out[key] = text;
  });
  return out;
}

function showTab(key, title) {
  tabs.forEach((t) => t.classList.remove("active"));
  panels.forEach((p) => p.classList.remove("active"));
  const panel = document.querySelector(`[data-tabpanel="${key}"]`);
  const nav = document.querySelector(`[data-tab="${key}"]`);
  if ((panel && panel.classList.contains("hidden-by-role")) || (nav && nav.classList.contains("hidden-by-role"))) {
    return;
  }
  if (panel) panel.classList.add("active");
  if (nav) nav.classList.add("active");
  if (pageTitle) pageTitle.textContent = title;
  if (window.innerWidth <= 900) {
    const shell = document.getElementById("app-shell") || document.querySelector(".app");
    if (shell) {
      shell.classList.remove("sidebar-hover-open");
      shell.classList.remove("mobile-sidebar-open");
    }
  }
  try {
    if (panel) panel.scrollTop = 0;
    const shellPanel = document.querySelector(".panel");
    if (shellPanel) shellPanel.scrollTop = 0;
    window.scrollTo({ top: 0, behavior: "auto" });
  } catch (_) {}
  if (key === "tests") {
    renderCards();
    if (!defsLoaded) loadDefs();
    loadPacks();
    showTestsSubtab("individual");
  } else if (key === "generate") {
    renderGenerateComments();
    setPreviewPanelVisible(false);
    resetPreviewToPlaceholder();
  } else if (key === "recent") {
    loadRecentReports(1);
  } else if (key === "revenue") {
    loadRevenue();
  } else if (key === "settings") {
    loadSettingsTab();
  } else if (key === "drive") {
    loadDriveStatus();
  } else if (key === "whatsapp") {
    loadDispatchCenterStatus();
  } else if (key === "help") {
    // Static help panel; no async loader required.
  } else if (key === "analytics") {
    loadAnalytics();
  } else if (key === "users") {
    loadUsers();
  }
}

function showTestsSubtab(key) {
  document.querySelectorAll(".tests-toggle-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.testsTab === key);
  });
  document.querySelectorAll(".tests-subtab").forEach((panel) => {
    panel.classList.toggle("active", panel.dataset.testsSubtab === key);
  });
  renderSelectedSummary();
}

const DEFAULT_DOCTOR_STORAGE_KEY = "plp_default_doctor";
const DEFAULT_DATES_STORAGE_KEY = "plp_default_dates";
const SIDEBAR_COLLAPSED_STORAGE_KEY = "plp_sidebar_collapsed";

let manualGenderSnapshot = null;

const FEMALE_FIRST_NAMES = new Set([
  "aarti", "aaradhya", "aashna", "abha", "aditi", "afsana", "aishwarya", "akanksha",
  "akriti", "alka", "amita", "amrita", "anamika", "ananya", "anita", "anjali", "anjana",
  "ankita", "annu", "anshika", "anushka", "aparna", "archana", "arpita", "arti", "aruna",
  "asha", "ashwini", "asmita", "ayesha", "aisha", "babita", "barkha", "bebi", "baby",
  "bharti", "bhavana", "bhavna", "bhawna", "bindiya", "bindu", "chandani", "chandni",
  "charu", "chhaya", "chitra", "damini", "darshana", "deepa", "deepali", "deepika",
  "deepti", "devika", "dhanya", "diksha", "dimple", "disha", "divya", "durga", "ekta",
  "esha", "farha", "farhana", "farida", "fatima", "garima", "gauri", "gayatri", "geeta",
  "geetanjali", "gita", "guddi", "gunjan", "harsha", "harshita", "heena", "hema",
  "hemantika", "hemlata", "himani", "hina", "indu", "indira", "isha", "ishita", "jagruti",
  "jahnavi", "janaki", "janki", "jaya", "jayanti", "jayashree", "jayshree", "juhi",
  "jyoti", "jyotsna", "kajal", "kajol", "kalpana", "kamala", "kamini", "kamla", "kanchan",
  "kanika", "kanta", "karishma", "kashish", "kavita", "kavya", "kiran", "kirti", "komal",
  "koyal", "kranti", "kriti", "kritika", "kshamta", "kumari", "kumud", "kusum", "lakshmi",
  "lalita", "lata", "laxmi", "leela", "leena", "lila", "madhabi", "madhu", "madhubala",
  "madhuri", "mahima", "maithili", "mala", "malati", "malini", "mamata", "mamta",
  "mandakini", "manisha", "manju", "manjula", "mansi", "maya", "meena", "meenakshi",
  "meera", "megha", "meghna", "menaka", "mina", "mira", "mona", "monika", "monica",
  "mridula", "mukta", "mumtaz", "muskan", "nandini", "nandita", "nargis", "nasreen",
  "navya", "nazia", "neelam", "neelu", "neerja", "neeta", "neetu", "neha", "nidhi",
  "niharika", "nikita", "nilam", "nimisha", "nirmala", "nisha", "nishu", "nita", "nitu",
  "nupur", "nutan", "padma", "pallavi", "pankti", "parul", "parvati", "parveen", "payal",
  "phoolmati", "pinki", "pinky", "pooja", "poonam", "prabha", "prachi", "pragati",
  "pragya", "pranali", "pratibha", "pratiksha", "preeti", "prema", "prerna", "priti",
  "priya", "priyanka", "puja", "purnima", "pushpa", "pushplata", "radha", "radhika",
  "ragini", "rajani", "rajeshwari", "rajni", "rakhi", "rama", "ramila", "rani",
  "ranjana", "rashmi", "raveena", "ravina", "reema", "reena", "rekha", "renu", "renuka",
  "reshma", "revati", "richa", "riddhi", "rinki", "rinku", "rita", "ritu", "rohini",
  "roma", "roshni", "rubi", "rubina", "ruby", "ruchi", "ruchika", "ruksana", "rukhsana",
  "rupa", "rupal", "rupali", "sabina", "sadhana", "sadhna", "saira", "sakshi", "salma",
  "saloni", "samiksha", "sana", "sandhya", "sangeeta", "sangita", "sanjana", "sanju",
  "santoshi", "sapna", "sara", "sarah", "saraswati", "sarika", "sarita", "saroj",
  "sarojini", "savitri", "savita", "seema", "sejal", "shabnam", "shaila", "shailaja",
  "shakuntala", "shalini", "shanta", "shanti", "sharda", "shashi", "shazia", "sheela",
  "sheetal", "shilpa", "shital", "shivani", "shobha", "shraddha", "shreya", "shruti",
  "shubhangi", "shweta", "sima", "simran", "sita", "smita", "smriti", "sneha", "snehal",
  "sohani", "sonal", "sonali", "sonam", "sonia", "soniya", "sonu", "srishti", "subhadra",
  "suchitra", "sudha", "sujata", "sukanya", "sulochana", "suman", "sumedha", "sumita",
  "sumitra", "sunaina", "sunanda", "sunita", "supriya", "surabhi", "surbhi", "sushila",
  "sushma", "sushmita", "suvarna", "swarnalata", "swati", "sweety", "tanu", "tanuja",
  "tanvi", "tara", "taruna", "taslim", "tasleem", "tejal", "trupti", "tulsi", "uma",
  "urvashi", "usha", "vaishali", "vandana", "vanita", "varsha", "vasudha", "veena",
  "vibha", "vidya", "vijaya", "vimla", "vina", "vineeta", "vinita", "vishakha", "yamini",
  "yasmin", "yogita", "zainab", "zoya",
  "mary", "maria", "emma", "sophia", "olivia", "emily", "jessica", "jennifer", "lisa",
  "linda", "susan", "karen", "nancy", "betty", "helen", "sandra", "donna", "carol",
  "ruth", "sharon", "michelle", "laura", "kimberly", "deborah", "dorothy", "amy",
  "angela", "ashley", "brenda", "pamela", "nicole", "samantha", "katherine", "christine",
  "debra", "rachel", "carolyn", "janet", "catherine", "heather", "diane", "julie",
  "joyce", "victoria", "kelly", "christina", "lauren", "joan", "evelyn", "judith",
  "megan", "andrea", "cheryl", "hannah", "jacqueline", "martha", "gloria", "teresa",
  "ann", "madison", "frances", "kathryn", "janice", "jean", "abigail", "alice", "julia",
  "judy", "grace", "denise", "amber", "marilyn", "beverly", "danielle", "theresa",
  "natalie", "brittany", "diana", "charlotte", "marie", "kayla", "alexis", "lori"
]);

function detectGenderFromPatientName(rawName) {
  const cleaned = String(rawName || "").trim();
  if (!cleaned) return null;
  const lower = cleaned.toLowerCase().replace(/\s+/g, " ");

  // Explicit relation/prefix markers (check female prefixes including MRS first)
  if (/^(?:dr\.?\s+)?(?:mrs|ms|miss|smt|shrimati|srimati|kumari|km|bibi|begum|madam|lady)\.?(?:\s|$)/i.test(lower)) {
    return "Female";
  }
  if (/(?:^|\s)(?:w\/o|d\/o)(?:\s|$)/i.test(lower)) {
    return "Female";
  }
  if (/^(?:dr\.?\s+)?(?:mr|master|mst|shri|sri|mohd|md)\.?(?:\s|$)/i.test(lower)) {
    return "Male";
  }
  if (/(?:^|\s)s\/o(?:\s|$)/i.test(lower)) {
    return "Male";
  }

  // Strip neutral honorifics before checking first given name
  const withoutHonorific = lower.replace(/^(?:dr|prof|late|smt|mrs|ms|miss|mr|mst|master|shri|sri|km)\.?\s+/i, "");
  const firstToken = (withoutHonorific.split(/[\s,./()]+/).find((t) => /^[a-z]+$/.test(t)) || "").trim();
  if (firstToken && FEMALE_FIRST_NAMES.has(firstToken)) {
    return "Female";
  }
  return null;
}

function setPatientGenderValue(genderVal) {
  if (!genderVal) return;
  const target = document.querySelector(`input[name="gender"][value="${genderVal}"]`);
  if (target && !target.checked) {
    target.checked = true;
    updateStatuses();
  }
}

function saveDefaultDoctor() {
  const doctorEl = document.getElementById("doctor");
  const doctorOtherEl = document.getElementById("doctor-other");
  if (!doctorEl) return;
  const sel = String(doctorEl.value || "").trim();
  const other = String(doctorOtherEl?.value || "").trim();
  const effective = sel === "Other" ? other : sel;
  if (!effective) return;
  try {
    localStorage.setItem(DEFAULT_DOCTOR_STORAGE_KEY, JSON.stringify({ select: sel, other }));
  } catch (_) {}
}

function applyDefaultDoctor() {
  const doctorEl = document.getElementById("doctor");
  const doctorOtherEl = document.getElementById("doctor-other");
  if (!doctorEl) return;
  let saved = null;
  try {
    const raw = localStorage.getItem(DEFAULT_DOCTOR_STORAGE_KEY);
    if (raw) saved = JSON.parse(raw);
  } catch (_) {}

  const options = Array.from(doctorEl.options).map((o) => o.value);
  if (saved && saved.select === "Other" && saved.other) {
    doctorEl.value = "Other";
    if (doctorOtherEl) {
      doctorOtherEl.value = saved.other;
      doctorOtherEl.style.display = "block";
    }
    return;
  }
  if (saved && saved.select && options.includes(saved.select) && saved.select !== "Other") {
    doctorEl.value = saved.select;
    if (doctorOtherEl) doctorOtherEl.style.display = "none";
    return;
  }
  const firstValid = options.find((v) => v && v !== "Other") || options[0] || "";
  if (firstValid) doctorEl.value = firstValid;
  if (doctorOtherEl) doctorOtherEl.style.display = doctorEl.value === "Other" ? "block" : "none";
}

function saveDefaultDates() {
  const collection = document.getElementById("collection-date")?.value || "";
  const reporting = document.getElementById("reporting-date")?.value || "";
  if (!collection && !reporting) return;
  try {
    localStorage.setItem(
      DEFAULT_DATES_STORAGE_KEY,
      JSON.stringify({
        saved_on: _todayIsoLocal(),
        collection_date: collection || _todayIsoLocal(),
        reporting_date: reporting || _todayIsoLocal(),
      })
    );
  } catch (_) {}
}

function _todayIsoLocal() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function ensurePatientDatesToday(force = false) {
  const today = _todayIsoLocal();
  const collection = document.getElementById("collection-date");
  const reporting = document.getElementById("reporting-date");
  let saved = null;
  try {
    const raw = localStorage.getItem(DEFAULT_DATES_STORAGE_KEY);
    if (raw) saved = JSON.parse(raw);
  } catch (_) {}
  const useSaved = saved && saved.saved_on === today;
  const colDefault = (useSaved && saved.collection_date) ? saved.collection_date : today;
  const repDefault = (useSaved && saved.reporting_date) ? saved.reporting_date : today;
  if (collection && (force || !collection.value)) collection.value = colDefault;
  if (reporting && (force || !reporting.value)) reporting.value = repDefault;
}

function getActiveTestsSubtab() {
  const activeBtn = document.querySelector(".tests-toggle-btn.active");
  return activeBtn?.dataset.testsTab || "individual";
}

async function loadDriveStatus() {
  if (driveStatusLoading) return;
  if (!window.pywebview || !window.pywebview.api) return;
  driveStatusLoading = true;
  try {
    const out = await window.pywebview.api.get_drive_status();
    const st = document.getElementById("drive-status-text");
    const plan = document.getElementById("drive-plan-text");
    const queued = document.getElementById("drive-queued-text");
    const msg = document.getElementById("drive-status-msg");
    const btnUpload = document.getElementById("btn-drive-upload");
    const btnCopy = document.getElementById("btn-drive-copy-link");
    const btnOpen = document.getElementById("btn-drive-open-link");
    driveLatestLink = String(out.link || "");
    if (st) st.textContent = out.status || "idle";
    if (plan) plan.textContent = out.plan_name || "-";
    if (queued) queued.textContent = String(out.queued ?? 0);
    if (msg) msg.textContent = out.message || "";
    if (btnUpload) btnUpload.disabled = !out.enabled || !out.current_report_ready;
    if (btnCopy) btnCopy.disabled = !driveLatestLink;
    if (btnOpen) btnOpen.disabled = !driveLatestLink;
    updateDriveSetupChecklist(out);
    toggleDriveViews(out);
    await loadDriveDashboardTable(out, driveActivityPage);
  } finally {
    driveStatusLoading = false;
  }
}

async function connectDriveNow() {
  if (!window.pywebview || !window.pywebview.api) return;
  const out = await window.pywebview.api.connect_google_drive();
  await loadDriveStatus();
  const msg = (out && out.message) || (out && out.ok ? "Drive connected." : "Drive connect failed.");
  const el = document.getElementById("drive-status-msg");
  if (el) el.textContent = msg;
}

async function uploadDriveNow() {
  if (!window.pywebview || !window.pywebview.api) return;
  const out = await window.pywebview.api.upload_current_report_to_drive();
  const msg = (out && out.message) || (out && out.ok ? "Drive upload started." : "Drive upload failed.");
  const el = document.getElementById("drive-status-msg");
  if (el) el.textContent = msg;
  await loadDriveStatus();
  if (out && out.ok) {
    setTimeout(() => loadDriveStatus(), 1500);
    setTimeout(() => loadDriveStatus(), 3500);
  }
}

function _setDriveStep(step, done, metaText = "") {
  const item = document.querySelector(`[data-drive-step="${step}"]`);
  if (!item) return false;
  const icon = item.querySelector(".drive-step-icon");
  const meta = item.querySelector(".drive-step-meta");
  item.classList.toggle("done", Boolean(done));
  if (icon) icon.textContent = done ? "[x]" : "[ ]";
  if (meta && metaText) meta.textContent = metaText;
  return Boolean(done);
}

function updateDriveSetupChecklist(out) {
  const status = String((out && out.status) || "").toLowerCase();
  const message = String((out && out.message) || "");
  const enabled = Boolean(out && out.enabled);
  const hasCreds = Boolean(out && out.has_credentials);
  const hasReport = Boolean(out && out.current_report_ready);
  const hasLink = Boolean(driveLatestLink);
  const connected = Boolean(out && out.is_authenticated) || ["ready", "uploading", "uploaded", "queued"].includes(status);

  const checks = [
    _setDriveStep("plan", enabled, enabled ? "License check complete." : "Requires Premium or Enterprise."),
    _setDriveStep("credentials", hasCreds, hasCreds ? "credentials.json selected." : "Pick credentials.json first."),
    _setDriveStep("connect", connected && hasCreds, connected && hasCreds ? "Google account connected." : "Run Connect Google Drive."),
    _setDriveStep("report", hasReport, hasReport ? "Report file is available." : "Generate report first."),
    _setDriveStep("upload", hasLink, hasLink ? "Link created and ready to copy." : "Upload pending."),
  ];
  const done = checks.filter(Boolean).length;
  const progress = document.getElementById("drive-setup-progress");
  if (progress) progress.textContent = `${done} / 5 completed`;
  const msg = document.getElementById("drive-status-msg");
  if (msg && !message && hasLink) msg.textContent = "Latest report uploaded. Link is ready.";
}

function escapeHtml(text) {
  return String(text || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function statusChip(label, status) {
  const safeLabel = escapeHtml(label || status || "-");
  const safeClass = escapeHtml(String(status || "").toLowerCase().replaceAll(/\s+/g, "_"));
  return `<span class="status-chip ${safeClass}">${safeLabel}</span>`;
}

function shortPathName(value) {
  const parts = String(value || "").split(/[/\\\\]+/).filter(Boolean);
  return parts.length ? parts[parts.length - 1] : "-";
}

function toggleDriveViews(out) {
  const setupView = document.getElementById("drive-setup-view");
  const dashboardView = document.getElementById("drive-dashboard-view");
  const ready = Boolean(out && out.setup_complete);
  if (setupView) setupView.hidden = ready;
  if (dashboardView) dashboardView.hidden = !ready;
  const syncMode = document.getElementById("drive-sync-mode-text");
  if (syncMode) syncMode.textContent = String((out && out.sync_mode) || "manual");
  const latestFile = document.getElementById("drive-latest-file");
  if (latestFile) latestFile.textContent = shortPathName((out && out.file_path) || "");
  const latestLink = document.getElementById("drive-latest-link-text");
  if (latestLink) latestLink.textContent = driveLatestLink ? "Link ready to copy or open." : "No share link yet.";
  const dashNote = document.getElementById("drive-dashboard-note");
  if (dashNote) {
    const queuedCount = Number((out && out.queued) || 0);
    const statusText = String((out && out.status) || "idle");
    dashNote.textContent = queuedCount > 0
      ? `${queuedCount} queued • ${statusText}`
      : `Live status: ${statusText}`;
  }
}

async function loadDriveDashboardTable(out, page = 1) {
  const body = document.querySelector("#drive-activity-table tbody");
  if (!body || !window.pywebview || !window.pywebview.api) return;
  body.innerHTML = "";
  if (!(out && out.setup_complete)) return;
  const res = await window.pywebview.api.get_recent_reports_page(page, 8);
  const rows = (res && Array.isArray(res.rows)) ? res.rows : [];
  driveActivityPage = Number((res && res.page) || page || 1);
  driveActivityTotalPages = Number((res && res.total_pages) || 1);
  if (!rows.length) {
    body.innerHTML = `<tr><td colspan="5" class="ops-empty">No reports available yet. Generate a report to see Drive activity here.</td></tr>`;
  } else {
    rows.forEach((row) => {
      const tr = document.createElement("tr");
      const link = _resolveRecentDriveLink(row);
      const key = _recentUploadKey(row);
      const uploading = recentDriveUploadsInProgress.has(key) || (String(out.file_path || "") === String(row.file_path || "") && String(out.status || "").toLowerCase() === "uploading");
      const driveState = uploading ? "uploading" : (link ? "uploaded" : "pending");
      tr.innerHTML = `
        <td>${escapeHtml(row.lab_number || "")}</td>
        <td>${escapeHtml(row.name || "")}</td>
        <td>${escapeHtml(row.date || "")}</td>
        <td>${statusChip(driveState, driveState)}</td>
        <td>${link ? `<button class="open-link recent-copy-link" data-drive-link="${escapeHtml(link)}">Copy Link</button>` : `<span class="ops-empty">Awaiting upload</span>`}</td>
      `;
      body.appendChild(tr);
    });
  }
  body.querySelectorAll("[data-drive-link]").forEach((btn) => {
    btn.onclick = async () => {
      const link = btn.getAttribute("data-drive-link") || "";
      const copied = await copyTextToClipboard(link);
      showStatus(copied ? "Drive link copied." : "Unable to copy Drive link.");
    };
  });
  const info = document.getElementById("drive-activity-page-info");
  if (info) info.textContent = `Page ${driveActivityPage} / ${driveActivityTotalPages}`;
  const prevBtn = document.getElementById("drive-activity-prev");
  if (prevBtn) prevBtn.disabled = driveActivityPage <= 1;
  const nextBtn = document.getElementById("drive-activity-next");
  if (nextBtn) nextBtn.disabled = driveActivityPage >= driveActivityTotalPages;
}

function _setWhatsAppStep(step, done, metaText = "") {
  const item = document.querySelector(`[data-wa-step="${step}"]`);
  if (!item) return false;
  const icon = item.querySelector(".drive-step-icon");
  const meta = item.querySelector(".drive-step-meta");
  item.classList.toggle("done", Boolean(done));
  if (icon) icon.textContent = done ? "[x]" : "[ ]";
  if (meta && metaText) meta.textContent = metaText;
  return Boolean(done);
}

function updateWhatsAppChecklist(out) {
  const cfg = (out && out.config) || {};
  const enabled = Boolean(out && out.enabled);
  const hasToken = Boolean(cfg.access_token && cfg.phone_number_id);
  const hasMetaBase = Boolean(cfg.phone_number_id);
  const hasCountry = Boolean(cfg.default_country_code);
  const reportReady = Boolean(out && out.setup_complete);
  const checks = [
    _setWhatsAppStep("enable", enabled, enabled ? "WhatsApp is enabled inside the app." : "Enable WhatsApp auto send first."),
    _setWhatsAppStep("meta", hasMetaBase, hasMetaBase ? "Meta phone number ID saved." : "Create Meta app and copy phone number ID."),
    _setWhatsAppStep("token", hasToken, hasToken ? "Token and phone number ID saved from the GUI." : "Paste token and phone number ID."),
    _setWhatsAppStep("country", hasCountry, hasCountry ? "Default country code saved." : "Set default country code for patient numbers."),
    _setWhatsAppStep("report", reportReady, reportReady ? "Setup complete. Reports can now send directly as PDF." : "Save setup first, then generate and send a report."),
  ];
  const done = checks.filter(Boolean).length;
  const progress = document.getElementById("wa-setup-progress");
  if (progress) progress.textContent = `${done} / 5 completed`;
}

function fillWhatsAppSetupForm(out) {
  const cfg = (out && out.config) || {};
  const setValue = (id, value) => {
    const el = document.getElementById(id);
    if (el) el.value = value ?? "";
  };
  const setChecked = (id, value) => {
    const el = document.getElementById(id);
    if (el) el.checked = Boolean(value);
  };
  setChecked("wa-enabled", out && out.enabled);
  setChecked("wa-auto-send", out && out.auto_send);
  setValue("wa-access-token", cfg.access_token || "");
  setValue("wa-phone-number-id", cfg.phone_number_id || "");
  setValue("wa-business-account-id", cfg.business_account_id || "");
  setValue("wa-api-version", cfg.api_version || "v23.0");
  setValue("wa-country-code", cfg.default_country_code || "");
}

function toggleWhatsAppViews(out) {
  const setupView = document.getElementById("wa-setup-view");
  const dashboardView = document.getElementById("wa-dashboard-view");
  const ready = Boolean(out && out.setup_complete);
  if (setupView) setupView.hidden = ready;
  if (dashboardView) dashboardView.hidden = !ready;
  const localUrl = document.getElementById("wa-local-url-text");
  if (localUrl) localUrl.textContent = (out && out.config && out.config.phone_number_id) || "-";
  const publicUrl = document.getElementById("wa-public-url-text");
  if (publicUrl) publicUrl.textContent = (out && out.config && out.config.business_account_id) || "-";
  const apiVersion = document.getElementById("wa-api-version-text");
  if (apiVersion) apiVersion.textContent = (out && out.config && out.config.api_version) || "v23.0";
  const lastNote = document.getElementById("wa-last-note");
  if (lastNote) lastNote.textContent = (out && out.message) || "Waiting";
}

function renderTableRows(selector, columns, rows, emptyMessage) {
  const body = document.querySelector(selector);
  if (!body) return;
  body.innerHTML = "";
  const items = Array.isArray(rows) ? rows : [];
  if (!items.length) {
    body.innerHTML = `<tr><td colspan="${columns}" class="ops-empty">${escapeHtml(emptyMessage)}</td></tr>`;
    return;
  }
  items.forEach((row) => body.appendChild(row));
}

function renderWhatsAppDashboard(out) {
  const statusRows = ((out && out.reports) || [])
    .slice(0, 8)
    .map((row) => {
      const tr = document.createElement("tr");
      const status = String(row.status || "info").toLowerCase();
      let actions = `<button class="open-link recent-open" data-wa-open="${escapeHtml(row.file_path || "")}">Open</button>`;
      actions += `<button class="open-link recent-copy-link" data-email-send="${escapeHtml(row.file_path || "")}" data-email-lab="${escapeHtml(row.lab_number || "")}" data-email-patient="${escapeHtml(row.patient_name || "")}" data-email-recipient="${escapeHtml(row.patient_email || "")}">Email</button>`;
      if (status === "sent") {
        actions += `<button class="open-link recent-open-link" data-wa-resend="${escapeHtml(row.lab_number || "")}">Resend</button>`;
      } else {
        const retryDisabled = status === "sending" ? " disabled" : "";
        const cancelDisabled = status === "sent" ? " disabled" : "";
        actions += `<button class="open-link recent-copy-link" data-wa-retry="${escapeHtml(row.lab_number || "")}"${retryDisabled}>Retry</button>`;
        actions += `<button class="open-link recent-print" data-wa-cancel="${escapeHtml(row.lab_number || "")}"${cancelDisabled}>Cancel</button>`;
      }
      tr.innerHTML = `
        <td>${escapeHtml(row.lab_number || "")}</td>
        <td>${escapeHtml(row.patient_name || "-")}</td>
        <td>${escapeHtml(row.phone || "-")}</td>
        <td>${statusChip(status, status)}</td>
        <td>${escapeHtml(row.updated_at || "")}</td>
        <td>${escapeHtml(row.detail || "")}</td>
        <td><div class="wa-status-actions">${actions}</div></td>
      `;
      return tr;
    });
  renderTableRows("#wa-session-table tbody", 7, statusRows, "No WhatsApp send results yet.");

  const activityRows = ((out && out.activity) || [])
    .filter((row) => {
      const direction = String((row && row.direction) || "").toLowerCase();
      const status = String((row && row.status) || "").toLowerCase();
      return !(direction === "system" && status === "sending");
    })
    .map((row) => {
    const tr = document.createElement("tr");
    const status = String(row.status || "info").toLowerCase();
    tr.innerHTML = `
      <td>${escapeHtml(row.time || "")}</td>
      <td>${escapeHtml(row.phone || "-")}</td>
      <td>${escapeHtml(row.direction || "-")}</td>
      <td>${statusChip(status, status)}</td>
      <td>${escapeHtml(row.detail || "")}</td>
    `;
    return tr;
  });
  renderTableRows("#wa-activity-table tbody", 5, activityRows, "No WhatsApp activity yet.");

  document.querySelectorAll("[data-wa-open]").forEach((btn) => {
    btn.onclick = async () => {
      const path = btn.getAttribute("data-wa-open") || "";
      if (!path) return;
      const out = await window.pywebview.api.open_report_path(path);
      if (!out.ok) showStatus(out.message || "Failed to open report.");
    };
  });
  document.querySelectorAll("[data-wa-retry]").forEach((btn) => {
    btn.onclick = async () => {
      const labNumber = btn.getAttribute("data-wa-retry") || "";
      if (!labNumber) return;
      const out = await window.pywebview.api.retry_whatsapp_send(labNumber);
      showStatus((out && out.message) || "WhatsApp retry started.");
      await loadWhatsAppStatus();
    };
  });
  document.querySelectorAll("[data-wa-cancel]").forEach((btn) => {
    btn.onclick = async () => {
      const labNumber = btn.getAttribute("data-wa-cancel") || "";
      if (!labNumber) return;
      const out = await window.pywebview.api.cancel_whatsapp_send(labNumber);
      showStatus((out && out.message) || "WhatsApp send cancelled.");
      await loadWhatsAppStatus();
    };
  });
  document.querySelectorAll("[data-wa-resend]").forEach((btn) => {
    btn.onclick = async () => {
      const labNumber = btn.getAttribute("data-wa-resend") || "";
      if (!labNumber) return;
      const out = await window.pywebview.api.resend_whatsapp_send(labNumber);
      showStatus((out && out.message) || "WhatsApp resend started.");
      await loadWhatsAppStatus();
    };
  });
  document.querySelectorAll("[data-email-send]").forEach((btn) => {
    btn.onclick = async () => {
      const path = btn.getAttribute("data-email-send") || "";
      const labNumber = btn.getAttribute("data-email-lab") || "";
      const patient = btn.getAttribute("data-email-patient") || "";
      const defaultEmail = btn.getAttribute("data-email-recipient") || "";
      const recipient = window.prompt("Enter recipient email:", defaultEmail);
      if (!recipient) return;
      const out = await window.pywebview.api.send_report_path_to_email(path, recipient, patient, labNumber);
      showStatus((out && out.message) || "Email dispatch completed.");
      await loadDispatchCenterStatus();
    };
  });
}

async function loadWhatsAppStatus() {
  if (!window.pywebview || !window.pywebview.api) return;
  const out = await window.pywebview.api.get_whatsapp_status();
  whatsappStatusCache = out || {};
  const st = document.getElementById("wa-status-text");
  const sessions = document.getElementById("wa-sessions-text");
  const pending = document.getElementById("wa-pending-text");
  const sent = document.getElementById("wa-sent-text");
  const msg = document.getElementById("wa-status-msg");
  if (st) st.textContent = (out && out.status) || "setup";
  if (sessions) sessions.textContent = (out && out.setup_complete) ? "Yes" : "No";
  if (pending) pending.textContent = String((out && out.failed_today) || 0);
  const quota = (out && out.quota) || {};
  const waLimit = quota.limits ? quota.limits.whatsapp : null;
  const waSent = Number((out && out.sent_today) || 0);
  if (sent) sent.textContent = waLimit == null ? `${waSent} / Unlimited` : `${waSent} / ${waLimit}`;
  if (msg) msg.textContent = (out && out.message) || "";
  if (!waFormDirty) {
    fillWhatsAppSetupForm(out);
  }
  updateWhatsAppChecklist(out);
  toggleWhatsAppViews(out);
  renderWhatsAppDashboard(out);
}

function toggleDispatchPanel(channel) {
  const waBtn = document.getElementById("rdc-tab-wa");
  const emailBtn = document.getElementById("rdc-tab-email");
  const waPanel = document.getElementById("rdc-wa-panel");
  const emailPanel = document.getElementById("rdc-email-panel");
  const isEmail = channel === "email";
  if (waBtn) waBtn.classList.toggle("active", !isEmail);
  if (emailBtn) emailBtn.classList.toggle("active", isEmail);
  if (waPanel) waPanel.hidden = isEmail;
  if (emailPanel) emailPanel.hidden = !isEmail;
}

function _setEmailStep(step, done, metaText = "") {
  const item = document.querySelector(`[data-email-step="${step}"]`);
  if (!item) return false;
  const icon = item.querySelector(".drive-step-icon");
  const meta = item.querySelector(".drive-step-meta");
  item.classList.toggle("done", Boolean(done));
  if (icon) icon.textContent = done ? "[x]" : "[ ]";
  if (meta && metaText) meta.textContent = metaText;
  return Boolean(done);
}

function updateEmailChecklist(statusPayload) {
  const cfg = statusPayload && statusPayload.email_config ? statusPayload.email_config : {};
  const email = ((statusPayload && statusPayload.channels) || {}).email || {};
  const checks = [
    _setEmailStep("enable", Boolean(cfg.enabled), cfg.enabled ? "Email dispatch enabled." : "Enable email dispatch and save."),
    _setEmailStep(
      "gmail",
      String(cfg.smtp_host || "").toLowerCase() === "smtp.gmail.com" && Number(cfg.smtp_port || 0) === 587 && cfg.smtp_use_tls !== false,
      "Use smtp.gmail.com, port 587, TLS."
    ),
    _setEmailStep("credentials", Boolean(cfg.smtp_username && cfg.smtp_password), "Gmail + App Password saved."),
    _setEmailStep("report", Boolean(lastGenerateOk), lastGenerateOk ? "Report generated in this session." : "Generate a report first."),
    _setEmailStep("send", Number(email.sent_today || 0) > 0, Number(email.sent_today || 0) > 0 ? "At least one email sent today." : "Send a report email from RDC."),
  ];
  const done = checks.filter(Boolean).length;
  const progress = document.getElementById("email-setup-progress");
  if (progress) progress.textContent = `${done} / 5 completed`;
}

function toggleEmailViews(statusPayload) {
  const setupView = document.getElementById("email-setup-view");
  const dashboardView = document.getElementById("email-dashboard-view");
  const email = ((statusPayload && statusPayload.channels) || {}).email || {};
  const ready = Boolean(email.enabled && email.configured && email.active);
  if (setupView) setupView.hidden = ready;
  if (dashboardView) dashboardView.hidden = !ready;
}

function renderEmailDispatchTable(statusPayload) {
  const rows = ((statusPayload && statusPayload.recent_dispatch) || [])
    .filter((r) => String((r && r.channel) || "").toLowerCase() === "email")
    .slice(0, 12)
    .map((row) => {
      const tr = document.createElement("tr");
      const status = String(row.status || "info").toLowerCase();
      tr.innerHTML = `
        <td>${escapeHtml(row.updated_at || row.created_at || "")}</td>
        <td>${escapeHtml(row.lab_number || "-")}</td>
        <td>${escapeHtml(row.patient_name || "-")}</td>
        <td>${escapeHtml(row.recipient || "-")}</td>
        <td>${statusChip(status, status)}</td>
        <td>${escapeHtml(row.detail || "")}</td>
      `;
      return tr;
    });
  renderTableRows("#email-dispatch-table tbody", 6, rows, "No email dispatch activity yet.");
}

function renderEmailDispatchStatus(out) {
  const channel = ((out && out.channels) || {}).email || {};
  const cfg = out && out.email_config ? out.email_config : {};
  const setText = (id, text) => {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  };
  setText("email-status-text", channel.enabled ? (channel.active ? "Ready" : "Disabled") : "Plan Locked");
  setText("email-ready-text", channel.configured ? "Yes" : "No");
  const sent = Number(channel.sent_today || 0);
  const lim = channel.limit;
  setText("email-sent-text", lim == null ? `${sent} / Unlimited` : `${sent} / ${lim}`);
  setText("email-remaining-text", lim == null ? "Unlimited" : String(channel.remaining ?? 0));
  setText("email-status-msg", channel.enabled ? "Email dispatch available." : "Email dispatch locked for current plan.");
  setText("email-host-text", cfg.smtp_host || "-");
  setText("email-user-text", cfg.smtp_username || "-");
  setText("email-tls-text", cfg.smtp_use_tls === false ? "Disabled" : "Enabled");
  setText("email-last-note", channel.enabled ? "Ready for report email dispatch." : "Plan not enabled.");

  const setValue = (id, value) => {
    const el = document.getElementById(id);
    if (el) el.value = value ?? "";
  };
  const setChecked = (id, value) => {
    const el = document.getElementById(id);
    if (el) el.checked = Boolean(value);
  };
  setChecked("email-enabled", cfg.enabled);
  setChecked("email-auto-send", cfg.auto_send);
  setValue("smtp-host", cfg.smtp_host || "smtp.gmail.com");
  setValue("smtp-port", cfg.smtp_port || 587);
  setChecked("smtp-use-tls", cfg.smtp_use_tls !== false);
  setValue("smtp-username", cfg.smtp_username || "");
  setValue("smtp-password", cfg.smtp_password || "");
  setValue("email-sender-name", cfg.sender_name || "Path Lab Pro");
  updateEmailChecklist(out || {});
  toggleEmailViews(out || {});
  renderEmailDispatchTable(out || {});
}

async function loadDispatchCenterStatus() {
  if (!window.pywebview || !window.pywebview.api) return;
  await loadWhatsAppStatus();
  const out = await window.pywebview.api.get_dispatch_center_status();
  renderEmailDispatchStatus(out || {});
}

async function saveEmailSetup() {
  if (!window.pywebview || !window.pywebview.api) return;
  const payload = {
    enabled: Boolean(document.getElementById("email-enabled")?.checked),
    auto_send: Boolean(document.getElementById("email-auto-send")?.checked),
    smtp_host: document.getElementById("smtp-host")?.value || "smtp.gmail.com",
    smtp_port: document.getElementById("smtp-port")?.value || "587",
    smtp_use_tls: Boolean(document.getElementById("smtp-use-tls")?.checked),
    smtp_username: document.getElementById("smtp-username")?.value || "",
    smtp_password: document.getElementById("smtp-password")?.value || "",
    sender_name: document.getElementById("email-sender-name")?.value || "Path Lab Pro",
  };
  const out = await window.pywebview.api.save_email_setup(payload);
  const msg = document.getElementById("email-status-msg");
  if (msg) msg.textContent = (out && out.message) || "Email setup saved.";
  await loadDispatchCenterStatus();
}

async function saveWhatsAppSetup() {
  if (!window.pywebview || !window.pywebview.api) return;
  const payload = {
    enabled: Boolean(document.getElementById("wa-enabled")?.checked),
    auto_send: Boolean(document.getElementById("wa-auto-send")?.checked),
    access_token: document.getElementById("wa-access-token")?.value || "",
    phone_number_id: document.getElementById("wa-phone-number-id")?.value || "",
    business_account_id: document.getElementById("wa-business-account-id")?.value || "",
    api_version: document.getElementById("wa-api-version")?.value || "v23.0",
    default_country_code: document.getElementById("wa-country-code")?.value || "",
  };
  const out = await window.pywebview.api.save_whatsapp_setup(payload);
  const msg = document.getElementById("wa-status-msg");
  if (msg) msg.textContent = (out && out.message) || "WhatsApp setup saved.";
  waFormDirty = false;
  await loadDispatchCenterStatus();
}

async function copyTextToClipboard(text) {
  const value = String(text || "").trim();
  if (!value) return false;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(value);
      return true;
    }
  } catch (_) {}
  const tmp = document.createElement("textarea");
  tmp.value = value;
  tmp.style.position = "fixed";
  tmp.style.left = "-9999px";
  document.body.appendChild(tmp);
  tmp.focus();
  tmp.select();
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch (_) {
    ok = false;
  }
  document.body.removeChild(tmp);
  return ok;
}

async function copyDriveLinkNow() {
  const msg = document.getElementById("drive-status-msg");
  if (!driveLatestLink) {
    if (msg) msg.textContent = "No uploaded link available yet.";
    return;
  }
  const ok = await copyTextToClipboard(driveLatestLink);
  if (msg) msg.textContent = ok ? "Latest Drive link copied." : "Could not copy link.";
}

function openDriveLinkNow() {
  if (!driveLatestLink) {
    const el = document.getElementById("drive-status-msg");
    if (el) el.textContent = "No share link available yet.";
    return;
  }
  window.open(driveLatestLink, "_blank");
}

async function chooseDriveCredentials() {
  if (!window.pywebview || !window.pywebview.api) return;
  const out = await window.pywebview.api.choose_drive_credentials();
  const msg = (out && out.message) || (out && out.ok ? "Credentials set." : "Unable to set credentials.");
  const el = document.getElementById("drive-status-msg");
  if (el) el.textContent = msg;
  await loadDriveStatus();
}

async function retryDriveQueue() {
  if (!window.pywebview || !window.pywebview.api) return;
  const out = await window.pywebview.api.retry_drive_queue();
  const msg = (out && out.message) || (out && out.ok ? "Retry started." : "Unable to retry queue.");
  const el = document.getElementById("drive-status-msg");
  if (el) el.textContent = msg;
  await loadDriveStatus();
}

function _recentUploadKey(row) {
  return String((row && (row.lab_number || row.file_path)) || "");
}

function _resolveRecentDriveLink(row) {
  const dbLink = String((row && row.drive_link) || "").trim();
  const labKey = String((row && row.lab_number) || "").trim();
  const pathKey = String((row && row.file_path) || "").trim();
  if (dbLink) {
    if (labKey) recentDriveLinks.set(labKey, dbLink);
    if (pathKey) recentDriveLinks.set(pathKey, dbLink);
  }
  return recentDriveLinks.get(labKey) || recentDriveLinks.get(pathKey) || dbLink || "";
}

async function uploadReportPathToDrive(path, labNumber) {
  if (!window.pywebview || !window.pywebview.api) return { ok: false, message: "API unavailable." };
  return await window.pywebview.api.upload_report_path_to_drive(path, labNumber || "");
}

function applyRoleUi() {
  const role = (currentUser && currentUser.role) ? currentUser.role : "viewer";
  setTabHidden("settings", false);
  setTabHidden("tests", role === "viewer");
  setTabHidden("generate", role === "viewer");
  document.querySelectorAll(".role-admin-only").forEach((el) => {
    setHiddenByAccess(el, role !== "admin");
  });
  document.querySelectorAll(".role-tech-up").forEach((el) => {
    setHiddenByAccess(el, !(role === "admin" || role === "technician"));
  });
  document.querySelectorAll(".role-viewer-up").forEach((el) => {
    setHiddenByAccess(el, false);
  });
  applyPlanUi();
  if (role === "viewer" || document.querySelector('[data-revtab="overview"]')?.classList.contains("hidden-by-role")) {
    _renderRevenueSubtab("overview");
  }
  const activeNav = document.querySelector(".nav-item.active");
  if (!activeNav || activeNav.classList.contains("hidden-by-role")) {
    const fallback = document.querySelector('.nav-item[data-tab="patient"]:not(.hidden-by-role)') ||
      document.querySelector('.nav-item[data-tab="revenue"]:not(.hidden-by-role)') ||
      document.querySelector('.nav-item:not(.hidden-by-role)');
    if (fallback) showTab(fallback.dataset.tab, fallback.textContent || "");
  }
}

async function bootstrapAuth() {
  if (!window.pywebview || !window.pywebview.api) return false;
  document.body.classList.add("app-locked");
  const isWeb = Boolean(window.__PLP_WEB_SERVER__);
  const loginScreen = document.getElementById("login-screen");
  if (loginScreen) loginScreen.classList.remove("active");
  const status = document.getElementById("login-status");
  const splashSubtitle = document.querySelector("#splash-screen .splash-subtitle");
  try {
    let boot = null;
    let opts = null;
    const maxAttempts = isWeb ? 6 : 1;
    for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
      try {
        boot = await window.pywebview.api.get_onboarding_status();
        opts = await window.pywebview.api.get_login_options();
        if (boot && boot.ok !== false && opts && opts.ok !== false) {
          break;
        }
      } catch (err) {
        boot = { ok: false, message: String(err || "") };
        opts = { ok: false, message: String(err || "") };
      }
      if (attempt < maxAttempts - 1) {
        if (splashSubtitle) {
          splashSubtitle.textContent = attempt === 0
            ? "Connecting to server..."
            : `Waking backend server (${attempt + 1}/${maxAttempts})...`;
        }
        await new Promise((r) => setTimeout(r, 1500));
      }
    }

    if (isWeb && (!opts || opts.ok === false) && (!boot || boot.ok === false)) {
      if (loginScreen) loginScreen.classList.remove("active");
      if (splashSubtitle) {
        splashSubtitle.textContent = "Backend server unreachable right now. Wait a few seconds and refresh the page.";
      }
      if (status) {
        status.textContent = "Backend server unreachable.";
      }
      return false;
    }

    applyLoginOptions(opts || {});
    const authRequired = Boolean(opts && opts.auth_enabled === true);
    if (boot && boot.needs_onboarding && (!isWeb || authRequired)) {
      await showSetupWizard();
      return true;
    }
    if (!authRequired) {
      currentUser = { id: 0, username: "local", role: "admin", must_change_password: false };
      if (loginScreen) loginScreen.classList.remove("active");
      document.body.classList.remove("app-locked");
      await loadDefs();
      await loadPacks();
      applyRoleUi();
      await loadSettingsTab();
      showTab("patient", "Enter Patient Details");
      if (status) status.textContent = "Password disabled. Opened directly.";
      triggerAutoUpdateWorkflow();
      return true;
    }
    if (loginScreen) loginScreen.classList.add("active");
    await syncDeviceOnStartWithRetry();
    if (status) {
      status.textContent = "Enter your credentials to login.";
    }
    return true;
  } catch (e) {
    if (!isWeb && loginScreen) loginScreen.classList.add("active");
    if (isWeb && splashSubtitle) {
      splashSubtitle.textContent = "Connection error. Please refresh the page.";
    }
    if (status) status.textContent = "Bootstrap failed.";
    return !isWeb;
  }
}

async function syncDeviceOnStartWithRetry(ownerName = "", labRegion = "", maxAttempts = 3) {
  if (!window.pywebview || !window.pywebview.api) return { ok: false, status: "unavailable" };
  let last = null;
  for (let i = 0; i < maxAttempts; i += 1) {
    try {
      const out = await window.pywebview.api.sync_device_on_start(ownerName, labRegion);
      last = out || null;
      if (out && out.ok) return out;
    } catch (e) {
      last = { ok: false, status: "error", message: String(e || "") };
    }
    await new Promise((r) => setTimeout(r, 900));
  }
  return last || { ok: false, status: "failed", message: "Device sync failed." };
}

async function syncDeviceNowFromSettings() {
  if (!window.pywebview || !window.pywebview.api) return;
  const status = document.getElementById("set-license-status");
  const ownerName = document.getElementById("set-owner-name")?.value || "";
  const labRegion = document.getElementById("set-lab-region")?.value || "";
  if (status) status.textContent = "Syncing device with server...";
  const out = await syncDeviceOnStartWithRetry(ownerName, labRegion, 3);
  if (status) {
    status.textContent = out && out.ok
      ? "Device synced successfully."
      : `Device sync failed: ${(out && out.message) || "Check internet/server and retry."}`;
  }
}

function applyLoginOptions(opts) {
  const allowSetup = !!opts.allow_setup_admin;
  const allowRecover = !!opts.allow_recover_admin;
  const setupBtn = document.getElementById("btn-setup-admin");
  const recoverBtn = document.getElementById("btn-forgot-password");
  if (setupBtn) setupBtn.style.display = allowSetup ? "inline-flex" : "none";
  if (recoverBtn) recoverBtn.style.display = allowRecover ? "inline-flex" : "none";
  const startupTheme = normalizeTheme(opts.theme || getStoredTheme());
  applyTheme(startupTheme);
  storeTheme(startupTheme);
  currentLicense = normalizeLicense(opts.license || null);
  applyLicenseUi();
  const authSelect = document.getElementById("user-auth-required");
  if (authSelect) authSelect.value = opts.auth_enabled === false ? "false" : "true";
}

async function setupFirstAdmin() {
  await showSetupWizard();
}

async function refreshLicenseStatus() {
  if (!window.pywebview || !window.pywebview.api) return;
  try {
    const out = await window.pywebview.api.get_license_status();
    currentLicense = normalizeLicense((out && out.license) || null);
    applyLicenseUi();
    applyRoleUi();
  } catch (_) {}
}

async function activateLicenseFromInput(inputId, statusId) {
  if (!window.pywebview || !window.pywebview.api) return;
  const input = document.getElementById(inputId);
  const status = document.getElementById(statusId);
  if (Date.now() < licenseCooldownUntil) {
    if (status) status.textContent = `Rate limited. Retry in ${_formatCooldown((licenseCooldownUntil - Date.now()) / 1000)}.`;
    return;
  }
  const key = (input?.value || "").trim();
  if (!key) {
    if (status) status.textContent = "Paste license key first.";
    return;
  }
  const out = await window.pywebview.api.activate_license(key);
  const ok = Boolean(out && out.ok);
  currentLicense = normalizeLicense((out && out.license) || null);
  applyLicenseUi();
  applyRoleUi();
  if (ok) {
    setLicenseCooldown(0);
    if (status) status.textContent = "License activated successfully.";
  } else {
    const rate = Number((out && out.retry_after) || 0);
    const parsed = _parseRateLimitMeta((out && out.message) || "");
    const retryAfter = rate > 0 ? rate : parsed.retryAfter;
    if (retryAfter > 0) {
      setLicenseCooldown(retryAfter);
      if (status) status.textContent = `Rate limited. Retry in ${_formatCooldown(retryAfter)}.`;
    } else if (status) {
      if (parsed.message && parsed.message !== (out && out.message)) {
        status.textContent = parsed.message;
      } else {
        status.textContent = (out && out.message) || "License activation failed.";
      }
    }
  }
  if (input) input.value = "";
}

async function validateLicenseOnline(statusId) {
  if (!window.pywebview || !window.pywebview.api) return;
  const status = document.getElementById(statusId);
  const out = await window.pywebview.api.validate_license_online();
  const ok = Boolean(out && out.ok);
  currentLicense = normalizeLicense((out && out.license) || null);
  applyLicenseUi();
  applyRoleUi();
  if (status) status.textContent = ok ? "Online validation successful." : ((out && out.message) || "Online validation failed.");
}

async function renewLicenseOnline(statusId, daysId = "") {
  if (!window.pywebview || !window.pywebview.api) return;
  const status = document.getElementById(statusId);
  const days = Number(document.getElementById(daysId)?.value || "30");
  const out = await window.pywebview.api.renew_license_online(days);
  const ok = Boolean(out && out.ok);
  currentLicense = normalizeLicense((out && out.license) || null);
  applyLicenseUi();
  applyRoleUi();
  if (status) status.textContent = ok ? "License renewed successfully." : ((out && out.message) || "Renew failed.");
}

async function suspendLicenseOnline(statusId) {
  if (!window.pywebview || !window.pywebview.api) return;
  const status = document.getElementById(statusId);
  const out = await window.pywebview.api.suspend_license_online();
  const ok = Boolean(out && out.ok);
  currentLicense = normalizeLicense((out && out.license) || null);
  applyLicenseUi();
  applyRoleUi();
  if (status) status.textContent = ok ? "License suspended." : ((out && out.message) || "Suspend failed.");
}

function showRecoverScreen() {
  const login = document.getElementById("login-screen");
  const recover = document.getElementById("recover-screen");
  if (login) login.classList.remove("active");
  if (recover) recover.classList.add("active");
}

function showLoginScreen() {
  const login = document.getElementById("login-screen");
  const recover = document.getElementById("recover-screen");
  if (recover) recover.classList.remove("active");
  if (login) login.classList.add("active");
}

async function browseRecoveryKeyFile() {
  if (!window.pywebview || !window.pywebview.api) return;
  const res = await window.pywebview.api.choose_recovery_key_file();
  const fileEl = document.getElementById("recovery-key-file");
  const contentEl = document.getElementById("recovery-key-content");
  const statusEl = document.getElementById("recovery-status");
  if (res && res.ok) {
    if (fileEl) fileEl.value = res.path || "";
    if (contentEl && !contentEl.value.trim()) contentEl.value = res.key_content || "";
    try {
      const obj = JSON.parse(res.key_content || "{}");
      const u = document.getElementById("recovery-username");
      if (u && obj && typeof obj.username === "string" && !u.value.trim()) {
        u.value = obj.username;
      }
    } catch (_) {}
    if (statusEl) statusEl.textContent = "Recovery key loaded.";
  } else if (statusEl) {
    statusEl.textContent = (res && res.message) ? res.message : "Recovery key load cancelled.";
  }
}

async function recoverAdminPassword() {
  const status = document.getElementById("recovery-status");
  const keyContent = (document.getElementById("recovery-key-content")?.value || "").trim();
  const username = (document.getElementById("recovery-username")?.value || "").trim();
  const newPass = document.getElementById("recovery-new-password")?.value || "";
  const confirmPass = document.getElementById("recovery-confirm-password")?.value || "";
  if (!keyContent) {
    if (status) status.textContent = "Paste recovery key content or load a key file.";
    return;
  }
  if (!newPass || newPass.length < 6) {
    if (status) status.textContent = "New password must be at least 6 characters.";
    return;
  }
  if (newPass !== confirmPass) {
    if (status) status.textContent = "Password confirmation does not match.";
    return;
  }
  try {
    const res = await window.pywebview.api.recover_user_with_key(keyContent, newPass, username);
    if (res && res.ok) {
      if (status) status.textContent = "Password reset successful. Redirecting to login...";
      const loginStatus = document.getElementById("login-status");
      if (loginStatus) loginStatus.textContent = `Password reset for user: ${res.username}`;
      const userEl = document.getElementById("login-username");
      if (userEl) userEl.value = res.username || "admin";
      const c1 = document.getElementById("recovery-key-content");
      const c2 = document.getElementById("recovery-username");
      const c3 = document.getElementById("recovery-new-password");
      const c4 = document.getElementById("recovery-confirm-password");
      const c5 = document.getElementById("recovery-key-file");
      if (c1) c1.value = "";
      if (c2) c2.value = "";
      if (c3) c3.value = "";
      if (c4) c4.value = "";
      if (c5) c5.value = "";
      setTimeout(() => showLoginScreen(), 500);
    } else if (status) {
      status.textContent = (res && res.message) ? res.message : "Reset failed.";
    }
  } catch (e) {
    if (status) status.textContent = `Reset failed: ${e}`;
  }
}

function setWizardStatus(msg) {
  const el = document.getElementById("wizard-status");
  if (el) el.textContent = msg || "";
}

function renderWizardStep() {
  const steps = [1, 2, 3, 4, 5, 6];
  steps.forEach((s) => {
    const el = document.getElementById(`wizard-step-${s}`);
    if (el) el.style.display = s === wizardStep ? "block" : "none";
  });
  const title = document.getElementById("wizard-title");
  if (title) {
    const names = {
      1: "Welcome to Path Lab Pro",
      2: "Generate Lab Reports",
      3: "Cloud Backup Mode",
      4: "Clinic Details",
      5: "Test Master Setup",
      6: "Admin Sign-up",
    };
    title.textContent = names[wizardStep] || "Setup";
  }
  const counter = document.getElementById("wizard-slide-counter");
  if (counter) counter.textContent = `${wizardStep} / ${steps.length}`;
  const dots = Array.from(document.querySelectorAll("#wizard-dots span"));
  dots.forEach((dot, idx) => {
    dot.classList.toggle("active", idx + 1 === wizardStep);
    dot.classList.toggle("done", idx + 1 < wizardStep);
  });
  const prev = document.getElementById("wiz-prev");
  if (prev) prev.disabled = wizardStep <= 1;
  const next = document.getElementById("wiz-next");
  if (next) {
    if (wizardStep === 1) next.textContent = "Get Started";
    else if (wizardStep >= steps.length) next.textContent = "Finish Setup";
    else next.textContent = "Next";
  }
}

function renderTestMasterTable(rows, tableId) {
  const tbody = document.querySelector(`${tableId} tbody`);
  if (!tbody) return;
  tbody.innerHTML = "";
  (rows || []).forEach((r) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${r.test_name || r.test_key}</td>
      <td><input data-master-key="${r.test_key}" data-field="lower_limit" value="${r.lower_limit ?? ""}" /></td>
      <td><input data-master-key="${r.test_key}" data-field="upper_limit" value="${r.upper_limit ?? ""}" /></td>
      <td><input data-master-key="${r.test_key}" data-field="rate" value="${r.rate ?? 0}" /></td>
      <td><input data-master-key="${r.test_key}" data-field="unit" value="${r.unit ?? ""}" /></td>
    `;
    tbody.appendChild(tr);
  });
}

function collectTestMasterFromTable(tableId, baseRows) {
  const rowsByKey = {};
  (baseRows || []).forEach((r) => {
    rowsByKey[r.test_key] = { ...r };
  });
  document.querySelectorAll(`${tableId} [data-master-key]`).forEach((el) => {
    const key = el.dataset.masterKey;
    const field = el.dataset.field;
    if (!rowsByKey[key]) rowsByKey[key] = { test_key: key, test_name: key };
    let val = el.value;
    if (field === "lower_limit" || field === "upper_limit" || field === "rate") {
      val = val === "" ? null : Number(val);
      if (Number.isNaN(val)) val = null;
    }
    rowsByKey[key][field] = val;
  });
  return Object.values(rowsByKey);
}

function refreshRateMap(rows) {
  testMasterRateMap = {};
  (rows || []).forEach((r) => {
    testMasterRateMap[r.test_key] = Number(r.rate || 0);
  });
  updateGenerateAmount();
}

async function preloadTestMasterRates() {
  if (!window.pywebview || !window.pywebview.api) return;
  try {
    const res = await window.pywebview.api.get_test_master_setup();
    if (res && res.ok) {
      testMasterRows = res.rows || [];
      refreshRateMap(testMasterRows);
    }
  } catch (_) {}
}

async function showSetupWizard() {
  wizardActive = true;
  wizardStep = 1;
  document.body.classList.add("app-locked");
  const wiz = document.getElementById("setup-wizard");
  if (wiz) wiz.style.display = "flex";
  const login = document.getElementById("login-screen");
  if (login) login.classList.remove("active");
  const clinic = await window.pywebview.api.get_settings();
  if (clinic && clinic.ok !== false) {
    const n = document.getElementById("wiz-clinic-name");
    const o = document.getElementById("wiz-owner-name");
    const e = document.getElementById("wiz-license-email");
    const r = document.getElementById("wiz-lab-region");
    const a = document.getElementById("wiz-clinic-address");
    const p = document.getElementById("wiz-clinic-phone");
    if (n) n.value = clinic.clinic_name || "";
    if (o) o.value = clinic.owner_name || "";
    if (e) e.value = clinic.license_email || "";
    if (r) r.value = clinic.lab_region || "";
    if (a) a.value = clinic.clinic_address || "";
    if (p) p.value = clinic.clinic_phone || "";
  }
  const adminUser = document.getElementById("wiz-admin-user");
  if (adminUser && !adminUser.value.trim()) adminUser.value = "admin";
  const tm = await window.pywebview.api.get_test_master_setup();
  if (tm && tm.ok) {
    testMasterRows = tm.rows || [];
    renderTestMasterTable(testMasterRows, "#wiz-test-master-table");
    refreshRateMap(testMasterRows);
  }
  renderWizardStep();
  setWizardStatus("");
}

async function wizardPrev() {
  if (wizardStep > 1) {
    wizardStep -= 1;
    renderWizardStep();
  }
}

async function wizardNext() {
  try {
    if (wizardStep === 1) {
      wizardStep = 2;
      renderWizardStep();
      return;
    }
    if (wizardStep === 2) {
      wizardStep = 3;
      renderWizardStep();
      return;
    }
    if (wizardStep === 3) {
      wizardStep = 4;
      renderWizardStep();
      return;
    }
    if (wizardStep === 4) {
      const clinicName = document.getElementById("wiz-clinic-name")?.value || "";
      const ownerName = document.getElementById("wiz-owner-name")?.value || "";
      const licenseEmail = document.getElementById("wiz-license-email")?.value || "";
      const labRegion = document.getElementById("wiz-lab-region")?.value || "";
      if (!clinicName.trim()) {
        setWizardStatus("Clinic name is required.");
        return;
      }
      if (!licenseEmail.trim()) {
        setWizardStatus("Email is required.");
        return;
      }
      await window.pywebview.api.save_onboarding_clinic({
        clinic_name: clinicName,
        owner_name: ownerName,
        license_email: licenseEmail,
        lab_region: labRegion,
        clinic_address: document.getElementById("wiz-clinic-address")?.value || "",
        clinic_phone: document.getElementById("wiz-clinic-phone")?.value || "",
      });
      wizardStep = 5;
      renderWizardStep();
      return;
    }
    if (wizardStep === 5) {
      const rows = collectTestMasterFromTable("#wiz-test-master-table", testMasterRows);
      const out = await window.pywebview.api.save_test_master_setup(rows);
      if (!out || !out.ok) {
        setWizardStatus((out && out.message) ? out.message : "Unable to save test master.");
        return;
      }
      testMasterRows = rows;
      refreshRateMap(rows);
      wizardStep = 6;
      renderWizardStep();
      return;
    }
    const username = document.getElementById("wiz-admin-user")?.value || "";
    const password = document.getElementById("wiz-admin-pass")?.value || "";
    const passwordConfirm = document.getElementById("wiz-admin-pass-confirm")?.value || "";
    const recovery = document.getElementById("wiz-admin-recovery")?.value || "";
    if (password !== passwordConfirm) {
      setWizardStatus("Admin password and confirm password do not match.");
      return;
    }
    const res = await window.pywebview.api.setup_first_admin(username, password, recovery);
    const msg = (res && res.message) ? String(res.message) : "";
    const alreadyExists = msg.toLowerCase().includes("users already exist");
    if (!res || !res.ok) {
      if (!alreadyExists) {
        setWizardStatus(msg || "Admin setup failed.");
        return;
      }
    }
    await window.pywebview.api.complete_onboarding();
    const syncRes = await syncDeviceOnStartWithRetry(
      document.getElementById("wiz-owner-name")?.value || "",
      document.getElementById("wiz-lab-region")?.value || ""
    );
    if (!syncRes || !syncRes.ok) {
      setWizardStatus((syncRes && syncRes.message) || "Device registration failed. Check internet and retry.");
      return;
    }
    wizardActive = false;
    document.getElementById("setup-wizard").style.display = "none";
    document.body.classList.add("app-locked");
    document.getElementById("login-screen").classList.add("active");
    setWizardStatus("");
    const status = document.getElementById("login-status");
    if (status) status.textContent = "Setup complete. Please login.";
    const lu = document.getElementById("login-username");
    if (lu) lu.value = username;
  } catch (e) {
    setWizardStatus(`Wizard error: ${e}`);
  }
}

async function loginNow() {
  const status = document.getElementById("login-status");
  const username = document.getElementById("login-username")?.value || "";
  const password = document.getElementById("login-password")?.value || "";
  const remember = document.getElementById("login-remember")?.checked;
  if (!username || !password) {
    if (status) status.textContent = "Enter username and password.";
    return;
  }
  try {
    const res = await window.pywebview.api.login(username, password);
    if (!res.ok) {
      if (status) status.textContent = res.message || "Login failed.";
      return;
    }
    authToken = res.token;
    currentUser = res.user;
    if (remember) {
      storeLoginUser(username);
    } else {
      storeLoginUser("");
    }
    await refreshLicenseStatus();
    applyRoleUi();
    const loginScreen = document.getElementById("login-screen");
    if (loginScreen) loginScreen.classList.remove("active");
    document.body.classList.remove("app-locked");
    if (status) status.textContent = "";
    if (currentUser && currentUser.must_change_password) {
      showStatus("Please change admin temporary password from User Management.");
    }
    await preloadTestMasterRates();
    window.pywebview.api.sync_device_on_start().catch(() => {});
    showTab("patient", "Enter Patient Details");
    triggerAutoUpdateWorkflow();
  } catch (e) {
    if (status) status.textContent = `Login failed: ${e}`;
  }
}

function bindUi() {
  tabs.forEach((btn) => {
    btn.onclick = () => showTab(btn.dataset.tab, btn.textContent);
  });
  const nextTests = document.getElementById("next-tests");
  if (nextTests) nextTests.onclick = () => showTab("tests", "Select Tests");
  const genFromTests = document.getElementById("generate-from-tests");
  if (genFromTests) {
    genFromTests.onclick = () => {
      showTab("generate", "Generate Report");
      genLog.textContent = "Review comments (Yes/No) and click Generate.";
    };
  }
  const addCustom = document.getElementById("add-custom");
  if (addCustom) {
    addCustom.onclick = () => {
      const row = document.createElement("div");
      row.className = "custom-row";
      row.innerHTML = `<input placeholder="Custom Test" />
                       <input placeholder="Value" />
                       <input placeholder="Unit" />
                       <button class="ghost small">Delete</button>`;
      row.querySelector("button").onclick = () => row.remove();
      if (customList) customList.appendChild(row);
    };
  }
  const btnGenerate = document.getElementById("btn-generate");
  if (btnGenerate) btnGenerate.onclick = generate;
  const btnPrint = document.getElementById("btn-print");
  if (btnPrint) btnPrint.onclick = () => onPrint();
  const btnOpenFolder = document.getElementById("btn-open-folder");
  if (btnOpenFolder) {
    btnOpenFolder.onclick = () => window.pywebview.api.open_reports_folder();
  }
  const btnOpenReport = document.getElementById("btn-open-report");
  if (btnOpenReport) {
    btnOpenReport.onclick = () => {
      const mode = document.getElementById("open-report-mode")?.value || "docx";
      if (window.pywebview?.api?.open_report_variant) return window.pywebview.api.open_report_variant(mode);
      return window.pywebview.api.open_report();
    };
  }
  const btnClear = document.getElementById("btn-clear");
  if (btnClear) btnClear.onclick = () => clearAll();

  const btnPreviewZoomIn = document.getElementById("preview-zoom-in");
  if (btnPreviewZoomIn) btnPreviewZoomIn.onclick = () => {
    previewZoom += 0.1;
    applyPreviewZoom();
  };
  const btnPreviewZoomOut = document.getElementById("preview-zoom-out");
  if (btnPreviewZoomOut) btnPreviewZoomOut.onclick = () => {
    previewZoom -= 0.1;
    applyPreviewZoom();
  };
  const btnPreviewFit = document.getElementById("preview-fit");
  if (btnPreviewFit) btnPreviewFit.onclick = () => fitPreviewToWidth();
  const btnPreviewPrint = document.getElementById("preview-print");
  if (btnPreviewPrint) btnPreviewPrint.onclick = () => onPrint();
  const btnPreviewModeDocx = document.getElementById("preview-mode-docx");
  if (btnPreviewModeDocx) btnPreviewModeDocx.onclick = () => setPreviewMode("docx");
  const btnPreviewModeColored = document.getElementById("preview-mode-colored");
  if (btnPreviewModeColored) btnPreviewModeColored.onclick = () => setPreviewMode("colored");
  updatePreviewModeButtons();
  
  const clearSearch = document.getElementById("clear-search");
  if (clearSearch) {
    clearSearch.onclick = () => {
      const searchInput = document.getElementById("test-search");
      if (searchInput) {
        searchInput.value = "";
        renderCards("");
      }
    };
  }
  const packSearch = document.getElementById("pack-search");
  if (packSearch) {
    packSearch.addEventListener("input", (e) => {
      packSearchValue = e.target.value || "";
      renderPackCards();
    });
  }
  const clearPackSearch = document.getElementById("clear-pack-search");
  if (clearPackSearch) {
    clearPackSearch.onclick = () => {
      const input = document.getElementById("pack-search");
      if (input) input.value = "";
      packSearchValue = "";
      renderPackCards();
    };
  }
  const btnOpenPackManager = document.getElementById("btn-open-pack-manager");
  if (btnOpenPackManager) btnOpenPackManager.onclick = () => openPackManager();
  const packAdminSearch = document.getElementById("pack-admin-search");
  if (packAdminSearch) {
    packAdminSearch.addEventListener("input", (e) => {
      packAdminSearchValue = e.target.value || "";
      renderPackAdminList();
    });
  }
  const packAdminNew = document.getElementById("pack-admin-new");
  if (packAdminNew) packAdminNew.onclick = () => setActivePack(null);
  const packClose = document.getElementById("pack-close");
  if (packClose) {
    packClose.onclick = () => {
      const modal = document.getElementById("pack-manager-modal");
      if (modal) modal.style.display = "none";
    };
  }
  const packSave = document.getElementById("pack-save");
  if (packSave) packSave.onclick = () => savePackNow();
  const packDisable = document.getElementById("pack-disable");
  if (packDisable) packDisable.onclick = () => disablePackNow();
  const packAutoPrice = document.getElementById("pack-auto-price");
  if (packAutoPrice) {
    packAutoPrice.addEventListener("change", () => updatePackPriceIfAuto());
  }
  const packTestSearch = document.getElementById("pack-test-search");
  if (packTestSearch) {
    packTestSearch.addEventListener("input", () => renderPackTestList());
  }
  const packTestList = document.getElementById("pack-test-list");
  if (packTestList) {
    packTestList.addEventListener("change", () => updatePackPriceIfAuto());
  }
  document.querySelectorAll(".tests-toggle-btn").forEach((btn) => {
    btn.onclick = () => showTestsSubtab(btn.dataset.testsTab || "individual");
  });
  const btnClearSelected = document.getElementById("btn-clear-selected");
  if (btnClearSelected) btnClearSelected.onclick = () => clearAllSelected();
  ["wa-access-token", "wa-phone-number-id", "wa-business-account-id", "wa-api-version", "wa-country-code"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("input", () => { waFormDirty = true; });
  });
  ["wa-enabled", "wa-auto-send"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("change", () => { waFormDirty = true; });
  });
  const btnSaveSettings = document.getElementById("btn-save-settings");
  if (btnSaveSettings) btnSaveSettings.onclick = () => saveSettingsTab();
  const btnSaveClinic = document.getElementById("btn-save-clinic");
  if (btnSaveClinic) btnSaveClinic.onclick = () => saveClinicSettings();
  const btnSavePrinter = document.getElementById("btn-save-printer");
  if (btnSavePrinter) btnSavePrinter.onclick = () => savePrinterSettings();
  const btnSaveLab = document.getElementById("btn-save-lab");
  if (btnSaveLab) btnSaveLab.onclick = () => saveLabSettings();
  const btnSavePaths = document.getElementById("btn-save-paths");
  if (btnSavePaths) btnSavePaths.onclick = () => savePathSettings();
  const btnRefreshPrinters = document.getElementById("btn-refresh-printers");
  if (btnRefreshPrinters) btnRefreshPrinters.onclick = () => loadPrinters();
  const btnTestPrinter = document.getElementById("btn-test-printer");
  if (btnTestPrinter) btnTestPrinter.onclick = () => testSelectedPrinter();
  const btnBrowseOutput = document.getElementById("btn-browse-output");
  if (btnBrowseOutput) btnBrowseOutput.onclick = () => browseFolderInto("set-output-dir");
  const btnBrowseArchive = document.getElementById("btn-browse-archive");
  if (btnBrowseArchive) btnBrowseArchive.onclick = () => browseFolderInto("set-archive-dir");
  const btnBrowseDb = document.getElementById("btn-browse-db");
  if (btnBrowseDb) btnBrowseDb.onclick = () => browseDbInto("set-db-path");
  const btnReloadSettings = document.getElementById("btn-reload-settings");
  if (btnReloadSettings) btnReloadSettings.onclick = () => loadSettingsTab();
  const btnCtBrowse = document.getElementById("btn-ct-browse");
  if (btnCtBrowse) btnCtBrowse.onclick = () => browseCustomTemplate();
  const btnCtBrowseColored = document.getElementById("btn-ct-browse-colored");
  if (btnCtBrowseColored) btnCtBrowseColored.onclick = () => browseCustomColoredTemplate();
  const btnCtScan = document.getElementById("btn-ct-scan");
  if (btnCtScan) btnCtScan.onclick = () => scanCustomTemplateNow();
  const btnCtAddField = document.getElementById("btn-ct-add-field");
  if (btnCtAddField) btnCtAddField.onclick = () => addCustomFieldRow();
  const btnCtSave = document.getElementById("btn-ct-save");
  if (btnCtSave) btnCtSave.onclick = () => saveCustomTestNow();
  const btnCtRefresh = document.getElementById("btn-ct-refresh");
  if (btnCtRefresh) btnCtRefresh.onclick = () => loadCustomTests();
  const btnUpdSaveSettings = document.getElementById("btn-upd-save-settings");
  if (btnUpdSaveSettings) btnUpdSaveSettings.onclick = () => saveUpdateSettingsNow();
  const btnUpdCheck = document.getElementById("btn-upd-check");
  if (btnUpdCheck) btnUpdCheck.onclick = () => checkUpdatesNow();
  const btnUpdDownload = document.getElementById("btn-upd-download");
  if (btnUpdDownload) btnUpdDownload.onclick = () => downloadUpdateNow();
  const btnUpdBrowser = document.getElementById("btn-upd-browser");
  if (btnUpdBrowser) {
    btnUpdBrowser.onclick = () => {
      if (window.pywebview && window.pywebview.api && window.pywebview.api.open_version_browser) {
        window.pywebview.api.open_version_browser();
      }
    };
  }
  const setTheme = document.getElementById("set-theme");
  if (setTheme) {
    setTheme.addEventListener("change", () => applyTheme(setTheme.value));
  }
  const btnSaveTheme = document.getElementById("btn-save-theme");
  if (btnSaveTheme) btnSaveTheme.onclick = () => saveThemeSetting();
  const btnSaveRecoverySecret = document.getElementById("btn-save-recovery-secret");
  if (btnSaveRecoverySecret) btnSaveRecoverySecret.onclick = () => saveRecoverySecret();
  const printLatest = document.getElementById("print-latest");
  if (printLatest) printLatest.onclick = () => onPrint();
  const statusClose = document.getElementById("status-close");
  if (statusClose) {
    statusClose.onclick = () => {
      document.getElementById("status-modal").style.display = "none";
    };
  }
  const statusOpen = document.getElementById("status-open");
  if (statusOpen) {
    statusOpen.onclick = async () => {
      await window.pywebview.api.open_report();
    };
  }
  const statusFolder = document.getElementById("status-folder");
  if (statusFolder) {
    statusFolder.onclick = async () => {
      await window.pywebview.api.open_reports_folder();
    };
  }
  document.querySelectorAll('input[name="comment-mode"]').forEach((el) => {
    el.addEventListener("change", renderGenerateComments);
  });
  const btnLogin = document.getElementById("btn-login");
  if (btnLogin) btnLogin.onclick = () => loginNow();
  const btnSetupAdmin = document.getElementById("btn-setup-admin");
  if (btnSetupAdmin) btnSetupAdmin.onclick = () => setupFirstAdmin();
  const btnActivateLicense = document.getElementById("btn-activate-license");
  if (btnActivateLicense) {
    btnActivateLicense.onclick = () => activateLicenseFromInput("login-license-key", "license-status");
  }
  const btnSetActivateLicense = document.getElementById("btn-set-activate-license");
  if (btnSetActivateLicense) {
    btnSetActivateLicense.onclick = () => activateLicenseFromInput("set-license-key", "set-license-status");
  }
  const btnSyncDeviceNow = document.getElementById("btn-sync-device-now");
  if (btnSyncDeviceNow) {
    btnSyncDeviceNow.onclick = () => syncDeviceNowFromSettings();
  }
  const btnDriveConnect = document.getElementById("btn-drive-connect");
  if (btnDriveConnect) btnDriveConnect.onclick = () => connectDriveNow();
  const btnDriveRefresh = document.getElementById("btn-drive-refresh");
  if (btnDriveRefresh) btnDriveRefresh.onclick = () => loadDriveStatus();
  const btnDriveCreds = document.getElementById("btn-drive-credentials");
  if (btnDriveCreds) btnDriveCreds.onclick = () => chooseDriveCredentials();
  const btnDriveUpload = document.getElementById("btn-drive-upload");
  if (btnDriveUpload) btnDriveUpload.onclick = () => uploadDriveNow();
  const btnDriveCopyLink = document.getElementById("btn-drive-copy-link");
  if (btnDriveCopyLink) btnDriveCopyLink.onclick = () => copyDriveLinkNow();
  const btnDriveOpenLink = document.getElementById("btn-drive-open-link");
  if (btnDriveOpenLink) btnDriveOpenLink.onclick = () => openDriveLinkNow();
  const btnDriveRetry = document.getElementById("btn-drive-retry");
  if (btnDriveRetry) btnDriveRetry.onclick = () => retryDriveQueue();
  const btnDriveGoGenerate = document.getElementById("btn-drive-go-generate");
  if (btnDriveGoGenerate) btnDriveGoGenerate.onclick = () => showTab("generate", "Generate Report");
  const btnDriveSyncCloud = document.getElementById("btn-drive-sync-from-cloud");
  if (btnDriveSyncCloud) btnDriveSyncCloud.onclick = () => syncReportsFromDriveNow();
  const btnRecentSyncDrive = document.getElementById("btn-recent-sync-drive");
  if (btnRecentSyncDrive) btnRecentSyncDrive.onclick = () => syncReportsFromDriveNow();
  const btnDriveActivityPrev = document.getElementById("drive-activity-prev");
  if (btnDriveActivityPrev) {
    btnDriveActivityPrev.onclick = async () => {
      driveActivityPage = Math.max(1, driveActivityPage - 1);
      await loadDriveStatus();
    };
  }
  const btnDriveActivityNext = document.getElementById("drive-activity-next");
  if (btnDriveActivityNext) {
    btnDriveActivityNext.onclick = async () => {
      driveActivityPage = Math.min(driveActivityTotalPages, driveActivityPage + 1);
      await loadDriveStatus();
    };
  }
  const btnWaSave = document.getElementById("btn-wa-save");
  if (btnWaSave) btnWaSave.onclick = () => saveWhatsAppSetup();
  const btnWaRefresh = document.getElementById("btn-wa-refresh");
  if (btnWaRefresh) btnWaRefresh.onclick = () => loadDispatchCenterStatus();
  const btnWaEditSetup = document.getElementById("btn-wa-edit-setup");
  if (btnWaEditSetup) {
    btnWaEditSetup.onclick = () => {
      const setupView = document.getElementById("wa-setup-view");
      if (!setupView) return;
      setupView.hidden = !setupView.hidden;
    };
  }
  const btnWaGoGenerate = document.getElementById("btn-wa-go-generate");
  if (btnWaGoGenerate) btnWaGoGenerate.onclick = () => showTab("generate", "Generate Report");
  const btnRdcWa = document.getElementById("rdc-tab-wa");
  if (btnRdcWa) btnRdcWa.onclick = () => toggleDispatchPanel("whatsapp");
  const btnRdcEmail = document.getElementById("rdc-tab-email");
  if (btnRdcEmail) btnRdcEmail.onclick = () => toggleDispatchPanel("email");
  const btnEmailSave = document.getElementById("btn-email-save");
  if (btnEmailSave) btnEmailSave.onclick = () => saveEmailSetup();
  const btnEmailRefresh = document.getElementById("btn-email-refresh");
  if (btnEmailRefresh) btnEmailRefresh.onclick = () => loadDispatchCenterStatus();
  const btnEmailEditSetup = document.getElementById("btn-email-edit-setup");
  if (btnEmailEditSetup) {
    btnEmailEditSetup.onclick = () => {
      const setupView = document.getElementById("email-setup-view");
      if (!setupView) return;
      setupView.hidden = !setupView.hidden;
    };
  }
  const btnEmailGoGenerate = document.getElementById("btn-email-go-generate");
  if (btnEmailGoGenerate) btnEmailGoGenerate.onclick = () => showTab("generate", "Generate Report");
  const btnForgotPassword = document.getElementById("btn-forgot-password");
  if (btnForgotPassword) btnForgotPassword.onclick = () => showRecoverScreen();
  const btnRecoveryBack = document.getElementById("btn-recovery-back");
  if (btnRecoveryBack) btnRecoveryBack.onclick = () => showLoginScreen();
  const btnRecoveryBrowse = document.getElementById("btn-recovery-browse");
  if (btnRecoveryBrowse) btnRecoveryBrowse.onclick = () => browseRecoveryKeyFile();
  const btnRecoverySubmit = document.getElementById("btn-recovery-submit");
  if (btnRecoverySubmit) btnRecoverySubmit.onclick = () => recoverAdminPassword();
  const btnCreateUser = document.getElementById("btn-create-user");
  if (btnCreateUser) btnCreateUser.onclick = () => createUser();
  const btnSaveUserAuth = document.getElementById("btn-save-user-auth");
  if (btnSaveUserAuth) btnSaveUserAuth.onclick = () => saveUserAuthMode();
  const btnRefreshAnalytics = document.getElementById("btn-refresh-analytics");
  if (btnRefreshAnalytics) btnRefreshAnalytics.onclick = () => loadAnalytics();
  const analyticsRange = document.getElementById("analytics-range");
  if (analyticsRange) analyticsRange.onchange = () => loadAnalytics();
  const analyticsTest = document.getElementById("analytics-test-filter");
  if (analyticsTest) analyticsTest.onchange = () => loadAnalytics();
  const analyticsTech = document.getElementById("analytics-tech-filter");
  if (analyticsTech) analyticsTech.onchange = () => loadAnalytics();
  const analyticsPay = document.getElementById("analytics-payment-filter");
  if (analyticsPay) analyticsPay.onchange = () => loadAnalytics();
  const btnCreateBackup = document.getElementById("btn-create-backup");
  if (btnCreateBackup) btnCreateBackup.onclick = () => createBackupNow();
  const btnListBackups = document.getElementById("btn-list-backups");
  if (btnListBackups) btnListBackups.onclick = () => loadBackups();
  const btnSaveBackup = document.getElementById("btn-save-backup");
  if (btnSaveBackup) btnSaveBackup.onclick = () => saveBackupSettings();
  const btnBrowseBackup = document.getElementById("btn-browse-backup");
  if (btnBrowseBackup) btnBrowseBackup.onclick = () => browseFolderInto("set-backup-dir");
  const btnChangePassword = document.getElementById("btn-change-password");
  if (btnChangePassword) btnChangePassword.onclick = () => changeMyPassword();
  const recentPrev = document.getElementById("recent-prev");
  if (recentPrev) recentPrev.onclick = () => loadRecentReports(Math.max(1, recentPage - 1));
  const recentNext = document.getElementById("recent-next");
  if (recentNext) recentNext.onclick = () => loadRecentReports(Math.min(recentTotalPages, recentPage + 1));
  const btnRevApply = document.getElementById("btn-rev-apply");
  if (btnRevApply) btnRevApply.onclick = () => loadRevenue(1);
  document.querySelectorAll(".rev-range-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".rev-range-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const rangeVal = btn.dataset.range || "30d";
      const select = document.getElementById("rev-range");
      if (select) {
        if (rangeVal === "today") {
          select.value = "custom";
          const iso = _todayIsoLocal();
          const start = document.getElementById("rev-start");
          const end = document.getElementById("rev-end");
          if (start) start.value = iso;
          if (end) end.value = iso;
        } else {
          select.value = rangeVal;
        }
      }
      loadRevenue(1);
    });
  });
  const btnRevExportCsv = document.getElementById("btn-rev-export-csv");
  if (btnRevExportCsv) {
    btnRevExportCsv.onclick = async () => {
      const out = await window.pywebview.api.export_revenue_csv(
        revRangeState.range_key,
        revRangeState.start_date,
        revRangeState.end_date
      );
      const status = document.getElementById("rev-export-status");
      if (status) status.textContent = out && out.ok ? `CSV exported: ${out.path}` : ((out && out.message) || "CSV export failed.");
    };
  }
  const btnRevExportXls = document.getElementById("btn-rev-export-xls");
  if (btnRevExportXls) {
    btnRevExportXls.onclick = async () => {
      const out = await window.pywebview.api.export_revenue_excel(
        revRangeState.range_key,
        revRangeState.start_date,
        revRangeState.end_date
      );
      const status = document.getElementById("rev-export-status");
      if (status) status.textContent = out && out.ok ? `Excel exported: ${out.path}` : ((out && out.message) || "Excel export failed.");
    };
  }
  const btnRevWeekly = document.getElementById("btn-rev-weekly-report");
  if (btnRevWeekly) btnRevWeekly.onclick = () => loadRevenue(1);
  const btnRevWhatsapp = document.getElementById("btn-rev-whatsapp");
  if (btnRevWhatsapp) btnRevWhatsapp.onclick = () => showStatus("WhatsApp summary will be available here.");
  const btnRefreshMaster = document.getElementById("btn-refresh-test-master");
  if (btnRefreshMaster) btnRefreshMaster.onclick = () => loadSettingsTestMaster();
  const btnSaveMaster = document.getElementById("btn-save-test-master");
  if (btnSaveMaster) btnSaveMaster.onclick = () => saveSettingsTestMaster();
  const btnRunWizard = document.getElementById("btn-run-setup-wizard");
  if (btnRunWizard) btnRunWizard.onclick = () => runSetupWizardAgain();
  const btnOpenTmWindow = document.getElementById("btn-open-test-master-window");
  if (btnOpenTmWindow) btnOpenTmWindow.onclick = () => openTestMasterWindow();
  const tmClose = document.getElementById("tm-close");
  if (tmClose) tmClose.onclick = () => closeTestMasterWindow();
  const tmSave = document.getElementById("tm-save");
  if (tmSave) tmSave.onclick = () => saveTestMasterWindow();
  const tmSelect = document.getElementById("tm-profile-select");
  if (tmSelect) tmSelect.onchange = () => loadTestMasterProfileDetails();
  const wizPrev = document.getElementById("wiz-prev");
  if (wizPrev) wizPrev.onclick = () => wizardPrev();
  const wizNext = document.getElementById("wiz-next");
  if (wizNext) wizNext.onclick = () => wizardNext();

  // Initialize Redesign bindings
  initSettingsPhoneUi();
  setupFieldSearch();

  const welcomeClose = document.getElementById("btn-welcome-close");
  if (welcomeClose) {
    welcomeClose.onclick = () => {
      const welcomeModal = document.getElementById("welcome-modal");
      if (welcomeModal) welcomeModal.style.display = "none";
    };
  }
}

function getPatientPayload() {
  const gender = document.querySelector('input[name="gender"]:checked')?.value || "Male";
  const doctorSelect = document.getElementById("doctor").value;
  const doctorOther = document.getElementById("doctor-other").value;
  const doctorValue = doctorSelect === "Other" ? doctorOther : doctorSelect;
  return {
    name: document.getElementById("patient-name").value,
    age: document.getElementById("age").value,
    age_unit: document.getElementById("age-unit").value,
    gender,
    doctor: doctorValue,
    collection_date: document.getElementById("collection-date").value,
    reporting_date: document.getElementById("reporting-date").value,
    whatsapp: document.getElementById("whatsapp").value,
    patient_email: document.getElementById("patient-email").value,
    comments: buildCommentsText(),
    test_comments: buildTestCommentsMap(),
    payment_mode: document.getElementById("payment").value,
  };
}

function getValuesPayload() {
  const values = {};
  fields.querySelectorAll("input[data-key]").forEach((inp) => {
    values[inp.dataset.key] = inp.value;
  });
  fields.querySelectorAll("select[data-key]").forEach((sel) => {
    values[sel.dataset.key] = sel.value;
  });
  return values;
}

function isNumericValue(val) {
  if (val === null || typeof val === "undefined") return false;
  const txt = String(val).trim();
  if (txt === "") return false;
  const num = Number(txt);
  return Number.isFinite(num);
}

function requiresNumericEntry(key, refText) {
  const k = String(key || "").trim();
  if (!k) return false;
  if (selectOptions[k]) return false;
  return Boolean(parseRefRange(refText));
}

function validateInputFields() {
  const invalidInputs = [];
  fields.querySelectorAll("input[data-key]").forEach((inp) => {
    const value = String(inp.value || "").trim();
    const needsNumeric = requiresNumericEntry(inp.dataset.key || "", inp.dataset.ref || "");
    const ok = needsNumeric ? isNumericValue(value) : value.length > 0;
    inp.classList.toggle("invalid", !ok);
    if (!ok) invalidInputs.push(inp);
  });
  return invalidInputs;
}

async function generate() {
  if (!patientComplete()) {
    genLog.textContent = "Please complete Name, Age, Gender, Doctor and Dates.";
    setGenerateState("red");
    return { ok: false, message: "Missing patient details." };
  }
  if (selected.size === 0) {
    genLog.textContent = "Please select at least one test.";
    setGenerateState("red");
    return { ok: false, message: "No tests selected." };
  }
  const invalidInputs = validateInputFields();
  if (invalidInputs.length > 0) {
    genLog.textContent = "Fill all test fields. Use numeric values where a numeric range is provided.";
    setGenerateState("red");
    showTab("tests", "Select Tests");
    const first = invalidInputs[0];
    const label = first.closest(".field-row")?.querySelector("label")?.textContent?.trim();
    const needsNumeric = requiresNumericEntry(first.dataset.key || "", first.dataset.ref || "");
    showToast(
      label
        ? needsNumeric
          ? `Enter a numeric value for ${label}.`
          : `Enter a value for ${label}.`
        : "Complete all required test fields."
    );
    invalidInputs[0].focus();
    return { ok: false, message: "Missing required values." };
  }
  const lic = normalizeLicense(currentLicense);
  const canPreview = Boolean(lic.features && lic.features.preview_enabled);
  setPreviewPanelVisible(canPreview);
  setGenerateState("orange");
  genLog.textContent = "Generating report...";
  if (canPreview) {
    setPreviewStatus("generating", "Generating...");
    setPreviewLoading(true, "Generating Report...");
  }
  const amountInput = document.getElementById("gen-total-amount");
  const amountVal = amountInput ? parseFloat(amountInput.value) : null;
  const payload = {
    patient: getPatientPayload(),
    tests: Array.from(selected),
    values: getValuesPayload(),
    use_color: document.getElementById("color-abnormal").checked,
    amount: isNaN(amountVal) ? null : amountVal,
  };
  if (!window.pywebview || !window.pywebview.api) {
    genLog.textContent = "App not ready. Please try again.";
    setGenerateState("red");
    return { ok: false, message: "App not ready." };
  }
  try {
    const res = await window.pywebview.api.generate_report(payload);
    genLog.textContent = res.message || (res.ok ? "Report generated." : "Generation failed.");
    if (res && typeof res.amount !== "undefined") {
      const amt = document.getElementById("gen-total-amount");
      if (amt) amt.value = String(res.amount);
    }
    setGenerateState(res.ok ? "green" : "red");
    lastGenerateOk = Boolean(res && res.ok);
    if (res && res.ok) {
      saveDefaultDoctor();
      saveDefaultDates();
      if (canPreview) {
        setPreviewStatus("generating", "Report ready. Preview is processing...");
        setPreviewLoading(true, "Preparing Preview...");
        startPreviewFlowBackground();
      } else {
        setPreviewPanelVisible(false);
      }
    } else {
      setPreviewStatus("error", res.message || "Generate failed");
      setPreviewLoading(false);
    }
    return res;
  } catch (err) {
    const msg = (err && err.message) ? err.message : String(err || "Unknown error");
    genLog.textContent = `Generation failed: ${msg}`;
    setGenerateState("red");
    lastGenerateOk = false;
    setPreviewStatus("error", msg);
    setPreviewLoading(false);
    return { ok: false, message: msg };
  }
}

async function syncReportsFromDriveNow() {
  if (!window.pywebview || !window.pywebview.api || !window.pywebview.api.sync_reports_from_drive_now) return;
  showToast("Syncing reports from Google Drive...");
  const res = await window.pywebview.api.sync_reports_from_drive_now();
  const msg = (res && res.message) || (res && res.ok ? "Drive sync complete." : "Drive sync failed.");
  const el = document.getElementById("drive-status-msg");
  if (el) el.textContent = msg;
  showToast(msg);
  await loadDriveStatus();
  await loadRecentReports(1);
}

async function onPrint() {
  if (!window.pywebview || !window.pywebview.api) {
    showStatus("App not ready. Please try again.", { type: "warning", title: "Print Unavailable" });
    return;
  }
  showToast(window.__PLP_WEB_SERVER__ ? "Preparing printable report..." : "Sending DOCX report to printer...");
  const res = await window.pywebview.api.print_report();
  if (res && res.ok) {
    showStatus(res.message || "Printed successfully.", { type: "print", title: res.web_mode ? "Print Ready" : "Print Sent" });
    return;
  }
  showStatus((res && res.message) || "No printer detected.", { type: "error", title: "Print Failed" });
}

async function onGenerateAndPrint() {
  const res = await generate();
  if (res && res.ok) {
    await onPrint();
  }
}

function showStatus(message, options = {}) {
  const modal = document.getElementById("status-modal");
  const titleEl = document.getElementById("status-modal-title");
  const textEl = document.getElementById("status-text");
  const shortcutsEl = document.getElementById("status-modal-shortcuts");
  const btnOpen = document.getElementById("status-open");
  const btnFolder = document.getElementById("status-folder");
  const btnClose = document.getElementById("status-close");
  const card = modal.querySelector(".modal-card");

  textEl.textContent = message;

  // Reset classes
  card.className = "modal-card";

  const type = options.type || "info"; // print, info, warning, error, success
  const title = options.title || (type === "print" ? "Print Status" : (type.charAt(0).toUpperCase() + type.slice(1)));

  if (titleEl) titleEl.textContent = title;

  if (type === "print") {
    if (shortcutsEl) shortcutsEl.style.display = "block";
    if (btnOpen) btnOpen.style.display = "inline-block";
    if (btnFolder) btnFolder.style.display = "inline-block";
    card.classList.add("modal-print");
  } else {
    if (shortcutsEl) shortcutsEl.style.display = "none";
    if (btnOpen) btnOpen.style.display = "none";
    if (btnFolder) btnFolder.style.display = "none";
    card.classList.add(`modal-${type}`);
  }

  modal.style.display = "flex";
}

async function loadRecent() {
  if (!window.pywebview || !window.pywebview.api) return;
  await window.pywebview.api.get_recent();
}

async function loadDefs() {
  if (defsLoaded) return;
  if (!window.pywebview || !window.pywebview.api) return;
  const defs = await window.pywebview.api.get_test_defs();
  if (defs && defs.ok === false) return;
  testDefs = defs || {};
  Object.keys(testDefs).forEach((key) => {
    if (tests.some((t) => t.key === key)) return;
    const rows = Array.isArray(testDefs[key]?.rows) ? testDefs[key].rows : [];
    const displayName = testDefs[key]?.display_name || key;
    tests.push({
      key,
      name: displayName,
      count: `${rows.length || 1} Test${rows.length === 1 ? "" : "s"}`,
    });
  });
  defsLoaded = true;
  renderFields();
  renderCards(document.getElementById("test-search")?.value || "");
}

function setTabStatus(key, status) {
  const btn = navByKey[key];
  if (!btn) return;
  btn.classList.remove("status-red", "status-orange", "status-green");
  btn.classList.add(`status-${status}`);
}

function setGenerateState(state) {
  generateState = state;
  setTabStatus("generate", state);
}

function clearAll() {
  if (previewRetryTimer) {
    clearTimeout(previewRetryTimer);
    previewRetryTimer = null;
  }
  if (previewStatusPollTimer) {
    clearTimeout(previewStatusPollTimer);
    previewStatusPollTimer = null;
  }
  document.getElementById("patient-name").value = "";
  document.getElementById("age").value = "";
  applyDefaultDoctor();
  ensurePatientDatesToday(true);
  manualGenderSnapshot = null;
  document.getElementById("whatsapp").value = "";
  document.getElementById("patient-email").value = "";
  const noComments = document.querySelector('input[name="comment-mode"][value="no"]');
  if (noComments) noComments.checked = true;
  if (testCommentList) testCommentList.innerHTML = "";
  document.getElementById("payment").value = "Cash";
  document.getElementById("age-unit").value = "Years";
  document.querySelector('input[name="gender"][value="Male"]').checked = true;
  document.getElementById("color-abnormal").checked = true;
  selected.clear();
  selectedCounts.clear();
  manualSelected.clear();
  selectedPacks.clear();
  customList.innerHTML = "";
  fields.innerHTML = "";
  genLog.textContent = "Ready.";
  setGenerateState("red");
  updateGenerateAmount();
  renderCards();
  renderSelectedSummary();
  renderGenerateComments();
  showTab("patient", "Enter Patient Details");
  ensurePatientDatesToday(true);
  updateStatuses();
  resetPreviewToPlaceholder();
  setPreviewPanelVisible(false);
  lastGenerateOk = false;
}

function getPreviewElements() {
  return {
    viewer: document.getElementById("preview-viewer"),
    paper: document.getElementById("preview-paper"),
    status: document.getElementById("preview-status-inline"),
    loading: document.getElementById("preview-loading"),
    progressFill: document.getElementById("preview-progress-fill"),
    progressLabel: document.getElementById("preview-progress-label"),
    zoomLabel: document.getElementById("preview-zoom-label"),
    page: document.getElementById("preview-page-indicator"),
  };
}

function updatePreviewModeButtons() {
  const btnDocx = document.getElementById("preview-mode-docx");
  const btnColored = document.getElementById("preview-mode-colored");
  if (btnDocx) btnDocx.classList.toggle("active", previewMode === "docx");
  if (btnColored) btnColored.classList.toggle("active", previewMode === "colored");
}

async function setPreviewMode(mode) {
  const normalized = String(mode || "docx").toLowerCase() === "colored" ? "colored" : "docx";
  previewMode = normalized;
  updatePreviewModeButtons();
  if (!lastGenerateOk) return;
  startPreviewFlowBackground();
}

function setPreviewStatus(type, text) {
  const { status } = getPreviewElements();
  if (!status) return;
  status.classList.remove("generating", "error");
  if (type === "generating" || type === "error") status.classList.add(type);
  status.textContent = text || "Ready";
}

function setPreviewLoading(isLoading, text) {
  const { loading } = getPreviewElements();
  if (!loading) return;
  loading.hidden = !isLoading;
  loading.style.display = isLoading ? "flex" : "none";
  const label = loading.querySelector(".preview-loading-text");
  if (label && text) label.textContent = text;
  if (!isLoading) {
    setPreviewProgress(100);
  }
}

function setPreviewProgress(progress, labelText = "") {
  const { progressFill, progressLabel } = getPreviewElements();
  const pct = Math.max(0, Math.min(100, Number(progress) || 0));
  if (progressFill) progressFill.style.width = `${pct}%`;
  if (progressLabel) progressLabel.textContent = labelText || `${Math.round(pct)}%`;
}

function updatePreviewZoomLabel() {
  const { zoomLabel } = getPreviewElements();
  if (zoomLabel) zoomLabel.textContent = `${Math.round(previewZoom * 100)}%`;
}

function applyPreviewZoom() {
  const { paper } = getPreviewElements();
  if (!paper) return;
  previewZoom = Math.max(PREVIEW_MIN_ZOOM, Math.min(PREVIEW_MAX_ZOOM, previewZoom));
  paper.style.transform = `scale(${previewZoom})`;
  updatePreviewZoomLabel();
}

function fitPreviewToWidth() {
  const { viewer } = getPreviewElements();
  if (!viewer) return;
  const available = Math.max(320, viewer.clientWidth - 40);
  previewZoom = available / PREVIEW_A4_WIDTH;
  applyPreviewZoom();
}

function buildPreviewHtml(payload) {
  const patient = (payload && payload.patient) || {};
  const values = (payload && payload.values) || {};
  const testsList = (payload && payload.tests) || [];
  const comments = (payload && payload.comments) || "";
  const testComments = (payload && payload.test_comments) || {};
  const clinicName = (document.getElementById("set-clinic-name")?.value || "Path Lab Pro") || "Path Lab Pro";

  const valuesRows = Object.keys(values).length
    ? Object.entries(values)
        .map(
          ([k, v]) =>
            `<tr><td><strong>${escapeHtml(labelMap[k] || k)}</strong></td><td>${escapeHtml(v)}</td></tr>`
        )
        .join("")
    : `<tr><td colspan="2">No values entered.</td></tr>`;

  const testNames = testsList.length
    ? testsList.map((t) => escapeHtml(getTestDisplayName(t))).join(", ")
    : "-";

  const testNotes = Object.keys(testComments).length
    ? Object.entries(testComments)
        .map(([k, v]) => `<div><strong>${escapeHtml(k)}:</strong> ${escapeHtml(v || "")}</div>`)
        .join("")
    : "";

  return `
    <div class="preview-doc-header">
      <h3>${escapeHtml(clinicName)}</h3>
    </div>
    <div class="preview-doc-section">
      <div class="preview-doc-grid">
        <div><strong>Patient Name:</strong> ${escapeHtml(patient.name || "-")}</div>
        <div><strong>Lab No:</strong> ${escapeHtml(patient.lab_number || "-")}</div>
        <div><strong>Age/Gender:</strong> ${escapeHtml(`${patient.age || "-"} ${patient.age_unit || ""}`)} / ${escapeHtml(patient.gender || "-")}</div>
        <div><strong>Doctor:</strong> ${escapeHtml(patient.doctor || "-")}</div>
        <div><strong>Collection:</strong> ${escapeHtml(patient.collection_date || "-")}</div>
        <div><strong>Reporting:</strong> ${escapeHtml(patient.reporting_date || "-")}</div>
      </div>
    </div>
    <div class="preview-doc-section">
      <h5>Selected Tests</h5>
      <div>${testNames}</div>
    </div>
    <div class="preview-doc-section">
      <h5>Entered Values</h5>
      <table class="preview-doc-table">${valuesRows}</table>
    </div>
    <div class="preview-doc-section">
      <h5>Comments</h5>
      <div>${escapeHtml(comments || "No comments")}</div>
      ${testNotes ? `<h5>Test-wise Comments</h5>${testNotes}` : ""}
    </div>
  `;
}

function resetPreviewToPlaceholder() {
  const { paper } = getPreviewElements();
  if (!paper) return;
  paper.classList.remove("is-pdf");
  paper.innerHTML = `
    <div class="preview-placeholder-inline">
      <div class="preview-placeholder-title">Live Preview</div>
      <div class="preview-placeholder-subtitle">Generate a report to see it here instantly.</div>
    </div>
  `;
  setPreviewStatus("ready", "Ready");
  setPreviewLoading(false);
  setPreviewProgress(0);
  applyPreviewZoom();
}

function renderInlinePreview(payload) {
  const { paper, page } = getPreviewElements();
  if (!paper) return;
  paper.classList.remove("preview-fade-in");
  paper.innerHTML = buildPreviewHtml(payload);
  void paper.offsetWidth;
  paper.classList.add("preview-fade-in");
  if (page) page.textContent = "Page 1 / 1";
  setPreviewStatus("ready", "Preview Ready");
  setPreviewLoading(false);
}

function toFileUrl(path) {
  const cleaned = String(path || "").trim();
  if (!cleaned) return "";
  const normalized = cleaned.replace(/\\/g, "/");
  if (normalized.startsWith("file://")) return normalized;
  return `file:///${encodeURI(normalized)}`;
}

function dataUrlToBlobUrl(dataUrl) {
  const parts = String(dataUrl || "").split(",");
  if (parts.length < 2) return "";
  const base64 = parts[1];
  try {
    const binary = atob(base64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i += 1) {
      bytes[i] = binary.charCodeAt(i);
    }
    const blob = new Blob([bytes], { type: "application/pdf" });
    if (previewBlobUrl) {
      URL.revokeObjectURL(previewBlobUrl);
    }
    previewBlobUrl = URL.createObjectURL(blob);
    return previewBlobUrl;
  } catch (_) {
    return "";
  }
}

function renderPdfPreview(pdfPath, pdfData) {
  const { paper, page } = getPreviewElements();
  if (!paper) return;
  const fileUrl = pdfData ? dataUrlToBlobUrl(pdfData) : toFileUrl(pdfPath);
  paper.classList.remove("preview-fade-in");
  paper.classList.add("is-pdf");
  if (!fileUrl) {
    renderPreviewFallback("Preview Unavailable", "Unable to open the preview file.");
    return;
  }
  paper.innerHTML = "";
  const frame = document.createElement("iframe");
  frame.className = "preview-pdf-frame";
  frame.src = fileUrl;
  frame.loading = "eager";
  frame.style.visibility = "hidden";
  let readyHandled = false;
  let quickReadyTimer = null;
  const markReady = () => {
    if (readyHandled) return;
    readyHandled = true;
    if (quickReadyTimer) {
      clearTimeout(quickReadyTimer);
      quickReadyTimer = null;
    }
    if (previewLoadTimer) {
      clearTimeout(previewLoadTimer);
      previewLoadTimer = null;
    }
    frame.style.visibility = "visible";
    setPreviewStatus("ready", "Preview Ready");
    setPreviewLoading(false);
    fitPreviewToWidth();
  };
  frame.onload = () => {
    markReady();
  };
  frame.onerror = () => {
    if (quickReadyTimer) {
      clearTimeout(quickReadyTimer);
      quickReadyTimer = null;
    }
    if (previewLoadTimer) {
      clearTimeout(previewLoadTimer);
      previewLoadTimer = null;
    }
    setPreviewStatus("error", "Preview failed.");
    setPreviewLoading(false);
    renderPreviewFallback("Preview failed.", "Open the report directly.");
  };
  paper.appendChild(frame);
  if (previewLoadTimer) clearTimeout(previewLoadTimer);
  previewLoadTimer = setTimeout(() => {
    setPreviewStatus("error", "Preview timed out.");
    setPreviewLoading(false);
    renderPreviewFallback("Preview is taking too long.", "Open the report directly.");
  }, 8000);
  if (pdfData) {
    quickReadyTimer = setTimeout(() => {
      markReady();
    }, 260);
  }
  void paper.offsetWidth;
  paper.classList.add("preview-fade-in");
  if (page) page.textContent = "PDF Preview";
  applyPreviewZoom();
}

function renderPreviewFallback(message, subtitle) {
  const { paper, page } = getPreviewElements();
  if (!paper) return;
  paper.classList.remove("preview-fade-in");
  paper.classList.remove("is-pdf");
  const title = escapeHtml(message || "Preview unavailable");
  const sub = escapeHtml(subtitle || "Open the report directly.");
  paper.innerHTML = `
    <div class="preview-placeholder-inline">
      <div class="preview-placeholder-title">${title}</div>
      <div class="preview-placeholder-subtitle">${sub}</div>
      <button class="btn-primary" id="preview-open-report">Open Report</button>
    </div>
  `;
  void paper.offsetWidth;
  paper.classList.add("preview-fade-in");
  if (page) page.textContent = "Report Preview";
  const btn = paper.querySelector("#preview-open-report");
  if (btn) {
    btn.onclick = () => {
      if (window.pywebview && window.pywebview.api) {
        window.pywebview.api.open_report();
      }
    };
  }
}

async function loadActivePreview() {
  if (!window.pywebview || !window.pywebview.api) {
    setPreviewStatus("error", "Preview not available.");
    setPreviewLoading(false);
    renderPreviewFallback("Preview not available.", "Open the report directly.");
    return false;
  }
  previewPending = true;
  const res = await window.pywebview.api.get_report_preview(previewMode);
  previewPending = false;
  if (!res || !res.ok) {
    if (res && res.code === "PREVIEW_PROCESSING") {
      const pct = Number(res.progress || 0);
      setPreviewStatus("generating", res.message || "Preview is processing...");
      setPreviewLoading(true, res.message || "Preview is processing...");
      setPreviewProgress(pct);
      return false;
    }
    const msg = (res && res.message) ? res.message : "Preview failed.";
    setPreviewStatus("error", msg);
    setPreviewLoading(false);
    renderPreviewFallback(msg, "Open the report directly.");
    return false;
  }
  renderPdfPreview(res.pdf, res.pdf_data);
  return true;
}

async function pollPreviewStatus() {
  if (!window.pywebview || !window.pywebview.api) {
    return { state: "error", message: "Preview not available." };
  }
  try {
    const out = await window.pywebview.api.get_report_preview_status(previewMode);
    if (!out || out.ok === false) {
      return { state: "error", message: (out && out.message) || "Preview status unavailable." };
    }
    const status = String(out.status || "").toLowerCase();
    const message = out.message || (previewMode === "colored" ? "Preparing Coloured PDF..." : "Preparing DOCX Preview...");
    const pct = Math.max(0, Math.min(100, Number(out.progress || 0)));
    if (status === "ready") {
      setPreviewStatus("generating", "Loading preview...");
      setPreviewLoading(true, "Loading preview...");
      setPreviewProgress(100);
      return { state: "ready" };
    }
    if (status === "error") {
      setPreviewStatus("error", message || "Preview failed.");
      setPreviewLoading(false);
      setPreviewProgress(100);
      return { state: "error", message };
    }
    setPreviewStatus("generating", message);
    setPreviewLoading(true, message);
    setPreviewProgress(pct, `${Math.round(pct)}%`);
    return { state: "processing" };
  } catch (err) {
    const msg = (err && err.message) ? err.message : String(err || "Preview status error");
    return { state: "error", message: msg };
  }
}

function startPreviewFlowBackground(maxAttempts = 20, delayMs = 700) {
  if (previewRetryTimer) {
    clearTimeout(previewRetryTimer);
    previewRetryTimer = null;
  }
  if (previewStatusPollTimer) {
    clearTimeout(previewStatusPollTimer);
    previewStatusPollTimer = null;
  }
  resetPreviewToPlaceholder();
  const title = previewMode === "colored" ? "Preparing Coloured PDF..." : "Preparing DOCX Preview...";
  setPreviewStatus("generating", title);
  setPreviewLoading(true, title);
  setPreviewProgress(4, "4%");
  let attempt = 0;
  const run = async () => {
    attempt += 1;
    const instant = await loadActivePreview();
    if (instant) {
      if (previewRetryTimer) {
        clearTimeout(previewRetryTimer);
        previewRetryTimer = null;
      }
      if (previewStatusPollTimer) {
        clearTimeout(previewStatusPollTimer);
        previewStatusPollTimer = null;
      }
      return;
    }
    const status = await pollPreviewStatus();
    if (status.state === "ready") {
      const ok = await loadActivePreview();
      if (!ok) {
        if (attempt >= maxAttempts) {
          setPreviewStatus("error", "Preview is still processing. Try again in a moment.");
          setPreviewLoading(false);
          setPreviewProgress(100);
          return;
        }
        previewStatusPollTimer = setTimeout(run, delayMs);
        return;
      }
      if (previewRetryTimer) {
        clearTimeout(previewRetryTimer);
        previewRetryTimer = null;
      }
      if (previewStatusPollTimer) {
        clearTimeout(previewStatusPollTimer);
        previewStatusPollTimer = null;
      }
      return;
    }
    if (status.state === "error") {
      renderPreviewFallback(status.message || "Preview failed.", "Open the report directly.");
      return;
    }
    if (attempt >= maxAttempts) {
      setPreviewStatus("error", "Preview is still processing. Try again in a moment.");
      setPreviewLoading(false);
      setPreviewProgress(100);
      return;
    }
    previewStatusPollTimer = setTimeout(run, Math.max(250, Math.floor(delayMs / 2)));
  };
  previewStatusPollTimer = setTimeout(run, 180);
}

function setPreviewPanelVisible(isVisible) {
  const panel = document.getElementById("report-preview-panel");
  if (panel) panel.hidden = !isVisible;
}

function patientComplete() {
  const name = document.getElementById("patient-name").value.trim();
  const age = document.getElementById("age").value.trim();
  const doctorSelect = document.getElementById("doctor").value;
  const doctorOther = document.getElementById("doctor-other").value.trim();
  const doctor = doctorSelect === "Other" ? doctorOther : doctorSelect;
  const collection = document.getElementById("collection-date").value;
  const reporting = document.getElementById("reporting-date").value;
  const gender = document.querySelector('input[name="gender"]:checked')?.value;
  return Boolean(name && age && doctor && collection && reporting && gender);
}

function updateStatuses() {
  setTabStatus("patient", patientComplete() ? "green" : "red");
  setTabStatus("tests", selected.size > 0 ? "green" : "red");
  setTabStatus("generate", generateState);
}

["patient-name", "age", "doctor", "collection-date", "reporting-date"].forEach((id) => {
  const el = document.getElementById(id);
  if (el) el.addEventListener("input", updateStatuses);
  if (el) el.addEventListener("change", updateStatuses);
});
document.querySelectorAll('input[name="gender"]').forEach((el) =>
  el.addEventListener("change", updateStatuses)
);
ensurePatientDatesToday(false);

function handleShortcuts(e) {
  if (!e || typeof e.key !== "string") return;
  const key = e.key.toLowerCase();
  if (e.ctrlKey && key === "g") {
    e.preventDefault();
    showTab("generate", "Generate Report");
    generate();
  } else if (e.ctrlKey && key === "p") {
    e.preventDefault();
    showTab("generate", "Generate Report");
    onGenerateAndPrint();
  } else if (e.ctrlKey && key === "r") {
    e.preventDefault();
    if (window.pywebview && window.pywebview.api) {
      window.pywebview.api.open_reports_folder();
    }
  } else if (e.ctrlKey && key === "u") {
    e.preventDefault();
    showTab("drive", "Upload to Drive");
    uploadDriveNow();
  } else if (e.ctrlKey && key === "n") {
    e.preventDefault();
    clearAll();
  } else if (key === "f1") {
    e.preventDefault();
    if (!document.body.classList.contains("app-locked")) {
      showTab("help", "Help Center");
    } else {
      showStatus("Login first to open Help Center.");
    }
  }
}

async function loadRecentReports(page = 1) {
  if (!window.pywebview || !window.pywebview.api) return;
  const table = document.querySelector("#recent-table tbody");
  if (!table) return;
  const res = await window.pywebview.api.get_recent_reports_page(page, recentPageSize);
  if (!res || res.ok === false) return;
  recentPage = Number(res.page || 1);
  recentTotalPages = Number(res.total_pages || 1);
  table.innerHTML = "";
  (res.rows || []).forEach((row) => {
    const tr = document.createElement("tr");
    const labTd = document.createElement("td");
    labTd.textContent = row.lab_number || "";
    tr.appendChild(labTd);

    const nameTd = document.createElement("td");
    nameTd.textContent = row.name || "";
    tr.appendChild(nameTd);

    const dateTd = document.createElement("td");
    dateTd.textContent = row.date || "";
    tr.appendChild(dateTd);

    const testsTd = document.createElement("td");
    testsTd.textContent = row.tests || "";
    tr.appendChild(testsTd);

    const actionTd = document.createElement("td");
    const actionRow = document.createElement("div");
    actionRow.className = "recent-actions";
    const path = String(row.file_path || "");
    const link = _resolveRecentDriveLink(row);
    const key = _recentUploadKey(row);
    const uploading = recentDriveUploadsInProgress.has(key);
    const whatsappNumber = String(row.whatsapp_number || "").trim();
    const patientEmail = String(row.patient_email || "").trim();

    const openBtn = document.createElement("button");
    openBtn.className = "open-link recent-open";
    openBtn.textContent = "Open";
    openBtn.onclick = async () => {
      if (!path) {
        showStatus("No file path for this report.");
        return;
      }
      const openRes = await window.pywebview.api.open_report_path(path);
      if (!openRes.ok) showStatus(openRes.message || "Failed to open report.");
    };
    actionRow.appendChild(openBtn);

    const printBtn = document.createElement("button");
    printBtn.className = "open-link recent-print";
    printBtn.textContent = "Print";
    printBtn.onclick = async () => {
      if (!path) {
        showStatus("No file path for this report.");
        return;
      }
      showStatus("Preparing print...");
      const out = await window.pywebview.api.print_report_path(path);
      if (out.ok) {
        showStatus("Sending to printer... Done.");
        setTimeout(() => {
          const modal = document.getElementById("status-modal");
          if (modal) modal.style.display = "none";
        }, 1500);
      } else {
        showStatus(out.message || "Print failed.");
      }
    };
    actionRow.appendChild(printBtn);

    if (whatsappNumber) {
      const sendWaBtn = document.createElement("button");
      sendWaBtn.className = "open-link recent-open-link";
      sendWaBtn.textContent = "Send WhatsApp";
      sendWaBtn.onclick = async () => {
        if (!path) {
          showStatus("No file path for this report.");
          return;
        }
        showStatus("Sending report on WhatsApp...");
        const out = await window.pywebview.api.send_report_path_to_whatsapp(
          path,
          whatsappNumber,
          row.name || "",
          row.lab_number || ""
        );
        showStatus((out && out.message) || "WhatsApp send finished.");
        await loadWhatsAppStatus();
      };
      actionRow.appendChild(sendWaBtn);
    }

    const sendEmailBtn = document.createElement("button");
    sendEmailBtn.className = "open-link recent-copy-link";
    sendEmailBtn.textContent = "Email";
    sendEmailBtn.onclick = async () => {
      if (!path) {
        showStatus("No file path for this report.");
        return;
      }
      const recipient = window.prompt("Enter recipient email:", patientEmail);
      if (!recipient) return;
      const out = await window.pywebview.api.send_report_path_to_email(
        path,
        recipient,
        row.name || "",
        row.lab_number || ""
      );
      showStatus((out && out.message) || "Email dispatch completed.");
      await loadDispatchCenterStatus();
    };
    actionRow.appendChild(sendEmailBtn);

    if (link) {
      const copyBtn = document.createElement("button");
      copyBtn.className = "open-link recent-copy-link";
      copyBtn.textContent = "Copy Link";
      copyBtn.onclick = async () => {
        const copied = await copyTextToClipboard(link);
        showStatus(copied ? "Report link copied." : "Unable to copy report link.");
      };
      actionRow.appendChild(copyBtn);

      const openLinkBtn = document.createElement("button");
      openLinkBtn.className = "open-link recent-open-link";
      openLinkBtn.textContent = "Open Link";
      openLinkBtn.onclick = () => window.open(link, "_blank");
      actionRow.appendChild(openLinkBtn);
    } else {
      const pushBtn = document.createElement("button");
      pushBtn.className = "open-link recent-push-drive";
      pushBtn.textContent = uploading ? "Uploading..." : "Push to Drive";
      pushBtn.disabled = uploading;
      pushBtn.onclick = async () => {
        if (!path) {
          showStatus("No file path for this report.");
          return;
        }
        if (recentDriveUploadsInProgress.has(key)) return;
        recentDriveUploadsInProgress.add(key);
        await loadRecentReports(recentPage);
        const out = await uploadReportPathToDrive(path, row.lab_number || "");
        if (out && out.ok && out.link) {
          const uploadedLink = String(out.link || "");
          if (uploadedLink) {
            const labKey = String(row.lab_number || "");
            if (labKey) recentDriveLinks.set(labKey, uploadedLink);
            if (path) recentDriveLinks.set(path, uploadedLink);
            driveLatestLink = uploadedLink;
          }
          showStatus(out.message || "Report uploaded to Google Drive.");
        } else {
          showStatus((out && out.message) || "Unable to upload report to Drive.");
        }
        recentDriveUploadsInProgress.delete(key);
        await loadDriveStatus();
        await loadRecentReports(recentPage);
      };
      actionRow.appendChild(pushBtn);
    }

    actionTd.appendChild(actionRow);
    const driveState = document.createElement("div");
    driveState.className = `recent-drive-state ${uploading ? "uploading" : (link ? "uploaded" : "pending")}`;
    driveState.textContent = uploading ? "Drive: uploading..." : (link ? "Drive: uploaded" : "Drive: not uploaded");
    actionTd.appendChild(driveState);
    tr.appendChild(actionTd);
    table.appendChild(tr);
  });
  const info = document.getElementById("recent-page-info");
  if (info) info.textContent = `Page ${recentPage} / ${recentTotalPages}`;
  const prevBtn = document.getElementById("recent-prev");
  if (prevBtn) prevBtn.disabled = recentPage <= 1;
  const nextBtn = document.getElementById("recent-next");
  if (nextBtn) nextBtn.disabled = recentPage >= recentTotalPages;
}

function _growthClass(direction) {
  if (direction === "up") return "up";
  if (direction === "down") return "down";
  return "neutral";
}

function _setGrowth(elId, label, direction) {
  const el = document.getElementById(elId);
  if (!el) return;
  el.classList.remove("up", "down", "neutral");
  el.classList.add(_growthClass(direction));
  let prefix = "";
  if (direction === "up") prefix = "↑ ";
  else if (direction === "down") prefix = "↓ ";
  el.textContent = `${prefix}${label || "-"}`;
}

function _animateKpiValue(elId, value, suffix = "") {
  const el = document.getElementById(elId);
  if (!el) return;
  const target = Number(value || 0);
  if (!Number.isFinite(target)) {
    el.textContent = String(value ?? "-");
    return;
  }
  const duration = 300;
  const start = performance.now();
  const from = Number(el.dataset.lastValue || 0);
  if (from === target) {
    el.textContent = `${target.toFixed(2)}${suffix}`;
    return;
  }
  const step = (now) => {
    const t = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - t, 3);
    const cur = from + (target - from) * eased;
    el.textContent = `${cur.toFixed(2)}${suffix}`;
    if (t < 1) requestAnimationFrame(step);
    else el.dataset.lastValue = String(target);
  };
  requestAnimationFrame(step);
}

function _renderSpark(canvasId, points) {
  const c = document.getElementById(canvasId);
  if (!c || !window.Chart) return;
  const ctx = c.getContext("2d");
  if (!ctx) return;
  if (sparkCharts[canvasId] && sparkCharts[canvasId].destroy) sparkCharts[canvasId].destroy();
  sparkCharts[canvasId] = new window.Chart(ctx, {
    type: "line",
    data: {
      labels: (points || []).map((x) => x.date || ""),
      datasets: [
        {
          data: (points || []).map((x) => Number(x.total || 0)),
          borderColor: "#5a86ff",
          borderWidth: 1.5,
          tension: 0.35,
          pointRadius: 0,
        },
      ],
    },
    options: {
      animation: { duration: 220 },
      plugins: { legend: { display: false }, tooltip: { enabled: false } },
      scales: { x: { display: false }, y: { display: false } },
      responsive: true,
      maintainAspectRatio: false,
    },
  });
}

function _renderRevenueSubtab(tabKey) {
  document.querySelectorAll(".rev-subtab").forEach((b) => {
    b.classList.toggle("active", b.dataset.revtab === tabKey);
  });
  document.querySelectorAll(".rev-subpanel").forEach((p) => {
    p.classList.toggle("active", p.dataset.revpanel === tabKey);
  });
}

async function loadRevenue(page = revTestPage) {
  if (!window.pywebview || !window.pywebview.api) return;
  revTestPage = Math.max(1, Number(page || 1));
  const rangeKey = document.getElementById("rev-range")?.value || revRangeState.range_key || "30d";
  const startDate = document.getElementById("rev-start")?.value || revRangeState.start_date || "";
  const endDate = document.getElementById("rev-end")?.value || revRangeState.end_date || "";
  const search = revSortState.search || "";
  const sort = revSortState.sort || "revenue_desc";
  revRangeState = { range_key: rangeKey, start_date: startDate, end_date: endDate };

  const res = await window.pywebview.api.get_revenue_intelligence(
    rangeKey,
    startDate,
    endDate,
    search,
    sort,
    revTestPage,
    10
  );
  if (!res || !res.ok) return;
  const d = res.data || {};
  const k = d.kpis || {};
  const o = d.overview || {};
  const growth = k.growth || {};

  const growthText = growth.label || "0.00%";
  _animateKpiValue("rev-kpi-total", k.selected_revenue || 0);
  const gEl = document.getElementById("rev-kpi-growth");
  if (gEl) gEl.textContent = growthText;
  const gStatus = document.getElementById("rev-kpi-growth-status");
  if (gStatus) {
    gStatus.classList.remove("up", "down", "neutral");
    const dir = _growthClass(growth.direction || "neutral");
    gStatus.classList.add(dir);
    gStatus.textContent = dir === "up" ? "Strong Growth" : (dir === "down" ? "Decline" : "Stable");
  }
  const testsDone = document.getElementById("rev-kpi-tests");
  if (testsDone) testsDone.textContent = String(o.total_tests || 0);
  const patients = document.getElementById("rev-kpi-patients");
  if (patients) patients.textContent = String(o.unique_patients || 0);
  _animateKpiValue("rev-kpi-avg", o.avg_rev_per_patient || 0);

  const insightBox = document.getElementById("rev-insight-banner");
  if (insightBox) {
    insightBox.innerHTML = "";
    const insights = (d.insights || []).slice(0, 3);
    if (!insights.length) {
      insightBox.textContent = "No insights available yet for this period.";
    } else {
      insights.forEach((it) => {
        const row = document.createElement("div");
        row.className = "rev-insight-item";
        row.textContent = it.text || "";
        insightBox.appendChild(row);
      });
    }
  }

  const tctx = document.getElementById("rev-combo-chart")?.getContext("2d");
  if (tctx && window.Chart) {
    if (revTrendChart && revTrendChart.destroy) revTrendChart.destroy();
    const trend = o.trend || [];
    const counts = o.daily_counts || [];
    revTrendChart = new window.Chart(tctx, {
      data: {
        labels: trend.map((x) => x.date),
        datasets: [
          {
            type: "line",
            label: "Revenue",
            data: trend.map((x) => x.total),
            borderColor: "#3f6cff",
            tension: 0.35,
            yAxisID: "y",
          },
          {
            type: "bar",
            label: "Tests",
            data: counts.map((x) => x.count),
            backgroundColor: "rgba(56,189,248,0.6)",
            yAxisID: "y1",
          },
        ],
      },
      options: {
        animation: { duration: 260 },
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            enabled: true,
            callbacks: {
              label(context) {
                const label = context.dataset.label || "";
                const value = context.raw ?? 0;
                return `${label}: ${value}`;
              },
            },
          },
        },
        layout: { padding: { left: 14, right: 12, top: 6, bottom: 6 } },
        scales: {
          x: { grid: { color: "rgba(130,140,170,0.18)" }, ticks: { maxRotation: 0, autoSkip: true } },
          y: { beginAtZero: true, position: "left", grid: { color: "rgba(130,140,170,0.18)" } },
          y1: { beginAtZero: true, position: "right", grid: { drawOnChartArea: false } },
        },
      },
    });
  }

  const byTestList = document.getElementById("rev-by-test-list");
  if (byTestList) {
    byTestList.innerHTML = "";
    const rows = (d.by_test || {}).rows || [];
    const max = Math.max(1, ...rows.map((r) => r.total_revenue || 0));
    rows.slice(0, 6).forEach((r) => {
      const row = document.createElement("div");
      row.className = "rev-break-item";
      const pct = ((r.total_revenue || 0) / max) * 100;
      row.innerHTML = `<span>${r.test_name || "-"}</span><div class="rev-break-bar"><div class="rev-break-fill" style="width:${pct}%"></div></div><strong>${r.total_revenue || 0}</strong>`;
      byTestList.appendChild(row);
    });
  }

  const techList = document.getElementById("rev-tech-list");
  if (techList) {
    techList.innerHTML = "";
    const rows = d.by_technician || [];
    const max = Math.max(1, ...rows.map((r) => r.total_revenue || 0));
    rows.slice(0, 6).forEach((r) => {
      const row = document.createElement("div");
      row.className = "rev-break-item";
      const pct = ((r.total_revenue || 0) / max) * 100;
      row.innerHTML = `<span>${r.technician || "-"}</span><div class="rev-break-bar"><div class="rev-break-fill" style="width:${pct}%"></div></div><strong>${r.total_revenue || 0}</strong>`;
      techList.appendChild(row);
    });
  }

  const paymentRows = d.by_payment_mode || [];
  const paymentList = document.getElementById("rev-payment-list");
  if (paymentList) {
    paymentList.innerHTML = "";
    const max = Math.max(1, ...paymentRows.map((r) => r.total_revenue || 0));
    paymentRows.forEach((r) => {
      const row = document.createElement("div");
      row.className = "rev-break-item";
      const pct = ((r.total_revenue || 0) / max) * 100;
      row.innerHTML = `<span>${r.mode || "-"}</span><div class="rev-break-bar"><div class="rev-break-fill" style="width:${pct}%"></div></div><strong>${r.total_revenue || 0}</strong>`;
      paymentList.appendChild(row);
    });
  }
  const pCtx = document.getElementById("rev-payment-donut")?.getContext("2d");
  if (pCtx && window.Chart) {
    if (revPaymentChart && revPaymentChart.destroy) revPaymentChart.destroy();
    revPaymentChart = new window.Chart(pCtx, {
      type: "doughnut",
      data: {
        labels: paymentRows.map((x) => x.mode),
        datasets: [{ data: paymentRows.map((x) => x.total_revenue) }],
      },
      options: {
        animation: { duration: 260 },
        maintainAspectRatio: false,
        plugins: { legend: { display: false }, tooltip: { enabled: true } },
        layout: { padding: { left: 14, right: 14, top: 8, bottom: 8 } },
      },
    });
  }

  const timeList = document.getElementById("rev-time-list");
  if (timeList) {
    timeList.innerHTML = "";
    const timeRows = o.by_time || {};
    const max = Math.max(1, ...Object.values(timeRows).map((v) => Number(v || 0)));
    Object.keys(timeRows).forEach((key) => {
      const val = Number(timeRows[key] || 0);
      const pct = (val / max) * 100;
      const row = document.createElement("div");
      row.className = "rev-break-item";
      row.innerHTML = `<span>${key}</span><div class="rev-break-bar"><div class="rev-break-fill" style="width:${pct}%"></div></div><strong>${val}</strong>`;
      timeList.appendChild(row);
    });
  }

  const topTest = document.getElementById("rev-top-test");
  if (topTest) topTest.textContent = k.highest_earning_test || "-";
  const topTech = document.getElementById("rev-top-tech");
  if (topTech) topTech.textContent = k.top_technician || "-";
  const peakDay = document.getElementById("rev-peak-day");
  if (peakDay) peakDay.textContent = o.peak_day || "-";
}
async function loadAnalytics() {
  if (!window.pywebview || !window.pywebview.api) return;
  const range = document.getElementById("analytics-range")?.value || "30d";
  const res = await window.pywebview.api.get_analytics(range);
  if (!res || !res.ok) return;
  const d = res.data || {};

  const setText = (id, v) => {
    const el = document.getElementById(id);
    if (el) el.textContent = String(v ?? "");
  };

  const ensureOptions = (id, values) => {
    const sel = document.getElementById(id);
    if (!sel) return;
    if (sel.options.length > 1) return;
    (values || []).forEach((val) => {
      const opt = document.createElement("option");
      opt.value = val;
      opt.textContent = val;
      sel.appendChild(opt);
    });
  };

  ensureOptions("analytics-test-filter", (d.top_tests || []).map((x) => x.test_name || x.test || "").filter(Boolean));
  ensureOptions("analytics-tech-filter", (d.by_technician || []).map((x) => x.technician || "").filter(Boolean));
  ensureOptions("analytics-payment-filter", (d.payment_mode || []).map((x) => x.mode || "").filter(Boolean));

  const growth = d.growth || {};
  const growthVal = Number(growth.value || 0);
  const revScore = Math.max(0, Math.min(100, 50 + growthVal));
  const effScore = Math.max(0, Math.min(100, Number(d.total_tests || 0) / Math.max(1, Number(d.unique_patients || 1)) * 10));
  const days = Math.max(1, (d.daily_counts || []).length || 30);
  const loadScore = Math.max(0, Math.min(100, (Number(d.total_patients || 0) / days) * 8));

  const applyRing = (id, score, color) => {
    const el = document.getElementById(id);
    if (!el) return;
    const deg = Math.round((score / 100) * 360);
    el.style.background = `conic-gradient(${color} ${deg}deg, rgba(150,170,210,0.25) 0deg)`;
  };

  setText("an-rev-score", Math.round(revScore));
  applyRing("an-rev-score-ring", revScore, "#3f6cff");
  setText("an-eff-score", Math.round(effScore));
  applyRing("an-eff-score-ring", effScore, "#22c55e");
  setText("an-load-score", Math.round(loadScore));
  applyRing("an-load-score-ring", loadScore, "#f59e0b");

  setText("an-rev-score-status", growthVal > 10 ? "Optimal" : (growthVal < -10 ? "Declining" : "Stable"));
  setText("an-eff-score-status", effScore > 70 ? "Efficient" : (effScore < 40 ? "Low" : "Normal"));
  setText("an-load-score-status", loadScore > 75 ? "Overloaded" : (loadScore < 35 ? "Underused" : "Balanced"));

  const revSeries = d.monthly_revenue || [];
  const revLabels = revSeries.map((x) => x.date || x.month || "");
  const revData = revSeries.map((x) => x.total || 0);

  const c1 = document.getElementById("chart-analytics-revenue")?.getContext("2d");
  if (c1 && window.Chart) {
    if (analyticsRevenueChart && analyticsRevenueChart.destroy) analyticsRevenueChart.destroy();
    const datasets = [{ label: "Revenue", data: revData, borderColor: "#3a6ff7", tension: 0.3 }];
    analyticsRevenueChart = new window.Chart(c1, {
      type: "line",
      data: { labels: revLabels, datasets },
      options: {
        animation: { duration: 260 },
        maintainAspectRatio: false,
        plugins: {
          tooltip: {
            enabled: true,
            callbacks: {
              label(context) {
                return `Revenue: ${context.raw ?? 0}`;
              },
            },
          },
        },
        layout: { padding: { left: 14, right: 12, top: 6, bottom: 6 } },
        scales: {
          x: { grid: { color: "rgba(130,140,170,0.18)" }, ticks: { maxRotation: 0, autoSkip: true } },
          y: { reverse: false, beginAtZero: true, grid: { color: "rgba(130,140,170,0.18)" } },
        },
      },
    });
  }

  const volumeSeries = d.daily_counts || [];
  const volLabels = volumeSeries.map((x) => x.date);
  const volData = volumeSeries.map((x) => x.count || 0);
  const c2 = document.getElementById("chart-analytics-volume")?.getContext("2d");
  if (c2 && window.Chart) {
    if (analyticsTestChart && analyticsTestChart.destroy) analyticsTestChart.destroy();
    analyticsTestChart = new window.Chart(c2, {
      type: "bar",
      data: { labels: volLabels, datasets: [{ label: "Tests", data: volData, backgroundColor: "#7ea2ff" }] },
      options: {
        animation: { duration: 240 },
        maintainAspectRatio: false,
        plugins: {
          tooltip: {
            enabled: true,
            callbacks: {
              label(context) {
                return `Tests: ${context.raw ?? 0}`;
              },
            },
          },
        },
        layout: { padding: { left: 14, right: 12, top: 6, bottom: 6 } },
        scales: {
          x: { grid: { color: "rgba(130,140,170,0.16)" }, ticks: { autoSkip: true } },
          y: { reverse: false, beginAtZero: true, grid: { color: "rgba(130,140,170,0.16)" } },
        },
      },
    });
  }

  const topTests = d.top_tests || [];
  const topList = document.getElementById("an-top-tests");
  const decList = document.getElementById("an-declining-tests");
  const emList = document.getElementById("an-emerging-tests");
  if (topList) {
    topList.innerHTML = "";
    topTests.slice(0, 5).forEach((x) => {
      const div = document.createElement("div");
      div.textContent = `${x.test_name || x.test || "-"} (${x.count || 0})`;
      topList.appendChild(div);
    });
  }
  if (decList) {
    decList.innerHTML = "";
    topTests.filter((x) => (x.trend || {}).direction === "down").slice(0, 4).forEach((x) => {
      const div = document.createElement("div");
      div.textContent = `${x.test_name || x.test || "-"} ${(x.trend || {}).label || ""}`;
      decList.appendChild(div);
    });
  }
  if (emList) {
    emList.innerHTML = "";
    topTests.filter((x) => (x.trend || {}).direction === "up").slice(0, 4).forEach((x) => {
      const div = document.createElement("div");
      div.textContent = `${x.test_name || x.test || "-"} ${(x.trend || {}).label || ""}`;
      emList.appendChild(div);
    });
  }

  const patientStats = d.patient_stats || {};
  setText("an-new-patients", patientStats.new || 0);
  setText("an-returning-patients", patientStats.returning || 0);
  setText("an-avg-visits", patientStats.avg_visits || 0);
  const ageGrid = document.getElementById("an-age-groups");
  if (ageGrid) {
    ageGrid.innerHTML = "";
    const groups = patientStats.age_groups || {};
    Object.keys(groups).forEach((key) => {
      const div = document.createElement("div");
      div.textContent = `${key}: ${groups[key]}`;
      ageGrid.appendChild(div);
    });
  }

  const newCount = Number(patientStats.new || 0);
  const retCount = Number(patientStats.returning || 0);
  const c3 = document.getElementById("chart-analytics-patients")?.getContext("2d");
  if (c3 && window.Chart) {
    if (analyticsPatientChart && analyticsPatientChart.destroy) analyticsPatientChart.destroy();
    analyticsPatientChart = new window.Chart(c3, {
      type: "doughnut",
      data: { labels: ["New", "Returning"], datasets: [{ data: [newCount, retCount] }] },
      options: {
        animation: { duration: 240 },
        maintainAspectRatio: false,
        plugins: { legend: { display: false }, tooltip: { enabled: true } },
        layout: { padding: { left: 14, right: 14, top: 8, bottom: 8 } },
      },
    });
  }

  const heatmap = document.getElementById("an-heatmap");
  if (heatmap) {
    heatmap.innerHTML = "";
    const cells = d.activity?.heatmap || [];
    const max = Math.max(1, ...cells.map((c) => c.count || 0));
    const dates = Array.from(new Set(cells.map((c) => c.date))).sort();
    const map = new Map(cells.map((c) => [`${c.date}-${c.hour}`, c.count || 0]));
    dates.forEach((date) => {
      for (let h = 0; h < 24; h += 1) {
        const val = map.get(`${date}-${h}`) || 0;
        const intensity = Math.min(1, val / max);
        const cell = document.createElement("div");
        cell.className = "heatmap-cell";
        cell.style.background = `rgba(72, 187, 255, ${0.15 + intensity * 0.8})`;
        cell.title = `${date} ${h}:00 - ${val} tests`;
        heatmap.appendChild(cell);
      }
    });
  }

  const forecast = d.forecast || {};
  setText("an-forecast-next", forecast.value ? `${forecast.value} (${forecast.label || "Projected"})` : "-");
  const c4 = document.getElementById("chart-analytics-forecast")?.getContext("2d");
  if (c4 && window.Chart) {
    if (analyticsForecastChart && analyticsForecastChart.destroy) analyticsForecastChart.destroy();
    const series = revSeries.map((x) => x.total || 0);
    const labels = revSeries.map((x) => x.date || x.month || "");
    if (forecast.value) {
      series.push(forecast.value);
      labels.push(forecast.date || "Projected");
    }
    analyticsForecastChart = new window.Chart(c4, {
      type: "line",
      data: { labels, datasets: [{ label: "Forecast", data: series, borderColor: "#94a3b8", tension: 0.3 }] },
      options: {
        animation: { duration: 200 },
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { x: { display: false }, y: { display: false } },
      },
    });
  }

  const anomalies = document.getElementById("an-anomalies");
  if (anomalies) {
    anomalies.innerHTML = "";
    const values = (revSeries || []).map((x) => Number(x.total || 0));
    const mean = values.reduce((a, b) => a + b, 0) / Math.max(1, values.length);
    const variance = values.reduce((a, b) => a + (b - mean) ** 2, 0) / Math.max(1, values.length);
    const std = Math.sqrt(variance);
    revSeries.forEach((x) => {
      const v = Number(x.total || 0);
      if (v > mean + std * 2 || v < mean - std * 2) {
        const div = document.createElement("div");
        div.textContent = `? ${x.date || x.month || ""}: ${v}`;
        anomalies.appendChild(div);
      }
    });
    if (!anomalies.innerHTML.trim()) {
      anomalies.textContent = "No anomalies detected in this range.";
    }
  }
}
async function loadUsers() {
  if (!window.pywebview || !window.pywebview.api) return;
  const res = await window.pywebview.api.admin_list_users();
  const table = document.querySelector("#users-table tbody");
  if (!table) return;
  table.innerHTML = "";
  if (!res.ok) return;
  (res.users || []).forEach((u) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><input data-user-name="${u.id}" value="${u.username}" /></td>
      <td>
        <select data-user-role="${u.id}">
          <option value="admin" ${u.role === "admin" ? "selected" : ""}>admin</option>
          <option value="technician" ${u.role === "technician" ? "selected" : ""}>technician</option>
          <option value="viewer" ${u.role === "viewer" ? "selected" : ""}>viewer</option>
        </select>
      </td>
      <td>${u.is_active ? "Yes" : "No"}</td>
      <td>
        <button class="open-link" data-save-name="${u.id}">Save Name</button>
        <button class="open-link" data-save-role="${u.id}">Save Role</button>
        <button class="open-link" data-toggle-user="${u.id}" data-active="${u.is_active ? "0" : "1"}">${u.is_active ? "Disable" : "Enable"}</button>
        <button class="open-link" data-rekey-user="${u.id}">Regen Key</button>
        <button class="open-link" data-reset-user="${u.id}">Reset Password</button>
      </td>
    `;
    tr.querySelector("[data-save-name]")?.addEventListener("click", async () => {
      const name = tr.querySelector(`[data-user-name="${u.id}"]`)?.value || "";
      const out = await window.pywebview.api.admin_update_username(u.id, name);
      setUsersStatus(out.ok ? "Username updated." : (out.message || "Username update failed."));
      if (out.ok) loadUsers();
    });
    tr.querySelector("[data-save-role]")?.addEventListener("click", async () => {
      const role = tr.querySelector(`[data-user-role="${u.id}"]`)?.value || "viewer";
      const out = await window.pywebview.api.admin_update_user_role(u.id, role);
      setUsersStatus(out.ok ? "Role updated." : (out.message || "Role update failed."));
    });
    tr.querySelector("[data-toggle-user]")?.addEventListener("click", async (e) => {
      const next = (e.currentTarget.dataset.active || "0") === "1";
      const out = await window.pywebview.api.admin_toggle_user_active(u.id, next);
      setUsersStatus(out.ok ? "User updated." : (out.message || "User update failed."));
      if (out.ok) loadUsers();
    });
    tr.querySelector("[data-reset-user]")?.addEventListener("click", async () => {
      const np = prompt(`Set new password for ${u.username} (min 6 chars):`, "");
      if (!np) return;
      const cp = prompt("Confirm new password:", "");
      if (np !== cp) {
        setUsersStatus("Password confirmation does not match.");
        return;
      }
      const out = await window.pywebview.api.admin_reset_password(u.id, np);
      setUsersStatus(
        out.ok
          ? `Password updated. New recovery key saved at: ${out.recovery_key_file || "N/A"}`
          : (out.message || "Reset failed.")
      );
    });
    tr.querySelector("[data-rekey-user]")?.addEventListener("click", async () => {
      const out = await window.pywebview.api.admin_regenerate_recovery_key(u.id);
      setUsersStatus(
        out.ok
          ? `Recovery key regenerated and saved at: ${out.recovery_key_file || "N/A"}`
          : (out.message || "Regenerate key failed.")
      );
    });
    table.appendChild(tr);
  });
}

async function createUser() {
  if (!window.pywebview || !window.pywebview.api) return;
  const payload = {
    username: document.getElementById("new-user-name")?.value || "",
    role: document.getElementById("new-user-role")?.value || "viewer",
    password: document.getElementById("new-user-pass")?.value || "",
  };
  const res = await window.pywebview.api.admin_create_user(payload);
  setUsersStatus(
    res.ok
      ? `User created. Recovery key saved at: ${res.recovery_key_file || "N/A"}`
      : (res.message || "Create failed.")
  );
  if (res.ok) {
    document.getElementById("new-user-pass").value = "";
    loadUsers();
  }
}

async function saveUserAuthMode() {
  if (!window.pywebview || !window.pywebview.api) return;
  const mode = document.getElementById("user-auth-required")?.value || "true";
  const enabled = mode !== "false";
  const res = await window.pywebview.api.save_settings({ auth_enabled: enabled });
  const targetLabel = window.__PLP_WEB_SERVER__ ? "Reload the page" : "Restart app";
  setUsersStatus(
    res && res.ok
      ? (enabled
          ? `Password login enabled. ${targetLabel} to require credentials.`
          : `Password login disabled. ${targetLabel} to open directly without login.`)
      : ((res && res.message) || "Unable to save auth mode.")
  );
}

function setUsersStatus(msg) {
  const el = document.getElementById("users-status");
  if (el) el.textContent = msg;
}

async function createBackupNow() {
  if (!window.pywebview || !window.pywebview.api) return;
  const res = await window.pywebview.api.backup_now();
  setSettingsStatus(res.ok ? `Backup created: ${res.path}` : (res.message || "Backup failed."));
  if (res.ok) loadBackups();
}

async function loadBackups() {
  if (!window.pywebview || !window.pywebview.api) return;
  const res = await window.pywebview.api.list_backups();
  const table = document.querySelector("#backup-table tbody");
  if (!table) return;
  table.innerHTML = "";
  if (!res.ok) return;
  (res.items || []).forEach((b) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${b.name || ""}</td>
      <td>${b.modified || ""}</td>
      <td>${b.size || 0}</td>
      <td><button class="open-link" data-restore="${b.name || ""}">Restore</button></td>
    `;
    tr.querySelector("[data-restore]")?.addEventListener("click", async () => {
      const ok = confirm(`Restore backup ${b.name}? App restart will be required.`);
      if (!ok) return;
      const out = await window.pywebview.api.restore_backup(b.name || "");
      setSettingsStatus(out.ok ? out.message : (out.message || "Restore failed."));
    });
    table.appendChild(tr);
  });
}

async function loadSettingsTestMaster() {
  if (!window.pywebview || !window.pywebview.api) return;
  const res = await window.pywebview.api.get_test_master();
  if (!res || !res.ok) return;
  testMasterRows = res.rows || [];
  renderTestMasterTable(testMasterRows, "#settings-test-master-table");
  refreshRateMap(testMasterRows);
  if (typeof applySettingsScopedFilter === "function") {
    applySettingsScopedFilter();
  }
}

async function saveSettingsTestMaster() {
  if (!window.pywebview || !window.pywebview.api) return;
  const rows = collectTestMasterFromTable("#settings-test-master-table", testMasterRows);
  const res = await window.pywebview.api.save_test_master(rows);
  setSettingsStatus(res && res.ok ? "Test master saved." : ((res && res.message) || "Save failed."));
  if (res && res.ok) {
    testMasterRows = rows;
    refreshRateMap(rows);
  }
}

async function runSetupWizardAgain() {
  if (!window.pywebview || !window.pywebview.api) return;
  const ok = confirm("Run setup wizard again now?");
  if (!ok) return;
  const res = await window.pywebview.api.run_setup_wizard_again();
  if (!res || !res.ok) {
    setSettingsStatus((res && res.message) || "Unable to run setup wizard.");
    return;
  }
  try {
    await window.pywebview.api.logout();
  } catch (_) {}
  authToken = "";
  currentUser = null;
  document.body.classList.add("app-locked");
  const login = document.getElementById("login-screen");
  if (login) login.classList.add("active");
  setSettingsStatus("Setup wizard will open before login.");
  await bootstrapAuth();
}

function _showTmStatus(msg) {
  const el = document.getElementById("tm-status");
  if (el) el.textContent = msg || "";
}

function _renderTmFields(fields) {
  const tbody = document.querySelector("#tm-field-table tbody");
  if (!tbody) return;
  tbody.innerHTML = "";
  (fields || []).forEach((f) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${f.label || f.key || ""}</td>
      <td><input data-tm-key="${f.key || ""}" data-tm-field="lower_limit" value="${f.lower_limit ?? ""}" /></td>
      <td><input data-tm-key="${f.key || ""}" data-tm-field="upper_limit" value="${f.upper_limit ?? ""}" /></td>
    `;
    tbody.appendChild(tr);
  });
}

async function loadTestMasterProfileDetails() {
  if (!window.pywebview || !window.pywebview.api) return;
  const sel = document.getElementById("tm-profile-select");
  const testName = sel?.value || "";
  if (!testName) return;
  tmCurrentProfile = testName;
  const res = await window.pywebview.api.get_test_master_profile(testName);
  if (!res || !res.ok) {
    _showTmStatus((res && res.message) || "Failed to load profile.");
    return;
  }
  const rateEl = document.getElementById("tm-profile-rate");
  if (rateEl) rateEl.value = String(res.rate || 0);
  _renderTmFields(res.fields || []);
  _showTmStatus("");
}

async function openTestMasterWindow() {
  if (!window.pywebview || !window.pywebview.api) return;
  const modal = document.getElementById("test-master-modal");
  if (!modal) return;
  const res = await window.pywebview.api.get_test_master_profiles();
  if (!res || !res.ok) {
    setSettingsStatus((res && res.message) || "Unable to open Test Master Window.");
    return;
  }
  tmProfiles = res.profiles || [];
  const sel = document.getElementById("tm-profile-select");
  if (sel) {
    sel.innerHTML = "";
    tmProfiles.forEach((p) => {
      const o = document.createElement("option");
      o.value = p.test_name || "";
      o.textContent = p.test_name || "";
      sel.appendChild(o);
    });
    if (tmProfiles.length > 0) sel.value = tmProfiles[0].test_name || "";
  }
  await loadTestMasterProfileDetails();
  modal.style.display = "flex";
}

function closeTestMasterWindow() {
  const modal = document.getElementById("test-master-modal");
  if (modal) modal.style.display = "none";
}

async function saveTestMasterWindow() {
  if (!window.pywebview || !window.pywebview.api) return;
  const sel = document.getElementById("tm-profile-select");
  const testName = sel?.value || tmCurrentProfile || "";
  const rate = document.getElementById("tm-profile-rate")?.value || "0";
  if (!testName) {
    _showTmStatus("Select a test profile.");
    return;
  }
  const fields = [];
  document.querySelectorAll("#tm-field-table [data-tm-key]").forEach((el) => {
    const key = el.dataset.tmKey || "";
    const fld = el.dataset.tmField || "";
    if (!key || !fld) return;
    let item = fields.find((x) => x.key === key);
    if (!item) {
      item = { key };
      fields.push(item);
    }
    item[fld] = el.value;
  });
  const res = await window.pywebview.api.save_test_master_profile(testName, rate, fields);
  _showTmStatus(res && res.ok ? "Saved." : ((res && res.message) || "Save failed."));
  if (res && res.ok) {
    await loadSettingsTestMaster();
  }
}

async function loadSettingsTab(loadPrintersNow = true) {
  if (!window.pywebview || !window.pywebview.api) return;
  const s = await window.pywebview.api.get_settings();
  const set = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.value = val ?? "";
  };
  set("set-clinic-name", s.clinic_name);
  set("set-owner-name", s.owner_name);
  set("set-license-email", s.license_email);
  set("set-license-public-key-path", s.license_public_key_path);
  set("set-lab-region", s.lab_region);
  set("set-clinic-address", s.clinic_address);
  set("set-clinic-phone", s.clinic_phone);
  set("set-lab-prefix", s.lab_prefix);
  set("set-lab-counter", s.lab_counter);
  set("set-output-dir", s.output_dir);
  set("set-archive-dir", s.archive_dir);
  set("set-db-path", s.db_path);
  set("set-backup-retention", s.backup_retention_days);
  set("set-backup-dir", s.backup_dir);
  set("set-backup-enabled", String(Boolean(s.backup_enabled)));
  set("upd-source", s.update_source || "manifest");
  set("upd-manifest-url", s.update_manifest_url || "https://adminlabupl.onrender.com/api/update-manifest");
  set("upd-policy", s.update_policy || "auto");
  set("upd-channel", s.update_channel || "stable");
  const theme = normalizeTheme(s.theme || getStoredTheme());
  set("set-theme", theme);
  applyTheme(theme);
  storeTheme(theme);
  if (loadPrintersNow) {
    await loadPrinters(s.printer_name);
  }
  loadBackups();
  if (currentUser && currentUser.role === "admin") {
    loadSettingsTestMaster();
    loadCustomTests();
  }
  loadUpdateStatus();
  await refreshLicenseStatus();
}

function _renderUpdateHistory(rows) {
  const tbody = document.querySelector("#upd-history-table tbody");
  if (!tbody) return;
  tbody.innerHTML = "";
  const list = rows || [];
  if (!list.length) {
    tbody.innerHTML = `<tr><td colspan="4" class="muted">No update history yet.</td></tr>`;
    return;
  }
  
  // Filter history to only show unique versions with their most recent status
  const seenVersions = new Set();
  const uniqueList = [];
  for (let i = 0; i < list.length; i++) {
    const r = list[i];
    const ver = String(r.version || "").trim();
    if (!ver) continue;
    if (!seenVersions.has(ver)) {
      seenVersions.add(ver);
      uniqueList.push(r);
    }
  }

  uniqueList.forEach((r) => {
    const rawStatus = String(r.type || "").trim().toLowerCase();
    const statusText = ({
      downloaded: "Downloaded",
      applied: "Installed",
      available: "Available",
      failed: "Failed",
    })[rawStatus] || (r.type || "");
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${escapeHtml(r.staged_at || r.time || "")}</td>
      <td>${escapeHtml(statusText)}</td>
      <td>${escapeHtml(r.version || "")}</td>
      <td>${escapeHtml(r.notes || "")}</td>
    `;
    tbody.appendChild(tr);
  });
}

function _normalizeUpdateEntry(r) {
  const notes = String((r && (r.notes || r.body || r.description)) || "").trim();
  const changes = Array.isArray(r && r.changes) ? r.changes : [];
  const added = Array.isArray(r && r.new_features) ? r.new_features : [];
  const removed = Array.isArray(r && r.removed) ? r.removed : [];
  const settingsChanged = Array.isArray(r && r.settings_changes) ? r.settings_changes : [];
  return {
    version: String((r && r.version) || "").trim(),
    title: String((r && r.title) || "").trim(),
    published_at: String((r && r.published_at) || r.staged_at || r.time || "").trim(),
    notes,
    changes,
    added,
    removed,
    settingsChanged,
  };
}

function _renderSelectedUpdate(entry) {
  const summary = document.getElementById("upd-summary");
  const title = document.getElementById("upd-version-title");
  const details = document.getElementById("upd-version-details");
  if (!summary || !title || !details) return;
  if (!entry || !entry.version) {
    summary.textContent = "No update selected.";
    title.textContent = "Select a version to view details.";
    details.innerHTML = "";
    return;
  }
  title.textContent = `${entry.version}${entry.title ? ` - ${entry.title}` : ""}`;
  const sections = [];
  const makeCards = (titleText, items, tone = "") => {
    if (!items.length) return "";
    return `
      <div class="update-note-section">
        <div class="update-note-heading">${escapeHtml(titleText)}</div>
        <div class="update-note-grid">
          ${items.map((x, idx) => `
            <div class="update-note-card ${tone}">
              <div class="update-note-index">${idx + 1}</div>
              <div class="update-note-text">${escapeHtml(x)}</div>
            </div>
          `).join("")}
        </div>
      </div>`;
  };
  if (entry.notes) sections.push(`<div class="update-note-section"><div class="update-note-heading">Release Notes</div><div class="update-note-card lead">${escapeHtml(entry.notes)}</div></div>`);
  const addCards = makeCards("New Features", entry.added, "good");
  const removedCards = makeCards("Removed or Replaced", entry.removed, "warn");
  const settingsCards = makeCards("Settings Changes", entry.settingsChanged, "accent");
  const changeCards = makeCards("Changes", entry.changes);
  if (addCards) sections.push(addCards);
  if (removedCards) sections.push(removedCards);
  if (settingsCards) sections.push(settingsCards);
  if (changeCards) sections.push(changeCards);
  if (!sections.length) sections.push(`<div class="muted">No detailed notes were provided for this version.</div>`);
  summary.textContent = `Version ${entry.version}${entry.published_at ? ` | ${entry.published_at}` : ""}`;
  details.innerHTML = sections.join("");
}

function _renderVersionSelect(catalog) {
  const sel = document.getElementById("upd-version-select");
  if (!sel) return;
  sel.innerHTML = "";
  const rows = (catalog || []).map(_normalizeUpdateEntry).filter((r) => r.version);
  if (!rows.length) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = "No versions available";
    sel.appendChild(opt);
    _renderSelectedUpdate(null);
    return;
  }
  rows.forEach((r, idx) => {
    const opt = document.createElement("option");
    opt.value = r.version;
    opt.textContent = `${r.version}${r.title ? ` - ${r.title}` : ""}`;
    opt.dataset.index = String(idx);
    sel.appendChild(opt);
  });
  sel.onchange = () => {
    const entry = rows.find((r) => r.version === sel.value) || rows[0];
    _renderSelectedUpdate(entry);
  };
  sel.value = rows[0].version;
  _renderSelectedUpdate(rows[0]);
}

async function loadUpdateStatus() {
  if (!window.pywebview || !window.pywebview.api || !window.pywebview.api.get_update_status) return;
  const out = await window.pywebview.api.get_update_status();
  
  // Auto-sync sidebar version
  const sidebarVer = document.querySelector(".version");
  if (sidebarVer && out.current_version) {
    sidebarVer.textContent = `V${out.current_version}`;
  }

  const status = document.getElementById("upd-status");
  if (!out || !out.ok) {
    if (status) status.textContent = (out && out.message) || "Update status unavailable.";
    return;
  }
  if (status) {
    const staged = out.staged || {};
    status.textContent = staged.version
      ? `Staged: v${staged.version} (${staged.staged_at || ""})`
      : `Current: v${out.current_version}`;
    if (out.source_label) {
      status.textContent += ` | ${out.source_label}`;
    }
    if (out.manifest_url) {
      status.textContent += ` • ${out.manifest_url}`;
    }
  }
  if (out.catalog) _renderVersionSelect(out.catalog || []);
  const latest = _normalizeUpdateEntry((out.catalog || [])[0] || null);
  const summary = document.getElementById("upd-summary");
  if (summary && latest.version) {
    const parts = [];
    if (latest.added.length) parts.push(`${latest.added.length} new item(s)`);
    if (latest.removed.length) parts.push(`${latest.removed.length} removed/replaced`);
    if (latest.settingsChanged.length) parts.push(`${latest.settingsChanged.length} settings updated`);
    summary.textContent = parts.length ? `Latest version ${latest.version}: ${parts.join(", ")}` : `Latest version ${latest.version}.`;
  }
  _renderUpdateHistory(out.history || []);
}

async function saveUpdateSettingsNow() {
  if (!window.pywebview || !window.pywebview.api || !window.pywebview.api.save_update_settings) return;
  const payload = {
    source: document.getElementById("upd-source")?.value || "manifest",
    manifest_url: document.getElementById("upd-manifest-url")?.value || "",
    policy: document.getElementById("upd-policy")?.value || "auto",
    channel: document.getElementById("upd-channel")?.value || "stable",
  };
  const out = await window.pywebview.api.save_update_settings(payload);
  const status = document.getElementById("upd-status");
  if (status) status.textContent = out && out.ok ? "Update settings saved." : ((out && out.message) || "Save failed.");
}

async function checkUpdatesNow() {
  if (!window.pywebview || !window.pywebview.api || !window.pywebview.api.check_updates_now) return;
  const out = await window.pywebview.api.check_updates_now();
  const status = document.getElementById("upd-status");
  if (!out || !out.ok) {
    if (status) status.textContent = (out && out.message) || "Update check failed.";
    return;
  }
  if (status) {
    status.textContent = out.available
      ? `Update available: v${out.remote_version}. ${out.critical ? "Critical." : ""} ${out.notes || ""}`
      : `You are up to date (v${out.current_version}).`;
  }
  if (out.available && out.manifest) {
    const entry = _normalizeUpdateEntry({
      version: out.manifest.version || out.remote_version,
      title: out.manifest.title || "",
      notes: out.manifest.notes || "",
      changes: out.manifest.changes || [],
      new_features: out.manifest.new_features || [],
      removed: out.manifest.removed || [],
      settings_changes: out.manifest.settings_changes || [],
      published_at: out.manifest.published_at || "",
    });
    _renderSelectedUpdate(entry);
  }
}

async function downloadUpdateNow() {
  if (!window.pywebview || !window.pywebview.api || !window.pywebview.api.download_update_now) return;
  const out = await window.pywebview.api.download_update_now();
  const status = document.getElementById("upd-status");
  if (status) status.textContent = (out && out.message) || (out && out.ok ? "Update downloaded." : "Download failed.");
  await loadUpdateStatus();
}

async function loadThemeAtStartup() {
  if (!window.pywebview || !window.pywebview.api) return;
  try {
    const opts = await window.pywebview.api.get_login_options();
    const theme = normalizeTheme((opts && opts.theme) || getStoredTheme());
    applyTheme(theme);
    storeTheme(theme);
    const themeSelect = document.getElementById("set-theme");
    if (themeSelect) {
      themeSelect.value = theme;
    }
  } catch (e) {
    applyTheme(getStoredTheme());
  }
}

async function saveSettingsTab() {
  if (!window.pywebview || !window.pywebview.api) return;
  const payload = {
    clinic_name: document.getElementById("set-clinic-name")?.value || "",
    owner_name: document.getElementById("set-owner-name")?.value || "",
    license_email: document.getElementById("set-license-email")?.value || "",
    license_public_key_path: document.getElementById("set-license-public-key-path")?.value || "",
    lab_region: document.getElementById("set-lab-region")?.value || "",
    clinic_address: document.getElementById("set-clinic-address")?.value || "",
    clinic_phone: document.getElementById("set-clinic-phone")?.value || "",
    printer_name: document.getElementById("set-printer-name")?.value || "",
    lab_prefix: document.getElementById("set-lab-prefix")?.value || "UPL",
    lab_counter: document.getElementById("set-lab-counter")?.value || "0",
    output_dir: document.getElementById("set-output-dir")?.value || "",
    archive_dir: document.getElementById("set-archive-dir")?.value || "",
    db_path: document.getElementById("set-db-path")?.value || "",
    theme: normalizeTheme(document.getElementById("set-theme")?.value || THEME_FALLBACK),
  };
  const res = await window.pywebview.api.save_settings(payload);
  const status = document.getElementById("settings-status");
  if (status) {
    status.textContent = res.ok ? "Settings saved." : (res.message || "Failed to save settings.");
  }
}

async function saveClinicSettings() {
  const res = await window.pywebview.api.save_settings({
    clinic_name: document.getElementById("set-clinic-name")?.value || "",
    owner_name: document.getElementById("set-owner-name")?.value || "",
    license_email: document.getElementById("set-license-email")?.value || "",
    license_public_key_path: document.getElementById("set-license-public-key-path")?.value || "",
    lab_region: document.getElementById("set-lab-region")?.value || "",
    clinic_address: document.getElementById("set-clinic-address")?.value || "",
    clinic_phone: document.getElementById("set-clinic-phone")?.value || "",
  });
  setSettingsStatus(res.ok ? "Clinic settings saved." : (res.message || "Clinic save failed."));
}

async function savePrinterSettings() {
  const res = await window.pywebview.api.save_settings({
    printer_name: document.getElementById("set-printer-name")?.value || "",
  });
  setSettingsStatus(res.ok ? "Printer settings saved." : (res.message || "Printer save failed."));
}

async function saveLabSettings() {
  const res = await window.pywebview.api.save_settings({
    lab_prefix: document.getElementById("set-lab-prefix")?.value || "UPL",
    lab_counter: document.getElementById("set-lab-counter")?.value || "0",
  });
  setSettingsStatus(res.ok ? "Lab number settings saved." : (res.message || "Lab save failed."));
}

async function savePathSettings() {
  const res = await window.pywebview.api.save_settings({
    output_dir: document.getElementById("set-output-dir")?.value || "",
    archive_dir: document.getElementById("set-archive-dir")?.value || "",
    db_path: document.getElementById("set-db-path")?.value || "",
  });
  setSettingsStatus(res.ok ? "Path settings saved." : (res.message || "Path save failed."));
}

async function saveBackupSettings() {
  const res = await window.pywebview.api.save_settings({
    backup_enabled: (document.getElementById("set-backup-enabled")?.value || "true") === "true",
    backup_retention_days: document.getElementById("set-backup-retention")?.value || "30",
    backup_dir: document.getElementById("set-backup-dir")?.value || "",
  });
  setSettingsStatus(res.ok ? "Backup settings saved." : (res.message || "Backup save failed."));
}

async function changeMyPassword() {
  if (!window.pywebview || !window.pywebview.api) return;
  const cur = document.getElementById("set-current-password")?.value || "";
  const nw = document.getElementById("set-new-password")?.value || "";
  const cf = document.getElementById("set-confirm-password")?.value || "";
  if (!cur || !nw || !cf) {
    setSettingsStatus("Please fill all password fields.");
    return;
  }
  if (nw !== cf) {
    setSettingsStatus("New password and confirm password do not match.");
    return;
  }
  const res = await window.pywebview.api.change_password(cur, nw);
  setSettingsStatus(res.ok ? "Password changed successfully." : (res.message || "Password change failed."));
  if (res.ok) {
    document.getElementById("set-current-password").value = "";
    document.getElementById("set-new-password").value = "";
    document.getElementById("set-confirm-password").value = "";
  }
}

async function saveThemeSetting() {
  if (!window.pywebview || !window.pywebview.api) return;
  const theme = normalizeTheme(document.getElementById("set-theme")?.value || THEME_FALLBACK);
  applyTheme(theme);
  storeTheme(theme);
  const res = await window.pywebview.api.save_settings({ theme });
  setSettingsStatus(res.ok ? "Theme saved." : (res.message || "Theme save failed."));
}

async function saveRecoverySecret() {
  if (!window.pywebview || !window.pywebview.api) return;
  const current = document.getElementById("set-recovery-current-password")?.value || "";
  const secret = document.getElementById("set-recovery-secret")?.value || "";
  if (!current || !secret) {
    setSettingsStatus("Enter current admin password and new recovery secret.");
    return;
  }
  const res = await window.pywebview.api.change_admin_recovery_secret(current, secret);
  setSettingsStatus(res.ok ? "Recovery secret updated." : (res.message || "Update failed."));
  if (res.ok) {
    document.getElementById("set-recovery-current-password").value = "";
    document.getElementById("set-recovery-secret").value = "";
  }
}

async function loadPrinters(selectedName) {
  if (!window.pywebview || !window.pywebview.api) return;
  const sel = document.getElementById("set-printer-name");
  if (!sel) return;
  const res = await window.pywebview.api.get_printers();
  sel.innerHTML = "";
  const printers = res.printers || [];
  if (!printers.length) {
    const empty = document.createElement("option");
    empty.value = "";
    empty.textContent = "No printer detected";
    sel.appendChild(empty);
    return;
  }
  printers.forEach((name) => {
    const opt = document.createElement("option");
    opt.value = name;
    opt.textContent = name;
    sel.appendChild(opt);
  });
  if (selectedName && printers.includes(selectedName)) {
    sel.value = selectedName;
  }
}

async function testSelectedPrinter() {
  if (!window.pywebview || !window.pywebview.api) return;
  const name = document.getElementById("set-printer-name")?.value || "";
  const res = await window.pywebview.api.test_printer(name);
  setSettingsStatus(res.ok ? res.message : (res.message || "Printer test failed."));
}

async function browseFolderInto(elementId) {
  if (!window.pywebview || !window.pywebview.api) return;
  const res = await window.pywebview.api.choose_folder();
  if (res.ok && res.path) {
    const el = document.getElementById(elementId);
    if (el) el.value = res.path;
  } else {
    setSettingsStatus(res.message || "Folder selection cancelled.");
  }
}

async function browseDbInto(elementId) {
  if (!window.pywebview || !window.pywebview.api) return;
  const res = await window.pywebview.api.choose_db_file();
  if (res.ok && res.path) {
    const el = document.getElementById(elementId);
    if (el) el.value = res.path;
  } else {
    setSettingsStatus(res.message || "File selection cancelled.");
  }
}

function setSettingsStatus(message) {
  const status = document.getElementById("settings-status");
  if (status) status.textContent = message;
}

function setCustomTestStatus(message) {
  const el = document.getElementById("ct-status-text");
  if (el) el.textContent = message || "";
}

function renderCustomFieldTable(fieldsList) {
  const tbody = document.querySelector("#ct-fields-table tbody");
  if (!tbody) return;
  tbody.innerHTML = "";
  (fieldsList || []).forEach((field, idx) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${idx + 1}</td>
      <td><input data-ct-field="${idx}" data-col="label" value="${escapeHtml(field.label || "")}" /></td>
      <td><input data-ct-field="${idx}" data-col="placeholder" value="${escapeHtml(field.placeholder || "")}" /></td>
      <td><input data-ct-field="${idx}" data-col="reference_placeholder" value="${escapeHtml(field.reference_placeholder || "")}" /></td>
      <td><input data-ct-field="${idx}" data-col="unit" value="${escapeHtml(field.unit || "")}" /></td>
      <td><input data-ct-field="${idx}" data-col="ref" value="${escapeHtml(field.ref || "")}" /></td>
      <td><button class="ghost small" data-ct-remove="${idx}">Delete</button></td>
    `;
    tbody.appendChild(tr);
  });
  tbody.querySelectorAll("[data-ct-remove]").forEach((btn) => {
    btn.onclick = () => {
      const idx = Number(btn.getAttribute("data-ct-remove"));
      customExtractedFields = (customExtractedFields || []).filter((_, i) => i !== idx);
      renderCustomFieldTable(customExtractedFields);
    };
  });
}

function addCustomFieldRow() {
  customExtractedFields = customExtractedFields || [];
  customExtractedFields.push({
    field_no: customExtractedFields.length + 1,
    label: "",
    placeholder: "",
    reference_placeholder: "",
    type: "result",
    unit: document.getElementById("ct-units")?.value || "",
    ref: "",
  });
  renderCustomFieldTable(customExtractedFields);
}

function readCustomFieldTable() {
  const grouped = {};
  document.querySelectorAll("#ct-fields-table [data-ct-field]").forEach((el) => {
    const idx = Number(el.getAttribute("data-ct-field"));
    const col = el.getAttribute("data-col") || "";
    if (!grouped[idx]) grouped[idx] = {};
    grouped[idx][col] = el.value || "";
  });
  return Object.keys(grouped)
    .sort((a, b) => Number(a) - Number(b))
    .map((k, i) => ({ field_no: i + 1, type: "result", ...grouped[k] }))
    .filter((row) => String(row.placeholder || "").trim());
}

function renderSavedCustomTests(items) {
  const wrap = document.getElementById("ct-saved-list");
  if (!wrap) return;
  const rows = items || [];
  if (!rows.length) {
    wrap.innerHTML = "No custom tests saved yet.";
    return;
  }
  wrap.innerHTML = "";
  rows.forEach((t) => {
    const row = document.createElement("div");
    row.className = "pack-admin-item";
    row.innerHTML = `
      <div class="pack-admin-main">
        <div class="pack-admin-name">${escapeHtml(t.main_name || "")}</div>
        <div class="muted">${escapeHtml(t.display_name || "")} | ${escapeHtml(t.category || "-")} | ${escapeHtml(t.sample_type || "-")}</div>
      </div>
      <div class="pack-admin-actions">
        <button class="ghost small" data-ct-use="${escapeHtml(t.main_name || "")}">Use</button>
        <button class="ghost small" data-ct-delete="${escapeHtml(t.main_name || "")}">Delete</button>
      </div>
    `;
    wrap.appendChild(row);
  });
  wrap.querySelectorAll("[data-ct-use]").forEach((btn) => {
    btn.onclick = () => {
      const key = btn.getAttribute("data-ct-use") || "";
      const item = rows.find((x) => x.main_name === key);
      if (!item) return;
      document.getElementById("ct-main-name").value = item.main_name || "";
      document.getElementById("ct-display-name").value = item.display_name || "";
      document.getElementById("ct-category").value = item.category || "";
      document.getElementById("ct-sample-type").value = item.sample_type || "";
      document.getElementById("ct-units").value = item.units || "";
      document.getElementById("ct-template-path").value = item.template_path || "";
      document.getElementById("ct-colored-template-path").value = item.colored_template_path || "";
      document.getElementById("ct-template-mode").value = item.template_mode || "plain";
      document.getElementById("ct-status").value = item.status || "draft";
      document.getElementById("ct-aliases").value = (item.aliases || []).join(", ");
      customExtractedFields = Array.isArray(item.fields) ? item.fields : [];
      renderCustomFieldTable(customExtractedFields);
      setCustomTestStatus(`Loaded ${item.main_name}.`);
    };
  });
  wrap.querySelectorAll("[data-ct-delete]").forEach((btn) => {
    btn.onclick = async () => {
      const key = btn.getAttribute("data-ct-delete") || "";
      if (!key || !window.pywebview?.api) return;
      const out = await window.pywebview.api.delete_custom_test(key);
      setCustomTestStatus((out && out.message) || (out && out.ok ? "Deleted." : "Delete failed."));
      if (out && out.ok) {
        defsLoaded = false;
        await loadDefs();
        await loadCustomTests();
      }
    };
  });
}

function renderCustomTestsPanel(items) {
  const tbody = document.querySelector("#ct-tests-panel-table tbody");
  const details = document.getElementById("ct-tests-panel-details");
  if (!tbody) return;
  tbody.innerHTML = "";
  const rows = items || [];
  if (!rows.length) {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td colspan="9" class="muted">No tests available.</td>`;
    tbody.appendChild(tr);
    if (details) details.textContent = "No test details to show.";
    return;
  }
  rows.forEach((t) => {
    const tr = document.createElement("tr");
    const fieldCount = Array.isArray(t.fields) ? t.fields.length : 0;
    const aliasCount = Array.isArray(t.aliases) ? t.aliases.length : 0;
    tr.innerHTML = `
      <td>${escapeHtml(t.main_name || "")}</td>
      <td>${escapeHtml(t.display_name || "")}</td>
      <td>${escapeHtml(t.category || "-")}</td>
      <td>${escapeHtml(t.sample_type || "-")}</td>
      <td>${escapeHtml(t.units || "-")}</td>
      <td>${escapeHtml(t.template_mode || "plain")}</td>
      <td>${fieldCount}</td>
      <td>${aliasCount}</td>
      <td><button class="ghost small" data-ct-panel-delete="${escapeHtml(t.main_name || "")}">Delete</button></td>
    `;
    tbody.appendChild(tr);
  });
  tbody.querySelectorAll("[data-ct-panel-delete]").forEach((btn) => {
    btn.onclick = async () => {
      const key = btn.getAttribute("data-ct-panel-delete") || "";
      if (!key || !window.pywebview?.api) return;
      const out = await window.pywebview.api.delete_custom_test(key);
      setCustomTestStatus((out && out.message) || (out && out.ok ? "Deleted." : "Delete failed."));
      if (out && out.ok) {
        defsLoaded = false;
        await loadDefs();
        await loadCustomTests();
      }
    };
  });
  if (details) {
    details.textContent = "Panel shows test identity, mode, field count, aliases count, and quick delete.";
  }
}

async function browseCustomTemplate() {
  if (!window.pywebview || !window.pywebview.api) return;
  const out = await window.pywebview.api.choose_docx_template_file();
  if (out && out.ok && out.path) {
    document.getElementById("ct-template-path").value = out.path;
    setCustomTestStatus("Template selected.");
    return;
  }
  setCustomTestStatus((out && out.message) || "Template selection cancelled.");
}

async function browseCustomColoredTemplate() {
  if (!window.pywebview || !window.pywebview.api) return;
  const out = await window.pywebview.api.choose_docx_colored_template_file();
  if (out && out.ok && out.path) {
    document.getElementById("ct-colored-template-path").value = out.path;
    setCustomTestStatus("Colored template selected.");
    return;
  }
  setCustomTestStatus((out && out.message) || "Colored template selection cancelled.");
}

async function scanCustomTemplateNow() {
  if (!window.pywebview || !window.pywebview.api) return;
  const path = document.getElementById("ct-template-path")?.value || "";
  if (!path.trim()) {
    setCustomTestStatus("Template path is required.");
    return;
  }
  const out = await window.pywebview.api.scan_custom_test_template(path);
  if (!out || !out.ok) {
    setCustomTestStatus((out && out.message) || "Scan failed.");
    return;
  }
  const mainNameEl = document.getElementById("ct-main-name");
  const displayNameEl = document.getElementById("ct-display-name");
  const hintText = out.heading_hint || out.name_hint || "";
  if (mainNameEl && !String(mainNameEl.value || "").trim() && hintText) {
    mainNameEl.placeholder = `Hint: ${hintText}`;
  }
  if (displayNameEl && !String(displayNameEl.value || "").trim() && hintText) {
    displayNameEl.placeholder = `Hint: ${hintText}`;
  }
  customExtractedFields = Array.isArray(out.fields) ? out.fields : [];
  const firstUnit = customExtractedFields
    .map((f) => String((f && f.unit) || "").trim())
    .find((u) => !!u);
  const unitsEl = document.getElementById("ct-units");
  if (unitsEl && !String(unitsEl.value || "").trim() && firstUnit) unitsEl.value = firstUnit;
  const aliasEl = document.getElementById("ct-aliases");
  if (aliasEl && !String(aliasEl.value || "").trim()) {
    const hints = Array.isArray(out.aliases_suggested) ? out.aliases_suggested : [];
    const mainName = document.getElementById("ct-main-name").value || "";
    const merged = Array.from(new Set([mainName, ...hints].filter(Boolean)));
    aliasEl.value = merged.join(", ");
  }
  renderCustomFieldTable(customExtractedFields);
  setCustomTestStatus(`Scan complete: ${(out.placeholders || []).length} placeholders found. Name hint: ${hintText || "-"}`);
}

async function saveCustomTestNow() {
  if (!window.pywebview || !window.pywebview.api) return;
  const payload = {
    main_name: document.getElementById("ct-main-name")?.value || "",
    display_name: document.getElementById("ct-display-name")?.value || "",
    category: document.getElementById("ct-category")?.value || "",
    sample_type: document.getElementById("ct-sample-type")?.value || "",
    units: document.getElementById("ct-units")?.value || "",
    template_path: document.getElementById("ct-template-path")?.value || "",
    colored_template_path: document.getElementById("ct-colored-template-path")?.value || "",
    template_mode: document.getElementById("ct-template-mode")?.value || "plain",
    status: document.getElementById("ct-status")?.value || "draft",
    aliases: document.getElementById("ct-aliases")?.value || "",
    fields: readCustomFieldTable(),
    active: true,
  };
  const out = await window.pywebview.api.save_custom_test(payload);
  setCustomTestStatus((out && out.message) || (out && out.ok ? "Custom test saved." : "Save failed."));
  if (out && out.ok) {
    defsLoaded = false;
    await loadDefs();
    await loadCustomTests();
  }
}

async function loadCustomTests() {
  if (!window.pywebview || !window.pywebview.api) return;
  const out = await window.pywebview.api.get_custom_tests();
  if (!out || !out.ok) {
    setCustomTestStatus((out && out.message) || "Unable to load custom tests.");
    return;
  }
  renderSavedCustomTests(out.tests || []);
  renderCustomTestsPanel(out.tests || []);
}

function initDom() {
  applyTheme(getStoredTheme());
  document.body.classList.add("app-locked");
  if (!window.pywebview || !window.pywebview.api) {
    document.body.classList.add("no-pywebview");
  }
  const splash = document.getElementById("splash-screen");
  if (splash) splash.style.display = "flex";
  const login = document.getElementById("login-screen");
  if (login) login.classList.remove("active");
  const remembered = getStoredLoginUser();
  const loginUser = document.getElementById("login-username");
  const loginRemember = document.getElementById("login-remember");
  if (loginUser && remembered) loginUser.value = remembered;
  if (loginRemember && remembered) loginRemember.checked = true;
  tabs = Array.from(document.querySelectorAll(".nav-item"));
  panels = Array.from(document.querySelectorAll(".tab"));
  pageTitle = document.getElementById("page-title");
  testCards = document.getElementById("test-cards");
  fields = document.getElementById("fields");
  customList = document.getElementById("custom-list");
  genLog = document.getElementById("gen-log");
  testCommentList = document.getElementById("test-comment-list");
  tabs.forEach((t) => (navByKey[t.dataset.tab] = t));

  document.addEventListener("keydown", handleShortcuts, true);
  window.addEventListener("keydown", handleShortcuts, true);
  document.addEventListener("keyup", handleShortcuts, true);
  window.addEventListener("keyup", handleShortcuts, true);

  bindUi();
  initSidebarBehavior();
  applyDefaultDoctor();
  ensurePatientDatesToday(false);
  updateStatuses();

  const patientNameEl = document.getElementById("patient-name");
  if (patientNameEl) {
    const handlePatientNameGender = () => {
      const raw = patientNameEl.value || "";
      const trimmed = raw.trim();
      if (!trimmed) {
        manualGenderSnapshot = null;
        return;
      }
      if (manualGenderSnapshot !== null && manualGenderSnapshot === trimmed) {
        return;
      }
      const detected = detectGenderFromPatientName(trimmed);
      if (detected) {
        setPatientGenderValue(detected);
      }
    };
    patientNameEl.addEventListener("input", handlePatientNameGender);
    patientNameEl.addEventListener("change", handlePatientNameGender);
  }

  document.querySelectorAll('input[name="gender"]').forEach((el) => {
    el.addEventListener("change", (e) => {
      if (e && e.isTrusted) {
        const trimmed = (document.getElementById("patient-name")?.value || "").trim();
        manualGenderSnapshot = trimmed || "__manual__";
      }
      updateStatuses();
    });
  });

  const doctor = document.getElementById("doctor");
  const doctorOther = document.getElementById("doctor-other");
  if (doctor && doctorOther) {
    doctor.addEventListener("change", () => {
      const val = doctor.value;
      doctorOther.style.display = val === "Other" ? "block" : "none";
      saveDefaultDoctor();
      updateStatuses();
    });
    doctorOther.addEventListener("input", () => {
      saveDefaultDoctor();
      updateStatuses();
    });
  }

  ["collection-date", "reporting-date"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) {
      el.addEventListener("change", () => {
        saveDefaultDates();
        updateStatuses();
      });
    }
  });

  // Add search functionality
  const testSearch = document.getElementById("test-search");
  if (testSearch) {
    testSearch.addEventListener("input", (e) => {
      const searchText = e.target.value;
      renderCards(searchText);
    });
    testSearch.addEventListener("keyup", (e) => {
      if (e.key === "Escape") {
        e.target.value = "";
        renderCards("");
      }
    });
  }

  const statusModal = document.getElementById("status-modal");
  if (statusModal) {
    statusModal.addEventListener("click", (e) => {
      if (e.target === statusModal) {
        statusModal.style.display = "none";
      }
    });
  }
  const packModal = document.getElementById("pack-manager-modal");
  if (packModal) {
    packModal.addEventListener("click", (e) => {
      if (e.target === packModal) {
        packModal.style.display = "none";
      }
    });
  }
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (statusModal && statusModal.style.display === "flex") statusModal.style.display = "none";
      if (packModal && packModal.style.display === "flex") packModal.style.display = "none";
    }
  });

  const editAmtIcon = document.getElementById("edit-amount-icon");
  const amtInput = document.getElementById("gen-total-amount");
  if (editAmtIcon && amtInput) {
    editAmtIcon.addEventListener("click", () => {
      amtInput.focus();
      amtInput.select();
    });
  }

  resetPreviewToPlaceholder();
  setPreviewPanelVisible(false);
}

async function initApi() {
  document.body.classList.remove("no-pywebview");
  if (window.__PLP_WEB_SERVER__) {
    document.body.classList.add("web-mode");
  }
  await loadThemeAtStartup();
  const booted = await bootstrapAuth();
  const splash = document.getElementById("splash-screen");
  if (splash && booted !== false) {
    splash.style.display = "none";
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initDom);
} else {
  initDom();
}

if (window.pywebview && window.pywebview.api) {
  initApi();
} else {
  window.addEventListener("pywebviewready", initApi);
}

let applySettingsScopedFilter = null;

function initSidebarBehavior() {
  const appShell = document.getElementById("app-shell") || document.querySelector(".app");
  const sidebar = document.getElementById("app-sidebar") || document.querySelector(".sidebar");
  const hoverZone = document.getElementById("sidebar-hover-zone");
  const toggleBtn = document.getElementById("btn-sidebar-toggle");
  const cornerBtn = document.getElementById("btn-sidebar-corner-toggle");
  if (!appShell || !sidebar) return;

  let closeTimer = null;
  let suppressHoverUntilLeave = false;

  const isCollapsed = () => appShell.classList.contains("sidebar-collapsed");

  const syncButtons = (collapsed) => {
    if (toggleBtn) {
      toggleBtn.textContent = collapsed ? "»" : "«";
      toggleBtn.title = collapsed ? "Pin / Keep Sidebar Open" : "Hide Sidebar";
      toggleBtn.setAttribute("aria-label", collapsed ? "Pin Sidebar" : "Hide Sidebar");
    }
    if (cornerBtn) {
      cornerBtn.title = collapsed ? "Show / Pin Sidebar" : "Hide Sidebar";
    }
  };

  const setCollapsed = (collapsed, suppressHover = false) => {
    if (closeTimer) {
      clearTimeout(closeTimer);
      closeTimer = null;
    }
    appShell.classList.toggle("sidebar-collapsed", Boolean(collapsed));
    document.body.classList.toggle("sidebar-is-collapsed", Boolean(collapsed));
    appShell.classList.remove("sidebar-hover-open");
    suppressHoverUntilLeave = Boolean(collapsed && suppressHover);
    syncButtons(Boolean(collapsed));
    try {
      localStorage.setItem(SIDEBAR_COLLAPSED_STORAGE_KEY, collapsed ? "true" : "false");
    } catch (_) {}
  };

  const openHoverMenu = () => {
    if (!isCollapsed() || suppressHoverUntilLeave) return;
    if (closeTimer) {
      clearTimeout(closeTimer);
      closeTimer = null;
    }
    appShell.classList.add("sidebar-hover-open");
  };

  const scheduleCloseHoverMenu = () => {
    if (!isCollapsed()) return;
    if (closeTimer) clearTimeout(closeTimer);
    closeTimer = setTimeout(() => {
      appShell.classList.remove("sidebar-hover-open");
      closeTimer = null;
    }, 150);
  };

  try {
    const savedCollapsed = localStorage.getItem(SIDEBAR_COLLAPSED_STORAGE_KEY) === "true";
    setCollapsed(savedCollapsed, false);
  } catch (_) {
    setCollapsed(false, false);
  }

  if (toggleBtn) {
    toggleBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      if (window.innerWidth <= 900) {
        appShell.classList.remove("mobile-sidebar-open", "sidebar-hover-open");
        return;
      }
      if (isCollapsed()) {
        setCollapsed(false, false);
      } else {
        setCollapsed(true, true);
      }
    });
  }

  if (cornerBtn) {
    cornerBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      if (window.innerWidth <= 900) {
        appShell.classList.toggle("mobile-sidebar-open");
        appShell.classList.toggle("sidebar-hover-open", appShell.classList.contains("mobile-sidebar-open"));
        return;
      }
      setCollapsed(!isCollapsed(), true);
    });
    cornerBtn.addEventListener("mouseenter", () => {
      openHoverMenu();
    });
    cornerBtn.addEventListener("mouseleave", () => {
      suppressHoverUntilLeave = false;
      scheduleCloseHoverMenu();
    });
  }

  if (hoverZone) {
    hoverZone.addEventListener("mouseenter", () => {
      openHoverMenu();
    });
    hoverZone.addEventListener("mouseleave", () => {
      suppressHoverUntilLeave = false;
      scheduleCloseHoverMenu();
    });
  }

  sidebar.addEventListener("mouseenter", () => {
    if (isCollapsed()) {
      if (closeTimer) {
        clearTimeout(closeTimer);
        closeTimer = null;
      }
      if (!suppressHoverUntilLeave) {
        appShell.classList.add("sidebar-hover-open");
      }
    }
  });

  sidebar.addEventListener("mouseleave", () => {
    suppressHoverUntilLeave = false;
    scheduleCloseHoverMenu();
  });
}

function initSettingsPhoneUi() {
  const home = document.getElementById("settings-home");
  const searchResults = document.getElementById("settings-search-results");
  const searchResultsList = document.getElementById("settings-search-results-list");
  const searchBar = document.getElementById("settings-search");
  const searchClear = document.getElementById("btn-settings-clear-search");
  const searchScope = document.getElementById("settings-search-scope");

  const DEFAULT_SEARCH_PLACEHOLDER = "Search settings, specific fields, test master, printer, backups...";
  let activeSettingsGroup = "";

  const clearPageScopedHighlights = (pg) => {
    if (!pg) return;
    pg.querySelectorAll(".settings-field-hit").forEach((el) => el.classList.remove("settings-field-hit"));
    pg.querySelectorAll(".settings-field-dim").forEach((el) => el.classList.remove("settings-field-dim"));
    pg.querySelectorAll("tbody tr").forEach((tr) => {
      if (tr.dataset.searchEmptyRow === "true") {
        tr.remove();
      } else {
        tr.style.display = "";
      }
    });
    const tmMeta = document.getElementById("tm-search-meta");
    if (tmMeta) tmMeta.textContent = "";
    const emptyMsg = pg.querySelector(".settings-scoped-empty");
    if (emptyMsg) emptyMsg.remove();
  };

  const resetAllSettingsFilters = () => {
    document.querySelectorAll(".settings-group-page").forEach((pg) => clearPageScopedHighlights(pg));
  };

  const resolveControlForLabel = (labelEl) => {
    if (!labelEl) return null;
    const next = labelEl.nextElementSibling;
    if (!next) return null;
    if (next.matches("input, select, textarea")) return next;
    if (next.classList.contains("path-row")) {
      return next.querySelector("input, select, textarea");
    }
    return next.querySelector("input, select, textarea");
  };

  const updateSearchContextUi = () => {
    if (!searchBar) return;
    if (!activeSettingsGroup) {
      searchBar.placeholder = DEFAULT_SEARCH_PLACEHOLDER;
      if (searchScope) {
        searchScope.style.display = "none";
        searchScope.textContent = "";
      }
      return;
    }
    const pageEl = document.getElementById(`settings-page-${activeSettingsGroup}`);
    const title = pageEl?.querySelector("h3")?.textContent?.trim() || activeSettingsGroup;
    if (activeSettingsGroup === "testmaster") {
      searchBar.placeholder = "Search in Test Master (test name, lower, upper, rate, unit)...";
    } else if (activeSettingsGroup === "testmanager") {
      searchBar.placeholder = "Search in Test Manager (fields, templates, saved tests)...";
    } else if (activeSettingsGroup === "backup") {
      searchBar.placeholder = "Search in Backup & Restore (fields or backup name)...";
    } else if (activeSettingsGroup === "updates") {
      searchBar.placeholder = "Search in Update Manager (mode, channel, version history)...";
    } else {
      searchBar.placeholder = `Search fields in ${title} only...`;
    }
    if (searchScope) {
      searchScope.style.display = "block";
      searchScope.textContent = `Searching inside "${title}" only — click ‹ Settings to search all settings.`;
    }
  };

  const focusTargetElement = (targetEl) => {
    if (!targetEl) return;
    targetEl.focus({ preventScroll: false });
    targetEl.scrollIntoView({ behavior: "smooth", block: "center" });
    targetEl.classList.add("settings-field-hit");
    setTimeout(() => targetEl.classList.remove("settings-field-hit"), 2200);
  };

  const filterTableRowsByQuery = (tableSelector, query, colSpan, metaElId = "") => {
    const tbody = document.querySelector(`${tableSelector} tbody`);
    if (!tbody) return 0;
    tbody.querySelectorAll('tr[data-search-empty-row="true"]').forEach((r) => r.remove());
    const rows = Array.from(tbody.querySelectorAll("tr"));
    let shown = 0;
    rows.forEach((tr) => {
      const cellsText = (tr.textContent || "").toLowerCase();
      const inputsText = Array.from(tr.querySelectorAll("input, select"))
        .map((el) => `${el.value || ""} ${el.dataset.masterKey || ""}`.toLowerCase())
        .join(" ");
      const matches = !query || cellsText.includes(query) || inputsText.includes(query);
      tr.style.display = matches ? "" : "none";
      if (matches) shown++;
    });
    if (metaElId) {
      const metaEl = document.getElementById(metaElId);
      if (metaEl) {
        metaEl.textContent = query ? `Showing ${shown} of ${rows.length} tests` : "";
      }
    }
    if (query && shown === 0 && rows.length > 0) {
      const emptyTr = document.createElement("tr");
      emptyTr.dataset.searchEmptyRow = "true";
      emptyTr.innerHTML = `<td colspan="${colSpan}" class="muted" style="text-align:center; padding:12px;">No matching items found for "${escapeHtml(query)}"</td>`;
      tbody.appendChild(emptyTr);
    }
    return shown;
  };

  const filterActiveSettingsPage = (rawQuery) => {
    const query = (rawQuery || "").trim().toLowerCase();
    const pg = document.getElementById(`settings-page-${activeSettingsGroup}`);
    if (!pg) return;
    clearPageScopedHighlights(pg);
    if (!query) return;

    let matchCount = 0;
    if (activeSettingsGroup === "testmaster") {
      matchCount += filterTableRowsByQuery("#settings-test-master-table", query, 5, "tm-search-meta");
    } else if (activeSettingsGroup === "backup") {
      matchCount += filterTableRowsByQuery("#backup-table", query, 4);
    } else if (activeSettingsGroup === "testmanager") {
      matchCount += filterTableRowsByQuery("#ct-tests-panel-table", query, 9);
    } else if (activeSettingsGroup === "updates") {
      matchCount += filterTableRowsByQuery("#upd-history-table", query, 4);
    }

    // Highlight matching labels/controls/buttons within this active page only
    const form = pg.querySelector(".form");
    if (form) {
      let firstHit = null;
      form.querySelectorAll("label").forEach((labelEl) => {
        const text = (labelEl.textContent || "").toLowerCase();
        const ctrl = resolveControlForLabel(labelEl);
        const ctrlHint = `${ctrl?.placeholder || ""} ${ctrl?.id || ""}`.toLowerCase();
        const hit = text.includes(query) || ctrlHint.includes(query);
        if (hit) {
          matchCount++;
          labelEl.classList.add("settings-field-hit");
          if (ctrl) {
            ctrl.classList.add("settings-field-hit");
            if (!firstHit) firstHit = ctrl;
          }
        } else {
          labelEl.classList.add("settings-field-dim");
          if (ctrl) ctrl.classList.add("settings-field-dim");
        }
      });
      form.querySelectorAll("button").forEach((btnEl) => {
        if (btnEl.classList.contains("btn-settings-back")) return;
        const text = (btnEl.textContent || "").toLowerCase();
        if (text.includes(query)) {
          matchCount++;
          btnEl.classList.add("settings-field-hit");
          if (!firstHit) firstHit = btnEl;
        }
      });
      if (firstHit) {
        firstHit.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
      if (matchCount === 0 && activeSettingsGroup !== "testmaster") {
        const empty = document.createElement("div");
        empty.className = "muted settings-scoped-empty";
        empty.style.padding = "10px 4px";
        empty.textContent = `No matching fields in this section for "${rawQuery.trim()}".`;
        form.prepend(empty);
      }
    }
  };

  applySettingsScopedFilter = () => {
    if (activeSettingsGroup && searchBar) {
      filterActiveSettingsPage(searchBar.value || "");
    }
  };

  const openSettingsPage = (targetGroup, onReady = null) => {
    if (!targetGroup) return;
    resetAllSettingsFilters();
    activeSettingsGroup = targetGroup;
    if (home) home.style.display = "none";
    if (searchResults) searchResults.style.display = "none";
    document.querySelectorAll(".settings-group-page").forEach((pg) => {
      pg.style.display = "none";
    });
    const targetPage = document.getElementById(`settings-page-${targetGroup}`);
    if (targetPage) targetPage.style.display = "block";
    if (searchBar) searchBar.value = "";
    if (searchClear) searchClear.style.display = "none";
    updateSearchContextUi();
    if (typeof onReady === "function") {
      setTimeout(onReady, 80);
    }
  };

  const backToSettingsHome = () => {
    resetAllSettingsFilters();
    activeSettingsGroup = "";
    document.querySelectorAll(".settings-group-page").forEach((pg) => {
      pg.style.display = "none";
    });
    if (searchResults) searchResults.style.display = "none";
    if (home) home.style.display = "block";
    if (searchBar) searchBar.value = "";
    if (searchClear) searchClear.style.display = "none";
    updateSearchContextUi();
  };

  // Category buttons click handler
  document.querySelectorAll(".settings-category-btn").forEach((btn) => {
    btn.onclick = () => openSettingsPage(btn.dataset.settingsGroup);
  });

  // Back buttons click handler
  document.querySelectorAll(".btn-settings-back").forEach((btn) => {
    btn.onclick = () => backToSettingsHome();
  });

  // Context-aware settings search
  if (searchBar) {
    searchBar.addEventListener("input", () => {
      const rawQuery = searchBar.value || "";
      const query = rawQuery.trim().toLowerCase();
      if (searchClear) searchClear.style.display = query ? "block" : "none";

      // If inside a specific setting page, search ONLY within that page!
      if (activeSettingsGroup) {
        filterActiveSettingsPage(rawQuery);
        return;
      }

      if (!query) {
        if (searchResults) searchResults.style.display = "none";
        document.querySelectorAll(".settings-group-page").forEach((pg) => {
          pg.style.display = "none";
        });
        if (home) home.style.display = "block";
        return;
      }

      if (home) home.style.display = "none";
      document.querySelectorAll(".settings-group-page").forEach((pg) => {
        pg.style.display = "none";
      });
      if (searchResults) searchResults.style.display = "block";
      if (searchResultsList) searchResultsList.innerHTML = "";

      let count = 0;
      const seenLabels = new Set();

      document.querySelectorAll(".settings-group-page").forEach((pg) => {
        if (pg.classList.contains("hidden-by-role")) return;
        const groupKey = pg.id.replace("settings-page-", "");
        const groupTitle = pg.querySelector("h3")?.textContent?.trim() || groupKey;

        // 1. Match category section title
        if (groupTitle.toLowerCase().includes(query)) {
          count++;
          const row = document.createElement("button");
          row.className = "settings-search-result-row";
          row.innerHTML = `
            <span>Open ${escapeHtml(groupTitle)}</span>
            <span class="search-result-path">Settings Section ›</span>
          `;
          row.onclick = () => openSettingsPage(groupKey);
          searchResultsList.appendChild(row);
        }

        // 2. Match individual specific fields (including .path-row and .summary-grid labels)
        pg.querySelectorAll(".form label").forEach((labelEl) => {
          const labelText = (labelEl.textContent || "").trim();
          const ctrl = resolveControlForLabel(labelEl);
          const ctrlText = `${ctrl?.id || ""} ${ctrl?.placeholder || ""}`.toLowerCase();
          if (!labelText) return;
          if (labelText.toLowerCase().includes(query) || ctrlText.includes(query)) {
            const targetId = ctrl?.id || "";
            const dedupeKey = `${groupKey}:${labelText}:${targetId}`;
            if (seenLabels.has(dedupeKey)) return;
            seenLabels.add(dedupeKey);
            count++;
            const row = document.createElement("button");
            row.className = "settings-search-result-row";
            row.innerHTML = `
              <span>${escapeHtml(labelText)}</span>
              <span class="search-result-path">${escapeHtml(groupTitle)} › Field</span>
            `;
            row.onclick = () => {
              openSettingsPage(groupKey, () => {
                const targetEl = targetId ? document.getElementById(targetId) : labelEl;
                focusTargetElement(targetEl);
              });
            };
            searchResultsList.appendChild(row);
          }
        });

        // 3. Match action buttons inside each setting page (e.g., Test Printer, Run Setup Wizard, Open Test Master Window)
        pg.querySelectorAll(".form button").forEach((btnEl) => {
          if (btnEl.classList.contains("btn-settings-back")) return;
          const btnText = (btnEl.textContent || "").trim();
          if (!btnText || !btnText.toLowerCase().includes(query)) return;
          const btnId = btnEl.id || "";
          const dedupeKey = `${groupKey}:btn:${btnText}:${btnId}`;
          if (seenLabels.has(dedupeKey)) return;
          seenLabels.add(dedupeKey);
          count++;
          const row = document.createElement("button");
          row.className = "settings-search-result-row";
          row.innerHTML = `
            <span>${escapeHtml(btnText)}</span>
            <span class="search-result-path">${escapeHtml(groupTitle)} › Action</span>
          `;
          row.onclick = () => {
            openSettingsPage(groupKey, () => {
              const targetEl = btnId ? document.getElementById(btnId) : null;
              focusTargetElement(targetEl);
            });
          };
          searchResultsList.appendChild(row);
        });
      });

      // 4. Match individual Test Master tests from main Settings search so user can jump straight to that test
      if (Array.isArray(testMasterRows) && testMasterRows.length) {
        const tmPage = document.getElementById("settings-page-testmaster");
        if (tmPage && !tmPage.classList.contains("hidden-by-role")) {
          testMasterRows.forEach((tm) => {
            const tName = String(tm.test_name || tm.test_key || "").trim();
            const tKey = String(tm.test_key || "").trim();
            const tUnit = String(tm.unit || "").trim();
            if (
              tName.toLowerCase().includes(query) ||
              tKey.toLowerCase().includes(query) ||
              tUnit.toLowerCase().includes(query)
            ) {
              count++;
              const row = document.createElement("button");
              row.className = "settings-search-result-row";
              row.innerHTML = `
                <span>${escapeHtml(tName)} ${tUnit ? `(${escapeHtml(tUnit)})` : ""}</span>
                <span class="search-result-path">Test Master › Test</span>
              `;
              row.onclick = () => {
                openSettingsPage("testmaster", () => {
                  if (searchBar) {
                    searchBar.value = tName;
                    if (searchClear) searchClear.style.display = "block";
                    filterActiveSettingsPage(tName);
                  }
                });
              };
              searchResultsList.appendChild(row);
            }
          });
        }
      }

      if (count === 0 && searchResultsList) {
        searchResultsList.innerHTML = `<div class="muted" style="padding:14px; text-align:center;">No matching settings found for "${escapeHtml(query)}"</div>`;
      }
    });

    if (searchClear) {
      searchClear.onclick = () => {
        searchBar.value = "";
        searchClear.style.display = "none";
        searchBar.dispatchEvent(new Event("input"));
      };
    }
  }
}

function setupFieldSearch() {
  const searchInput = document.getElementById("field-search-input");
  const clearBtn = document.getElementById("clear-field-search");
  if (!searchInput) return;

  searchInput.addEventListener("input", () => {
    const query = (searchInput.value || "").trim().toLowerCase();
    if (clearBtn) {
      clearBtn.style.display = query ? "block" : "none";
    }
    const blocks = document.querySelectorAll(".test-field-block");
    blocks.forEach((block) => {
      let hasVisible = false;
      const rows = block.querySelectorAll(".field-row");
      rows.forEach((row) => {
        const label = (row.querySelector("label")?.textContent || "").toLowerCase();
        const input = row.querySelector("input[data-key]");
        const key = (input?.dataset.key || "").toLowerCase();
        if (label.includes(query) || key.includes(query)) {
          row.style.display = "grid"; // keep native grid display
          hasVisible = true;
        } else {
          row.style.display = "none";
        }
      });
      // Handle "No fields available" message if present
      const mutedMsg = block.querySelector(".muted");
      if (mutedMsg) {
        mutedMsg.style.display = query ? "none" : "block";
      }
      block.style.display = (hasVisible || (!rows.length && !query)) ? "block" : "none";
    });
  });

  if (clearBtn) {
    clearBtn.onclick = () => {
      searchInput.value = "";
      clearBtn.style.display = "none";
      searchInput.dispatchEvent(new Event("input"));
    };
  }
}

async function triggerAutoUpdateWorkflow() {
  if (!window.pywebview || !window.pywebview.api) return;

  let currentVer = "1.0.1";

  // 1. Check if the app was just updated (Welcome / What's New dialog)
  try {
    const statusOut = await window.pywebview.api.get_update_status();
    if (statusOut && statusOut.ok) {
      currentVer = statusOut.current_version || currentVer;
      
      // Dynamic version auto-sync on startup
      const sidebarVer = document.querySelector(".version");
      if (sidebarVer) {
        sidebarVer.textContent = `V${currentVer}`;
      }

      const lastSeen = localStorage.getItem("last_seen_version");
      if (lastSeen && lastSeen !== currentVer) {
        if (statusOut.catalog && statusOut.catalog.length) {
          const latest = _normalizeUpdateEntry(statusOut.catalog[0]);
          const notesContainer = document.getElementById("welcome-notes");
          if (notesContainer) {
            let html = "";
            if (latest.notes) {
              html += `<p style="font-weight:600; margin-bottom:8px;">Release Notes:</p><p style="margin-bottom:12px;">${escapeHtml(latest.notes)}</p>`;
            }
            if (latest.added && latest.added.length) {
              html += `<p style="font-weight:600; color:var(--ok); margin-bottom:4px;">Added:</p><ul style="margin:0 0 10px 16px; padding:0;">${latest.added.map(x => `<li>${escapeHtml(x)}</li>`).join("")}</ul>`;
            }
            if (latest.removed && latest.removed.length) {
              html += `<p style="font-weight:600; color:var(--critical); margin-bottom:4px;">Removed:</p><ul style="margin:0 0 10px 16px; padding:0;">${latest.removed.map(x => `<li>${escapeHtml(x)}</li>`).join("")}</ul>`;
            }
            notesContainer.innerHTML = html || "<p>General performance and visual improvements.</p>";
          }
          const welcomeTitle = document.getElementById("welcome-title");
          if (welcomeTitle) welcomeTitle.textContent = `Welcome to Path Lab Pro! (v${currentVer})`;
          const welcomeModal = document.getElementById("welcome-modal");
          if (welcomeModal) welcomeModal.style.display = "flex";
        }
      }
      localStorage.setItem("last_seen_version", currentVer);
    }
  } catch (err) {
    console.error("Welcome check failed", err);
  }

  // 2. Perform background update check
  try {
    const out = await window.pywebview.api.check_updates_now();
    if (out && out.ok && out.available && out.manifest) {
      const remoteVer = out.manifest.version || out.remote_version;
      const isIgnored = localStorage.getItem("ignore_update_" + remoteVer);
      if (isIgnored === "true") return;

      // Check if already staged/downloaded - if so, suppress prompt
      const statusOut = await window.pywebview.api.get_update_status();
      if (statusOut && statusOut.ok && statusOut.staged && statusOut.staged.version === remoteVer) {
        return;
      }

      const notesContainer = document.getElementById("upd-prompt-notes");
      if (notesContainer) {
        let html = "";
        const manifest = out.manifest;
        if (manifest.notes) {
          html += `<p style="font-weight:600; margin-bottom:8px;">Release Notes:</p><p style="margin-bottom:12px;">${escapeHtml(manifest.notes)}</p>`;
        }
        const added = manifest.new_features || manifest.added || [];
        if (added.length) {
          html += `<p style="font-weight:600; color:var(--ok); margin-bottom:4px;">New Features:</p><ul style="margin:0 0 10px 16px; padding:0;">${added.map(x => `<li>${escapeHtml(x)}</li>`).join("")}</ul>`;
        }
        notesContainer.innerHTML = html || `<p>New version v${remoteVer} is available.</p>`;
      }

      const promptTitle = document.getElementById("upd-prompt-title");
      if (promptTitle) promptTitle.textContent = `New Version Available (v${remoteVer})!`;
      
      const promptModal = document.getElementById("update-prompt-modal");
      if (promptModal) {
        promptModal.style.display = "flex";

        const btnDownload = document.getElementById("btn-upd-prompt-download");
        const btnLater = document.getElementById("btn-upd-prompt-later");

        if (btnDownload) {
          btnDownload.onclick = async () => {
            promptModal.style.display = "none";
            showStatus(`Downloading update v${remoteVer} in the background...`);
            await window.pywebview.api.download_update_now();
            showStatus(`Update v${remoteVer} downloaded. Please restart the app to apply.`);
            if (typeof loadUpdateStatus === "function") await loadUpdateStatus();
          };
        }

        if (btnLater) {
          btnLater.onclick = () => {
            promptModal.style.display = "none";
            localStorage.setItem("ignore_update_" + remoteVer, "true");
            showStatus("Update ignored. You can still install it from settings at any time.");
          };
        }
      }
    }
  } catch (err) {
    console.error("Auto check updates failed", err);
  }
}
