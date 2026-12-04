import React from 'react';
import { 
  X, 
  CheckSquare, 
  PlayCircle, 
  StopCircle, 
  GitFork, 
  ArrowRightLeft, 
  Layers,
  Info,
  FileCode2
} from 'lucide-react';

export default function ProcessDetailsModal({ isOpen, onClose, processTitle, stats = {}, xml = '' }) {
  if (!isOpen) return null;

  const {
    tasks = 0,
    startEvents = 0,
    endEvents = 0,
    gateways = 0,
    sequenceFlows = 0,
    lanes = 0
  } = stats;

  const totalElements = tasks + startEvents + endEvents + gateways + sequenceFlows + lanes;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-xs animate-in fade-in duration-150">
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl max-w-lg w-full shadow-2xl overflow-hidden">
        
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-100 dark:border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-teal-50 dark:bg-teal-950/60 border border-teal-200 dark:border-teal-900/50 flex items-center justify-center text-teal-700 dark:text-teal-300">
              <Info className="w-4 h-4" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-900 dark:text-white">
                Process Details
              </h3>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                {processTitle || 'Untitled Process'}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition cursor-pointer"
            aria-label="Close"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Content */}
        <div className="p-6 space-y-5">
          
          {/* Summary Stat Cards Grid */}
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            
            {/* Tasks */}
            <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-700/60 flex items-center gap-3">
              <div className="w-9 h-9 rounded-lg bg-blue-50 dark:bg-blue-950/50 text-blue-600 dark:text-blue-400 border border-blue-200 dark:border-blue-900/50 flex items-center justify-center shrink-0">
                <CheckSquare className="w-4 h-4" />
              </div>
              <div>
                <div className="text-lg font-bold text-slate-900 dark:text-white">{tasks}</div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400 font-medium">Tasks</div>
              </div>
            </div>

            {/* Start Events */}
            <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-700/60 flex items-center gap-3">
              <div className="w-9 h-9 rounded-lg bg-emerald-50 dark:bg-emerald-950/50 text-emerald-600 dark:text-emerald-400 border border-emerald-200 dark:border-emerald-900/50 flex items-center justify-center shrink-0">
                <PlayCircle className="w-4 h-4" />
              </div>
              <div>
                <div className="text-lg font-bold text-slate-900 dark:text-white">{startEvents}</div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400 font-medium">Start Events</div>
              </div>
            </div>

            {/* End Events */}
            <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-700/60 flex items-center gap-3">
              <div className="w-9 h-9 rounded-lg bg-rose-50 dark:bg-rose-950/50 text-rose-600 dark:text-rose-400 border border-rose-200 dark:border-rose-900/50 flex items-center justify-center shrink-0">
                <StopCircle className="w-4 h-4" />
              </div>
              <div>
                <div className="text-lg font-bold text-slate-900 dark:text-white">{endEvents}</div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400 font-medium">End Events</div>
              </div>
            </div>

            {/* Gateways */}
            <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-700/60 flex items-center gap-3">
              <div className="w-9 h-9 rounded-lg bg-amber-50 dark:bg-amber-950/50 text-amber-600 dark:text-amber-400 border border-amber-200 dark:border-amber-900/50 flex items-center justify-center shrink-0">
                <GitFork className="w-4 h-4" />
              </div>
              <div>
                <div className="text-lg font-bold text-slate-900 dark:text-white">{gateways}</div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400 font-medium">Gateways</div>
              </div>
            </div>

            {/* Sequence Flows */}
            <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-700/60 flex items-center gap-3">
              <div className="w-9 h-9 rounded-lg bg-purple-50 dark:bg-purple-950/50 text-purple-600 dark:text-purple-400 border border-purple-200 dark:border-purple-900/50 flex items-center justify-center shrink-0">
                <ArrowRightLeft className="w-4 h-4" />
              </div>
              <div>
                <div className="text-lg font-bold text-slate-900 dark:text-white">{sequenceFlows}</div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400 font-medium">Sequence Flows</div>
              </div>
            </div>

            {/* Lanes / Actors */}
            <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-700/60 flex items-center gap-3">
              <div className="w-9 h-9 rounded-lg bg-teal-50 dark:bg-teal-950/50 text-teal-600 dark:text-teal-400 border border-teal-200 dark:border-teal-900/50 flex items-center justify-center shrink-0">
                <Layers className="w-4 h-4" />
              </div>
              <div>
                <div className="text-lg font-bold text-slate-900 dark:text-white">{lanes}</div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400 font-medium">Lanes / Actors</div>
              </div>
            </div>

          </div>

          {/* Model Specification Info */}
          <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-200 dark:border-slate-800 flex items-center justify-between text-xs text-slate-600 dark:text-slate-400">
            <div className="flex items-center gap-2">
              <FileCode2 className="w-4 h-4 text-teal-600 dark:text-teal-400" />
              <span className="font-semibold text-slate-800 dark:text-slate-200">Specification:</span>
              <span>OMG BPMN 2.0 Standard</span>
            </div>
            <span className="font-mono text-[11px]">
              Total Elements: <b>{totalElements}</b>
            </span>
          </div>

        </div>

        {/* Footer */}
        <div className="px-6 py-3.5 bg-slate-50 dark:bg-slate-800/80 border-t border-slate-100 dark:border-slate-800 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white dark:bg-slate-100 dark:hover:bg-white dark:text-slate-900 text-xs font-semibold transition shadow-xs cursor-pointer"
          >
            Close
          </button>
        </div>

      </div>
    </div>
  );
}
