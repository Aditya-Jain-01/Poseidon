import React, { useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { 
  Search, 
  SquarePen,
  Trash2, 
  Edit2, 
  Check, 
  PanelLeftClose, 
  PanelLeft,
  MessageSquare,
  Bot, BrainCircuit, Globe, Settings, Moon, Sun,
} from 'lucide-react';
import { useChat } from '../../context/ChatContext';
import { useAgents } from '../../context/AgentContext';
import './LeftSidebar.css';
import { useTheme } from '../../context/ThemeContext';

const AVATAR_COLORS = ['#507d73', '#7a8665', '#667b85', '#866f65', '#6c7688', '#567f82'];

/**
 * Format timestamp into compact short indicator like "11h", "12h", "2d"
 */
function formatShortTime(timestamp) {
  if (!timestamp) return '';
  const now = Date.now();
  const then = new Date(timestamp).getTime();
  const diffSec = Math.max(0, Math.floor((now - then) / 1000));
  if (diffSec < 60) return 'now';
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h`;
  if (diffSec < 604800) return `${Math.floor(diffSec / 86400)}d`;
  return `${Math.floor(diffSec / 604800)}w`;
}

/**
 * Get a deterministic color for a session based on its index
 */
function getSessionColor(index) {
  return AVATAR_COLORS[index % AVATAR_COLORS.length];
}

export function LeftSidebar({ isCollapsed, onToggleCollapse, sidebarMode, width, resizeHandlers, connection, connected }) {
  const navigate = useNavigate();
  const location = useLocation();
  const { theme, toggleTheme } = useTheme();
  const {
    sessions,
    activeSessionId,
    switchSession,
    createNewSession,
    deleteSession,
    renameSession
  } = useChat();

  const { agents } = useAgents();

  const openPage = (path, options) => {
    navigate(path, options);
    if (window.innerWidth <= 760 && !isCollapsed) onToggleCollapse();
  };

  const handleCreateNewSession = () => {
    createNewSession();
    openPage('/');
  };

  const handleSelectSession = (sessionId) => {
    switchSession(sessionId);
    openPage('/');
  };

  const [searchQuery, setSearchQuery] = useState('');
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const [showAllSessions, setShowAllSessions] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [editTitle, setEditTitle] = useState('');

  const handleStartRename = (session, e) => {
    e.stopPropagation();
    setEditingId(session.id);
    setEditTitle(session.title);
  };

  const handleSaveRename = (sessionId, e) => {
    if (e) e.stopPropagation();
    if (editTitle.trim()) {
      renameSession(sessionId, editTitle.trim());
    }
    setEditingId(null);
  };

  const handleDelete = (sessionId, e) => {
    e.stopPropagation();
    if (window.confirm('Delete this conversation?')) {
      deleteSession(sessionId);
    }
  };

  const filteredSessions = sessions.filter((s) => {
    if (!searchQuery) return true;
    const q = searchQuery.toLowerCase();
    return s.title.toLowerCase().includes(q) || s.messages?.some(m => m.content.toLowerCase().includes(q));
  });

  const DISPLAY_LIMIT = 8;
  const visibleSessions = showAllSessions ? filteredSessions : filteredSessions.slice(0, DISPLAY_LIMIT);
  const hiddenCount = filteredSessions.length - visibleSessions.length;

  return (
    <aside className={`left-sidebar ${isCollapsed ? 'collapsed' : ''}`} style={{ width }}>
      {/* Header / Brand */}
      <div className="sidebar-header">
        <button type="button" className="brand-wrapper" onClick={() => openPage('/')} title="Go to Chat">
          {!isCollapsed && (
            <><img src="/favicon.svg" alt="" width="30" height="30" /><span className="brand-title">Poseidon</span></>
          )}
        </button>

        <div className="sidebar-header-actions">
          {!isCollapsed && <button className="sidebar-toggle-btn" onClick={() => { setIsSearchOpen(!isSearchOpen); setSearchQuery(''); }} title="Search conversations" aria-label="Search conversations" aria-expanded={isSearchOpen}><Search size={17} /></button>}
          <button
            className="sidebar-toggle-btn"
            onClick={onToggleCollapse}
            title={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-label={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {isCollapsed ? <PanelLeft size={16} /> : <PanelLeftClose size={16} />}
          </button>
        </div>
      </div>

      <div className="sidebar-action-container">
        <button className="new-session-btn" onClick={handleCreateNewSession} title="New session"><SquarePen size={17} />{!isCollapsed && <span>New Session</span>}</button>
      </div>
      <nav className="sidebar-primary-nav" aria-label="Workspace navigation">
        {[
          { label: 'Chat', icon: MessageSquare, path: '/' },
          { label: 'Agents', icon: Bot, path: '/agents' },
          { label: 'Brain', icon: BrainCircuit, path: '/brain' },
          { label: 'Gateway', icon: Globe, path: '/gateway' },
        ].map(({ label, icon: Icon, path }) => {
          const active = location.pathname === path || (path === '/agents' && sidebarMode === 'agents');
          return <button key={path} title={label} aria-current={active ? 'page' : undefined}
            className={active ? 'active' : ''} onClick={() => openPage(path)}>
            <Icon size={18} />{!isCollapsed && <span>{label}</span>}
            {!isCollapsed && path === '/agents' && agents.length > 0 && <small>{agents.length}</small>}
          </button>;
        })}
      </nav>
      <div className="sidebar-body-scrollable">
        {(
          <>
            {!isCollapsed && (
              <>
                {/* Search */}
                <div className="session-section-header">
                  <span className="section-title">Recent conversations</span>
                </div>

                {isSearchOpen && (
                  <div className="search-bar">
                    <Search size={14} className="search-icon" />
                    <input
                      type="text"
                      placeholder="Search conversations..."
                      aria-label="Search conversations"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      autoFocus
                    />
                  </div>
                )}

                {/* Session List */}
                <div className="session-list">
                  {filteredSessions.length === 0 ? (
                    <div className="empty-state">
                      <MessageSquare size={20} />
                      <p>{searchQuery ? 'No matching conversations' : 'No conversations yet'}</p>
                      {searchQuery && <button className="show-more-btn" onClick={() => setSearchQuery('')}>Clear search</button>}
                    </div>
                  ) : (
                    <>
                      {visibleSessions.map((session, index) => {
                        const isActive = session.id === activeSessionId;
                        const isEditing = editingId === session.id;
                        const timeStr = formatShortTime(session.updatedAt || session.createdAt);

                        return (
                          <div
                            key={session.id}
                            className={`session-item ${isActive ? 'active' : ''}`}
                          >
                            <div className="session-avatar" style={{ backgroundColor: getSessionColor(index) }}>
                              {(session.title || 'N')[0].toUpperCase()}
                            </div>

                            {isEditing ? (
                              <input
                                type="text"
                                className="session-edit-input"
                                value={editTitle}
                                onChange={(e) => setEditTitle(e.target.value)}
                                onKeyDown={(e) => {
                                  if (e.key === 'Enter') handleSaveRename(session.id, e);
                                  if (e.key === 'Escape') setEditingId(null);
                                }}
                                onBlur={(e) => handleSaveRename(session.id, e)}
                                autoFocus
                                onClick={(e) => e.stopPropagation()}
                              />
                            ) : (
                              <>
                                <button type="button" className="session-title" title={session.title}
                                  aria-current={isActive && location.pathname === '/' ? 'page' : undefined}
                                  onClick={() => handleSelectSession(session.id)}>
                                  {session.title || 'New Chat'}
                                </button>
                                {timeStr && (
                                  <span className="session-time">{timeStr}</span>
                                )}
                              </>
                            )}

                            <div className="session-actions">
                              {isEditing ? (
                                <button className="action-btn" aria-label="Save conversation title" onClick={(e) => handleSaveRename(session.id, e)}>
                                  <Check size={12} />
                                </button>
                              ) : (
                                <>
                                  <button className="action-btn" aria-label={`Rename ${session.title || 'conversation'}`} onClick={(e) => handleStartRename(session, e)}>
                                    <Edit2 size={12} />
                                  </button>
                                  <button className="action-btn delete" aria-label={`Delete ${session.title || 'conversation'}`} onClick={(e) => handleDelete(session.id, e)}>
                                    <Trash2 size={12} />
                                  </button>
                                </>
                              )}
                            </div>
                          </div>
                        );
                      })}

                      {hiddenCount > 0 && !showAllSessions && (
                        <button
                          className="show-more-btn"
                          onClick={() => setShowAllSessions(true)}
                        >
                          Show {hiddenCount} more
                        </button>
                      )}

                      {showAllSessions && filteredSessions.length > DISPLAY_LIMIT && (
                        <button
                          className="show-more-btn"
                          onClick={() => setShowAllSessions(false)}
                        >
                          Show less
                        </button>
                      )}
                    </>
                  )}
                </div>
              </>
            )}
          </>
        )}
      </div>
      <footer className="workspace-sidebar-footer">
        <div>
          <button type="button" title="Settings" onClick={() => openPage('/settings', { state: { fromWorkspace: true } })}><Settings size={17} />{!isCollapsed && 'Settings'}</button>
          <button type="button" onClick={toggleTheme} aria-label={theme === 'dark' ? 'Use light theme' : 'Use dark theme'} title={theme === 'dark' ? 'Use light theme' : 'Use dark theme'}>{theme === 'dark' ? <Sun size={17} /> : <Moon size={17} />}</button>
        </div>
        {!isCollapsed && <span className="workspace-connection" data-online={connected}>{connection}</span>}
      </footer>
      {!isCollapsed && <div className="left-sidebar-resize-handle" role="separator" tabIndex={0} aria-label="Resize conversations sidebar" aria-orientation="vertical" aria-valuenow={width} aria-valuemin={220} aria-valuemax={360} {...resizeHandlers} />}

    </aside>
  );
}

export default LeftSidebar;
