/** 主题方案：只覆盖设计令牌白名单，不含脚本、图片或网络资源。 */

export interface ThemePack {
  id: string;
  name: string;
  desc: string;
  swatches: string[];
  light: Record<string, string>;
  dark: Record<string, string>;
}

export const THEME_PACKS: Record<string, ThemePack> = {
  cornflower: {
    id: 'cornflower',
    name: '矢车菊',
    desc: '默认 · 取自 PZHUtools.svg',
    swatches: ['#5d73b9', '#7b93d6', '#b35c6b', '#a8663f'],
    light: {},
    dark: {},
  },
  qinghe: {
    id: 'qinghe',
    name: '青禾',
    desc: '初版配色 · 薄荷青绿',
    swatches: ['#126b57', '#4ea991', '#9a6516', '#9e4457'],
    light: {
      '--bg': '#f2f5f3', '--surface': '#ffffff', '--surface-2': '#f7faf8', '--surface-3': '#edf3f0',
      '--ink': '#0f1f1a', '--ink-2': '#3f514a', '--ink-3': '#5a6e66', '--ink-4': '#66786f',
      '--line': '#e1e9e4', '--line-2': '#cedbd4',
      '--brand': '#126b57', '--brand-2': '#0c5343', '--brand-ink': '#0c5343',
      '--brand-soft': '#e3f1eb', '--brand-softer': '#f0f8f4', '--brand-contrast': '#ffffff',
      '--amber': '#9a6516', '--amber-soft': '#f8eedc',
      '--red': '#ae3f36', '--red-soft': '#fae9e6',
      '--blue': '#2b6690', '--blue-soft': '#e5eff7',
      '--violet': '#5b5289', '--violet-soft': '#edebf7',
      '--rose': '#9e4457', '--rose-soft': '#f8e8ec',
      '--c1': '#126b57', '--c1-bg': '#e1f0e9', '--c1-line': '#bfddd1',
      '--c2': '#2b6690', '--c2-bg': '#e5eff7', '--c2-line': '#c4daeb',
      '--c3': '#9a6516', '--c3-bg': '#f8eedc', '--c3-line': '#ebd6b4',
      '--c4': '#9e4457', '--c4-bg': '#f8e8ec', '--c4-line': '#ebc9d1',
      '--c5': '#5b5289', '--c5-bg': '#edebf7', '--c5-line': '#d5d0ea',
      '--shadow-1': '0 1px 2px rgba(15, 31, 26, 0.05)',
      '--shadow-2': '0 10px 28px -16px rgba(15, 31, 26, 0.28)',
      '--shadow-3': '0 28px 70px -30px rgba(15, 31, 26, 0.38)',
    },
    dark: {
      '--bg': '#0b1210', '--surface': '#121b18', '--surface-2': '#16211d', '--surface-3': '#1b2823',
      '--ink': '#e6efea', '--ink-2': '#b6c6be', '--ink-3': '#93a69e', '--ink-4': '#7d9088',
      '--line': '#24322c', '--line-2': '#32443c',
      '--brand': '#5cc3a4', '--brand-2': '#7ad3b8', '--brand-ink': '#9de0cb',
      '--brand-soft': '#15332b', '--brand-softer': '#112722', '--brand-contrast': '#06231c',
      '--amber': '#dfa45f', '--amber-soft': '#2e2417',
      '--red': '#e28379', '--red-soft': '#2e1b19',
      '--blue': '#7fb3d6', '--blue-soft': '#16262f',
      '--violet': '#a79ed6', '--violet-soft': '#1e1b2c',
      '--rose': '#d992a2', '--rose-soft': '#2a1a1f',
      '--c1': '#6fcbae', '--c1-bg': '#14322a', '--c1-line': '#1f4a3d',
      '--c2': '#8cbedd', '--c2-bg': '#132833', '--c2-line': '#1d3b4b',
      '--c3': '#dfae6a', '--c3-bg': '#2c2418', '--c3-line': '#43351f',
      '--c4': '#db94a4', '--c4-bg': '#2c1c21', '--c4-line': '#432a31',
      '--c5': '#aca3d8', '--c5-bg': '#201d30', '--c5-line': '#312c49',
      '--shadow-1': '0 1px 2px rgba(0, 0, 0, 0.3)',
      '--shadow-2': '0 10px 28px -16px rgba(0, 0, 0, 0.7)',
      '--shadow-3': '0 28px 70px -30px rgba(0, 0, 0, 0.85)',
    },
  },
  coral: {
    id: 'coral',
    name: '珊瑚町',
    desc: '社区示例 · 暖珊瑚',
    swatches: ['#b35c6b', '#c05260', '#a8663f', '#5d73b9'],
    light: {
      '--bg': '#fbf8f7', '--surface-2': '#fdfaf9', '--surface-3': '#f8efed',
      '--line': '#efe3e1', '--line-2': '#e2ceca',
      '--brand': '#b35c6b', '--brand-2': '#97495a', '--brand-ink': '#8f4053',
      '--brand-soft': '#fbecef', '--brand-softer': '#fdf5f5',
      '--c1': '#b35c6b', '--c1-bg': '#fbecef', '--c1-line': '#f0cdd4',
      '--c2': '#5d73b9', '--c2-bg': '#e7edfb', '--c2-line': '#c4d1f3',
      '--amber': '#a8663f', '--amber-soft': '#fbf0e9',
      '--red': '#a84352', '--red-soft': '#fae8eb',
    },
    dark: {
      '--bg': '#171019', '--surface': '#241a25', '--surface-2': '#2b1e2a', '--surface-3': '#352733',
      '--line': '#422e3d', '--line-2': '#553c4e',
      '--brand': '#eba7b3', '--brand-2': '#f2c2c9', '--brand-ink': '#f6d3d9',
      '--brand-soft': '#452832', '--brand-softer': '#341f28',
      '--c1': '#eba7b3', '--c1-bg': '#452832', '--c1-line': '#5d3945',
      '--c2': '#a8bdf1', '--c2-bg': '#25304f', '--c2-line': '#35456b',
      '--amber': '#e8b08c', '--amber-soft': '#3a2b23',
      '--red': '#f0a0a8', '--red-soft': '#46252e',
    },
  },
  graphite: {
    id: 'graphite',
    name: '石墨蓝',
    desc: '社区示例 · 低饱和',
    swatches: ['#44506b', '#6b7a99', '#8c9ab4', '#a8663f'],
    light: {
      '--bg': '#f5f6f8', '--surface-2': '#f8f9fb', '--surface-3': '#eef0f4',
      '--line': '#e3e6ed', '--line-2': '#d1d6e0',
      '--brand': '#44506b', '--brand-2': '#333e56', '--brand-ink': '#333e56',
      '--brand-soft': '#e8ebf2', '--brand-softer': '#f3f5f8',
      '--c1': '#44506b', '--c1-bg': '#e8ebf2', '--c1-line': '#cbd2df',
      '--c2': '#6b7a99', '--c2-bg': '#edf0f5', '--c2-line': '#d5dce7',
      '--amber': '#8a6a3f', '--amber-soft': '#f7f0e6',
      '--red': '#a34f56', '--red-soft': '#f7e9ea',
    },
    dark: {
      '--bg': '#10141c', '--surface': '#181e28', '--surface-2': '#1e2531', '--surface-3': '#262f3d',
      '--line': '#2d3645', '--line-2': '#3d485a',
      '--brand': '#a9b8d6', '--brand-2': '#c2cde2', '--brand-ink': '#d5deee',
      '--brand-soft': '#2a3549', '--brand-softer': '#202a3a',
      '--c1': '#a9b8d6', '--c1-bg': '#2a3549', '--c1-line': '#3b4a63',
      '--c2': '#8fa2c4', '--c2-bg': '#253042', '--c2-line': '#35435a',
      '--amber': '#d5b184', '--amber-soft': '#352d22',
      '--red': '#d8919a', '--red-soft': '#3b2529',
    },
  },
};

let appliedKeys: string[] = [];

/** 应用主题方案；只写白名单令牌，深浅模式各取对应一套。 */
export function applyPack(id: string): string {
  const pack = THEME_PACKS[id] ?? THEME_PACKS.cornflower;
  const root = document.documentElement;
  appliedKeys.forEach((key) => root.style.removeProperty(key));
  appliedKeys = [];
  const tokens = root.dataset.theme === 'dark' ? pack.dark : pack.light;
  Object.entries(tokens).forEach(([key, value]) => {
    root.style.setProperty(key, value);
    appliedKeys.push(key);
  });
  try {
    localStorage.setItem('pz.pack', pack.id);
  } catch (error) {
    // 存储不可用时只影响记忆，不影响本次显示。
  }
  return pack.id;
}

export function savedPack(): string {
  try {
    const id = localStorage.getItem('pz.pack') ?? '';
    return THEME_PACKS[id] ? id : 'cornflower';
  } catch (error) {
    return 'cornflower';
  }
}
