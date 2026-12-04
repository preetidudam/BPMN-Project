import React, { useEffect, useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { 
  Workflow, 
  Cpu, 
  CheckCircle2, 
  AlertCircle, 
  RefreshCw, 
  Sun, 
  Moon, 
  LogOut, 
  ShieldCheck, 
  Sparkles,
  FileText,
  Plus,
  Trash2,
  History,
  Clock,
  ChevronRight
} from 'lucide-react';

function formatTimestamp(timestamp) {
  if (!timestamp) return 'Recently';
  const date = new Date(timestamp);
  if (isNaN(date.getTime())) return 'Recently';
  
  const now = new Date();
  const diffMs = now - date;
  const diffSec = Math.floor(diffMs / 1000);
  const diffMin = Math.floor(diffSec / 60);
  const diffHour = Math.floor(diffMin / 60);
  const diffDay = Math.floor(diffHour / 24);

  if (diffSec < 60) return 'Just now';
  if (diffMin < 60) return `${diffMin}m ago`;
  if (diffHour < 24) return `${diffHour}h ago`;
  if (diffDay === 1) return 'Yesterday';
  if (diffDay < 7) return `${diffDay}d ago`;
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

export default function Sidebar({ 
  isOpen,
  onClose,
  history = [],
  selectedHistoryId = null,
  onSelectHistory,
  onDeleteHistory,
  onClearHistory,
  onNewProcess,
  loadingHistory = false
}) {
  const { user, logout } = useAuth();
  const { isDark, toggleTheme } = useTheme();

  const [healthStatus, setHealthStatus] = useState({ checked: false, online: false, hasKey: false, model: '' });
  const [checking, setChecking] = useState(false);

  const checkHealth = async () => {
    setChecking(true);
    try {
      const res = await fetch('/api/health');
      if (res.ok) {
        const data = await res.json();
        setHealthStatus({
          checked: true,
          online: true,
          hasKey: (data.ai_configured ?? data.gemini_api_key_configured),
          model: data.model || 'deepseek-chat'
        });
      } else {
        setHealthStatus({ checked: true, online: false, hasKey: false, model: '' });
      }
    } catch {
      setHealthStatus({ checked: true, online: false, hasKey: false, model: '' });
    } finally {
      setChecking(false);
    }
  };

  useEffect(() => {
    checkHealth();
    const interval = setInterval(checkHealth, 15000);
    return () => clearInterval(interval);
  }, []);

  const getInitials = (name) => {
    if (!name) return 'U';
    return name
      .split(' ')
      .map(part => part[0])
      .join('')
      .toUpperCase()
      .slice(0, 2);
  };

  return (
    <>
      {/* Mobile Backdrop Overlay */}
      {isOpen && (
        <div 
          className="fixed inset-0 bg-slate-900/50 backdrop-blur-xs z-40 lg:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      {/* Sidebar Container */}
      <aside 
        className={`fixed lg:static top-0 bottom-0 left-0 z-50 h-screen bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800 flex flex-col justify-between transition-all duration-300 ease-in-out shrink-0 ${
          isOpen 
            ? 'w-72 sm:w-80 translate-x-0 opacity-100 shadow-2xl lg:shadow-none' 
            : 'w-0 -translate-x-full lg:translate-x-0 lg:w-0 opacity-0 pointer-events-none border-r-0 overflow-hidden'
        }`}
      >
        <div className="w-72 sm:w-80 h-full flex flex-col justify-between overflow-hidden">
          
          {/* Top Section: Branding, Workspace, Search History */}
          <div className="flex flex-col flex-1 overflow-y-auto">
            
            {/* Logo & App Name Header */}
            <div className="p-4 sm:p-5 border-b border-slate-200 dark:border-slate-800 flex items-center gap-3">
              <div className="w-9 h-9 rounded-xl bg-blue-600 flex items-center justify-center text-white shadow-md shadow-blue-500/20 shrink-0">
                <Workflow className="w-5 h-5" />
              </div>
              <div>
                <h1 className="text-sm font-bold text-slate-900 dark:text-white tracking-tight leading-tight">
                  BPMN 2.0 Modeler
                </h1>
                <span className="inline-block text-[10px] font-semibold text-blue-700 dark:text-blue-300 bg-blue-50 dark:bg-blue-950/60 px-1.5 py-0.2 rounded border border-blue-200 dark:border-blue-900/50">
                  Enterprise Suite
                </span>
              </div>
            </div>

            {/* Navigation & History Section */}
            <div className="p-4 space-y-6 flex-1 flex flex-col">
              
              {/* Primary Workspace Action: New Process */}
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500 px-2 mb-2">
                  Workspace
                </div>
                <button
                  type="button"
                  onClick={() => {
                    if (onNewProcess) onNewProcess();
                    if (window.innerWidth < 1024 && onClose) onClose();
                  }}
                  className="w-full flex items-center justify-between px-3 py-2.5 rounded-lg bg-blue-50 dark:bg-blue-950/50 hover:bg-blue-100 dark:hover:bg-blue-900/60 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-900/50 text-xs font-semibold transition cursor-pointer group shadow-xs"
                  title="Start a fresh BPMN workflow search"
                >
                  <div className="flex items-center gap-2.5">
                    <Plus className="w-4 h-4 text-blue-600 dark:text-blue-400 group-hover:rotate-90 transition-transform duration-200" />
                    <span>New Process</span>
                  </div>
                  <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-blue-100 dark:bg-blue-900/80 text-blue-800 dark:text-blue-200 font-bold">
                    +
                  </span>
                </button>
              </div>

              {/* Search History (Replaces Old Templates) */}
              <div className="flex-1 flex flex-col min-h-0">
                <div className="flex items-center justify-between px-2 mb-2">
                  <div className="flex items-center gap-1.5">
                    <History className="w-3.5 h-3.5 text-slate-400 dark:text-slate-500" />
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
                      Search History
                    </span>
                  </div>
                  <span className="text-[10px] text-slate-400 dark:text-slate-500 font-mono">
                    {history.length} {history.length === 1 ? 'Search' : 'Searches'}
                  </span>
                </div>

                {/* History List */}
                <div className="space-y-1.5 overflow-y-auto max-h-[320px] pr-1">
                  {loadingHistory && history.length === 0 ? (
                    <div className="p-4 text-center text-xs text-slate-400 dark:text-slate-500 animate-pulse">
                      Loading your history...
                    </div>
                  ) : history.length === 0 ? (
                    <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-dashed border-slate-200 dark:border-slate-800 text-center space-y-2">
                      <Clock className="w-6 h-6 mx-auto text-slate-300 dark:text-slate-600" />
                      <div className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                        No search history yet
                      </div>
                      <p className="text-[11px] text-slate-500 dark:text-slate-400 leading-snug">
                        Your process searches and generated BPMN diagrams will appear here.
                      </p>
                    </div>
                  ) : (
                    history.map((item) => {
                      const isSelected = selectedHistoryId === item.id;
                      const displayTitle = item.title || item.query || 'BPMN Process';
                      const displaySubtitle = item.query || item.input_text || '';

                      return (
                        <div
                          key={item.id}
                          className={`group relative w-full rounded-lg text-xs font-medium transition flex items-center justify-between border cursor-pointer ${
                            isSelected
                              ? 'bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-800 shadow-xs'
                              : 'bg-white dark:bg-slate-900 hover:bg-slate-50 dark:hover:bg-slate-800/60 text-slate-700 dark:text-slate-300 border-transparent hover:border-slate-200 dark:hover:border-slate-800'
                          }`}
                        >
                          <button
                            type="button"
                            onClick={() => {
                              if (onSelectHistory) onSelectHistory(item);
                              if (window.innerWidth < 1024 && onClose) onClose();
                            }}
                            className="flex-1 text-left px-3 py-2 min-w-0 flex items-start gap-2.5"
                            title={displaySubtitle || displayTitle}
                          >
                            <FileText className={`w-3.5 h-3.5 mt-0.5 shrink-0 ${
                              isSelected ? 'text-blue-600 dark:text-blue-400' : 'text-slate-400 dark:text-slate-500 group-hover:text-slate-700 dark:group-hover:text-slate-300'
                            }`} />
                            <div className="min-w-0 flex-1">
                              <div className="font-semibold truncate text-slate-900 dark:text-slate-100 leading-tight">
                                {displayTitle}
                              </div>
                              <div className="text-[10px] text-slate-400 dark:text-slate-500 truncate mt-0.5">
                                {formatTimestamp(item.created_at || item.timestamp)}
                              </div>
                            </div>
                          </button>

                          {/* Delete Item from History */}
                          {onDeleteHistory && (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                onDeleteHistory(item.id);
                              }}
                              className="p-1.5 mr-1.5 rounded-md text-slate-400 hover:text-rose-600 dark:hover:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/40 opacity-0 group-hover:opacity-100 focus:opacity-100 transition shrink-0 cursor-pointer"
                              title="Delete from history"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          )}
                        </div>
                      );
                    })
                  )}
                </div>

                {/* Clear All History Button */}
                {history.length > 1 && onClearHistory && (
                  <div className="pt-2 flex justify-end">
                    <button
                      type="button"
                      onClick={onClearHistory}
                      className="text-[11px] font-medium text-slate-400 hover:text-rose-600 dark:hover:text-rose-400 transition cursor-pointer"
                    >
                      Clear all history
                    </button>
                  </div>
                )}
              </div>

              {/* System Status Indicators */}
              <div className="pt-2 border-t border-slate-100 dark:border-slate-800/80">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500 px-2 mb-2">
                  System Status
                </div>

                <div className="space-y-2 text-xs">
                  {/* Backend Connection */}
                  <div className="p-2.5 rounded-lg bg-white dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 flex items-center justify-between shadow-xs">
                    <div className="flex items-center gap-2">
                      <span className={`w-2 h-2 rounded-full shrink-0 ${healthStatus.online ? 'bg-emerald-500' : 'bg-rose-500'}`} />
                      <span className="text-slate-600 dark:text-slate-400 font-medium">Backend:</span>
                      <span className={`font-semibold ${healthStatus.online ? 'text-emerald-700 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}`}>
                        {healthStatus.online ? 'Connected' : 'Offline'}
                      </span>
                    </div>

                    <button
                      type="button"
                      onClick={checkHealth}
                      className="p-1 rounded text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 transition cursor-pointer"
                      title="Recheck backend health"
                    >
                      <RefreshCw className={`w-3 h-3 ${checking ? 'animate-spin text-blue-600' : ''}`} />
                    </button>
                  </div>

                  {/* AI Engine Status */}
                  <div className="p-2.5 rounded-lg bg-white dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 flex items-center justify-between shadow-xs">
                    <div className="flex items-center gap-2 truncate">
                      <Cpu className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400 shrink-0" />
                      <span className="text-slate-600 dark:text-slate-400 font-medium">Engine:</span>
                      <span className="font-mono text-[11px] text-slate-900 dark:text-white truncate">
                        {healthStatus.model || 'deepseek-chat'}
                      </span>
                    </div>

                    {healthStatus.hasKey ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500 shrink-0" title="API Key Configured" />
                    ) : (
                      <AlertCircle className="w-3.5 h-3.5 text-amber-500 shrink-0" title="API Key Missing" />
                    )}
                  </div>

                  {/* Compliance Badge */}
                  <div className="p-2.5 rounded-lg bg-white dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 flex items-center gap-2 text-slate-600 dark:text-slate-400 text-[11px] shadow-xs">
                    <ShieldCheck className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400 shrink-0" />
                    <span>OMG BPMN 2.0 Compliance</span>
                  </div>
                </div>
              </div>

            </div>

          </div>

          {/* Bottom Section: Theme Toggle & User Profile */}
          <div className="p-4 border-t border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 space-y-3 shrink-0">
            
            {/* Light / Dark Theme Switcher Button */}
            <button
              type="button"
              onClick={toggleTheme}
              className="w-full flex items-center justify-between px-3 py-2 rounded-lg bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700/80 border border-slate-300 dark:border-slate-700 text-slate-900 dark:text-white text-xs font-semibold transition shadow-xs cursor-pointer"
              title={isDark ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
            >
              <div className="flex items-center gap-2">
                {isDark ? (
                  <Sun className="w-4 h-4 text-amber-400" />
                ) : (
                  <Moon className="w-4 h-4 text-slate-700" />
                )}
                <span>Theme</span>
              </div>
              <span className="text-[11px] font-medium px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-700 text-slate-700 dark:text-slate-200 border border-slate-200 dark:border-slate-600">
                {isDark ? 'Dark Mode' : 'Light Mode'}
              </span>
            </button>

            {/* User Profile Card & Logout */}
            {user && (
              <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 flex items-center justify-between gap-2">
                
                <div className="flex items-center gap-2.5 min-w-0">
                  <div className="w-8 h-8 rounded-full bg-blue-600 text-white font-bold text-xs flex items-center justify-center shrink-0 shadow-xs">
                    {getInitials(user.name)}
                  </div>
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-slate-900 dark:text-white truncate" title={user.name}>
                      {user.name}
                    </div>
                    <div className="text-[10px] text-slate-500 dark:text-slate-400 truncate font-mono" title={user.email}>
                      {user.email}
                    </div>
                  </div>
                </div>

                {/* Logout Button */}
                <button
                  type="button"
                  onClick={logout}
                  className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 dark:hover:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/40 border border-transparent hover:border-rose-200 dark:hover:border-rose-800/60 transition shrink-0 cursor-pointer"
                  title="Log out of your account"
                >
                  <LogOut className="w-4 h-4" />
                </button>

              </div>
            )}

          </div>

        </div>
      </aside>
    </>
  );
}
