import { Alert, Button, Drawer, Empty, List, Modal, Popconfirm, Spin, Tabs } from 'antd';
import { useCallback, useEffect, useState } from 'react';

import { cancelOrder, getAccount, getClaimGuide, isUnauthorized } from './api';
import { PolicyInfoCard } from './PolicyInfoCard';
import type { Account, ApplyProductTarget, ClaimGuide, Order } from './types';

interface AccountDrawerProps {
  initialTab: 'plans' | 'orders';
  onClose: () => void;
  onSessionExpired: () => void;
  onApplyProduct: (target: ApplyProductTarget) => void;
}

const ORDER_LABELS: Record<Order['status'], string> = {
  pending_payment: '待支付',
  pending_policy: '待出单',
  paid: '已支付',
  completed: '已完成',
  cancelled: '已取消',
};

export function AccountDrawer({ initialTab, onClose, onSessionExpired, onApplyProduct }: AccountDrawerProps) {
  const [account, setAccount] = useState<Account>();
  const [guide, setGuide] = useState<ClaimGuide>();
  const [error, setError] = useState('');

  const handleError = useCallback(
    (reason: unknown) => {
      if (isUnauthorized(reason)) onSessionExpired();
      else setError(reason instanceof Error ? reason.message : '请求失败');
    },
    [onSessionExpired],
  );

  useEffect(() => {
    getAccount().then(setAccount).catch(handleError);
  }, [handleError]);

  async function cancel(id: string) {
    try {
      const cancelled = await cancelOrder(id);
      setAccount(
        (current) =>
          current && {
            ...current,
            orders: current.orders.map((order) => (order.id === id ? cancelled : order)),
          },
      );
    } catch (reason) {
      handleError(reason);
    }
  }

  const tabs = account && [
    {
      key: 'plans',
      label: '方案',
      children: (
        <List
          dataSource={account.plans}
          renderItem={(plan) => (
            <List.Item>
              <div className="account-item">
                <strong>
                  {plan.plan_name} · 第 {plan.version} 版
                </strong>
                <span>{plan.summary}</span>
                <span>年缴预算 ¥{plan.annual_premium_budget}</span>
                {plan.items.map((item) => (
                  <div className="account-row" key={item.id}>
                    {item.product.name}
                    {item.status === 'insured' ? (
                      '（已投保）'
                    ) : (
                      <Button
                        size="small"
                        onClick={() =>
                          onApplyProduct({
                            planId: plan.id,
                            itemId: item.id,
                            productId: String(item.product_id),
                          })
                        }
                      >
                        去投保
                      </Button>
                    )}
                  </div>
                ))}
              </div>
            </List.Item>
          )}
        />
      ),
    },
    {
      key: 'policies',
      label: '保单',
      children: account.policies.length ? (
        account.policies.map((policy) => (
          <section className="account-item" key={policy.id}>
            <PolicyInfoCard policy={policy} />
            <Button onClick={() => getClaimGuide(policy.id).then(setGuide).catch(handleError)}>
              查看理赔指引
            </Button>
          </section>
        ))
      ) : (
        <Empty description="暂无保单" />
      ),
    },
    {
      key: 'claims',
      label: '理赔记录',
      children: (
        <List
          dataSource={account.claims}
          renderItem={(claim) => (
            <List.Item>
              <List.Item.Meta
                title={claim.claim_number}
                description={
                  <>
                    {claim.policy?.policy_number} · {claim.description}
                    <br />
                    {claim.status_message}
                  </>
                }
              />
            </List.Item>
          )}
        />
      ),
    },
    {
      key: 'orders',
      label: '演示订单',
      children: (
        <List
          dataSource={account.orders}
          renderItem={(order) => (
            <List.Item>
              <List.Item.Meta
                title={order.order_number}
                description={`${order.items.length} 款产品 · ¥${order.total_premium} · ${ORDER_LABELS[order.status]}`}
              />
              {order.status === 'pending_payment' && (
                <Popconfirm title="确认取消该演示订单？" onConfirm={() => cancel(order.id)}>
                  <Button danger>取消订单</Button>
                </Popconfirm>
              )}
            </List.Item>
          )}
        />
      ),
    },
  ];

  return (
    <Drawer
      open
      title={account ? `我的保障 · ${account.user.display_name || account.user.username}` : '我的保障'}
      width={640}
      onClose={onClose}
    >
      {error && <Alert type="error" message={error} />}
      {!account && !error && <Spin />}
      {tabs && <Tabs defaultActiveKey={initialTab} items={tabs} />}
      <Modal
        open={Boolean(guide)}
        footer={null}
        title={guide?.product_name}
        onCancel={() => setGuide(undefined)}
      >
        {guide?.steps.map((step) => (
          <p key={step.title}>
            <strong>{step.title} </strong>
            {step.description}
          </p>
        ))}
        <h4>参考材料</h4>
        {guide?.materials.map((item) => (
          <p key={item.name}>
            {item.name} · {item.remark}
          </p>
        ))}
        {guide?.notes.map((note) => (
          <p key={note}>{note}</p>
        ))}
        <a href={guide?.download_uri}>下载教学理赔申请表</a>
      </Modal>
    </Drawer>
  );
}
