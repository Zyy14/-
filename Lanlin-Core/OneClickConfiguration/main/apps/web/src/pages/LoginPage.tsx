import { useEffect, useState } from "react";
import { Alert, Button, Card, Typography, message } from "antd";
import { getAuthStatus, login as apiLogin } from "../api";

interface Props {
  onLoggedIn: () => void;
}

export default function LoginPage({ onLoggedIn }: Props) {
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    void getAuthStatus().then((s) => {
      if (s.loggedIn) onLoggedIn();
    });
  }, [onLoggedIn]);

  const handleLogin = async () => {
    setLoading(true);
    try {
      await apiLogin();
      message.success("登录成功");
      onLoggedIn();
    } catch (err) {
      message.error(err instanceof Error ? err.message : "登录失败");
    } finally {
      setLoading(false);
    }
  };

  return (
    <Card title="登录测试后台">
      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="账号密码从 config/config.local.yaml 读取。点击按钮将自动获取验证码并完成登录。"
      />
      <Button type="primary" loading={loading} onClick={handleLogin} block size="large">
        一键登录
      </Button>
      <Typography.Text type="secondary" style={{ display: "block", marginTop: 12 }}>
        登录成功后 token 会缓存在本机 .cache/session.json
      </Typography.Text>
    </Card>
  );
}
