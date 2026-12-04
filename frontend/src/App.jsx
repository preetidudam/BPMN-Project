import React, { useState, useEffect, useRef, useCallback } from 'react';
import BpmnStudioHeader from './components/BpmnStudioHeader';
import BpmnToolRail from './components/BpmnToolRail';
import BpmnCanvasWorkspace from './components/BpmnCanvasWorkspace';
import AiAssistantPanel from './components/AiAssistantPanel';
import ProcessDetailsModal from './components/ProcessDetailsModal';
import XmlViewerModal from './components/XmlViewerModal';
import ProjectsModal from './components/ProjectsModal';
import Login from './components/Login';
import Signup from './components/Signup';
import { ThemeProvider } from './context/ThemeContext';
import { AuthProvider, useAuth } from './context/AuthContext';
import { Loader2 } from 'lucide-react';

function generateTitleFromQuery(text) {
  if (!text) return 'Untitled Process';
  const clean = text.trim().replace(/\s+/g, ' ');
  const firstSentence = clean.split(/[.\n]/)[0].trim();
  if (firstSentence.length > 0 && firstSentence.length <= 35) {
    return firstSentence;
  }
  const words = clean.split(' ');
  return words.slice(0, 4).join(' ') + (words.length > 4 ? '...' : '');
}

function BPMNStudioWorkspace() {
  const { user, isAuthenticated, isLoading, authView, authFetch } = useAuth();

  const canvasRef = useRef(null);
  const isInitializedRef = useRef(false);

  // Process & diagram state
  const [processTitle, setProcessTitle] = useState('Untitled Process');
  const [xml, setXml] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [activeProjectId, setActiveProjectId] = useState(null);
  const [activeTurnId, setActiveTurnId] = useState(null);

  // Chat Sessions & Active Session State
  const [sessions, setSessions] = useState([]);
  const [currentSession, setCurrentSession] = useState(null);

  // UI Panels and Modals
  const [aiPanelOpen, setAiPanelOpen] = useState(true);
  const [projectsModalOpen, setProjectsModalOpen] = useState(false);
  const [detailsModalOpen, setDetailsModalOpen] = useState(false);
  const [xmlModalOpen, setXmlModalOpen] = useState(false);
  const [viewerXml, setViewerXml] = useState('');

  const [stats, setStats] = useState({
    tasks: 0,
    startEvents: 0,
    endEvents: 0,
    gateways: 0,
    sequenceFlows: 0,
    lanes: 0
  });

  const [exportingPng, setExportingPng] = useState(false);
  const [exportingPdf, setExportingPdf] = useState(false);

  // 1. Initial State Restoration: Load persisted sessions & diagram when authenticated user is ready
  useEffect(() => {
    if (!isAuthenticated || !user?.email) {
      isInitializedRef.current = false;
      return;
    }

    const userEmail = user.email;
    const storageKey = `bpmn_ai_chat_sessions_${userEmail}`;
    const activeSessionKey = `bpmn_active_chat_session_id_${userEmail}`;

    let loadedSessions = [];
    try {
      const saved = localStorage.getItem(storageKey);
      if (saved) {
        loadedSessions = JSON.parse(saved);
      }
    } catch (e) {
      console.warn('Failed to parse saved chat sessions:', e);
    }

    const savedActiveId = localStorage.getItem(activeSessionKey);
    let activeSess = null;

    if (Array.isArray(loadedSessions) && loadedSessions.length > 0) {
      if (savedActiveId) {
        activeSess = loadedSessions.find(s => s.id === savedActiveId);
      }
      if (!activeSess) {
        activeSess = loadedSessions[0];
      }
    }

    // If no existing sessions exist, initialize with a clean session
    if (!activeSess) {
      activeSess = {
        id: `session_${Date.now()}`,
        title: 'New Process',
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
        turns: []
      };
      loadedSessions = [activeSess];
    }

    setSessions(loadedSessions);
    setCurrentSession(activeSess);

    // Restore active diagram and title from the active session if present
    let diagramXmlToRestore = null;
    let turnIdToRestore = null;
    let titleToRestore = activeSess?.title || 'Untitled Process';

    if (activeSess) {
      if (Array.isArray(activeSess.turns) && activeSess.turns.length > 0) {
        const turnToRestore = (activeSess.activeTurnId && activeSess.turns.find(t => t.id === activeSess.activeTurnId))
          || [...activeSess.turns].reverse().find(t => t.bpmnXml);

        if (turnToRestore && turnToRestore.bpmnXml) {
          diagramXmlToRestore = turnToRestore.bpmnXml;
          turnIdToRestore = turnToRestore.id;
          if (turnToRestore.projectTitle) {
            titleToRestore = turnToRestore.projectTitle;
          }
        }
      }

      // Check for session-level bpmnXml (for manual-first creation without AI turns)
      if (!diagramXmlToRestore && activeSess.bpmnXml) {
        diagramXmlToRestore = activeSess.bpmnXml;
      }
    }

    if (diagramXmlToRestore) {
      setXml(diagramXmlToRestore);
      setProcessTitle(titleToRestore);
      setActiveTurnId(turnIdToRestore);
    } else {
      setXml(null);
      setProcessTitle(titleToRestore);
      setActiveTurnId(null);
    }

    isInitializedRef.current = true;
  }, [user?.email, isAuthenticated]);

  // 2. Persist Sessions to localStorage whenever sessions state changes
  useEffect(() => {
    if (!isAuthenticated || !user?.email || !isInitializedRef.current) return;
    const storageKey = `bpmn_ai_chat_sessions_${user.email}`;
    try {
      localStorage.setItem(storageKey, JSON.stringify(sessions));
    } catch (e) {
      console.warn('Failed to persist chat sessions:', e);
    }
  }, [sessions, user?.email, isAuthenticated]);

  // 3. Persist Active Session ID to localStorage whenever currentSession changes
  useEffect(() => {
    if (!isAuthenticated || !user?.email || !isInitializedRef.current || !currentSession?.id) return;
    const activeSessionKey = `bpmn_active_chat_session_id_${user.email}`;
    try {
      localStorage.setItem(activeSessionKey, currentSession.id);
    } catch (e) {
      console.warn('Failed to persist active session ID:', e);
    }
  }, [currentSession?.id, user?.email, isAuthenticated]);

  const currentSessionRef = useRef(currentSession);
  useEffect(() => {
    currentSessionRef.current = currentSession;
  }, [currentSession]);

  const activeTurnIdRef = useRef(activeTurnId);
  useEffect(() => {
    activeTurnIdRef.current = activeTurnId;
  }, [activeTurnId]);

  // 4. Update Process Title in Header and Active Session
  const handleTitleChange = (newTitle) => {
    setProcessTitle(newTitle);
    if (currentSession) {
      const updatedSession = {
        ...currentSession,
        title: newTitle,
        updatedAt: new Date().toISOString()
      };
      setCurrentSession(updatedSession);
      setSessions(prev => prev.map(s => s.id === currentSession.id ? updatedSession : s));
    }
  };

  // 5. Canvas Diagram Edits Callback: Save edited XML into React state & active turn or session
  const handleModelChange = useCallback((updatedXml) => {
    if (!updatedXml) return;
    setXml(updatedXml);

    const activeSess = currentSessionRef.current;
    if (!activeSess) return;

    let updatedSession = {
      ...activeSess,
      bpmnXml: updatedXml,
      updatedAt: new Date().toISOString()
    };

    if (Array.isArray(activeSess.turns) && activeSess.turns.length > 0) {
      const currentTurnId = activeTurnIdRef.current 
        || activeSess.activeTurnId 
        || activeSess.turns[activeSess.turns.length - 1]?.id;

      const updatedTurns = activeSess.turns.map(t => {
        if (t.id === currentTurnId) {
          return { ...t, bpmnXml: updatedXml };
        }
        return t;
      });

      updatedSession = {
        ...updatedSession,
        activeTurnId: currentTurnId,
        turns: updatedTurns
      };
    }

    setCurrentSession(updatedSession);
    setSessions(prev => {
      const exists = prev.some(s => s.id === updatedSession.id);
      const nextSessions = exists 
        ? prev.map(s => s.id === updatedSession.id ? updatedSession : s)
        : [updatedSession, ...prev];
      
      // Immediately sync to localStorage
      if (user?.email && isInitializedRef.current) {
        try {
          localStorage.setItem(`bpmn_ai_chat_sessions_${user.email}`, JSON.stringify(nextSessions));
        } catch (e) {
          console.warn('Failed to sync sessions on canvas edit:', e);
        }
      }
      return nextSessions;
    });
  }, [user?.email]);

  // Left Tool Rail Trigger Handler
  const handleTriggerTool = (toolType, event) => {
    if (canvasRef.current && canvasRef.current.triggerTool) {
      canvasRef.current.triggerTool(toolType, event);
    }
  };

  // Open Details Modal and recalculate live stats
  const handleOpenDetails = () => {
    if (canvasRef.current && canvasRef.current.getStats) {
      const liveStats = canvasRef.current.getStats();
      setStats(liveStats);
    }
    setDetailsModalOpen(true);
  };

  // Open XML Viewer Modal and fetch latest XML from canvas
  const handleOpenXmlViewer = async () => {
    let latestXml = xml;
    if (canvasRef.current && canvasRef.current.getXml) {
      try {
        latestXml = await canvasRef.current.getXml();
      } catch (err) {
        console.error('Error fetching current XML:', err);
      }
    }
    setViewerXml(latestXml || '');
    setXmlModalOpen(true);
  };

  // Download actions delegating to canvas instance
  const handleDownloadBpmn = () => {
    if (canvasRef.current && canvasRef.current.downloadBpmn) {
      canvasRef.current.downloadBpmn();
    }
  };

  const handleDownloadPng = async () => {
    if (canvasRef.current && canvasRef.current.downloadPng) {
      setExportingPng(true);
      try {
        await canvasRef.current.downloadPng();
      } finally {
        setExportingPng(false);
      }
    }
  };

  const handleDownloadPdf = async () => {
    if (canvasRef.current && canvasRef.current.downloadPdf) {
      setExportingPdf(true);
      try {
        await canvasRef.current.downloadPdf();
      } finally {
        setExportingPdf(false);
      }
    }
  };

  // AI Generation Handler with Turn Preservation & Immediate Message Display
  const handleGenerate = async (processText) => {
    const cleanText = processText.trim();
    if (!cleanText) return;

    const timeStr = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    const turnId = `turn_${Date.now()}`;
    const initialTitle = (!currentSession || currentSession.turns.length === 0) 
      ? generateTitleFromQuery(cleanText) 
      : currentSession.title;

    // 1. Immediately create pending turn with user message and 'generating' status
    const pendingTurn = {
      id: turnId,
      userMessage: cleanText,
      timestamp: timeStr,
      bpmnXml: null,
      projectTitle: null,
      status: 'generating',
      assistantMessage: null
    };

    const targetSession = currentSession || {
      id: `session_${Date.now()}`,
      title: initialTitle,
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
      turns: []
    };

    const sessionWithPending = {
      ...targetSession,
      title: initialTitle,
      updatedAt: new Date().toISOString(),
      turns: [...(targetSession.turns || []), pendingTurn]
    };

    setCurrentSession(sessionWithPending);
    setSessions(prev => {
      const exists = prev.some(s => s.id === sessionWithPending.id);
      if (exists) {
        return prev.map(s => s.id === sessionWithPending.id ? sessionWithPending : s);
      }
      return [sessionWithPending, ...prev];
    });

    setLoading(true);
    setError(null);

    try {
      const response = await authFetch('/api/generate', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ process_text: cleanText }),
      });

      const data = await response.json();

      if (!response.ok) {
        const message = data.detail || `Server error: ${response.status} ${response.statusText}`;
        throw new Error(message);
      }

      if (data.bpmn_xml) {
        const generatedTitle = data.project_title || generateTitleFromQuery(cleanText);
        
        // 2. Update turn to 'completed' with generated XML and active status
        const completedTurn = {
          id: turnId,
          userMessage: cleanText,
          timestamp: timeStr,
          bpmnXml: data.bpmn_xml,
          projectTitle: generatedTitle,
          status: 'completed',
          assistantMessage: data.message || null
        };

        setCurrentSession(prev => {
          if (!prev) return prev;
          const updatedTurns = (prev.turns || []).map(t => t.id === turnId ? completedTurn : t);
          return {
            ...prev,
            title: prev.turns.length <= 1 ? generatedTitle : prev.title,
            activeTurnId: turnId,
            updatedAt: new Date().toISOString(),
            turns: updatedTurns
          };
        });

        setSessions(prev => {
          return prev.map(s => {
            if (s.id === targetSession.id) {
              const updatedTurns = (s.turns || []).map(t => t.id === turnId ? completedTurn : t);
              return {
                ...s,
                title: s.turns.length <= 1 ? generatedTitle : s.title,
                activeTurnId: turnId,
                updatedAt: new Date().toISOString(),
                turns: updatedTurns
              };
            }
            return s;
          });
        });

        // 3. Render latest diagram on canvas
        setXml(data.bpmn_xml);
        setProcessTitle(generatedTitle);
        setActiveTurnId(turnId);
        setActiveProjectId(data.project_id || null);

      } else {
        throw new Error('No BPMN XML was generated from the provided narrative.');
      }

    } catch (err) {
      console.error('Generation error:', err);
      const errMsg = err.message || 'Failed to connect to backend generation service.';
      setError(errMsg);

      // 4. Update turn to 'error' while keeping user message visible
      const errorTurn = {
        id: turnId,
        userMessage: cleanText,
        timestamp: timeStr,
        bpmnXml: null,
        projectTitle: null,
        status: 'error',
        assistantMessage: errMsg
      };

      setCurrentSession(prev => {
        if (!prev) return prev;
        const updatedTurns = (prev.turns || []).map(t => t.id === turnId ? errorTurn : t);
        return {
          ...prev,
          updatedAt: new Date().toISOString(),
          turns: updatedTurns
        };
      });

      setSessions(prev => {
        return prev.map(s => {
          if (s.id === targetSession.id) {
            const updatedTurns = (s.turns || []).map(t => t.id === turnId ? errorTurn : t);
            return {
              ...s,
              updatedAt: new Date().toISOString(),
              turns: updatedTurns
            };
          }
          return s;
        });
      });

    } finally {
      setLoading(false);
    }
  };

  // File Upload Handler (PDF / DOCX / TXT)
  const handleFileUpload = async (file) => {
    if (!file) return;

    const timeStr = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    const turnId = `turn_file_${Date.now()}`;
    const userMsg = `Uploaded document: ${file.name}`;
    const docTitle = file.name.replace(/\.[^/.]+$/, '');
    const initialTitle = (!currentSession || currentSession.turns.length === 0) ? docTitle : currentSession.title;

    const pendingTurn = {
      id: turnId,
      userMessage: userMsg,
      timestamp: timeStr,
      bpmnXml: null,
      projectTitle: null,
      status: 'generating',
      assistantMessage: null
    };

    const targetSession = currentSession || {
      id: `session_${Date.now()}`,
      title: initialTitle,
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
      turns: []
    };

    const sessionWithPending = {
      ...targetSession,
      title: initialTitle,
      updatedAt: new Date().toISOString(),
      turns: [...(targetSession.turns || []), pendingTurn]
    };

    setCurrentSession(sessionWithPending);
    setSessions(prev => {
      const exists = prev.some(s => s.id === sessionWithPending.id);
      if (exists) {
        return prev.map(s => s.id === sessionWithPending.id ? sessionWithPending : s);
      }
      return [sessionWithPending, ...prev];
    });

    setLoading(true);
    setError(null);

    try {
      const formData = new FormData();
      formData.append('file', file);

      const response = await authFetch('/api/extract-file', {
        method: 'POST',
        body: formData,
      });

      const data = await response.json();

      if (!response.ok) {
        const message = data.detail || `Server error: ${response.status} ${response.statusText}`;
        throw new Error(message);
      }

      if (data.bpmn_xml) {
        const finalTitle = data.project_title || docTitle;
        
        const completedTurn = {
          id: turnId,
          userMessage: userMsg,
          timestamp: timeStr,
          bpmnXml: data.bpmn_xml,
          projectTitle: finalTitle,
          status: 'completed',
          assistantMessage: data.message || null
        };

        setCurrentSession(prev => {
          if (!prev) return prev;
          const updatedTurns = (prev.turns || []).map(t => t.id === turnId ? completedTurn : t);
          return {
            ...prev,
            title: prev.turns.length <= 1 ? finalTitle : prev.title,
            activeTurnId: turnId,
            updatedAt: new Date().toISOString(),
            turns: updatedTurns
          };
        });

        setSessions(prev => {
          return prev.map(s => {
            if (s.id === targetSession.id) {
              const updatedTurns = (s.turns || []).map(t => t.id === turnId ? completedTurn : t);
              return {
                ...s,
                title: s.turns.length <= 1 ? finalTitle : s.title,
                activeTurnId: turnId,
                updatedAt: new Date().toISOString(),
                turns: updatedTurns
              };
            }
            return s;
          });
        });

        setXml(data.bpmn_xml);
        setProcessTitle(finalTitle);
        setActiveTurnId(turnId);
        setActiveProjectId(data.project_id || null);
      } else {
        throw new Error('No BPMN XML was generated from the uploaded document.');
      }
    } catch (err) {
      console.error('File extraction error:', err);
      const errMsg = err.message || 'Failed to extract BPMN model from uploaded file.';
      setError(errMsg);

      const errorTurn = {
        id: turnId,
        userMessage: userMsg,
        timestamp: timeStr,
        bpmnXml: null,
        projectTitle: null,
        status: 'error',
        assistantMessage: errMsg
      };

      setCurrentSession(prev => {
        if (!prev) return prev;
        const updatedTurns = (prev.turns || []).map(t => t.id === turnId ? errorTurn : t);
        return {
          ...prev,
          updatedAt: new Date().toISOString(),
          turns: updatedTurns
        };
      });

      setSessions(prev => {
        return prev.map(s => {
          if (s.id === targetSession.id) {
            const updatedTurns = (s.turns || []).map(t => t.id === turnId ? errorTurn : t);
            return {
              ...s,
              updatedAt: new Date().toISOString(),
              turns: updatedTurns
            };
          }
          return s;
        });
      });

    } finally {
      setLoading(false);
    }
  };

  // Select a specific turn in conversation to view/restore on canvas
  const handleSelectTurn = (turn) => {
    if (!turn || !turn.bpmnXml) return;
    setActiveTurnId(turn.id);
    setXml(turn.bpmnXml);
    if (turn.projectTitle) {
      setProcessTitle(turn.projectTitle);
    }
    if (currentSession) {
      const updatedSession = {
        ...currentSession,
        activeTurnId: turn.id,
        updatedAt: new Date().toISOString()
      };
      setCurrentSession(updatedSession);
      setSessions(prev => prev.map(s => s.id === currentSession.id ? updatedSession : s));
    }
  };

  // Start New Chat session
  const handleNewChat = () => {
    // If current session is already an empty new session with no turns AND no manual diagram, just ensure canvas and state are clean
    if (currentSession && (!currentSession.turns || currentSession.turns.length === 0) && !currentSession.bpmnXml) {
      setActiveTurnId(null);
      setXml(null);
      setProcessTitle(currentSession.title || 'Untitled Process');
      setActiveProjectId(null);
      setError(null);
      if (canvasRef.current && canvasRef.current.clear) {
        canvasRef.current.clear();
      }
      return;
    }

    const newSession = {
      id: `session_${Date.now()}`,
      title: 'New Process',
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
      turns: [],
      bpmnXml: null
    };
    setSessions(prev => [newSession, ...prev]);
    setCurrentSession(newSession);
    setActiveTurnId(null);
    setXml(null);
    setProcessTitle('Untitled Process');
    setActiveProjectId(null);
    setError(null);
    if (canvasRef.current && canvasRef.current.clear) {
      canvasRef.current.clear();
    }
  };

  // Select a past conversation from Chat History
  const handleSelectSession = (session) => {
    if (!session) return;
    setCurrentSession(session);
    setError(null);
    
    // Restore diagram from this session if present
    let diagramXmlToRestore = null;
    let turnIdToRestore = null;
    let titleToRestore = session.title || 'Untitled Process';

    if (Array.isArray(session.turns) && session.turns.length > 0) {
      const turnToRestore = (session.activeTurnId && session.turns.find(t => t.id === session.activeTurnId))
        || [...session.turns].reverse().find(t => t.bpmnXml);

      if (turnToRestore && turnToRestore.bpmnXml) {
        diagramXmlToRestore = turnToRestore.bpmnXml;
        turnIdToRestore = turnToRestore.id;
        if (turnToRestore.projectTitle) {
          titleToRestore = turnToRestore.projectTitle;
        }
      }
    }

    // Check session-level bpmnXml if turn XML not found (for manual-first sessions)
    if (!diagramXmlToRestore && session.bpmnXml) {
      diagramXmlToRestore = session.bpmnXml;
    }

    if (diagramXmlToRestore) {
      setXml(diagramXmlToRestore);
      setProcessTitle(titleToRestore);
      setActiveTurnId(turnIdToRestore);
    } else {
      setXml(null);
      setProcessTitle(titleToRestore);
      setActiveTurnId(null);
      if (canvasRef.current && canvasRef.current.clear) {
        canvasRef.current.clear();
      }
    }
  };

  // Delete a session from Chat History
  const handleDeleteSession = (sessionId) => {
    setSessions(prev => {
      const remaining = prev.filter(s => s.id !== sessionId);
      if (currentSession?.id === sessionId) {
        if (remaining.length > 0) {
          handleSelectSession(remaining[0]);
        } else {
          handleNewChat();
        }
      }
      return remaining;
    });
  };

  // Load project selected from Projects modal (Existing Project functionality)
  const handleLoadProject = (projectDetail) => {
    if (!projectDetail) return;
    setActiveProjectId(projectDetail.id);
    const title = projectDetail.title || 'Saved Project';
    setProcessTitle(title);

    if (projectDetail.bpmn_xml) {
      setXml(projectDetail.bpmn_xml);
    }

    const turnId = `turn_proj_${projectDetail.id}`;
    const newTurn = {
      id: turnId,
      userMessage: projectDetail.input_text || `Loaded Project: ${title}`,
      timestamp: new Date(projectDetail.created_at || Date.now()).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      bpmnXml: projectDetail.bpmn_xml || null,
      projectTitle: title,
      status: 'completed'
    };

    const projSession = {
      id: `session_proj_${projectDetail.id}`,
      title: title,
      createdAt: projectDetail.created_at || new Date().toISOString(),
      updatedAt: new Date().toISOString(),
      activeTurnId: turnId,
      turns: [newTurn]
    };

    setCurrentSession(projSession);
    setActiveTurnId(turnId);
    setSessions(prev => [projSession, ...prev.filter(s => s.id !== projSession.id)]);
  };

  // Authentication Loading Screen
  if (isLoading) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center bg-white dark:bg-[#0b0f19] text-slate-900 dark:text-slate-100 font-sans">
        <div className="flex flex-col items-center gap-3">
          <Loader2 className="w-8 h-8 text-[#007074] dark:text-[#2dd4bf] animate-spin" />
          <span className="text-xs font-semibold text-slate-600 dark:text-slate-400">
            Initializing BPMN Studio...
          </span>
        </div>
      </div>
    );
  }

  // Not authenticated: Show Login or Signup view
  if (!isAuthenticated) {
    return authView === 'signup' ? <Signup /> : <Login />;
  }

  return (
    <div className="h-screen w-screen flex flex-col bg-white dark:bg-[#0b0f19] text-slate-900 dark:text-slate-100 overflow-hidden font-sans select-none">
      
      {/* 1. TOP & SECOND HEADERS */}
      <BpmnStudioHeader
        processTitle={processTitle}
        setProcessTitle={handleTitleChange}
        onOpenDetails={handleOpenDetails}
        onOpenXmlViewer={handleOpenXmlViewer}
        onDownloadBpmn={handleDownloadBpmn}
        onDownloadPng={handleDownloadPng}
        onDownloadPdf={handleDownloadPdf}
        exportingPng={exportingPng}
        exportingPdf={exportingPdf}
        onOpenProjectsModal={() => setProjectsModalOpen(true)}
        aiPanelOpen={aiPanelOpen}
        setAiPanelOpen={setAiPanelOpen}
        hasDiagram={!!xml}
      />

      {/* 2. MAIN WORKSPACE (LEFT TOOL RAIL + CENTER CANVAS + RIGHT AI PANEL) */}
      <div className="flex-1 flex min-h-0 w-full overflow-hidden relative">
        
        {/* Left BPMN Tool Rail */}
        <BpmnToolRail 
          onTriggerTool={handleTriggerTool} 
        />

        {/* Center BPMN Canvas Workspace */}
        <main className="flex-1 h-full min-w-0 relative flex flex-col overflow-hidden bg-white dark:bg-[#0b0f19]">
          <BpmnCanvasWorkspace
            ref={canvasRef}
            xml={xml}
            processTitle={processTitle}
            onModelChange={handleModelChange}
            onStatsUpdate={setStats}
          />
        </main>

        {/* Right AI Assistant Panel */}
        {aiPanelOpen && (
          <AiAssistantPanel
            currentSession={currentSession}
            sessions={sessions}
            onSendMessage={handleGenerate}
            onFileUpload={handleFileUpload}
            loading={loading}
            error={error}
            onClose={() => setAiPanelOpen(false)}
            onNewChat={handleNewChat}
            onSelectSession={handleSelectSession}
            onDeleteSession={handleDeleteSession}
            onSelectTurn={handleSelectTurn}
            activeTurnId={activeTurnId}
          />
        )}

      </div>

      {/* 3. MODALS */}
      {/* Live Element Statistics Modal */}
      <ProcessDetailsModal
        isOpen={detailsModalOpen}
        onClose={() => setDetailsModalOpen(false)}
        processTitle={processTitle}
        stats={stats}
        xml={xml}
      />

      {/* Live BPMN 2.0 XML Code Viewer Modal */}
      <XmlViewerModal
        isOpen={xmlModalOpen}
        onClose={() => setXmlModalOpen(false)}
        xml={viewerXml}
        processTitle={processTitle}
        onDownloadBpmn={handleDownloadBpmn}
      />

      {/* My Saved Projects Modal */}
      <ProjectsModal
        isOpen={projectsModalOpen}
        onClose={() => setProjectsModalOpen(false)}
        onLoadProject={handleLoadProject}
        activeProjectId={activeProjectId}
      />

    </div>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <BPMNStudioWorkspace />
      </AuthProvider>
    </ThemeProvider>
  );
}
