import React, { useState, useEffect } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate, Outlet } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ToastProvider } from './context/ToastContext';
import { ThemeProvider } from './context/ThemeContext';
import { followupApi } from './api/followupApi';

import { ProtectedRoute } from './components/ProtectedRoute';
import { RoleGuard } from './components/RoleGuard';
import { Navbar } from './components/Navbar';
import { Sidebar } from './components/Sidebar';

import { Login } from './pages/Login';
import { Dashboard } from './pages/Dashboard';
import { Leads } from './pages/Leads';
import { LeadCreate } from './pages/LeadCreate';
import { LeadEdit } from './pages/LeadEdit';
import { LeadDetails } from './pages/LeadDetails';
import { Pipeline } from './pages/Pipeline';
import { FollowUps } from './pages/FollowUps';
import { Customers } from './pages/Customers';
import { CustomerDetails } from './pages/CustomerDetails';
import { Contacts } from './pages/Contacts';
import { FileCenter } from './pages/FileCenter';
import { Reports } from './pages/Reports';
import { Users } from './pages/Users';
import { Settings } from './pages/Settings';
import { Notifications } from './pages/Notifications';
import { Calendar } from './pages/Calendar';
import { AiCenter } from './pages/AiCenter';
import { AiCallSummaryPage } from './pages/AiCallSummaryPage';
import { Chat } from './pages/Chat';
import { Partners } from './pages/Partners';
import { PartnerPortal } from './pages/PartnerPortal';
import { Bot } from 'lucide-react';
import { AiAssistantDrawer } from './components/AiAssistantDrawer';
import { NotFound } from './pages/NotFound';

import './styles/global.css';
import './styles/layout.css';
import './styles/dashboard.css';
import './styles/leads.css';
import './styles/pipeline.css';
import './styles/forms.css';
import './styles/modal.css';
import './styles/responsive.css';
import './styles/notifications.css';
import './styles/calendar.css';
import './styles/ai.css';
import './styles/icp.css';
import './styles/pld.css';
import './styles/stage_tasks.css';
import './styles/funnel.css';
import './styles/targets.css';
import './styles/chat.css';
import './styles/partners.css';


const INTERNAL_CRM_ROLES = ['ADMIN', 'MANAGER', 'EXECUTIVE', 'PARTNER_MANAGER'];

const DefaultHomeRedirect = () => {
  const { isPartnerUser } = useAuth();
  return <Navigate to={isPartnerUser ? '/partner-portal' : '/dashboard'} replace />;
};

const AppLayout = () => {
  const { isPartnerUser } = useAuth();
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [overdueCount, setOverdueCount] = useState(0);
  const [aiDrawerOpen, setAiDrawerOpen] = useState(false);

  useEffect(() => {
    followupApi
      .getOverdue()
      .then((res) => {
        const count = res.count !== undefined ? res.count : Array.isArray(res.data) ? res.data.length : 0;
        setOverdueCount(count);
      })
      .catch(() => { });
  }, []);

  return (
    <div className="app-layout">
      <Sidebar
        isMobileOpen={mobileSidebarOpen}
        onCloseMobile={() => setMobileSidebarOpen(false)}
      />

      <div className="main-content-wrapper">
        <Navbar
          onToggleMobileSidebar={() => setMobileSidebarOpen(!mobileSidebarOpen)}
          overdueCount={overdueCount}
          mobileSidebarOpen={mobileSidebarOpen}
          onOpenAi={() => setAiDrawerOpen((prev) => !prev)}
          isAiOpen={aiDrawerOpen}
        />
        <main className="page-container">
          <Outlet
            context={{
              onOpenAssistant: () => setAiDrawerOpen(true),
              onCloseAssistant: () => setAiDrawerOpen(false),
              onToggleAssistant: () => setAiDrawerOpen((prev) => !prev),
              isAssistantOpen: aiDrawerOpen,
            }}
          />
        </main>
      </div>

      {/* Floating AI Assistant Trigger Button (Bottom Right) */}
      {!isPartnerUser && !aiDrawerOpen && (
        <button
          type="button"
          className="floating-ai-trigger"
          onClick={() => setAiDrawerOpen(true)}
          title="Open CRM AI Assistant"
          aria-label="Open CRM AI Assistant"
        >
          <Bot size={22} />
        </button>
      )}

      {/* Floating CRM AI Assistant Drawer */}
      {!isPartnerUser && (
        <AiAssistantDrawer
          isOpen={aiDrawerOpen}
          onClose={() => setAiDrawerOpen(false)}
        />
      )}
    </div>
  );
};

export default function App() {
  return (
    <Router>
      <ThemeProvider>
        <AuthProvider>
          <ToastProvider>
            <Routes>
              <Route path="/login" element={<Login />} />

              <Route
                path="/"
                element={
                  <ProtectedRoute>
                    <AppLayout />
                  </ProtectedRoute>
                }
              >
                <Route index element={<DefaultHomeRedirect />} />
                <Route
                  path="dashboard"
                  element={
                    <RoleGuard allowedRoles={INTERNAL_CRM_ROLES}>
                      <Dashboard />
                    </RoleGuard>
                  }
                />
                <Route path="leads" element={<Leads />} />
                <Route path="leads/create" element={<LeadCreate />} />
                <Route path="leads/:id" element={<LeadDetails />} />
                <Route path="leads/:id/edit" element={<LeadEdit />} />
                <Route
                  path="contacts"
                  element={
                    <RoleGuard allowedRoles={INTERNAL_CRM_ROLES}>
                      <Contacts />
                    </RoleGuard>
                  }
                />
                <Route path="contact" element={<Navigate to="/contacts" replace />} />
                <Route
                  path="pipeline"
                  element={
                    <RoleGuard allowedRoles={INTERNAL_CRM_ROLES}>
                      <Pipeline />
                    </RoleGuard>
                  }
                />
                <Route
                  path="calendar"
                  element={
                    <RoleGuard allowedRoles={INTERNAL_CRM_ROLES}>
                      <Calendar />
                    </RoleGuard>
                  }
                />
                <Route path="follow-ups" element={<FollowUps />} />
                <Route
                  path="customers"
                  element={
                    <RoleGuard allowedRoles={INTERNAL_CRM_ROLES}>
                      <Customers />
                    </RoleGuard>
                  }
                />
                <Route
                  path="customers/:id"
                  element={
                    <RoleGuard allowedRoles={INTERNAL_CRM_ROLES}>
                      <CustomerDetails />
                    </RoleGuard>
                  }
                />
                <Route
                  path="file-center"
                  element={
                    <RoleGuard allowedRoles={INTERNAL_CRM_ROLES}>
                      <FileCenter />
                    </RoleGuard>
                  }
                />
                <Route path="files" element={<Navigate to="/file-center" replace />} />
                <Route
                  path="reports"
                  element={
                    <RoleGuard allowedRoles={INTERNAL_CRM_ROLES}>
                      <Reports />
                    </RoleGuard>
                  }
                />
                <Route
                  path="partners"
                  element={
                    <RoleGuard allowedRoles={['ADMIN', 'MANAGER', 'PARTNER_MANAGER']}>
                      <Partners />
                    </RoleGuard>
                  }
                />
                <Route
                  path="partner-portal"
                  element={
                    <RoleGuard allowedRoles={['PARTNER_USER', 'ADMIN', 'MANAGER', 'PARTNER_MANAGER']}>
                      <PartnerPortal />
                    </RoleGuard>
                  }
                />
                <Route
                  path="users"
                  element={
                    <RoleGuard allowedRoles={['ADMIN', 'MANAGER']}>
                      <Users />
                    </RoleGuard>
                  }
                />
                <Route path="settings" element={<Settings />} />
                <Route path="notifications" element={<Notifications />} />
                <Route
                  path="chat"
                  element={
                    <RoleGuard allowedRoles={INTERNAL_CRM_ROLES}>
                      <Chat />
                    </RoleGuard>
                  }
                />
                <Route
                  path="chat/:userId"
                  element={
                    <RoleGuard allowedRoles={INTERNAL_CRM_ROLES}>
                      <Chat />
                    </RoleGuard>
                  }
                />
                <Route
                  path="ai"
                  element={
                    <RoleGuard allowedRoles={INTERNAL_CRM_ROLES}>
                      <AiCenter />
                    </RoleGuard>
                  }
                />
                <Route
                  path="ai/call-summary"
                  element={
                    <RoleGuard allowedRoles={INTERNAL_CRM_ROLES}>
                      <AiCallSummaryPage />
                    </RoleGuard>
                  }
                />
                <Route path="*" element={<NotFound />} />
              </Route>
            </Routes>
          </ToastProvider>
        </AuthProvider>
      </ThemeProvider>
    </Router>
  );
}
