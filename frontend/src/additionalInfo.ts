import type { AdditionalInfo, AdditionalPolicy, AdditionalProduct, ClauseSource } from './types';

export function normalizeAdditionalInfo(raw: unknown): AdditionalInfo[] {
  if (!raw) return [];
  if (Array.isArray(raw)) {
    if (raw.some(isPolicy)) return policyInfo(raw);
    return productInfo(raw, inferProductTitle(raw));
  }
  if (typeof raw !== 'object') return [];

  const record = raw as Record<string, unknown>;
  const sources = record.clause_sources ?? record.sources;
  const candidates = record.candidate_products ?? record.candidates_products;
  const policies = record.policies ?? record.policy_items;
  if (sources || candidates || record.plan_items || policies) {
    return [
      ...sourceInfo(sources ?? {}),
      ...productInfo(candidates, '候选产品'),
      ...productInfo(record.plan_items, '推荐方案产品'),
      ...policyInfo(policies),
    ];
  }
  return isPolicy(record) ? policyInfo([record]) : sourceInfo(record);
}

function sourceInfo(raw: unknown): AdditionalInfo[] {
  const sources = normalizeSources(raw);
  return sources.length ? [{ type: 'clause_sources', sources }] : [];
}

function productInfo(raw: unknown, title: string): AdditionalInfo[] {
  const products = normalizeProducts(raw);
  return products.length ? [{ type: 'products', title, products }] : [];
}

function policyInfo(raw: unknown): AdditionalInfo[] {
  const policies = Array.isArray(raw) ? raw.filter(isPolicy) : [];
  return policies.length ? [{ type: 'policies', title: '保单信息', policies }] : [];
}

function normalizeSources(raw: unknown): ClauseSource[] {
  const entries: Array<[string | undefined, unknown]> = Array.isArray(raw)
    ? raw.map((item) => [undefined, item])
    : Object.entries(raw as Record<string, unknown>);
  return entries
    .filter(
      (entry): entry is [string | undefined, Record<string, unknown>] =>
        Boolean(entry[1]) && typeof entry[1] === 'object',
    )
    .map(([sourceId, item]) => ({
      ...item,
      source_id: String(item.source_id ?? sourceId ?? ''),
    }))
    .filter((item) => item.source_id);
}

function normalizeProducts(raw: unknown): AdditionalProduct[] {
  if (!Array.isArray(raw)) return [];
  return raw.filter((item): item is AdditionalProduct => Boolean(item) && typeof item === 'object');
}

function isPolicy(value: unknown): value is AdditionalPolicy {
  if (!value || typeof value !== 'object') return false;
  const record = value as AdditionalPolicy;
  return Boolean(
    record.policy_number || record.effective_at || record.coverage_snapshot || record.policy_snapshot,
  );
}

function inferProductTitle(items: unknown[]): string {
  const first = items.find((item) => Boolean(item) && typeof item === 'object') as
    Record<string, unknown> | undefined;
  return first?.product_id ? '推荐方案产品' : '候选产品';
}

function uniqueBy<T>(items: T[], key: keyof T): T[] {
  return [...new Map(items.map((item) => [item[key], item])).values()];
}

export function mergeAdditionalInfo(
  current: AdditionalInfo[] = [],
  incoming: AdditionalInfo[],
): AdditionalInfo[] {
  const groups = [...current];
  for (const next of incoming) {
    const index = groups.findIndex(
      (g) =>
        g.type === next.type &&
        (g.type !== 'products' || (next.type === 'products' && g.title === next.title)),
    );
    const group = groups[index];
    if (!group) {
      groups.push(next);
    } else if (group.type === 'clause_sources' && next.type === 'clause_sources') {
      groups[index] = { ...group, sources: uniqueBy([...group.sources, ...next.sources], 'source_id') };
    } else if (group.type === 'products' && next.type === 'products') {
      groups[index] = { ...group, products: uniqueBy([...group.products, ...next.products], 'id') };
    } else if (group.type === 'policies' && next.type === 'policies') {
      groups[index] = { ...group, policies: uniqueBy([...group.policies, ...next.policies], 'id') };
    }
  }
  return groups;
}
