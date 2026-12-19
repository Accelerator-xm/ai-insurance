export function textOf(value: unknown): string {
  return value == null ? '' : String(value);
}

export function formatMoney(value: unknown): string {
  const amount = Number(value);
  return Number.isFinite(amount) ? amount.toLocaleString('zh-CN') : textOf(value);
}
