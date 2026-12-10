import { useCallback, useEffect, useState } from "react";
import { Button, Layout, Tabs, App as AntApp, message } from "antd";
import { getAuthStatus, logout as apiLogout } from "./api";
import LoginPage from "./pages/LoginPage";
import OneClickPage from "./pages/OneClickPage";
import RequestLogPanel from "./components/RequestLogPanel";
import { JobProvider, useJobContext } from "./context/JobContext";

const { Header, Content } = Layout;

function AppContent() {
  const [loggedIn, setLoggedIn] = useState(false);
  const [checking, setChecking] = useState(true);
  const { activeTab, setActiveTab } = useJobContext();

  const refreshAuth = useCallback(async () => {
    try {
      const status = await getAuthStatus();
      setLoggedIn(status.loggedIn);
    } catch {
      setLoggedIn(false);
    } finally {
      setChecking(false);
    }
  }, []);

  useEffect(() => {
    void refreshAuth();
  }, [refreshAuth]);

  const handleLogout = async () => {
    try {
      await apiLogout();
      setLoggedIn(false);
      message.success("已退出登录");
    } catch (err) {
      message.error(err instanceof Error ? err.message : "退出失败");
    }
  };

  if (checking) {
    return (
      <Layout className="app-layout">
        <Header className="app-header">后台一键配置</Header>
        <Content className="app-content">加载中…</Content>
      </Layout>
    );
  }

  return (
    <Layout className="app-layout">
      <Header className="app-header">
        <span style={{ flex: 1 }}>后台一键配置</span>
        {loggedIn && (
          <Button type="link" style={{ color: "#fff" }} onClick={handleLogout}>
            退出登录
          </Button>
        )}
      </Header>
      <Content className="app-content">
        <Tabs
          activeKey={activeTab}
          onChange={setActiveTab}
          items={[
            {
              key: "main",
              label: loggedIn ? "一键配置" : "登录",
              children: loggedIn ? (
                <OneClickPage />
              ) : (
                <LoginPage onLoggedIn={() => setLoggedIn(true)} />
              ),
            },
            {
              key: "logs",
              label: "接口日志",
              children: <RequestLogPanel active={activeTab === "logs"} />,
            },
          ]}
        />
      </Content>
    </Layout>
  );
}

export default function App() {
  return (
    <JobProvider>
      <AntApp notification={{ placement: "topRight", top: 64 }}>
        <AppContent />
      </AntApp>
    </JobProvider>
  );
}
