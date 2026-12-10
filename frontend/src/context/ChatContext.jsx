import React, { createContext, useContext, useCallback, useRef, useState, useEffect } from 'react';
import { useLocalStorage } from '../hooks/useLocalStorage';
import { sendChatMessage, sendApprovalDecision, startTeamRun, getTeamRun, cancelTeamRun } from '../api/chat';
import { useAgents } from './AgentContext';

export const ChatContext = createContext(null);
const TEAM_TERMINAL = new Set(['completed', 'partial', 'failed', 'cancelled', 'timed_out']);

/**
 * Creates a default initial session object.
 */
function createNewSessionObject(title = 'New Conversation') {
  const now = new Date().toISOString();
  return {
    id: `session-${Date.now()}-${Math.random().toString(36).substr(2, 6)}`,
    title,
    createdAt: now,
    updatedAt: now,
    messages: [],
  };
}

/**
 * Provides multi-session chat history state + actions to the entire app.
 * Persisted in localStorage.
 */
export function ChatProvider({ children }) {
  const { activeAgentId } = useAgents();
  const [sessions, setSessions] = useLocalStorage('poseidon-chat-sessions', []);
  const [activeSessionId, setActiveSessionId] = useLocalStorage('poseidon-active-session-id', '');

  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);
  const [selectedTurn, setSelectedTurn] = useState(null);
  const [approvalStatuses, setApprovalStatuses] = useState({});
  const [teamMode, setTeamMode] = useState(false);
  const [teamSnapshot, setTeamSnapshot] = useState(null);
  const abortControllerRef = useRef(null);

  // Overview Drawer State (Right)
  const [isOverviewOpen, setIsOverviewOpen] = useLocalStorage('poseidon-overview-open', false);
  const [overviewTab, setOverviewTab] = useState('trajectory'); // 'trajectory' | 'topology' | 'security'

  // History Drawer State (Left)
  const [isHistoryOpen, setIsHistoryOpen] = useState(false);

  // Legacy Migration & Initial Setup
  useEffect(() => {
    // If no sessions exist yet, check for legacy poseidon-chat-messages
    if (!sessions || sessions.length === 0) {
      let legacyMessages = [];
      try {
        const stored = localStorage.getItem('poseidon-chat-messages');
        if (stored) legacyMessages = JSON.parse(stored);
      } catch {
        // ignore parse error
      }

      const initialSession = createNewSessionObject(
        legacyMessages.length > 0 ? (legacyMessages[0]?.content?.slice(0, 30) || 'Previous Session') : 'New Conversation'
      );
      initialSession.messages = legacyMessages;

      setSessions([initialSession]);
      setActiveSessionId(initialSession.id);
    } else if (!activeSessionId || !sessions.some((s) => s.id === activeSessionId)) {
      setActiveSessionId(sessions[0].id);
    }
  }, [sessions, activeSessionId, setSessions, setActiveSessionId]);

  // Get active session
  const activeSession = sessions.find((s) => s.id === activeSessionId) || sessions[0] || null;
  const messages = activeSession ? activeSession.messages : [];
  const teamRunId = activeSession?.teamRunId;
  const teamRun = teamSnapshot?.run_id === teamRunId ? teamSnapshot : null;

  useEffect(() => {
    if (!teamRunId) return;
    const controller = new AbortController();
    const sessionId = activeSession.id;
    let timer;
    async function poll() {
      try {
        const snapshot = await getTeamRun(teamRunId, controller.signal);
        if (controller.signal.aborted) return;
        setTeamSnapshot(snapshot);
        if (snapshot.reply || snapshot.approval || TEAM_TERMINAL.has(snapshot.status)) {
          setSessions((prev) => prev.map((session) => {
            if (session.id !== sessionId || session.teamRunId !== teamRunId) return session;
            const id = `team-${teamRunId}`;
            const old = session.messages.find((message) => message.id === id);
            const message = {
              id, role: 'agent', activeAgent: 'poseidon', runId: teamRunId,
              content: snapshot.reply || snapshot.error || snapshot.status.replaceAll('_', ' '),
              approvalRequest: snapshot.approval,
              timestamp: old?.timestamp || new Date().toISOString(),
            };
            return { ...session, messages: old ? session.messages.map((entry) =>
              entry.id === id ? message : entry) : [...session.messages, message] };
          }));
        }
        if (!TEAM_TERMINAL.has(snapshot.status)) timer = setTimeout(poll, 1000);
      } catch (err) {
        if (controller.signal.aborted) return;
        setError(err.message || 'Could not load team activity.');
        if (err.status === 404) {
          setSessions((prev) => prev.map((session) => session.id === sessionId && session.teamRunId === teamRunId
            ? { ...session, teamRunId: null } : session));
        } else {
          timer = setTimeout(poll, 1000);
        }
      }
    }
    poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [activeSession?.id, teamRunId, setSessions]);

  const stopTeamRun = useCallback(async () => {
    if (!teamRunId) return;
    try {
      await cancelTeamRun(teamRunId);
    } catch (err) {
      setError(err.message || 'Could not stop the team run.');
    }
  }, [teamRunId]);

  const idCounter = useRef(0);

  const nextId = () => {
    idCounter.current += 1;
    return `msg-${Date.now()}-${idCounter.current}`;
  };

  // Create a fresh session and switch to it immediately
  const createNewSession = useCallback(() => {
    const newSession = createNewSessionObject('New Conversation');
    setActiveSessionId(newSession.id);
    setSessions((prev) => {
      const validPrev = Array.isArray(prev) ? prev : [];
      // Keep sessions that have messages, discarding any abandoned blank sessions
      const withMessages = validPrev.filter((s) => s.messages && s.messages.length > 0);
      return [newSession, ...withMessages];
    });
    setError(null);
    return newSession.id;
  }, [setActiveSessionId, setSessions]);

  // Switch to an existing session (pruning any unused blank session)
  const switchSession = useCallback((sessionId) => {
    if (sessions.some((s) => s.id === sessionId)) {
      setActiveSessionId(sessionId);
      setError(null);
    }
  }, [sessions, setActiveSessionId]);

  // Delete a session
  const deleteSession = useCallback((sessionId) => {
    setSessions((prev) => {
      const filtered = prev.filter((s) => s.id !== sessionId);
      if (filtered.length === 0) {
        const fresh = createNewSessionObject('New Conversation');
        setActiveSessionId(fresh.id);
        return [fresh];
      }
      if (sessionId === activeSessionId) {
        setActiveSessionId(filtered[0].id);
      }
      return filtered;
    });
  }, [activeSessionId, setSessions, setActiveSessionId]);

  // Rename a session
  const renameSession = useCallback((sessionId, newTitle) => {
    setSessions((prev) =>
      prev.map((s) => (s.id === sessionId ? { ...s, title: newTitle, updatedAt: new Date().toISOString() } : s))
    );
  }, [setSessions]);

  // Clear all history
  const clearAllHistory = useCallback(() => {
    const fresh = createNewSessionObject('New Conversation');
    setSessions([fresh]);
    setActiveSessionId(fresh.id);
    setError(null);
  }, [setSessions, setActiveSessionId]);

  // Send message in current active session
  const sendMessage = useCallback(async (text, { team = false } = {}) => {
    if (!text.trim() || isLoading) return;

    // Abort any previous inflight request
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    const controller = new AbortController();
    abortControllerRef.current = controller;

    // Ensure we have an active session
    let targetSessionId = activeSessionId;
    if (!targetSessionId || !sessions.some((s) => s.id === targetSessionId)) {
      targetSessionId = createNewSession();
    }

    const userMessage = {
      id: nextId(),
      role: 'user',
      content: text.trim(),
      timestamp: new Date().toISOString(),
    };

    // Update session with user message + auto-generate title if it's the first message
    setSessions((prev) =>
      prev.map((s) => {
        if (s.id !== targetSessionId) return s;

        const updatedMessages = [...s.messages, userMessage];
        const newTitle =
          s.messages.length === 0 || s.title === 'New Conversation'
            ? text.trim().slice(0, 32) + (text.trim().length > 32 ? '...' : '')
            : s.title;

        return {
          ...s,
          title: newTitle,
          updatedAt: new Date().toISOString(),
          messages: updatedMessages,
        };
      })
    );

    setIsLoading(true);
    setError(null);

    try {
      if (team) {
        const { run_id } = await startTeamRun({
          request_id: userMessage.id, thread_id: targetSessionId, text: text.trim(),
        }, controller.signal);
        setSessions((prev) => prev.map((session) => session.id === targetSessionId
          ? { ...session, teamRunId: run_id } : session));
        return;
      }
      const data = await sendChatMessage(text.trim(), 'local_user', controller.signal, targetSessionId, activeAgentId);

      const agentMessage = {
        id: nextId(),
        role: 'agent',
        content: data.reply,
        runId: data.run_id,
        approvalRequest: data.approval_request || null,
        activeAgent: data.active_agent || 'poseidon',
        memoryContext: data.memory_context || null,
        trajectory: data.trajectory || [],
        timestamp: new Date().toISOString(),
      };

      setSelectedTurn(agentMessage);

      setSessions((prev) =>
        prev.map((s) => {
          if (s.id !== targetSessionId) return s;
          return {
            ...s,
            updatedAt: new Date().toISOString(),
            messages: [...s.messages, agentMessage],
          };
        })
      );
    } catch (err) {
      if (err.name === 'AbortError' || controller.signal.aborted) {
        // User clicked stop
        const stoppedMessage = {
          id: nextId(),
          role: 'agent',
          content: '⏹ *Generation stopped by user.*',
          timestamp: new Date().toISOString(),
        };

        setSessions((prev) =>
          prev.map((s) => {
            if (s.id !== targetSessionId) return s;
            return {
              ...s,
              updatedAt: new Date().toISOString(),
              messages: [...s.messages, stoppedMessage],
            };
          })
        );
        return;
      }

      const isConnectionError =
        err.message === 'Failed to fetch' ||
        err.message?.includes('NetworkError') ||
        err.message?.includes('Failed to connect');

      const isUnknownAgent = err.data?.error === 'unknown_agent';
      const errorText = isUnknownAgent
        ? `Unknown agent "${err.data.agent_id}". Available agents: ${(err.data.available_agent_ids || []).join(', ')}`
        : isConnectionError
          ? 'Could not connect to the backend server. Is FastAPI running on http://127.0.0.1:8000?'
          : err.message || 'Something went wrong.';

      setError(errorText);

      const errorMessage = {
        id: nextId(),
        role: 'agent',
        content: `⚠ **Error:** ${errorText}`,
        isError: true,
        timestamp: new Date().toISOString(),
      };

      setSessions((prev) =>
        prev.map((s) => {
          if (s.id !== targetSessionId) return s;
          return {
            ...s,
            updatedAt: new Date().toISOString(),
            messages: [...s.messages, errorMessage],
          };
        })
      );
    } finally {
      if (abortControllerRef.current === controller) {
        abortControllerRef.current = null;
      }
      setIsLoading(false);
    }
  }, [isLoading, activeSessionId, sessions, activeAgentId, createNewSession, setSessions]);

  // Stop active generation
  const stopGeneration = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setIsLoading(false);
  }, []);

  const handleApprovalDecision = useCallback(
    async (approvalId, decision, originatingSessionId = null) => {
      // Find originating session
      let targetSessionId = originatingSessionId;
      if (!targetSessionId) {
        const found = sessions.find((s) =>
          (s.messages || []).some(
            (m) =>
              m.approvalRequest &&
              (m.approvalRequest.id === approvalId || m.approvalRequest.approval_id === approvalId)
          )
        );
        targetSessionId = found ? found.id : activeSessionId;
      }

      setApprovalStatuses((prev) => ({
        ...prev,
        [approvalId]: { status: 'submitting', error: null },
      }));
      setError(null);

      try {
        const data = await sendApprovalDecision(approvalId, decision);
        setApprovalStatuses((prev) => ({
          ...prev,
          [approvalId]: { status: decision, error: null },
        }));
        if (data.receipt) return;

        const agentMessage = {
          id: nextId(),
          role: 'agent',
          content: data.reply,
          runId: data.run_id,
          approvalRequest: data.approval_request || null,
          activeAgent: data.active_agent || 'poseidon',
          memoryContext: data.memory_context || null,
          trajectory: data.trajectory || [],
          timestamp: new Date().toISOString(),
        };
        setSelectedTurn(agentMessage);

        setSessions((prev) =>
          prev.map((s) => {
            if (s.id !== targetSessionId) return s;
            return {
              ...s,
              updatedAt: new Date().toISOString(),
              messages: [...s.messages, agentMessage],
            };
          })
        );
      } catch (err) {
        const isExpired =
          err.status === 404 ||
          err.message?.toLowerCase().includes('expired') ||
          err.message?.toLowerCase().includes('not found');
        const finalStatus = isExpired ? 'expired' : 'failed';
        setApprovalStatuses((prev) => ({
          ...prev,
          [approvalId]: {
            status: finalStatus,
            error: err.message || 'Failed to submit approval decision',
          },
        }));
        setError(err.message || 'Failed to submit approval decision');
      }
    },
    [activeSessionId, sessions, setSessions]
  );

  const inspectTurn = useCallback((msg) => {
    setSelectedTurn(msg);
    setIsOverviewOpen(true);
  }, [setIsOverviewOpen]);

  const clearChat = useCallback(() => {
    createNewSession();
  }, [createNewSession]);

  // Overview Controls
  const toggleOverview = useCallback(() => {
    setIsOverviewOpen((prev) => !prev);
  }, [setIsOverviewOpen]);

  const openOverview = useCallback((tab = 'trajectory') => {
    setOverviewTab(tab);
    setIsOverviewOpen(true);
  }, [setOverviewTab, setIsOverviewOpen]);

  const closeOverview = useCallback(() => {
    setIsOverviewOpen(false);
  }, [setIsOverviewOpen]);

  // History Controls
  const toggleHistory = useCallback(() => {
    setIsHistoryOpen((prev) => !prev);
  }, []);

  const openHistory = useCallback(() => {
    setIsHistoryOpen(true);
  }, []);

  const closeHistory = useCallback(() => {
    setIsHistoryOpen(false);
  }, []);

  const value = {
    sessions,
    activeSessionId,
    activeSession,
    messages,
    isLoading,
    error,
    setError,
    approvalStatuses,
    activeAgentId,
    teamMode,
    setTeamMode,
    teamRun,
    teamRunId,
    stopTeamRun,

    // Session Actions
    createNewSession,
    switchSession,
    deleteSession,
    renameSession,
    clearAllHistory,
    sendMessage,
    stopGeneration,
    clearChat,
    handleApprovalDecision,
    selectedTurn,
    inspectTurn,

    // Overview Drawer
    isOverviewOpen,
    overviewTab,
    setOverviewTab,
    toggleOverview,
    openOverview,
    closeOverview,

    // History Drawer
    isHistoryOpen,
    toggleHistory,
    openHistory,
    closeHistory,
  };

  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
}

export function useChat() {
  const context = useContext(ChatContext);
  if (!context) {
    throw new Error('useChat must be used within a ChatProvider');
  }
  return context;
}
