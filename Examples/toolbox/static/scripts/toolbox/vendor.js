/* 工具箱第三方库清单与懒加载；版本、哈希与许可证见 vendor/toolbox/VENDOR.md */
var TBX_VENDOR_BASE = "/tools/pzhutools/toolbox/vendor/toolbox/";
var TBX_VENDOR = {
  jszip: { file: "jszip-3.10.1.min.js", global: "JSZip", label: "JSZip" },
  dompurify: { file: "dompurify-3.2.4.min.js", global: "DOMPurify", label: "DOMPurify" },
  marked: { file: "marked-12.0.2.umd.js", global: "marked", label: "marked" },
  turndown: { file: "turndown-7.1.2.js", global: "TurndownService", label: "Turndown" },
  turndownGfm: { file: "turndown-plugin-gfm-1.0.2.js", global: "turndownPluginGfm", label: "turndown-plugin-gfm" },
  mammoth: { file: "mammoth-1.8.0.browser.min.js", global: "mammoth", label: "mammoth" },
  docx: { file: "docx-8.5.0.umd.js", global: "docx", label: "docx" },
  xlsx: { file: "xlsx-0.18.5.full.min.js", global: "XLSX", label: "SheetJS" },
  pdfjsWorker: { file: "pdf.worker-3.11.174.min.js", global: "pdfjsWorker", label: "PDF.js 解析组件" },
  pdfjs: { file: "pdfjs-3.11.174.min.js", global: "pdfjsLib", label: "PDF.js" },
  pdfjsCmaps: { file: "pdfjs-cmaps-3.11.174.js", global: "TBX_PDF_CMAPS", label: "PDF.js CMap" },
  pdfjsFonts: { file: "pdfjs-standard-fonts-3.11.174.js", global: "TBX_PDF_STANDARD_FONTS", label: "PDF.js 标准字体" },
  tesseract: { file: "tesseract-5.1.1.min.js", global: "Tesseract", label: "Tesseract.js" },
  tesseractWorker: { file: "tesseract-worker-5.1.1.js", global: "TBX_OCR_WORKER_SOURCE", label: "Tesseract 解析组件" },
  tesseractChiSim: { file: "tesseract-chi_sim-4.0.0.js", global: "TBX_OCR_LANGS", label: "OCR 中文模型" }
};
var tbxVendorLoading = {};

function tbxVendorAvailable(key) {
  var spec = TBX_VENDOR[key];
  return !!(spec && window[spec.global]);
}

function tbxLoadVendorScript(key) {
  var spec = TBX_VENDOR[key];
  if (!spec) return Promise.reject(new Error("未知的工具箱组件：" + key));
  if (tbxVendorAvailable(key)) return Promise.resolve();
  if (tbxVendorLoading[key]) return tbxVendorLoading[key];
  tbxVendorLoading[key] = new Promise(function (resolve, reject) {
    var script = document.createElement("script");
    script.src = TBX_VENDOR_BASE + spec.file;
    script.async = false;
    script.onload = function () {
      if (tbxVendorAvailable(key)) { resolve(); return; }
      reject(new Error("工具箱组件加载失败：" + spec.label));
    };
    script.onerror = function () {
      reject(new Error("工具箱组件加载失败：" + spec.label));
    };
    document.head.appendChild(script);
  });
  return tbxVendorLoading[key];
}

function tbxLoadVendor(keys) {
  var list = Array.isArray(keys) ? keys.slice() : [keys];
  var chain = Promise.resolve();
  list.forEach(function (key) {
    chain = chain.then(function () { return tbxLoadVendorScript(key); });
  });
  return chain.then(function () { return true; }).catch(function (error) {
    var wrapped = new Error("工具箱组件加载失败，请检查 static/vendor/toolbox。" + (error && error.message ? "（" + error.message + "）" : ""));
    wrapped.cause = error;
    throw wrapped;
  });
}
