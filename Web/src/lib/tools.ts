/**
 * 工具的宿主入口：由清单的 `[presentation]` 派生，不单独维护一份状态。
 *
 * 工具只声明 label / group / icon / order；落在哪里、每组显示几条由宿主决定。
 */
import type { ToolRecord } from './api';

export interface EmbedEntry {
  toolId: string;
  label: string;
  group: string;
  icon: string;
  order: number;
}

export interface GroupedEntries {
  inline: EmbedEntry[];
  overflow: EmbedEntry[];
}

/** 侧边栏每个分组最多直接显示的动态入口数，其余折叠进「更多工具」。 */
export const MAX_INLINE_PER_GROUP = 3;

const TOOL_HASH_PREFIX = 'tool/';

export const EMBED_GROUP_LABELS: Record<string, string> = {
  campus: '校园',
  community: '社区',
  platform: '平台',
};

export function toolHash(toolId: string): string {
  return `${TOOL_HASH_PREFIX}${toolId}`;
}

export function toolIdFromHash(hash: string): string {
  if (!hash.startsWith(TOOL_HASH_PREFIX)) return '';
  try {
    return decodeURIComponent(hash.slice(TOOL_HASH_PREFIX.length));
  } catch {
    return hash.slice(TOOL_HASH_PREFIX.length);
  }
}

/** 可嵌入的工具：已启用、清单声明了入口，且具备独立页面。 */
export function embedEntries(tools: ToolRecord[]): EmbedEntry[] {
  return tools
    .filter(
      (tool) =>
        tool.state === 'enabled' &&
        !!tool.presentation &&
        (tool.capabilities?.ui ?? []).includes('iframe'),
    )
    .map((tool) => ({
      toolId: tool.id,
      label: tool.presentation!.label,
      group: tool.presentation!.group,
      icon: tool.presentation!.icon,
      order: tool.presentation!.order,
    }))
    .sort(
      (a, b) =>
        a.order - b.order ||
        a.label.localeCompare(b.label, 'zh-CN') ||
        a.toolId.localeCompare(b.toolId),
    );
}

export function splitEntries(entries: EmbedEntry[]): GroupedEntries {
  const count: Record<string, number> = {};
  const inline: EmbedEntry[] = [];
  const overflow: EmbedEntry[] = [];
  for (const entry of entries) {
    count[entry.group] = (count[entry.group] ?? 0) + 1;
    (count[entry.group] <= MAX_INLINE_PER_GROUP ? inline : overflow).push(entry);
  }
  return { inline, overflow };
}

export function entriesInGroup(entries: EmbedEntry[], group: string): EmbedEntry[] {
  return entries.filter((entry) => entry.group === group);
}
