export function readMap(name: string): Record<string, boolean> {
  try {
    const raw = localStorage.getItem(name);
    if (!raw) return {};
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {};
    const map: Record<string, boolean> = {};
    for (const [key, value] of Object.entries(parsed as Record<string, unknown>)) {
      if (value === true) map[key] = true;
    }
    return map;
  } catch {
    return {};
  }
}

export function writeMap(name: string, value: Record<string, boolean>): void {
  try {
    localStorage.setItem(name, JSON.stringify(value));
  } catch {
    /* 隐私模式下忽略 */
  }
}
