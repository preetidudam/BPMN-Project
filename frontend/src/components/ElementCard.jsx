import React from 'react';
import { 
  PlayCircle, 
  StopCircle, 
  CheckSquare, 
  GitFork, 
  Layers, 
  ArrowRight, 
  User, 
  Tag, 
  Activity
} from 'lucide-react';

export function TaskCard({ task }) {
  return (
    <div className="enterprise-card enterprise-card-hover p-4 border-l-4 border-l-blue-600 space-y-3 bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <CheckSquare className="w-4 h-4 text-blue-600 dark:text-blue-400" />
          <span className="text-[11px] font-mono font-medium text-slate-700 dark:text-slate-300 bg-white dark:bg-slate-800 px-1.5 py-0.5 rounded border border-slate-200 dark:border-slate-700 shadow-xs">
            {task.id}
          </span>
        </div>
        <span className="text-[11px] font-medium text-blue-700 dark:text-blue-300 bg-blue-50 dark:bg-blue-950/50 px-2 py-0.5 rounded border border-blue-200 dark:border-blue-800/60">
          Task
        </span>
      </div>

      <h4 className="text-sm font-semibold text-slate-900 dark:text-white leading-snug">
        {task.name}
      </h4>

      <div className="flex items-center gap-1.5 text-xs text-slate-600 dark:text-slate-300 bg-white dark:bg-slate-800/80 px-2.5 py-1.5 rounded-md border border-slate-200 dark:border-slate-700 shadow-xs">
        <User className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400 shrink-0" />
        <span className="text-slate-500 dark:text-slate-400">Actor:</span>
        <span className="font-medium text-slate-800 dark:text-slate-200 truncate">{task.actor || 'Unassigned'}</span>
      </div>
    </div>
  );
}

export function EventCard({ event }) {
  const isStart = event.type === 'start';

  return (
    <div className={`enterprise-card enterprise-card-hover p-4 border-l-4 space-y-3 bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800 ${
      isStart ? 'border-l-emerald-600' : 'border-l-rose-600'
    }`}>
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          {isStart ? (
            <PlayCircle className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
          ) : (
            <StopCircle className="w-4 h-4 text-rose-600 dark:text-rose-400" />
          )}
          <span className="text-[11px] font-mono font-medium text-slate-700 dark:text-slate-300 bg-white dark:bg-slate-800 px-1.5 py-0.5 rounded border border-slate-200 dark:border-slate-700 shadow-xs">
            {event.id}
          </span>
        </div>
        <span className={`text-[11px] font-medium px-2 py-0.5 rounded border ${
          isStart 
            ? 'text-emerald-700 dark:text-emerald-300 bg-emerald-50 dark:bg-emerald-950/50 border-emerald-200 dark:border-emerald-800/60' 
            : 'text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-950/50 border-rose-200 dark:border-rose-800/60'
        }`}>
          {isStart ? 'Start Event' : 'End Event'}
        </span>
      </div>

      <h4 className="text-sm font-semibold text-slate-900 dark:text-white leading-snug">
        {event.name}
      </h4>

      <div className="text-xs text-slate-500 dark:text-slate-400 flex items-center gap-1.5">
        <Activity className="w-3.5 h-3.5 text-slate-400 dark:text-slate-500" />
        <span>{isStart ? 'Triggers process instance' : 'Terminates branch execution'}</span>
      </div>
    </div>
  );
}

export function GatewayCard({ gateway }) {
  const isExclusive = gateway.type === 'exclusive';

  return (
    <div className={`enterprise-card enterprise-card-hover p-4 border-l-4 space-y-3 bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800 ${
      isExclusive ? 'border-l-amber-500' : 'border-l-purple-600'
    }`}>
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          {isExclusive ? (
            <GitFork className="w-4 h-4 text-amber-600 dark:text-amber-400" />
          ) : (
            <Layers className="w-4 h-4 text-purple-600 dark:text-purple-400" />
          )}
          <span className="text-[11px] font-mono font-medium text-slate-700 dark:text-slate-300 bg-white dark:bg-slate-800 px-1.5 py-0.5 rounded border border-slate-200 dark:border-slate-700 shadow-xs">
            {gateway.id}
          </span>
        </div>
        <span className={`text-[11px] font-medium px-2 py-0.5 rounded border ${
          isExclusive 
            ? 'text-amber-800 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/50 border-amber-200 dark:border-amber-800/60' 
            : 'text-purple-800 dark:text-purple-300 bg-purple-50 dark:bg-purple-950/50 border-purple-200 dark:border-purple-800/60'
        }`}>
          {isExclusive ? 'Exclusive (XOR)' : 'Parallel (AND)'}
        </span>
      </div>

      <div>
        <span className="text-[11px] text-slate-500 dark:text-slate-400 font-medium block mb-0.5">
          Branch Condition
        </span>
        <h4 className="text-sm font-semibold text-slate-900 dark:text-white leading-snug">
          {gateway.condition || (isExclusive ? 'Conditional Evaluation' : 'Parallel Synchronization')}
        </h4>
      </div>
    </div>
  );
}

export function FlowCard({ flow, index, elementsMap = {} }) {
  const fromName = elementsMap[flow.from]?.name || elementsMap[flow.from]?.condition || flow.from;
  const toName = elementsMap[flow.to]?.name || elementsMap[flow.to]?.condition || flow.to;

  return (
    <div className="enterprise-card enterprise-card-hover p-3.5 border-l-4 border-l-slate-400 dark:border-l-slate-600 space-y-2.5 bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-mono font-medium text-slate-600 dark:text-slate-300 bg-white dark:bg-slate-800 px-1.5 py-0.5 rounded border border-slate-200 dark:border-slate-700 shadow-xs">
          Flow #{index + 1}
        </span>
        {flow.label && (
          <span className="text-[11px] font-medium text-blue-700 dark:text-blue-300 bg-blue-50 dark:bg-blue-950/50 border border-blue-200 dark:border-blue-800/60 px-2 py-0.5 rounded flex items-center gap-1">
            <Tag className="w-3 h-3" /> {flow.label}
          </span>
        )}
      </div>

      <div className="flex items-center justify-between gap-2 text-xs bg-white dark:bg-slate-800/80 p-2 rounded-md border border-slate-200 dark:border-slate-700 shadow-xs">
        <div className="flex-1 min-w-0">
          <div className="font-mono text-[10px] text-slate-500 dark:text-slate-400 truncate">{flow.from}</div>
          <div className="font-medium text-slate-900 dark:text-white truncate" title={fromName}>{fromName}</div>
        </div>

        <div className="text-slate-400 dark:text-slate-500 shrink-0 px-1">
          <ArrowRight className="w-3.5 h-3.5" />
        </div>

        <div className="flex-1 min-w-0 text-right">
          <div className="font-mono text-[10px] text-slate-500 dark:text-slate-400 truncate">{flow.to}</div>
          <div className="font-medium text-slate-900 dark:text-white truncate" title={toName}>{toName}</div>
        </div>
      </div>
    </div>
  );
}
