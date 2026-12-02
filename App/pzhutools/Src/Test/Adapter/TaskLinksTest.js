/* Run with node --test; executes real renderers without browser/network IO. */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function setup() {
  const targets = { 'task-list': { innerHTML: '' }, 'task-screen-list': { innerHTML: '' } };
  const context = vm.createContext({
    URL, console, window: {}, location: { href: 'http://localhost:8766/' },
    setInterval() { return 1; }, clearInterval() {},
    document: {
      getElementById(id) { return targets[id] || null; },
      querySelectorAll() { return []; },
      createElement() { return {
        textContent: '',
        get innerHTML() { return this.textContent.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;'); }
      }; }
    }
  });
  for (const file of ['core.js', 'tasks.js']) {
    vm.runInContext(fs.readFileSync(path.resolve(__dirname, '../../../static/scripts', file), 'utf8'), context);
  }
  context.state.apiOk = true;
  return { context, targets };
}

for (const [kind, header, label] of [['work', 8, '作业'], ['exam', 9, '考试']]) {
  test(`${kind}: both screens use desktop module URL and escaped label`, () => {
    const { context, targets } = setup();
    context.state.pending = [{ type: kind, title: '标题" <x>', course: '课程',
      url: `https://mooc1.chaoxing.com/visit/stucoursemiddle?courseid=1&clazzid=2&cpi=3&ismooc2=1&v=2&pageHeader=${header}` }];
    for (const id of Object.keys(targets)) {
      context.renderTasks(id);
      const html = targets[id].innerHTML;
      assert.match(html, /href="https:\/\/mooc1\.chaoxing\.com\/visit\/stucoursemiddle\?/);
      assert.ok(html.includes(`pageHeader=${header}"`));
      assert.ok(html.includes(`打开课程${label}模块（电脑端）`));
      assert.ok(html.includes('标题&quot; &lt;x&gt;'));
      assert.match(html, /target="_blank" rel="noopener"/);
      assert.doesNotMatch(html, /mooc1-api|\/phone\//);
    }
  });
}

test('missing and unsafe links are disabled, not current-page or mobile fallbacks', () => {
  for (const url of ['', null, undefined, 'javascript:alert(1)']) {
    const { context, targets } = setup();
    context.state.pending = [{ type: 'work', title: '作业', url }];
    context.renderTasks('task-list');
    assert.match(targets['task-list'].innerHTML, /aria-disabled="true"/);
    assert.match(targets['task-list'].innerHTML, /课程链接暂不可用/);
    assert.doesNotMatch(targets['task-list'].innerHTML, /<a |href=/);
  }
});

test('empty list still renders existing empty state', () => {
  const { context, targets } = setup();
  context.renderTasks('task-list');
  assert.match(targets['task-list'].innerHTML, /暂无待办事项/);
});

test('work without a deadline is labelled 未提供截止时间', () => {
  const { context, targets } = setup();
  context.state.pending = [{
    type: 'work', title: '示例作业', course: '示例课程', status: '未提交', url: ''
  }];
  context.renderTasks('task-list');
  assert.ok(targets['task-list'].innerHTML.includes('未提供截止时间'));
  assert.doesNotMatch(targets['task-list'].innerHTML, /task-row-expired/);
});
