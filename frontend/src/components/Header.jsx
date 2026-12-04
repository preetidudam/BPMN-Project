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
  User as UserIcon 
} from 'lucide-react';

export default function Header() {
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
    <header className="border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 sticky top-0 z-40 transition-colors duration-200 shadow-xs">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-14 flex items-center justify-between gap-4">
        
        {/* App Logo & Title */}
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center text-white shadow-xs">
            <Workflow className="w-4 h-4" />
          </div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-sm sm:text-base font-semibold text-slate-900 dark:text-white tracking-tight">
              BPMN 2.0 Process Modeler
            </h1>
            <span className="hidden sm:inline-block text-[11px] font-medium text-slate-600 dark:text-slate-400 bg-white dark:bg-slate-800 px-2 py-0.5 rounded border border-slate-200 dark:border-slate-700">
              Enterprise Suite
            </span>
          </div>
        </div>

        {/* Status Indicators, Theme Toggle & User Actions */}
        <div className="flex items-center gap-2.5 text-xs">
          
          {/* Backend Status */}
          <button 
            type="button"
            onClick={checkHealth}
            className="flex items-center gap-2 px-2.5 py-1 rounded-md bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700/70 border border-slate-200 dark:border-slate-700 transition text-slate-700 dark:text-slate-200"
            title="Click to recheck backend connection"
          >
            <div className="flex items-center gap-1.5">
              <span className={`w-2 h-2 rounded-full ${healthStatus.online ? 'bg-emerald-500' : 'bg-rose-500'}`} />
              <span className="text-slate-500 dark:text-slate-400 font-normal">Backend:</span>
              <span className={healthStatus.online ? 'text-slate-800 dark:text-slate-200 font-medium' : 'text-rose-600 dark:text-rose-400 font-medium'}>
                {healthStatus.online ? 'Connected' : 'Offline'}
              </span>
            </div>
            <RefreshCw className={`w-3 h-3 text-slate-400 dark:text-slate-500 ${checking ? 'animate-spin' : ''}`} />
          </button>

          {/* DeepSeek AI Status */}
          <div className="hidden md:flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200">
            <Cpu className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
            <span className="text-slate-500 dark:text-slate-400 font-normal">Engine:</span>
            <span className="text-slate-800 dark:text-slate-200 font-mono font-medium text-[11px]">
              {healthStatus.model || 'deepseek-chat'}
            </span>
            {healthStatus.hasKey ? (
              <span className="text-emerald-600 dark:text-emerald-400 flex items-center ml-0.5" title="API Key Configured">
                <CheckCircle2 className="w-3.5 h-3.5" />
              </span>
            ) : (
              <span className="text-amber-600 dark:text-amber-400 flex items-center ml-0.5" title="API Key Missing in backend/.env">
                <AlertCircle className="w-3.5 h-3.5" />
              </span>
            )}
          </div>

          <div className="h-5 w-px bg-slate-200 dark:bg-slate-800 mx-0.5 hidden sm:block" />

          {/* Light / Dark Theme Toggle */}
          <button
            type="button"
            onClick={toggleTheme}
            className="px-2.5 py-1.5 rounded-md bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 border border-slate-300 dark:border-slate-700 text-slate-900 dark:text-white transition flex items-center gap-1.5 shadow-xs cursor-pointer"
            title={isDark ? 'Switch to Light Mode (Pure White Background & Black Text)' : 'Switch to Dark Mode'}
            aria-label="Toggle Theme"
          >
            {isDark ? (
              <>
                <Sun className="w-4 h-4 text-amber-400" />
                <span className="text-slate-100 font-medium">Light Mode</span>
              </>
            ) : (
              <>
                <Moon className="w-4 h-4 text-slate-700" />
                <span className="text-slate-900 font-medium">Dark Mode</span>
              </>
            )}
          </button>

          {/* User Profile & Logout */}
          {user && (
            <div className="flex items-center gap-2">
              <div 
                className="hidden lg:flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-blue-50 dark:bg-blue-950/40 border border-blue-200 dark:border-blue-900/50 text-blue-900 dark:text-blue-200"
                title={`Signed in as ${user.name} (${user.email})`}
              >
                <div className="w-4 h-4 rounded-full bg-blue-600 text-white font-semibold text-[10px] flex items-center justify-center">
                  {getInitials(user.name)}
                </div>
                <span className="font-medium max-w-[120px] truncate">{user.name}</span>
              </div>

              <button
                type="button"
                onClick={logout}
                className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-white dark:bg-slate-800 hover:bg-rose-50 dark:hover:bg-rose-950/40 border border-slate-200 dark:border-slate-700 hover:border-rose-300 dark:hover:border-rose-800 text-slate-700 dark:text-slate-300 hover:text-rose-600 dark:hover:text-rose-400 transition shadow-xs"
                title="Sign out of your account"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span className="hidden sm:inline font-medium">Log out</span>
              </button>
            </div>
          )}

        </div>

      </div>
    </header>
  );
}
