/* GB/T 7714—2015 常用文献类型格式化 */
(function (global) {
  "use strict";

  function clean(value) {
    return String(value == null ? "" : value).replace(/\s+/g, " ").trim();
  }

  function author(value) {
    var text = clean(value);
    if (!text) return "";
    return /[.．]$/.test(text) ? text : text + ".";
  }

  function volumeIssue(ref) {
    var volume = clean(ref.volume);
    var issue = clean(ref.issue);
    if (volume && issue) return volume + "(" + issue + ")";
    if (issue) return "(" + issue + ")";
    return volume;
  }

  function pages(ref) {
    var value = clean(ref.pages).replace(/^[:：]\s*/, "");
    return value ? ": " + value : "";
  }

  function placePublisher(ref) {
    var place = clean(ref.place);
    var publisher = clean(ref.publisher);
    if (place && publisher) return place + ": " + publisher;
    return place || publisher;
  }

  function withPeriod(value) {
    var text = clean(value);
    if (!text) return "";
    return /[.。]$/.test(text) ? text : text + ".";
  }

  function typeTag(ref) {
    return "[" + (clean(ref.type) || "M").toUpperCase() + "]";
  }

  function format(ref, warnings) {
    var out = [];
    var tag = typeTag(ref);
    var authors = author(ref.author);
    var title = clean(ref.title);
    var type = (clean(ref.type) || "M").toUpperCase();
    if (!title) warnings.push("参考文献 " + ref.id + " 缺少题名。");
    if (!authors) warnings.push("参考文献 " + ref.id + " 缺少作者。");
    if (authors) out.push(authors);
    out.push(withPeriod(title + tag));
    if (type.indexOf("/OL") >= 0) {
      var online = [];
      if (ref.date) online.push("(" + clean(ref.date) + ")");
      if (ref.access_date) online.push("[" + clean(ref.access_date) + "]");
      if (online.length) out.push(online.join("") + ".");
      if (ref.url) out.push(clean(ref.url));
      else warnings.push("网络文献 " + ref.id + " 缺少 url。");
    } else if (type === "J" || type === "N") {
      var serial = clean(ref.journal || ref.newspaper);
      var journal = [clean(ref.year), volumeIssue(ref)].filter(Boolean).join(", ");
      var detail = journal + pages(ref);
      var combined = [serial, detail].filter(Boolean).join(", ");
      if (combined) out.push(withPeriod(combined));
    } else if (type === "C") {
      if (ref.booktitle) out.push("//" + withPeriod(clean(ref.booktitle)));
      var conference = [placePublisher(ref), clean(ref.year)].filter(Boolean).join(", ") + pages(ref);
      if (conference) out.push(withPeriod(conference));
    } else if (type === "D") {
      var school = [clean(ref.place), clean(ref.institution || ref.publisher)].filter(Boolean).join(": ");
      var dissertation = [school, clean(ref.year)].filter(Boolean).join(", ");
      if (dissertation) out.push(withPeriod(dissertation));
    } else if (type === "S") {
      var standard = [clean(ref.standard_no), title].filter(Boolean).join(" ");
      out = out.slice(0, out.length - 1);
      out.push(withPeriod(standard + tag));
      var publish = [placePublisher(ref), clean(ref.year)].filter(Boolean).join(", ");
      if (publish) out.push(withPeriod(publish));
    } else if (type === "P") {
      out = out.slice(0, out.length - 1);
      out.push(withPeriod([clean(ref.patent_no), title].filter(Boolean).join(" ") + tag));
      if (ref.date || ref.year) out.push(withPeriod(clean(ref.date || ref.year)));
    } else if (type === "R") {
      var report = [placePublisher(ref), clean(ref.year)].filter(Boolean).join(", ");
      if (report) out.push(withPeriod(report));
    } else {
      var book = [placePublisher(ref), clean(ref.year)].filter(Boolean).join(", ");
      var detailPages = pages(ref);
      if (book) out.push(withPeriod(book + detailPages));
    }
    return out.filter(Boolean).join(" ").replace(/\s+/g, " ").trim();
  }

  function formatAll(references, warnings) {
    return (references || []).map(function (item) {
      var text = format(item.ref || item, warnings);
      return { index: item.index, key: item.key || (item.ref && item.ref.id) || item.id, text: text };
    });
  }

  global.MDWThesisReferences = {
    format: format,
    formatAll: formatAll
  };
})(typeof window !== "undefined" ? window : globalThis);
