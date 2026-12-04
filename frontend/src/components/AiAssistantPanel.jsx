import React, { useState, useRef, useEffect } from 'react';
import { 
  Sparkles, 
  X, 
  Send, 
  MessageSquarePlus, 
  History, 
  Loader2, 
  AlertCircle,
  Paperclip,
  ArrowLeft,
  Trash2,
  CheckCircle2,
  Workflow,
  Clock,
  ChevronRight,
  Eye
} from 'lucide-react';

export default function AiAssistantPanel({ 
  currentSession,
  sessions = [],
  onSendMessage,
  onFileUpload,
  loading = false, 
  error = null, 
  onClose,
  onNewChat,
  onSelectSession,
  onDeleteSession,
  onSelectTurn,
  activeTurnId
}) {
  const [prompt, setPrompt] = useState('');
  const [showHistory, setShowHistory] = useState(false);
  const textareaRef = useRef(null);
  const fileInputRef = useRef(null);
  const messagesEndRef = useRef(null);

  const turns = currentSession?.turns || [];
  const hasTurns = turns.length > 0;

  // Auto-resize textarea
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 160)}px`;
    }
  }, [prompt]);

  // Auto-scroll to bottom on new turns or loading state
  useEffect(() => {
    if (!showHistory) {
      messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [turns, loading, showHistory]);

  const handleSubmit = (e) => {
    if (e) e.preventDefault();
    const cleanPrompt = prompt.trim();
    if (!cleanPrompt || loading) return;
    
    // Immediately clear textarea
    setPrompt('');
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }

    // Pass immediately to parent to trigger immediate UI turn addition
    if (onSendMessage) {
      onSendMessage(cleanPrompt);
    }
  };

  const handleKeyDown = (e) => {
    // Send on Enter without shift
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleFileChange = (e) => {
    const file = e.target.files?.[0];
    if (file && onFileUpload) {
      onFileUpload(file);
    }
  };

  const formatSessionDate = (dateStr) => {
    if (!dateStr) return 'Recent';
    try {
      const date = new Date(dateStr);
      const now = new Date();
      const isToday = date.toDateString() === now.toDateString();
      
      const yesterday = new Date();
      yesterday.setDate(now.getDate() - 1);
      const isYesterday = date.toDateString() === yesterday.toDateString();

      const timeString = date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
      if (isToday) return `Today, ${timeString}`;
      if (isYesterday) return `Yesterday, ${timeString}`;
      return `${date.toLocaleDateString([], { month: 'short', day: 'numeric' })}, ${timeString}`;
    } catch {
      return dateStr;
    }
  };

  return (
    <div 
      className="w-80 sm:w-96 shrink-0 bg-white dark:bg-[#0b0f19] border-l border-slate-200/80 dark:border-slate-800 flex flex-col h-full z-20 transition-all font-sans"
      aria-label="AI Assistant Panel"
    >
      
      {/* 1. AI PANEL HEADER */}
      <div className="h-12 px-4 border-b border-slate-200/80 dark:border-slate-800 flex items-center justify-between shrink-0 select-none">
        
        {/* Left: Spark Icon + Title or Back button when in History mode */}
        {showHistory ? (
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setShowHistory(false)}
              className="p-1 -ml-1 rounded-lg text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 transition cursor-pointer"
              title="Back to Chat"
              aria-label="Back to chat"
            >
              <ArrowLeft className="w-4 h-4" />
            </button>
            <span className="text-sm font-semibold text-slate-900 dark:text-white">
              Chat History
            </span>
          </div>
        ) : (
          <div className="flex items-center gap-2">
            <svg className="w-4 h-4 text-[#007074] dark:text-[#2dd4bf] fill-current" viewBox="0 0 24 24">
              <path d="M12 2L14.4 9.6L22 12L14.4 14.4L12 22L9.6 14.4L2 12L9.6 9.6L12 2Z" />
            </svg>
            <span className="text-sm font-semibold text-slate-900 dark:text-white truncate max-w-[140px] sm:max-w-[170px]">
              AI Assistant
            </span>
          </div>
        )}

        {/* Right: History Icon + New Chat Icon + X Close */}
        <div className="flex items-center gap-1">
          
          {/* History Icon Button */}
          <button
            type="button"
            onClick={() => setShowHistory(prev => !prev)}
            className={`p-1.5 rounded-lg transition cursor-pointer ${
              showHistory 
                ? 'bg-teal-50 dark:bg-teal-950/60 text-[#007074] dark:text-[#2dd4bf]' 
                : 'text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800'
            }`}
            title="Chat History"
            aria-label="Chat history"
          >
            <History className="w-4 h-4" />
          </button>

          {/* Icon-only New Chat Button */}
          <button
            type="button"
            onClick={() => {
              setShowHistory(false);
              setPrompt('');
              if (onNewChat) onNewChat();
            }}
            className="p-1.5 rounded-lg text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 transition cursor-pointer"
            title="Start New Chat"
            aria-label="New chat"
          >
            <MessageSquarePlus className="w-4 h-4" />
          </button>

          {/* X Close Button */}
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 transition cursor-pointer"
            title="Close AI Assistant Panel"
            aria-label="Close"
          >
            <X className="w-4 h-4" />
          </button>

        </div>

      </div>

      {/* 2. CHAT HISTORY VIEW (When History Icon is clicked) */}
      {showHistory ? (
        <div className="flex-1 flex flex-col p-3 overflow-y-auto overflow-x-hidden min-w-0">
          {sessions.length === 0 ? (
            <div className="flex-1 flex flex-col items-center justify-center p-6 text-center my-auto select-none">
              <div className="w-12 h-12 rounded-xl bg-slate-100 dark:bg-slate-800 flex items-center justify-center text-slate-400 mb-3">
                <Clock className="w-5 h-5" />
              </div>
              <h4 className="text-xs font-semibold text-slate-700 dark:text-slate-300">No Chat History Yet</h4>
              <p className="text-[11px] text-slate-400 dark:text-slate-500 mt-1 max-w-[200px]">
                Describe a process in the chat to generate and save your first conversation.
              </p>
            </div>
          ) : (
            <div className="space-y-2 w-full min-w-0">
              <div className="px-2 py-1 flex items-center justify-between text-[11px] font-semibold text-slate-400 uppercase tracking-wider select-none">
                <span>Previous Conversations</span>
                <span>{sessions.length}</span>
              </div>

              {sessions.map((sess) => {
                const isCurrent = sess.id === currentSession?.id;
                const diagramCount = (sess.turns && sess.turns.filter(t => t.bpmnXml).length) || (sess.bpmnXml ? 1 : 0);

                return (
                  <div
                    key={sess.id}
                    onClick={() => {
                      if (onSelectSession) onSelectSession(sess);
                      setShowHistory(false);
                    }}
                    className={`group relative p-3 rounded-xl border text-left transition cursor-pointer w-full min-w-0 ${
                      isCurrent
                        ? 'bg-teal-50/70 dark:bg-teal-950/40 border-teal-200 dark:border-teal-900/60 shadow-2xs'
                        : 'bg-white dark:bg-slate-900 border-slate-200/80 dark:border-slate-800 hover:border-slate-300 dark:hover:border-slate-700 hover:bg-slate-50/80 dark:hover:bg-slate-800/50'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2 pr-6 min-w-0">
                      <div className="min-w-0 space-y-1 flex-1">
                        <div className="flex items-center gap-1.5 min-w-0">
                          <Workflow className={`w-3.5 h-3.5 shrink-0 ${isCurrent ? 'text-[#007074] dark:text-[#2dd4bf]' : 'text-slate-400'}`} />
                          <h4 className={`text-xs font-semibold truncate ${isCurrent ? 'text-[#007074] dark:text-[#2dd4bf]' : 'text-slate-900 dark:text-white'}`}>
                            {sess.title || 'Untitled Process'}
                          </h4>
                        </div>
                        <div className="flex items-center gap-2 text-[10px] text-slate-400 dark:text-slate-500">
                          <span>{formatSessionDate(sess.updatedAt || sess.createdAt)}</span>
                          <span>&bull;</span>
                          <span>{diagramCount} diagram{diagramCount === 1 ? '' : 's'}</span>
                        </div>
                      </div>

                      <ChevronRight className="w-4 h-4 text-slate-300 dark:text-slate-600 group-hover:text-slate-500 transition shrink-0 mt-1" />
                    </div>

                    {/* Delete Session Button on hover */}
                    {onDeleteSession && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onDeleteSession(sess.id);
                        }}
                        className="absolute right-2 top-2 p-1 rounded-md text-slate-300 hover:text-rose-600 dark:text-slate-600 dark:hover:text-rose-400 opacity-0 group-hover:opacity-100 transition cursor-pointer"
                        title="Delete conversation"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      ) : (
        /* 3. ACTIVE CHAT CONVERSATION VIEW */
        <div className="flex-1 flex flex-col p-4 overflow-y-auto overflow-x-hidden min-w-0">
          
          {!hasTurns ? (
            /* Empty State */
            <div className="flex-1 flex flex-col items-center justify-center p-6 text-center my-auto select-none">
              <div className="space-y-4 max-w-[240px]">
                
                {/* Minimal Document with Sparkle Illustration */}
                <div className="relative w-14 h-14 mx-auto flex items-center justify-center">
                  <div className="w-12 h-14 rounded-lg border-2 border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 flex flex-col p-2 space-y-1.5 shadow-xs">
                    <div className="w-6 h-1 rounded bg-slate-300 dark:bg-slate-700" />
                    <div className="w-7 h-1 rounded bg-slate-300 dark:bg-slate-700" />
                    <div className="w-4 h-1 rounded bg-slate-300 dark:bg-slate-700" />
                  </div>
                  <svg className="w-4 h-4 text-[#007074] dark:text-[#2dd4bf] fill-current absolute -top-1 -right-1" viewBox="0 0 24 24">
                    <path d="M12 2L14.4 9.6L22 12L14.4 14.4L12 22L9.6 14.4L2 12L9.6 9.6L12 2Z" />
                  </svg>
                  <svg className="w-2.5 h-2.5 text-[#007074] dark:text-[#2dd4bf] fill-current absolute top-5 -right-3 opacity-70" viewBox="0 0 24 24">
                    <path d="M12 2L14.4 9.6L22 12L14.4 14.4L12 22L9.6 14.4L2 12L9.6 9.6L12 2Z" />
                  </svg>
                </div>

                <p className="text-xs text-slate-600 dark:text-slate-400 font-medium leading-relaxed">
                  Describe your business process<br />
                  to generate a BPMN diagram.
                </p>

              </div>
            </div>
          ) : (
            /* Chat Conversation Turns History */
            <div className="space-y-4 flex-1 w-full min-w-0">
              {turns.map((turn, index) => {
                const isActiveOnCanvas = activeTurnId === turn.id || (!activeTurnId && index === turns.length - 1);

                return (
                  <div key={turn.id} className="space-y-2.5 w-full min-w-0">
                    
                    {/* A. User Process Description Message (IMMEDIATELY DISPLAYED & SELECTABLE) */}
                    <div className="flex flex-col items-end space-y-1 w-full min-w-0">
                      <div className="max-w-[92%] px-3.5 py-2.5 rounded-2xl rounded-tr-xs bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-slate-100 text-xs sm:text-sm leading-relaxed border border-slate-200/60 dark:border-slate-700/60 shadow-2xs whitespace-pre-wrap break-words [overflow-wrap:anywhere] select-text">
                        {turn.userMessage}
                      </div>
                      {turn.timestamp && (
                        <span className="text-[10px] text-slate-400 dark:text-slate-500 px-1 select-text">
                          {turn.timestamp}
                        </span>
                      )}
                    </div>

                    {/* B. Loading State for THIS Turn */}
                    {turn.status === 'generating' && (
                      <div className="flex items-start gap-2 max-w-[92%] min-w-0 animate-in fade-in duration-150">
                        <div className="w-6 h-6 rounded-lg bg-teal-50 dark:bg-teal-950/60 border border-teal-200 dark:border-teal-900/50 flex items-center justify-center text-[#007074] dark:text-[#2dd4bf] shrink-0 mt-0.5 select-none">
                          <Sparkles className="w-3 h-3" />
                        </div>
                        <div className="px-3.5 py-2.5 rounded-2xl rounded-tl-xs bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-xs text-slate-600 dark:text-slate-400 shadow-2xs flex items-center gap-2 select-text break-words [overflow-wrap:anywhere] min-w-0">
                          <Loader2 className="w-3.5 h-3.5 animate-spin text-[#007074] dark:text-[#2dd4bf] shrink-0" />
                          <span className="truncate">Synthesizing BPMN 2.0 diagram...</span>
                        </div>
                      </div>
                    )}

                    {/* C. Completed Generated BPMN Diagram Card */}
                    {turn.status === 'completed' && turn.bpmnXml && (
                      <div className="flex items-start gap-2 w-full max-w-[94%] min-w-0 animate-in fade-in duration-200">
                        <div className="w-6 h-6 rounded-lg bg-teal-50 dark:bg-teal-950/60 border border-teal-200 dark:border-teal-900/50 flex items-center justify-center text-[#007074] dark:text-[#2dd4bf] shrink-0 mt-0.5 select-none">
                          <Sparkles className="w-3 h-3" />
                        </div>

                        <div className="flex-1 space-y-1.5 min-w-0">
                          <div 
                            onClick={() => onSelectTurn && onSelectTurn(turn)}
                            className={`p-3 rounded-2xl rounded-tl-xs border transition cursor-pointer min-w-0 ${
                              isActiveOnCanvas
                                ? 'bg-teal-50/50 dark:bg-teal-950/30 border-[#007074]/40 dark:border-[#2dd4bf]/40 ring-1 ring-[#007074]/30 shadow-xs'
                                : 'bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800 hover:border-slate-300 dark:hover:border-slate-700 shadow-2xs'
                            }`}
                          >
                            <div className="flex items-center justify-between gap-2 min-w-0">
                              <div className="min-w-0 flex-1">
                                <div className="text-xs font-semibold text-slate-900 dark:text-white truncate select-text">
                                  {turn.projectTitle || `Process Model #${index + 1}`}
                                </div>
                                <div className="text-[10px] text-slate-400 dark:text-slate-500 mt-0.5 select-text truncate">
                                  OMG BPMN 2.0 XML Model
                                </div>
                              </div>

                              {isActiveOnCanvas ? (
                                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-[#007074] text-white shrink-0 shadow-2xs select-none">
                                  <CheckCircle2 className="w-3 h-3" />
                                  <span>Active</span>
                                </span>
                              ) : (
                                <button
                                  type="button"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    if (onSelectTurn) onSelectTurn(turn);
                                  }}
                                  className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[10px] font-medium border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:border-[#007074] hover:text-[#007074] dark:hover:text-[#2dd4bf] transition shrink-0 cursor-pointer select-none"
                                >
                                  <Eye className="w-3 h-3" />
                                  <span>Restore</span>
                                </button>
                              )}
                            </div>

                            {/* Optional Assistant textual message from backend */}
                            {turn.assistantMessage && (
                              <p className="text-xs text-slate-600 dark:text-slate-300 mt-2 pt-2 border-t border-slate-100 dark:border-slate-800 leading-relaxed break-words [overflow-wrap:anywhere] select-text">
                                {turn.assistantMessage}
                              </p>
                            )}
                          </div>
                        </div>
                      </div>
                    )}

                    {/* D. Error State for this Turn (User message remains visible!) */}
                    {turn.status === 'error' && (
                      <div className="flex items-start gap-2 w-full max-w-[94%] min-w-0 animate-in fade-in duration-200">
                        <div className="w-6 h-6 rounded-lg bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-900/50 flex items-center justify-center text-rose-600 dark:text-rose-400 shrink-0 mt-0.5 select-none">
                          <AlertCircle className="w-3.5 h-3.5" />
                        </div>
                        <div className="px-3.5 py-2.5 rounded-2xl rounded-tl-xs bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-900/50 text-xs text-rose-800 dark:text-rose-200 leading-relaxed break-words [overflow-wrap:anywhere] select-text min-w-0">
                          {turn.assistantMessage || 'Unable to generate BPMN diagram. Please try again.'}
                        </div>
                      </div>
                    )}

                  </div>
                );
              })}

              <div ref={messagesEndRef} />
            </div>
          )}

          {/* Global Fallback Error Notification */}
          {error && !turns.some(t => t.status === 'error' && t.assistantMessage === error) && (
            <div className="w-full mt-3 p-3 rounded-xl bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-900/50 flex items-start gap-2 text-rose-700 dark:text-rose-300 text-left text-xs min-w-0 select-text">
              <AlertCircle className="w-4 h-4 text-rose-500 shrink-0 mt-0.5 select-none" />
              <span className="font-medium text-[11px] leading-tight break-words [overflow-wrap:anywhere]">{error}</span>
            </div>
          )}

        </div>
      )}

      {/* 4. AI INPUT (Bottom Input Card: Subtle light border by default, Teal on Focus) */}
      <div className="p-4 border-t border-slate-100 dark:border-slate-800 shrink-0">
        <form onSubmit={handleSubmit} className="relative">
          <div className="relative rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800/80 focus-within:border-[#007074] dark:focus-within:border-[#2dd4bf] shadow-none transition-all p-3 pb-12">
            
            <textarea
              ref={textareaRef}
              rows={3}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              onKeyDown={handleKeyDown}
              disabled={loading}
              placeholder="Describe your business process here..."
              className="w-full resize-none bg-transparent text-xs sm:text-sm text-slate-900 dark:text-white placeholder-slate-400 focus:outline-hidden leading-relaxed max-h-40 overflow-y-auto"
            />

            {/* Bottom Actions Row: Attach file & Teal Send button */}
            <div className="absolute bottom-2.5 left-3 right-3 flex items-center justify-between select-none">
              
              {/* Optional Document Upload Attachment */}
              <div className="flex items-center">
                <input
                  type="file"
                  ref={fileInputRef}
                  onChange={handleFileChange}
                  accept=".txt,.pdf,.docx"
                  className="hidden"
                />
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={loading}
                  title="Upload Document (PDF / DOCX / TXT)"
                  className="p-1 rounded-md text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 transition cursor-pointer"
                >
                  <Paperclip className="w-4 h-4" />
                </button>
              </div>

              {/* Teal Send Button */}
              <button
                type="submit"
                disabled={!prompt.trim() || loading}
                title="Generate BPMN Diagram"
                className="w-8 h-8 rounded-xl bg-[#007074] hover:bg-[#005a5d] active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed text-white flex items-center justify-center shadow-xs transition cursor-pointer"
              >
                {loading ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : (
                  <Send className="w-3.5 h-3.5" />
                )}
              </button>

            </div>

          </div>
        </form>
      </div>

    </div>
  );
}

