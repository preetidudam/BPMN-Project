import React from 'react';
import { ArrowRight, Play, StopCircle, CheckSquare, GitFork, Layers, Tag } from 'lucide-react';

export default function FlowVisualizer({ data }) {
  const { tasks = [], events = [], gateways = [], sequence_flows = [] } = data;

  // Build lookup dictionary
  const elementsMap = {};
  tasks.forEach(t => { elementsMap[t.id] = { ...t, category: 'task' }; });
  events.forEach(e => { elementsMap[e.id] = { ...e, category: 'event' }; });
  gateways.forEach(g => { elementsMap[g.id] = { ...g, category: 'gateway' }; });

  const getElementBadge = (id) => {
    const el = elementsMap[id];
    if (!el) {
      return (
        <div className="px-2.5 py-1.5 rounded bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-xs font-mono text-slate-700 dark:text-slate-300 shadow-xs">
          {id}
        </div>
      );
    }

    if (el.category === 'event') {
      const isStart = el.type === 'start';
      return (
        <div className={`px-2.5 py-1.5 rounded-md border text-xs flex items-center gap-2 ${
          isStart 
            ? 'bg-emerald-50 dark:bg-emerald-950/50 border-emerald-200 dark:border-emerald-800/60 text-emerald-900 dark:text-emerald-200' 
            : 'bg-rose-50 dark:bg-rose-950/50 border-rose-200 dark:border-rose-800/60 text-rose-900 dark:text-rose-200'
        }`}>
          {isStart ? <Play className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400 fill-current" /> : <StopCircle className="w-3.5 h-3.5 text-rose-600 dark:text-rose-400" />}
          <div>
            <div className="font-semibold text-slate-900 dark:text-white">{el.name}</div>
            <div className="text-[10px] text-slate-500 dark:text-slate-400 font-mono">{el.id} ({el.type})</div>
          </div>
        </div>
      );
    }

    if (el.category === 'task') {
      return (
        <div className="px-2.5 py-1.5 rounded-md bg-blue-50 dark:bg-blue-950/50 border border-blue-200 dark:border-blue-800/60 text-slate-900 dark:text-white text-xs flex items-center gap-2">
          <CheckSquare className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400 shrink-0" />
          <div>
            <div className="font-semibold text-slate-900 dark:text-white">{el.name}</div>
            <div className="text-[10px] text-slate-500 dark:text-slate-400 font-mono">[{el.actor}] &bull; {el.id}</div>
          </div>
        </div>
      );
    }

    if (el.category === 'gateway') {
      const isExclusive = el.type === 'exclusive';
      return (
        <div className={`px-2.5 py-1.5 rounded-md border text-xs flex items-center gap-2 ${
          isExclusive 
            ? 'bg-amber-50 dark:bg-amber-950/50 border-amber-200 dark:border-amber-800/60 text-amber-900 dark:text-amber-200' 
            : 'bg-purple-50 dark:bg-purple-950/50 border-purple-200 dark:border-purple-800/60 text-purple-900 dark:text-purple-200'
        }`}>
          {isExclusive ? <GitFork className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" /> : <Layers className="w-3.5 h-3.5 text-purple-600 dark:text-purple-400" />}
          <div>
            <div className="font-semibold text-slate-900 dark:text-white">{el.condition || el.type}</div>
            <div className="text-[10px] text-slate-500 dark:text-slate-400 font-mono">{el.id} ({el.type})</div>
          </div>
        </div>
      );
    }

    return null;
  };

  if (!sequence_flows || sequence_flows.length === 0) {
    return (
      <div className="p-8 text-center text-slate-500 dark:text-slate-400 text-sm bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800">
        No sequence flows detected in this model.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="text-xs text-slate-500 dark:text-slate-400 mb-1">
        Sequential execution transitions between process nodes:
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {sequence_flows.map((flow, index) => (
          <div 
            key={index}
            className="enterprise-card p-3.5 flex flex-col gap-2 relative bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800"
          >
            <div className="flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400">
              <span className="font-mono">Transition #{index + 1}</span>
              {flow.label && (
                <span className="inline-flex items-center gap-1 text-blue-700 dark:text-blue-300 bg-blue-50 dark:bg-blue-950/50 border border-blue-200 dark:border-blue-800/60 px-2 py-0.5 rounded text-[10px] font-medium">
                  <Tag className="w-2.5 h-2.5" /> Condition: {flow.label}
                </span>
              )}
            </div>

            <div className="flex items-center gap-2">
              <div className="flex-1">
                {getElementBadge(flow.from)}
              </div>

              <div className="text-slate-400 dark:text-slate-500 shrink-0 px-1">
                <ArrowRight className="w-4 h-4" />
              </div>

              <div className="flex-1">
                {getElementBadge(flow.to)}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
