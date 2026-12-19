import { formatCategoryLabel } from './categoryLabels';
import { formatMoney, textOf } from './format';
import type { AdditionalPolicy } from './types';

export function PolicyInfoCard({ policy }: { policy: AdditionalPolicy }) {
  const productName = textOf(policy.product?.name ?? policy.policy_snapshot?.product_name ?? '保险产品');
  const category = textOf(policy.product?.category ?? policy.policy_snapshot?.category);
  const coverageAmount =
    policy.coverage_amount ??
    policy.coverage_snapshot?.coverage_amount ??
    policy.coverage_snapshot?.annual_limit;
  return (
    <article className="policy-card">
      <div className="policy-card__top">
        <div>
          <strong>{productName}</strong>
          {policy.policy_number ? <span>{textOf(policy.policy_number)}</span> : null}
        </div>
        <em className={`policy-status policy-status--${textOf(policy.status || 'active')}`}>
          {formatPolicyStatus(policy.status)}
        </em>
      </div>
      <dl>
        {category ? <PolicyField label="险种" value={formatCategoryLabel(category)} /> : null}
        <PolicyField label="被保人" value={textOf(policy.insured_name || '未提供')} />
        {policy.insured_phone ? <PolicyField label="联系电话" value={textOf(policy.insured_phone)} /> : null}
        <PolicyField label="保障期间" value={policyPeriod(policy)} />
        {coverageAmount ? <PolicyField label="保额/限额" value={`¥${formatMoney(coverageAmount)}`} /> : null}
        {policy.premium_amount ? (
          <PolicyField label="保费" value={`¥${formatMoney(policy.premium_amount)} / 年`} />
        ) : null}
      </dl>
    </article>
  );
}

function PolicyField({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function policyPeriod(policy: AdditionalPolicy): string {
  const start = formatDate(policy.effective_at);
  const end = formatDate(policy.expires_at);
  if (start && end) return `${start} 至 ${end}`;
  return start || end || '未提供';
}

function formatDate(value: unknown): string {
  const text = textOf(value);
  return text ? text.slice(0, 10) : '';
}

function formatPolicyStatus(value: unknown): string {
  switch (textOf(value)) {
    case 'active':
      return '生效中';
    case 'pending':
      return '待生效';
    case 'expired':
      return '已失效';
    case 'cancelled':
    case 'terminated':
      return '已终止';
    default:
      return textOf(value || '未知');
  }
}
