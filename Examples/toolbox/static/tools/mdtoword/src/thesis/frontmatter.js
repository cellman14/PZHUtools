/* YAML front matter：解析、字段归一化与回写；解析失败只记录警告 */
(function (global) {
  "use strict";

  var MAX_FRONT_MATTER = 64 * 1024;
  var KEY_ALIASES = {
    "题目": "title",
    "论文题目": "title",
    "姓名": "student",
    "学生姓名": "student",
    "学号": "student_id",
    "学生学号": "student_id",
    "学院": "college",
    "院系": "college",
    "专业": "major",
    "班级": "class",
    "年级专业": "class",
    "指导教师": "advisor",
    "职称": "advisor_title",
    "助理指导教师": "assistant_advisor",
    "日期": "date",
    "关键词": "keywords",
    "摘要": "abstract",
    "英文题目": "title_en",
    "英文摘要": "abstract_en",
    "英文关键词": "keywords_en"
  };

  function splitLines(markdown) {
    var text = String(markdown == null ? "" : markdown).replace(/^\uFEFF/, "");
    return text.split(/\r?\n/);
  }

  function isFence(line, value) {
    return String(line || "").trim() === value;
  }

  function split(markdown) {
    var lines = splitLines(markdown);
    var warnings = [];
    if (!lines.length || !isFence(lines[0], "---")) {
      return { meta: normalize({}, warnings), body: String(markdown == null ? "" : markdown).replace(/^\uFEFF/, ""), raw: "", frontMatter: "", warnings: warnings };
    }
    var end = -1;
    for (var i = 1; i < lines.length; i += 1) {
      if (isFence(lines[i], "---") || isFence(lines[i], "...")) { end = i; break; }
    }
    if (end < 0) {
      warnings.push("front matter 缺少结束的 ---，已按普通正文处理。");
      return { meta: normalize({}, warnings), body: String(markdown == null ? "" : markdown).replace(/^\uFEFF/, ""), raw: "", frontMatter: "", warnings: warnings };
    }
    var raw = lines.slice(1, end).join("\n");
    var body = lines.slice(end + 1).join("\n");
    if (raw.length > MAX_FRONT_MATTER) {
      warnings.push("front matter 超过 64 KB，已忽略并保留为正文。");
      return { meta: normalize({}, warnings), body: String(markdown == null ? "" : markdown).replace(/^\uFEFF/, ""), raw: "", frontMatter: "", warnings: warnings };
    }
    var meta = {};
    try {
      if (!global.jsyaml || typeof global.jsyaml.load !== "function") throw new Error("YAML 组件未加载");
      var loaded = global.jsyaml.load(raw, { schema: global.jsyaml.CORE_SCHEMA });
      if (loaded == null) loaded = {};
      if (typeof loaded !== "object" || Array.isArray(loaded)) throw new Error("front matter 必须是键值映射");
      meta = loaded;
    } catch (error) {
      warnings.push("front matter 解析失败：" + (error && error.message || error) + "；已忽略这些字段。");
      meta = {};
    }
    return {
      meta: normalize(meta, warnings),
      body: body,
      raw: raw,
      frontMatter: "---\n" + raw + "\n---\n",
      warnings: warnings
    };
  }

  function text(value) {
    if (value == null) return "";
    if (value instanceof Date) {
      var y = value.getFullYear();
      var m = String(value.getMonth() + 1).padStart(2, "0");
      var d = String(value.getDate()).padStart(2, "0");
      return y + "-" + m + "-" + d;
    }
    return String(value).replace(/\r\n?/g, "\n").trim();
  }

  function list(value) {
    if (value == null) return [];
    if (Array.isArray(value)) return value.map(text).filter(Boolean);
    return String(value).split(/[,，;；、]/).map(function (item) { return item.trim(); }).filter(Boolean);
  }

  function normalizeReference(item, index, warnings) {
    if (!item || typeof item !== "object") {
      warnings.push("参考文献第 " + (index + 1) + " 项不是对象，已忽略。");
      return null;
    }
    var ref = {};
    Object.keys(item).forEach(function (key) { ref[key] = item[key]; });
    if (ref.author == null && ref.authors != null) ref.author = ref.authors;
    if (ref.title == null && ref.name != null) ref.title = ref.name;
    ref.id = text(ref.id || "ref" + (index + 1));
    ref.type = text(ref.type || "M").toUpperCase();
    ref.author = Array.isArray(ref.author) ? ref.author.map(text).filter(Boolean).join(", ") : text(ref.author);
    ["title", "journal", "booktitle", "place", "publisher", "year", "volume", "issue", "pages", "edition", "institution", "url", "access_date", "date", "standard_no", "report_no", "patent_no", "newspaper"].forEach(function (key) {
      if (ref[key] != null) ref[key] = text(ref[key]);
    });
    return ref;
  }

  function normalize(input, warnings) {
    var raw = {};
    Object.keys(input || {}).forEach(function (key) {
      var target = KEY_ALIASES[key] || key;
      raw[target] = input[key];
    });
    var meta = {
      profile: text(raw.profile).toLowerCase(),
      title: text(raw.title),
      title_en: text(raw.title_en),
      student: text(raw.student),
      student_id: text(raw.student_id),
      college: text(raw.college),
      major: text(raw.major),
      class: text(raw.class),
      advisor: text(raw.advisor),
      advisor_title: text(raw.advisor_title),
      assistant_advisor: text(raw.assistant_advisor),
      assistant_advisor_title: text(raw.assistant_advisor_title),
      date: text(raw.date),
      paper_kind: text(raw.paper_kind || raw.kind),
      keywords: list(raw.keywords),
      keywords_en: list(raw.keywords_en),
      abstract: text(raw.abstract),
      abstract_en: text(raw.abstract_en),
      numbering: raw.numbering === false ? "none" : text(raw.numbering || "auto").toLowerCase(),
      toc: raw.toc !== false,
      references: [],
      task_purpose: text(raw.task_purpose),
      task_content: text(raw.task_content),
      task_references: text(raw.task_references),
      task_schedule: text(raw.task_schedule),
      raw: input || {}
    };
    if (raw.references != null) {
      if (!Array.isArray(raw.references)) {
        warnings.push("references 必须是数组，已忽略。");
      } else {
        meta.references = raw.references.map(function (item, index) { return normalizeReference(item, index, warnings); }).filter(Boolean);
      }
    }
    return meta;
  }

  function validate(meta, profile) {
    var warnings = [];
    if (!profile) return warnings;
    (profile.required || []).forEach(function (field) {
      if (!meta[field]) {
        warnings.push("缺少必填字段 " + field + "，封面对应位置会留空。");
      }
    });
    if (meta.abstract && meta.abstract.replace(/\s/g, "").length > 600) {
      warnings.push("中文摘要约 " + meta.abstract.replace(/\s/g, "").length + " 字，规范建议 200～400 字。");
    }
    if (meta.keywords.length && (meta.keywords.length < 3 || meta.keywords.length > 5)) {
      warnings.push("中文关键词为 " + meta.keywords.length + " 个，规范建议 3～5 个。");
    }
    if (profile.id === "thesis" && !meta.title_en) warnings.push("缺少英文题目 title_en。");
    if (profile.id === "thesis" && !meta.abstract_en) warnings.push("缺少英文摘要 abstract_en。");
    if (profile.id === "thesis" && !meta.keywords_en.length) warnings.push("缺少英文关键词 keywords_en。");
    return warnings;
  }

  function dumpValue(value) {
    if (!global.jsyaml || typeof global.jsyaml.dump !== "function") throw new Error("YAML 组件未加载");
    return global.jsyaml.dump(value, { noRefs: true, lineWidth: -1, quotingType: "\"", forceQuotes: false });
  }

  function upsert(markdown, fields, profileId) {
    var parsed = split(markdown);
    var raw = {};
    if (parsed.raw) {
      try { raw = global.jsyaml.load(parsed.raw, { schema: global.jsyaml.CORE_SCHEMA }) || {}; } catch (error) { raw = {}; }
    }
    if (typeof raw !== "object" || Array.isArray(raw)) raw = {};
    Object.keys(fields || {}).forEach(function (key) {
      var value = fields[key];
      if (value == null || value === "" || (Array.isArray(value) && !value.length)) delete raw[key];
      else raw[key] = value;
    });
    if (profileId) raw.profile = profileId;
    return "---\n" + dumpValue(raw) + "---\n\n" + parsed.body.replace(/^\n+/, "");
  }

  function stripForPreview(markdown) {
    return split(markdown).body;
  }

  global.MDWThesisFrontMatter = {
    split: split,
    normalize: normalize,
    validate: validate,
    upsert: upsert,
    stripForPreview: stripForPreview,
    maxBytes: MAX_FRONT_MATTER
  };
})(typeof window !== "undefined" ? window : globalThis);
