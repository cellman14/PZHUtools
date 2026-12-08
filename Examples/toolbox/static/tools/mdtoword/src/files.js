/* 文件读取、编码检测与下载；转换过程不发起网络请求 */
(function (global) {
  "use strict";

  var MAX_FILE_BYTES = 25 * 1024 * 1024;
  var MAX_IMAGE_BYTES = 10 * 1024 * 1024;
  var MAX_IMAGE_DIMENSION = 4000;
  var ACCEPT_EXTENSIONS = [".md", ".markdown", ".txt"];
  var IMAGE_EXTENSIONS = [".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"];
  var IMAGE_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp"
  };

  function extension(name) {
    var match = String(name || "").match(/\.([^.\\/]+)$/);
    return match ? "." + match[1].toLowerCase() : "";
  }

  function formatBytes(bytes) {
    var value = Number(bytes) || 0;
    if (value < 1024) return value + " B";
    if (value < 1024 * 1024) return (value / 1024).toFixed(value < 10240 ? 1 : 0) + " KB";
    return (value / (1024 * 1024)).toFixed(value < 10 * 1024 * 1024 ? 1 : 0) + " MB";
  }

  function validate(file) {
    if (!file) return "请选择一个 Markdown 文件。";
    if (ACCEPT_EXTENSIONS.indexOf(extension(file.name)) < 0) {
      return "只支持 .md、.markdown 或 .txt 文件。";
    }
    if (!file.size) return "文件为空：" + file.name + "。";
    if (file.size > MAX_FILE_BYTES) {
      return "文件超过 " + formatBytes(MAX_FILE_BYTES) + " 上限：" + formatBytes(file.size) + "。";
    }
    return "";
  }

  function readArrayBuffer(file) {
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onload = function () { resolve(reader.result); };
      reader.onerror = function () { reject(new Error("读取文件失败：" + (file && file.name || "未知文件"))); };
      reader.readAsArrayBuffer(file);
    });
  }

  function decodeBytes(buffer, encoding) {
    var bytes = new Uint8Array(buffer);
    var label = String(encoding || "auto").toLowerCase();
    if (label === "auto") {
      if (bytes.length >= 3 && bytes[0] === 0xEF && bytes[1] === 0xBB && bytes[2] === 0xBF) {
        label = "utf-8";
        bytes = bytes.subarray(3);
      } else if (bytes.length >= 2 && bytes[0] === 0xFF && bytes[1] === 0xFE) {
        label = "utf-16le";
        bytes = bytes.subarray(2);
      } else if (bytes.length >= 2 && bytes[0] === 0xFE && bytes[1] === 0xFF) {
        label = "utf-16be";
        bytes = bytes.subarray(2);
      } else {
        try {
          return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
        } catch (error) {
          label = "gb18030";
        }
      }
    }
    var decoder;
    try {
      decoder = new TextDecoder(label, { fatal: false });
    } catch (error) {
      decoder = new TextDecoder("utf-8", { fatal: false });
    }
    return decoder.decode(bytes).replace(/^\uFEFF/, "");
  }

  function readText(file, encoding) {
    return readArrayBuffer(file).then(function (buffer) {
      return decodeBytes(buffer, encoding);
    });
  }

  function imageMime(file) {
    var type = String(file && file.type || "").toLowerCase();
    if (/^image\/(png|jpeg|webp|gif|bmp)$/.test(type)) return type;
    return IMAGE_MIME[extension(file && file.name)] || "";
  }

  function isImageFile(file) {
    if (!file) return false;
    if (String(file.type || "").toLowerCase().indexOf("image/") === 0) return true;
    return IMAGE_EXTENSIONS.indexOf(extension(file.name)) >= 0;
  }

  function validateImage(file) {
    if (!file) return "请选择图片文件。";
    if (extension(file.name) === ".svg" || String(file.type || "").toLowerCase() === "image/svg+xml") {
      return "不支持 SVG 图片，请先导出为 PNG 或 JPEG。";
    }
    if (!isImageFile(file)) return "只支持 PNG、JPEG、WebP、GIF 或 BMP 图片。";
    if (!file.size) return "图片为空：" + file.name + "。";
    if (file.size > MAX_IMAGE_BYTES) {
      return "图片超过 " + formatBytes(MAX_IMAGE_BYTES) + " 上限：" + file.name + "。";
    }
    return "";
  }

  function decodeImage(file) {
    return readArrayBuffer(file).then(function (buffer) {
      var mime = imageMime(file) || "image/png";
      var url = URL.createObjectURL(new Blob([buffer], { type: mime }));
      return new Promise(function (resolve, reject) {
        var image = new Image();
        image.onload = function () { resolve({ image: image, url: url }); };
        image.onerror = function () {
          URL.revokeObjectURL(url);
          reject(new Error("无法解码图片：" + file.name));
        };
        image.src = url;
      });
    });
  }

  function encodePng(image) {
    var width = image.naturalWidth || image.width || 0;
    var height = image.naturalHeight || image.height || 0;
    if (!width || !height) return Promise.reject(new Error("图片尺寸无效。"));
    var scale = Math.min(1, MAX_IMAGE_DIMENSION / Math.max(width, height));
    var outWidth = Math.max(1, Math.round(width * scale));
    var outHeight = Math.max(1, Math.round(height * scale));
    var canvas = document.createElement("canvas");
    canvas.width = outWidth;
    canvas.height = outHeight;
    var context = canvas.getContext("2d");
    if (!context) return Promise.reject(new Error("浏览器不支持 canvas，无法处理图片。"));
    context.drawImage(image, 0, 0, outWidth, outHeight);
    if (!canvas.toBlob) return Promise.reject(new Error("浏览器不支持图片编码。"));
    return new Promise(function (resolve, reject) {
      canvas.toBlob(function (blob) {
        if (!blob) {
          reject(new Error("图片编码失败。"));
          return;
        }
        blob.arrayBuffer().then(function (buffer) {
          resolve({ bytes: new Uint8Array(buffer), width: outWidth, height: outHeight });
        }).catch(reject);
      }, "image/png");
    });
  }

  function loadImage(file) {
    var problem = validateImage(file);
    if (problem) return Promise.reject(new Error(problem));
    return decodeImage(file).then(function (decoded) {
      return encodePng(decoded.image).then(function (encoded) {
        URL.revokeObjectURL(decoded.url);
        return {
          name: file.name,
          bytes: encoded.bytes,
          width: encoded.width,
          height: encoded.height,
          mime: "image/png",
          sourceMime: imageMime(file) || "",
          sourceBytes: file.size,
          previewUrl: URL.createObjectURL(new Blob([encoded.bytes], { type: "image/png" }))
        };
      }, function (error) {
        URL.revokeObjectURL(decoded.url);
        throw error;
      });
    });
  }

  var imageMap = new Map();

  function imageKey(value) {
    return String(value == null ? "" : value).replace(/\\/g, "/").replace(/^\.\//, "").trim();
  }

  function getImage(src) {
    var key = imageKey(src);
    if (!key) return null;
    if (imageMap.has(key)) return imageMap.get(key);
    var base = key.replace(/^.*\//, "");
    if (imageMap.has(base)) return imageMap.get(base);
    var lower = base.toLowerCase();
    var found = null;
    imageMap.forEach(function (item, name) {
      if (String(name).replace(/^.*\//, "").toLowerCase() === lower) found = item;
    });
    return found;
  }

  function addImage(file) {
    return loadImage(file).then(function (record) {
      var previous = getImage(record.name);
      if (previous && previous.previewUrl) URL.revokeObjectURL(previous.previewUrl);
      imageMap.set(record.name, record);
      return record;
    });
  }

  function addImages(files) {
    return Promise.all(Array.prototype.map.call(files || [], addImage));
  }

  function removeImage(name) {
    var record = getImage(name);
    if (!record) return false;
    if (record.previewUrl) URL.revokeObjectURL(record.previewUrl);
    imageMap.delete(record.name);
    return true;
  }

  function clearImages() {
    imageMap.forEach(function (record) {
      if (record.previewUrl) URL.revokeObjectURL(record.previewUrl);
    });
    imageMap.clear();
  }

  function listImages() {
    return Array.from(imageMap.values());
  }

  function download(blob, filename) {
    var url = URL.createObjectURL(blob);
    var link = document.createElement("a");
    link.href = url;
    link.download = filename || "document.docx";
    link.rel = "noopener";
    document.body.appendChild(link);
    link.click();
    link.remove();
    global.setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
  }

  global.MDWFiles = {
    maxBytes: MAX_FILE_BYTES,
    maxImageBytes: MAX_IMAGE_BYTES,
    maxImageDimension: MAX_IMAGE_DIMENSION,
    validate: validate,
    readText: readText,
    formatBytes: formatBytes,
    download: download,
    isImageFile: isImageFile,
    validateImage: validateImage,
    getImage: getImage,
    addImage: addImage,
    addImages: addImages,
    removeImage: removeImage,
    clearImages: clearImages,
    listImages: listImages
  };

  global.MDWImages = {
    get: getImage,
    list: listImages,
    add: addImage,
    addFiles: addImages,
    remove: removeImage,
    clear: clearImages,
    validate: validateImage
  };
})(typeof window !== "undefined" ? window : globalThis);
