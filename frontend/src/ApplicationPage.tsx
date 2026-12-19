import {
  ArrowLeftOutlined,
  CheckCircleOutlined,
  FileTextOutlined,
  HeartOutlined,
  IdcardOutlined,
  PayCircleOutlined,
  SafetyCertificateOutlined,
} from '@ant-design/icons';
import { Alert, Button, Steps } from 'antd';
import { useCallback, useEffect, useState } from 'react';

import { ApiError, getInsurancePlan, isUnauthorized, markPlanItemInsured } from './api';
import { PremiumForm, QuoteSummary } from './PremiumForm';
import type { AuthSession, PlanItem, Quote } from './types';

interface ApplicationPageProps {
  session: AuthSession;
  onBack: () => void;
  onSessionExpired: () => void;
}

const APPLICATION_STEPS = [
  { title: '保费试算', icon: <PayCircleOutlined /> },
  { title: '客户告知', icon: <FileTextOutlined /> },
  { title: '健康告知', icon: <HeartOutlined /> },
  { title: '保单信息', icon: <IdcardOutlined /> },
  { title: '模拟支付', icon: <CheckCircleOutlined /> },
];

export function ApplicationPage({ session, onBack, onSessionExpired }: ApplicationPageProps) {
  const params = new URLSearchParams(window.location.search);
  const productId = params.get('product_id');
  const planId = params.get('plan_id');
  const itemId = params.get('item_id');
  const [currentStep, setCurrentStep] = useState(0);
  const [paying, setPaying] = useState(false);
  const [paid, setPaid] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [item, setItem] = useState<PlanItem>();
  const [quote, setQuote] = useState<Quote | null>(null);
  const [noTemplate, setNoTemplate] = useState(false);
  const unavailable = useCallback(() => setNoTemplate(true), []);

  useEffect(() => {
    if (!planId || !itemId) return;
    getInsurancePlan(planId)
      .then((plan) => {
        const selected = plan.items.find(
          (value) => value.id === itemId && String(value.product_id) === productId,
        );
        if (!selected) throw new Error('方案项已变更，请返回顾问重新选择');
        setItem(selected);
        setPaid(selected.status === 'insured');
      })
      .catch((reason) => {
        if (isUnauthorized(reason)) onSessionExpired();
        setError(reason.message);
      });
  }, [planId, itemId, productId, onSessionExpired]);

  async function pay() {
    if (!planId || !itemId || paying || paid) return;
    setPaying(true);
    setError(null);
    try {
      await markPlanItemInsured(planId, itemId, quote?.quote_id);
      setPaid(true);
    } catch (reason) {
      if (isUnauthorized(reason)) {
        onSessionExpired();
        return;
      }
      if (reason instanceof ApiError && reason.code === 'QUOTE_EXPIRED') {
        setQuote(null);
        setCurrentStep(0);
      }
      setError(reason instanceof Error ? reason.message : '模拟支付失败，请稍后重试');
    } finally {
      setPaying(false);
    }
  }

  const isLastStep = currentStep === APPLICATION_STEPS.length - 1;

  return (
    <div className="application-page">
      <header className="advisor-header">
        <div className="brand">
          <span className="brand__mark">
            <SafetyCertificateOutlined />
          </span>
          <span>
            <strong>安心保</strong>
            <small>投保流程</small>
          </span>
        </div>
        <div>
          <span>{session.user.display_name || session.user.username}</span>
          <Button icon={<ArrowLeftOutlined />} onClick={onBack}>
            返回顾问
          </Button>
        </div>
      </header>

      <main className="application-shell">
        <section className="application-header">
          <div>
            <span>当前产品</span>
            <h1>{item?.product.name ?? '投保演示'}</h1>
            <p>仅用于教学演示，不会实际扣款或产生真实保险保障。</p>
          </div>
        </section>

        <section className="application-flow">
          <Steps current={paid ? APPLICATION_STEPS.length : currentStep} items={APPLICATION_STEPS} />
          {error ? <Alert showIcon type="error" message={error} /> : null}
          {paid ? (
            <Alert
              showIcon
              type="success"
              message="模拟投保成功"
              description="已生成教学保单，可返回商城查看或向顾问咨询理赔流程。"
            />
          ) : (
            <div className="application-step-body">
              <h2>{APPLICATION_STEPS[currentStep].title}</h2>
              {item && (
                <div hidden={currentStep !== 0}>
                  <PremiumForm
                    productId={item.product_id}
                    onQuote={setQuote}
                    onUnavailable={unavailable}
                    onSessionExpired={onSessionExpired}
                  />
                </div>
              )}
              {quote && <QuoteSummary quote={quote} />}
              {noTemplate && (
                <p>
                  无试算模板，教学保单沿用方案年缴预算（
                  {item?.annual_premium_budget ? `¥${item.annual_premium_budget}` : '未填写'}）。
                </p>
              )}
              {currentStep === 1 && <p>模拟试算仅供参考。实际投保前请阅读产品条款、责任免除和投保须知。</p>}
              {currentStep === 2 && <p>本次演示不收集健康信息，也不作出核保结论。</p>}
              {currentStep === 3 && <p>教学保单将保存当前方案中的被保人画像、产品和保障信息。</p>}
              {isLastStep && <p>确认后将该方案项标为已投保并生成教学保单，不涉及真实支付。</p>}
              {!planId || !itemId ? (
                <Alert
                  showIcon
                  type="warning"
                  message="缺少方案项信息"
                  description="当前入口没有携带 plan_id 或 item_id，无法在支付后更新投保状态。请从保险方案产品卡片进入投保流程。"
                />
              ) : null}
              <div className="application-actions">
                {currentStep > 0 ? (
                  <Button onClick={() => setCurrentStep((step) => step - 1)}>上一步</Button>
                ) : null}
                {isLastStep ? (
                  <Button
                    type="primary"
                    icon={<PayCircleOutlined />}
                    loading={paying}
                    disabled={!planId || !itemId}
                    onClick={() => void pay()}
                  >
                    确认模拟支付
                  </Button>
                ) : (
                  <Button
                    type="primary"
                    disabled={!item || (!quote && !noTemplate)}
                    onClick={() => {
                      setError(null);
                      setCurrentStep((step) => step + 1);
                    }}
                  >
                    下一步
                  </Button>
                )}
              </div>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
