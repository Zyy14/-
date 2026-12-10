import { Navigate, Route, Routes } from "react-router-dom";
import { Toaster } from "sonner";
import { AppShell } from "./components/AppShell";
import { MaterialsPage } from "./pages/MaterialsPage";
import { MaterialsQueryPage } from "./pages/MaterialsQueryPage";
import { PortalPage } from "./pages/PortalPage";
import { RegistrationPage } from "./pages/RegistrationPage";

export default function App() {
  return (
    <>
      <Routes>
        <Route element={<AppShell />}>
          <Route index element={<Navigate to="/registration" replace />} />
          <Route path="/registration" element={<RegistrationPage />} />
          <Route path="/materials" element={<MaterialsPage />} />
          <Route
            path="/portal"
            element={
              <PortalPage
                portalId="website"
                title="官网 · 白包"
                description="内嵌官网验证与白包系统"
                defaultUrl="http://192.168.11.15:8001"
              />
            }
          />
          <Route path="/materials-query" element={<MaterialsQueryPage />} />
          <Route path="*" element={<Navigate to="/registration" replace />} />
        </Route>
      </Routes>
      <Toaster
        position="bottom-right"
        closeButton
        toastOptions={{
          className: "atlas-toast",
          duration: 4200,
        }}
      />
    </>
  );
}
