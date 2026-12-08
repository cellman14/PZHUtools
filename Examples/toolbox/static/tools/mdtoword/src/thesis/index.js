/* 学术模板入口：YAML + Markdown → 攀枝花学院论文 docx + 格式审计 */
(function (global) {
  "use strict";

  var P = global.MDWThesisProfiles;

  function normalizeImages(images) {
    if (!images) return null;
    if (typeof images.get === "function") return images;
    var map = new Map();
    if (Array.isArray(images)) {
      images.forEach(function (image) {
        if (!image) return;
        var key = image.name || image.src || "";
        if (key) map.set(key, image);
      });
      return map;
    }
    Object.keys(images).forEach(function (key) {
      map.set(key, images[key]);
    });
    return map;
  }

  function resolveProfile(meta, options) {
    var requested = (options && options.profile) || meta.profile || "";
    var profile = P.resolve(requested);
    if (!profile) {
      throw new Error("请选择输出模板：course-design（课程设计报告）或 thesis（毕业论文）。");
    }
    return profile;
  }

  function buildThesisDocx(markdown, options) {
    var opts = options || {};
    if (!global.MDWThesisFrontMatter || !global.MDWThesisParser || !global.MDWThesisRenderer) {
      return Promise.reject(new Error("论文模板组件未加载，请刷新页面重试。"));
    }
    var front = global.MDWThesisFrontMatter.split(markdown);
    var warnings = front.warnings.slice();
    var profile;
    try {
      profile = resolveProfile(front.meta, opts);
    } catch (error) {
      return Promise.reject(error);
    }
    warnings = warnings.concat(global.MDWThesisFrontMatter.validate(front.meta, profile));
    var model = global.MDWThesisParser.build(front.body, front.meta, profile, { warnings: warnings });
    model.images = normalizeImages(opts.images);
    var doc;
    try {
      doc = global.MDWThesisRenderer.buildDocument(model, opts);
    } catch (error) {
      return Promise.reject(error);
    }
    return global.docx.Packer.toBlob(doc).then(function (blob) {
      var auditPromise = global.MDWThesisAudit && global.MDWThesisAudit.audit
        ? global.MDWThesisAudit.audit(blob, model)
        : Promise.resolve({ errors: [], warnings: model.warnings.slice(), checks: [] });
      return auditPromise.then(function (audit) {
        return {
          blob: blob,
          title: front.meta.title || "未命名文档",
          profile: profile,
          stats: model.stats,
          wordCount: model.wordCount,
          warnings: model.warnings,
          audit: audit,
          model: model
        };
      });
    });
  }

  global.MDWThesis = {
    buildThesisDocx: buildThesisDocx,
    normalizeImages: normalizeImages
  };
})(typeof window !== "undefined" ? window : globalThis);
