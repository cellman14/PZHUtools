/* 工具箱注册表：工具元数据、分类与查找 */
var TBX_CATEGORIES = [
  { id: "to-markdown", label: "转为 Markdown" },
  { id: "document", label: "生成文档" },
  { id: "data", label: "表格数据" }
];
var TBX_TOOLBOX_TOOLS = [];

function tbxRegisterTool(tool) {
  if (!tool || !tool.id || !tool.name || typeof tool.renderSingle !== "function") {
    throw new Error("工具箱工具定义不完整：" + (tool && tool.id || "未知"));
  }
  var existing = TBX_TOOLBOX_TOOLS.some(function (item) { return item.id === tool.id; });
  if (existing) throw new Error("工具箱工具重复注册：" + tool.id);
  TBX_TOOLBOX_TOOLS.push(tool);
}

function tbxGetTool(id) {
  for (var i = 0; i < TBX_TOOLBOX_TOOLS.length; i += 1) {
    if (TBX_TOOLBOX_TOOLS[i].id === id) return TBX_TOOLBOX_TOOLS[i];
  }
  return null;
}

function tbxToolCategoryLabel(id) {
  for (var i = 0; i < TBX_CATEGORIES.length; i += 1) {
    if (TBX_CATEGORIES[i].id === id) return TBX_CATEGORIES[i].label;
  }
  return "工具";
}

function tbxToolSearchText(tool) {
  return [tool.name, tool.summary, tool.note, tool.inputLabel, tool.outputLabel, (tool.keywords || []).join(" "), tbxToolCategoryLabel(tool.category)]
    .join(" ").toLowerCase();
}
