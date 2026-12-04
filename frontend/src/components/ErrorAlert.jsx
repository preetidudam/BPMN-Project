import React from 'react';
import { AlertTriangle, XCircle, Key, RefreshCw } from 'lucide-react';

export default function ErrorAlert({ error, onDismiss, onRetry }) {
  if (!error) return null;

  const isKeyError = error.toLowerCase().includes('deepseek_api_key') || error.toLowerCase().includes('api key');

  return (
    <div className="rounded-xl bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-900/50 p-4 text-red-900 dark:text-red-200 shadow-xs">
      <div className="flex items-start gap-3">
        <div className="p-1.5 rounded-md bg-red-100 dark:bg-red-900/60 text-red-600 dark:text-red-300 shrink-0">
          <AlertTriangle className="w-5 h-5" />
        </div>
        
        <div className="flex-1 min-w-0">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-red-900 dark:text-red-200">Process Extraction Issue</h3>
            {onDismiss && (
              <button 
                onClick={onDismiss}
                className="text-red-400 hover:text-red-700 dark:hover:text-red-200 p-1 rounded transition"
                title="Dismiss"
              >
                <XCircle className="w-4 h-4" />
              </button>
            )}
          </div>

          <p className="text-sm text-red-800 dark:text-red-300 mt-1 break-words">
            {error}
          </p>

          {isKeyError && (
            <div className="mt-3 p-3 rounded-lg bg-white dark:bg-slate-900 border border-red-200 dark:border-red-900/50 text-xs text-slate-700 dark:text-slate-300 space-y-1.5">
              <div className="flex items-center gap-1.5 font-medium text-amber-700 dark:text-amber-400">
                <Key className="w-3.5 h-3.5" /> API Key Configuration Required:
              </div>
              <p>
                1. Open <code className="bg-slate-100 dark:bg-slate-800 px-1 py-0.5 rounded text-slate-800 dark:text-slate-200 font-mono">backend/.env</code>
              </p>
              <p>
                2. Set key: <code className="bg-slate-100 dark:bg-slate-800 px-1 py-0.5 rounded text-emerald-800 dark:text-emerald-400 font-mono">DEEPSEEK_API_KEY=your_actual_key</code>
              </p>
              <p>
                3. Restart the FastAPI server.
              </p>
            </div>
          )}

          {onRetry && (
            <div className="mt-3 flex items-center gap-2">
              <button
                onClick={onRetry}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-red-600 hover:bg-red-700 text-white text-xs font-medium transition shadow-xs"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span>Retry Request</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
