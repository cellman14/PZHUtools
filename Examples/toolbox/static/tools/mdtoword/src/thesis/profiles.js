/* 攀枝花学院课程设计/本科毕业论文版式常量与模板定义 */
(function (global) {
  "use strict";

  var PAGE = {
    width: 11906,
    height: 16838,
    margin: { top: 1701, right: 1701, bottom: 1418, left: 1701, header: 1247, footer: 1020 }
  };
  var CONTENT_WIDTH = PAGE.width - PAGE.margin.left - PAGE.margin.right;

  var FONT = {
    body: { ascii: "Times New Roman", hAnsi: "Times New Roman", eastAsia: "宋体", cs: "Times New Roman" },
    heading: { ascii: "Times New Roman", hAnsi: "Times New Roman", eastAsia: "黑体", cs: "Times New Roman" },
    hei: { ascii: "黑体", hAnsi: "黑体", eastAsia: "黑体", cs: "黑体" },
    song: { ascii: "Times New Roman", hAnsi: "Times New Roman", eastAsia: "宋体", cs: "Times New Roman" },
    fangsong: { ascii: "Times New Roman", hAnsi: "Times New Roman", eastAsia: "仿宋_GB2312", cs: "Times New Roman" },
    xiaobiaosong: { ascii: "Times New Roman", hAnsi: "Times New Roman", eastAsia: "方正小标宋_GBK", cs: "Times New Roman" },
    english: { ascii: "Times New Roman", hAnsi: "Times New Roman", eastAsia: "宋体", cs: "Times New Roman" },
    code: { ascii: "Consolas", hAnsi: "Consolas", eastAsia: "宋体", cs: "Consolas" }
  };

  var SIZE = {
    chuhao: 84,
    xiaochu: 72,
    erhao: 44,
    xiaoer: 36,
    sanhao: 32,
    xiaosan: 30,
    sihao: 28,
    xiaosi: 24,
    wuhao: 21,
    xiaowu: 18
  };

  var LINE = { exact20: 400, exact36: 720, exact28: 560, exact18: 360, exact14: 280, exact12: 240 };
  var FIRST_LINE_2CHARS = { xiaosi: 480, wuhao: 420, sihao: 560, shiliu: 640 };
  var HEADER_WIDTH = CONTENT_WIDTH;

  var HEADINGS = {
    1: { size: SIZE.sanhao, font: FONT.heading, align: "center", before: 0, after: 360, outline: 0 },
    2: { size: SIZE.xiaosan, font: FONT.heading, align: "left", before: 240, after: 120, outline: 1 },
    3: { size: SIZE.sihao, font: FONT.heading, align: "left", before: 120, after: 120, outline: 2 },
    4: { size: SIZE.xiaosi, font: FONT.body, align: "left", before: 120, after: 0, outline: 3 }
  };

  var SPECIAL_HEADINGS = ["摘要", "ABSTRACT", "目录", "目次", "参考文献", "致谢", "附录"];

  var PROFILES = {
    "course-design": {
      id: "course-design",
      label: "课程设计报告",
      header: "攀枝花学院学生课程设计（论文）",
      coverKind: "course",
      minWords: 2000,
      required: ["title", "student", "student_id", "college", "major", "class", "advisor"],
      abstractTitle: "摘    要",
      abstractTitleEn: "ABSTRACT",
      tocTitle: "目    录",
      refTitle: "参考文献",
      keywordsLabel: "关键词：",
      keywordsLabelEn: "Keywords: "
    },
    thesis: {
      id: "thesis",
      label: "毕业论文（设计）",
      header: "攀枝花学院本科毕业设计（论文）",
      coverKind: "thesis",
      minWords: 12000,
      required: ["title", "student", "student_id", "college", "class", "advisor"],
      abstractTitle: "摘    要",
      abstractTitleEn: "ABSTRACT",
      tocTitle: "目    录",
      refTitle: "参考文献",
      keywordsLabel: "关键词：",
      keywordsLabelEn: "Keywords: "
    }
  };

  var ALIASES = {
    "course-design": "course-design",
    "course": "course-design",
    "课程设计": "course-design",
    "课程设计报告": "course-design",
    "thesis": "thesis",
    "graduation": "thesis",
    "毕业论文": "thesis",
    "毕业论文（设计）": "thesis",
    "毕业设计": "thesis"
  };

  function resolveProfile(value) {
    var key = String(value == null ? "" : value).trim().toLowerCase();
    if (!key) return null;
    if (ALIASES[key]) return PROFILES[ALIASES[key]];
    return null;
  }

  function isSpecialHeading(text) {
    var plain = String(text == null ? "" : text).replace(/\s+/g, "").replace(/[：:]/g, "");
    return SPECIAL_HEADINGS.some(function (name) {
      if (name === "附录") return plain.indexOf("附录") === 0;
      return plain === name || plain === name.toUpperCase();
    });
  }

  function chineseNumber(value) {
    var digits = ["〇", "一", "二", "三", "四", "五", "六", "七", "八", "九"];
    var n = Number(value);
    if (!isFinite(n) || n < 0) return "";
    if (n < 10) return digits[n];
    if (n === 10) return "十";
    if (n < 20) return "十" + digits[n - 10];
    if (n < 100) return digits[Math.floor(n / 10)] + "十" + (n % 10 ? digits[n % 10] : "");
    return String(n);
  }

  function chineseYearMonth(dateValue) {
    var text = String(dateValue == null ? "" : dateValue).trim();
    var match = text.match(/^(\d{4})(?:[-/.年](\d{1,2}))?/);
    if (!match) return text;
    var year = match[1];
    var month = match[2] ? Number(match[2]) : null;
    var yearText = year.split("").map(function (digit) { return "〇一二三四五六七八九"[Number(digit)]; }).join("");
    return yearText + "年" + (month ? chineseNumber(month) + "月" : "");
  }

  function displayDate(dateValue) {
    var text = String(dateValue == null ? "" : dateValue).trim();
    if (!text) return "";
    var match = text.match(/^(\d{4})(?:[-/.年](\d{1,2}))?(?:[-/.月](\d{1,2}))?/);
    if (!match) return text;
    var out = match[1] + " 年 " + (match[2] ? String(Number(match[2])) : "  ") + " 月";
    if (match[3]) out += " " + String(Number(match[3])) + " 日";
    return out;
  }

  global.MDWThesisProfiles = {
    PAGE: PAGE,
    CONTENT_WIDTH: CONTENT_WIDTH,
    HEADER_WIDTH: HEADER_WIDTH,
    FONT: FONT,
    SIZE: SIZE,
    LINE: LINE,
    FIRST_LINE_2CHARS: FIRST_LINE_2CHARS,
    HEADINGS: HEADINGS,
    PROFILES: PROFILES,
    resolve: resolveProfile,
    isSpecialHeading: isSpecialHeading,
    chineseNumber: chineseNumber,
    chineseYearMonth: chineseYearMonth,
    displayDate: displayDate
  };
})(typeof window !== "undefined" ? window : globalThis);
