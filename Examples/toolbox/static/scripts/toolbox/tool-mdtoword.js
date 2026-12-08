/* Markdown → Word（mdtoword 子应用）：工具箱内嵌完整转换器，另提供新标签页入口 */
(function () {
  var TBX_MDTOWORD_BASE = "/tools/pzhutools/toolbox/tools/mdtoword/index.html";

  function tbxRenderMdtowordTool(host) {
    host.innerHTML =
      '<div class="toolbox-toolbar-row">' +
      '<a class="outline-button" href="' + TBX_MDTOWORD_BASE + '" target="_blank" rel="noopener">在新标签页打开</a>' +
      '</div>' +
      '<div class="toolbox-embed">' +
      '<iframe class="toolbox-embed-frame" src="' + TBX_MDTOWORD_BASE + '" title="mdtoword：Markdown 转 Word" loading="lazy"></iframe>' +
      '</div>' +
      '<p class="toolbox-inline-note">LaTeX 公式先预览为 MathML，导出为 Word 原生 OMML；支持代码高亮、课程设计报告与毕业论文（设计）模板。全部转换在本机完成，文件不会上传。</p>';
  }

  tbxRegisterTool({
    id: "markdown-to-docx",
    name: "Markdown 转 Word",
    summary: "公式可编辑，支持论文模板。",
    category: "document",
    icon: "icon-doc",
    art: "/tools/pzhutools/toolbox/theme/toolbox/tool-md-to-word.webp",
    inputLabel: "Markdown (.md)",
    outputLabel: "Word (.docx)",
    keywords: ["markdown", "md", "word", "docx", "文档", "公式", "omml", "论文", "课程设计", "毕业论文"],
    note: "内嵌 mdtoword：公式保持可编辑、代码高亮、课程设计报告与毕业论文模板；无批量模式。",
    renderSingle: tbxRenderMdtowordTool
  });
}());
