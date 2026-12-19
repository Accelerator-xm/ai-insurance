import { Alert, Button, Form, InputNumber, Select, Spin } from 'antd';
import { useEffect, useState } from 'react';

import { ApiError, calculatePremium, getPricingSchema, isUnauthorized } from './api';
import { formatMoney } from './format';
import type { PricingTemplate, Quote } from './types';

interface PremiumFormProps {
  productId: number;
  onQuote: (quote: Quote | null) => void;
  onUnavailable?: () => void;
  onSessionExpired?: () => void;
}

export function PremiumForm({ productId, onQuote, onUnavailable, onSessionExpired }: PremiumFormProps) {
  const [template, setTemplate] = useState<PricingTemplate>();
  const [calculating, setCalculating] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let ignore = false;
    getPricingSchema(productId)
      .then((result) => {
        if (!ignore) setTemplate(result);
      })
      .catch((reason) => {
        if (ignore) return;
        if (reason instanceof ApiError && reason.code === 'PRICING_SCHEMA_NOT_FOUND') onUnavailable?.();
        setError(reason.message);
      });
    return () => {
      ignore = true;
    };
  }, [productId, onUnavailable]);

  async function calculate(answers: Record<string, unknown>) {
    if (!template) return;
    setCalculating(true);
    setError('');
    try {
      onQuote(await calculatePremium(template, answers));
    } catch (reason) {
      if (isUnauthorized(reason)) onSessionExpired?.();
      setError(reason instanceof Error ? reason.message : '试算失败');
    } finally {
      setCalculating(false);
    }
  }

  if (!template) return error ? <Alert showIcon type="info" message={error} /> : <Spin />;
  const { schema } = template;
  return (
    <Form layout="vertical" onFinish={calculate} onValuesChange={() => onQuote(null)} disabled={calculating}>
      <div className="premium-fields">
        {schema.fields.map((field) => {
          const options = field.options_ref ? schema[field.options_ref] : field.options;
          return (
            <Form.Item
              key={field.key}
              label={field.label}
              name={field.key.split('.')}
              rules={[{ required: field.required, message: `请填写${field.label}` }]}
            >
              {options ? (
                <Select
                  placeholder="请选择"
                  options={options.map((option) =>
                    typeof option === 'number'
                      ? { label: `${formatMoney(option)} 元`, value: option }
                      : option,
                  )}
                />
              ) : (
                <InputNumber
                  min={field.min}
                  max={field.max}
                  precision={field.type === 'integer' ? 0 : 2}
                  placeholder={`${field.min} – ${field.max}`}
                />
              )}
            </Form.Item>
          );
        })}
      </div>
      {error && <Alert message={error} type="error" showIcon />}
      <Button htmlType="submit" loading={calculating}>
        模拟试算
      </Button>
    </Form>
  );
}

export function QuoteSummary({ quote }: { quote: Quote }) {
  return (
    <Alert
      type="success"
      showIcon
      message={`模拟年缴保费 ¥${quote.annual_premium}`}
      description={`${quote.warnings.join(' ')} 报价有效至 ${new Date(quote.expires_at).toLocaleString('zh-CN')}。`}
    />
  );
}
