import React, { useEffect, useRef } from 'react';
import { Routes, Route, useLocation, useNavigate } from 'react-router-dom';
import { PanelLeft, PanelRight } from 'lucide-react';
import SettingsDialog from './pages/Settings/SettingsDialog';
import LeftSidebar from './components/LeftSidebar/LeftSidebar';
import RightPanel from './components/RightPanel/RightPanel';
import AgentView from './components/AgentView/AgentView';
import AgentAssignments from './components/AgentView/AgentAssignments';
import Gateway from './pages/Gateway/Gateway';
import Brain from './pages/Brain/Brain';
import { ChatProvider, useChat } from './context/ChatContext';
import { HealthProvider, useHealth } from './context/HealthContext';
import { ThemeProvider } from './context/ThemeContext';
import { AgentProvider, useAgents } from './context/AgentContext';
import ChatDock from './components/ChatDock/ChatDock';
import { useWorkspaceLayout } from './layout/useWorkspaceLayout';
import { MOBILE_BREAKPOINT } from './layout/columns';
import './App.css';
import './ReferenceShell.css';
import './WorkspaceRefinement.css';

function AppLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const isAssignment = location.pathname.startsWith('/agent-tasks/');
  const inAgents = location.pathname === '/agents' || isAssignment;
  const pageTitle = isAssignment ? 'Agent assignments' : ({
    '/': 'Chat', '/agents': 'Agents', '/brain': 'Brain', '/gateway': 'Gateway', '/settings': 'Settings',
  }[location.pathname]);

  const { isOverviewOpen, toggleOverview, createNewSession, isLoading } = useChat();
  const { agents, setActiveAgentId } = useAgents();
  const { isConnected, isLoading: checkingHealth } = useHealth();
  const connection = checkingHealth ? 'Connecting' : isConnected ? 'Backend online' : 'Backend offline';
  const detailsOpen = isOverviewOpen;
  const { columns, sidebarCollapsed, toggleSidebar, dragging, sidebarResize, detailsResize } = useWorkspaceLayout(detailsOpen);
  const sidebarToggleRef = useRef(null);
  const inspectorToggleRef = useRef(null);
  const handleToggleRight = () => {
    toggleOverview();
    if (detailsOpen) inspectorToggleRef.current?.focus();
  };
  useEffect(() => {
    const closeOverlay = (event) => {
      if (event.key !== 'Escape' || event.defaultPrevented || location.pathname === '/settings') return;
      if (detailsOpen && columns.detailsOverlay) {
        toggleOverview();
        inspectorToggleRef.current?.focus();
      } else if (!sidebarCollapsed && window.innerWidth <= MOBILE_BREAKPOINT) {
        toggleSidebar();
        sidebarToggleRef.current?.focus();
      }
    };
    window.addEventListener('keydown', closeOverlay);
    return () => window.removeEventListener('keydown', closeOverlay);
  }, [columns.detailsOverlay, detailsOpen, location.pathname, sidebarCollapsed, toggleOverview, toggleSidebar]);
  const startAgentChat = (agentId) => {
    if (isLoading) return;
    setActiveAgentId(agentId);
    createNewSession();
    navigate('/');
  };

  return (
    <div
      className="app-workspace-layout"
      data-dragging={dragging}
      data-details-overlay={columns.detailsOverlay}
      style={{ '--workspace-rail': `${columns.rail}px`, '--workspace-sidebar': `${columns.gridSidebar}px`, '--workspace-details': `${columns.gridDetails}px` }}
    >
      {/* 1. Left Navigation Sidebar */}
      <LeftSidebar
        isCollapsed={sidebarCollapsed}
        onToggleCollapse={() => {
          toggleSidebar();
          if (!sidebarCollapsed && window.innerWidth <= MOBILE_BREAKPOINT) sidebarToggleRef.current?.focus();
        }}
        width={columns.sidebar}
        resizeHandlers={sidebarResize}
        sidebarMode={inAgents ? 'agents' : 'chat'}
        connection={connection}
        connected={isConnected}
      />

      {/* 2. Center Main Canvas */}
      <div className="center-workspace">
        <header className="workspace-topbar">
          <div className="workspace-breadcrumb">
          <button ref={sidebarToggleRef} type="button" className="workspace-mobile-toggle" onClick={toggleSidebar} aria-label="Toggle sidebar" aria-expanded={!sidebarCollapsed}><PanelLeft size={17} /></button>
          <div className="workspace-location"><span>Poseidon</span><span aria-hidden="true">/</span><strong>{pageTitle}</strong>
            {inAgents && <small>{agents.length} {agents.length === 1 ? 'agent' : 'agents'}</small>}
            {location.pathname === '/brain' && <small>Notes &amp; memory</small>}
            {location.pathname === '/gateway' && <small>Model routes</small>}
          </div>
          </div>
          <div className="workspace-header-actions">
            <span className="workspace-connection" data-online={isConnected}>{connection}</span>
            <button ref={inspectorToggleRef} type="button" className="workspace-topbar-inspector" onClick={handleToggleRight} aria-expanded={detailsOpen}><PanelRight size={16} />Inspector</button>
          </div>
        </header>
        <main className="center-content">
          <Routes>
            <Route path="/" element={<ChatDock />} />
            <Route path="/agents" element={<AgentView onChat={startAgentChat} chatBusy={isLoading} onGiveTask={(id) => navigate(`/agent-tasks/${id}`)} />} />
            <Route path="/agent-tasks/:agentId" element={<AgentAssignments onBack={() => navigate('/agents')} />} />
            <Route path="/gateway" element={<Gateway />} />
            <Route path="/settings" element={<ChatDock />} />
            <Route path="/brain" element={<Brain />} />
          </Routes>
        </main>
      </div>

      {location.pathname === '/settings' && <SettingsDialog />}
      {/* 3. Right Inspector Panel */}
      <RightPanel
        isCollapsed={!detailsOpen}
        onToggleCollapse={handleToggleRight}
        width={columns.details}
        resizeHandlers={detailsResize}
      />
    </div>
  );
}

export function App() {
  return (
    <ThemeProvider>
      <HealthProvider>
        <AgentProvider>
          <ChatProvider>
            <AppLayout />
          </ChatProvider>
        </AgentProvider>
      </HealthProvider>
    </ThemeProvider>
  );
}

export default App;
