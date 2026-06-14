import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import type { ReactNode } from 'react';
import Layout from './components/layout/Layout';
import FloatingAssistant from './components/common/FloatingAssistant';
import RoleSelect from './components/RoleSelect';
import DeveloperPage from './pages/DeveloperPage';
import SprintPage from './pages/SprintPage';
import ExecutivePage from './pages/ExecutivePage';
import { useRole } from './lib/RoleContext';
import { homeFor } from './lib/roles';
import { AssistantChatProvider } from './lib/AssistantChat';

/** Redirect to the role's home page if it can't access the requested route. */
function RequireRoute({ path, children }: { path: string; children: ReactNode }) {
  const { role, canRoute } = useRole();
  if (!role) return null;
  if (!canRoute(path)) {
    console.warn('[role] route blocked:', path, '→ redirecting to', homeFor(role));
    return <Navigate to={homeFor(role)} replace />;
  }
  return <>{children}</>;
}

export default function App() {
  const { role } = useRole();
  const location = useLocation();

  // No role chosen yet → show the role-selection screen.
  if (!role) {
    return <RoleSelect />;
  }

  // Developer page has its own DevBot, so don't show FloatingAssistant there.
  const showFloatingAssistant = !location.pathname.startsWith('/developer');

  return (
    <AssistantChatProvider>
      <Layout>
        <Routes>
          <Route path="/" element={<Navigate to={homeFor(role)} replace />} />
          <Route
            path="/developer/*"
            element={
              <RequireRoute path="/developer">
                <DeveloperPage />
              </RequireRoute>
            }
          />
          <Route
            path="/sprint/*"
            element={
              <RequireRoute path="/sprint">
                <SprintPage />
              </RequireRoute>
            }
          />
          <Route
            path="/executive/*"
            element={
              <RequireRoute path="/executive">
                <ExecutivePage />
              </RequireRoute>
            }
          />
          <Route path="*" element={<Navigate to={homeFor(role)} replace />} />
        </Routes>
        {/* SprintForge assistant shown on sprint/executive, DevBot on developer */}
        {showFloatingAssistant && <FloatingAssistant key={location.pathname} />}
      </Layout>
    </AssistantChatProvider>
  );
}
