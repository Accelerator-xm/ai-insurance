import { LockOutlined, MailOutlined, UserOutlined } from '@ant-design/icons';
import { Alert, Button, Form, Input, Modal } from 'antd';
import { useState } from 'react';

import { authenticate } from './api';
import type { AuthFormValues, AuthSession } from './types';

interface AuthModalProps {
  open: boolean;
  onCancel: () => void;
  onSuccess: (session: AuthSession) => void;
}

export function AuthModal({ open, onCancel, onSuccess }: AuthModalProps) {
  const [registering, setRegistering] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function submit(values: AuthFormValues) {
    setLoading(true);
    setError('');
    try {
      onSuccess(await authenticate(values));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '登录失败');
    } finally {
      setLoading(false);
    }
  }

  return (
    <Modal
      open={open}
      footer={null}
      width={420}
      onCancel={onCancel}
      afterClose={() => setError('')}
      destroyOnHidden
      centered
    >
      <div className="auth-modal__header">
        <h2>{registering ? '注册安心保账号' : '欢迎来到安心保'}</h2>
        <p>登录后可使用智能顾问服务</p>
      </div>
      {error && <Alert className="auth-modal__alert" message={error} type="error" showIcon />}
      <Form<AuthFormValues> layout="vertical" onFinish={submit} requiredMark={false}>
        <Form.Item
          label={registering ? '用户名' : '用户名或邮箱'}
          name="username"
          rules={[{ required: true, whitespace: true, message: '请输入用户名' }]}
        >
          <Input prefix={<UserOutlined />} size="large" autoComplete="username" />
        </Form.Item>
        {registering && (
          <Form.Item
            label="邮箱"
            name="email"
            preserve={false}
            rules={[{ required: true, type: 'email', message: '请输入有效邮箱' }]}
          >
            <Input prefix={<MailOutlined />} size="large" autoComplete="email" />
          </Form.Item>
        )}
        <Form.Item
          label="密码"
          name="password"
          rules={[{ required: true, min: 6, message: '密码至少需要 6 位' }]}
        >
          <Input.Password
            prefix={<LockOutlined />}
            size="large"
            autoComplete={registering ? 'new-password' : 'current-password'}
          />
        </Form.Item>
        <button className="auth-submit" type="submit" disabled={loading}>
          {registering ? '注册并登录' : '登录'}
        </button>
        <Button
          block
          type="link"
          disabled={loading}
          onClick={() => {
            setRegistering(!registering);
            setError('');
          }}
        >
          {registering ? '已有账号，去登录' : '没有账号，立即注册'}
        </Button>
      </Form>
    </Modal>
  );
}
