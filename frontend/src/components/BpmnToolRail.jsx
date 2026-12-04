import React, { useState, useRef, useEffect } from 'react';
import { 
  Plus, 
  Circle, 
  Square, 
  MoreHorizontal, 
  MoveRight,
  Split,
  Hand,
  Lasso,
  Move,
  FileText,
  Database,
  Box
} from 'lucide-react';

export default function BpmnToolRail({ onTriggerTool }) {
  const [moreMenuOpen, setMoreMenuOpen] = useState(false);
  const moreMenuRef = useRef(null);

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (moreMenuRef.current && !moreMenuRef.current.contains(e.target)) {
        setMoreMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleToolClick = (toolType, e) => {
    if (onTriggerTool) {
      onTriggerTool(toolType, e);
    }
  };

  return (
    <aside 
      className="w-18 shrink-0 bg-white dark:bg-[#0b0f19] border-r border-slate-200/80 dark:border-slate-800 flex flex-col items-center py-3.5 space-y-2 select-none z-20 transition-colors"
      aria-label="BPMN Modeling Tools"
    >
      
      {/* 1. Add / Create Primary Button */}
      <button
        type="button"
        onClick={(e) => handleToolClick('createMenu', e)}
        title="Create BPMN Element"
        className="w-10 h-10 rounded-xl bg-[#007074] hover:bg-[#005a5d] active:scale-95 text-white flex items-center justify-center shadow-sm shadow-teal-700/20 transition cursor-pointer mb-1"
      >
        <Plus className="w-5 h-5 stroke-[2.5]" />
      </button>

      {/* 2. Start Event */}
      <button
        type="button"
        onClick={(e) => handleToolClick('bpmn:StartEvent', e)}
        title="Start Event"
        className="w-16 py-1.5 px-1 rounded-xl flex flex-col items-center gap-1 text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800/80 transition cursor-pointer group"
      >
        <div className="w-7 h-7 flex items-center justify-center">
          <svg className="w-6 h-6 stroke-current text-slate-700 dark:text-slate-300 group-hover:text-slate-900 dark:group-hover:text-white" viewBox="0 0 24 24" fill="none" strokeWidth="1.75">
            <circle cx="12" cy="12" r="9" stroke="currentColor" fill="none" />
          </svg>
        </div>
        <span className="text-[10px] font-medium leading-tight text-center">Start<br />Event</span>
      </button>

      {/* 3. End Event */}
      <button
        type="button"
        onClick={(e) => handleToolClick('bpmn:EndEvent', e)}
        title="End Event"
        className="w-16 py-1.5 px-1 rounded-xl flex flex-col items-center gap-1 text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800/80 transition cursor-pointer group"
      >
        <div className="w-7 h-7 flex items-center justify-center">
          <svg className="w-6 h-6 stroke-current text-slate-700 dark:text-slate-300 group-hover:text-slate-900 dark:group-hover:text-white" viewBox="0 0 24 24" fill="none">
            <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="3" fill="none" />
          </svg>
        </div>
        <span className="text-[10px] font-medium leading-tight text-center">End<br />Event</span>
      </button>

      {/* 4. Task */}
      <button
        type="button"
        onClick={(e) => handleToolClick('bpmn:Task', e)}
        title="Activity / Task"
        className="w-16 py-1.5 px-1 rounded-xl flex flex-col items-center gap-1 text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800/80 transition cursor-pointer group"
      >
        <div className="w-7 h-7 flex items-center justify-center">
          <svg className="w-6 h-6 stroke-current text-slate-700 dark:text-slate-300 group-hover:text-slate-900 dark:group-hover:text-white" viewBox="0 0 24 24" fill="none" strokeWidth="1.75">
            <rect x="3" y="5" width="18" height="14" rx="3" stroke="currentColor" fill="none" />
          </svg>
        </div>
        <span className="text-[10px] font-medium leading-tight text-center">Task</span>
      </button>

      {/* 5. Gateway */}
      <button
        type="button"
        onClick={(e) => handleToolClick('bpmn:ExclusiveGateway', e)}
        title="Exclusive Gateway"
        className="w-16 py-1.5 px-1 rounded-xl flex flex-col items-center gap-1 text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800/80 transition cursor-pointer group"
      >
        <div className="w-7 h-7 flex items-center justify-center">
          <svg className="w-6 h-6 stroke-current text-slate-700 dark:text-slate-300 group-hover:text-slate-900 dark:group-hover:text-white" viewBox="0 0 24 24" fill="none" strokeWidth="1.75">
            <rect x="12" y="2" width="14" height="14" rx="1" transform="rotate(45 12 2)" stroke="currentColor" fill="none" />
          </svg>
        </div>
        <span className="text-[10px] font-medium leading-tight text-center">Gateway</span>
      </button>

      {/* 6. Sequence Flow */}
      <button
        type="button"
        onClick={(e) => handleToolClick('sequenceFlow', e)}
        title="Connect Sequence Flow"
        className="w-16 py-1.5 px-1 rounded-xl flex flex-col items-center gap-1 text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800/80 transition cursor-pointer group"
      >
        <div className="w-7 h-7 flex items-center justify-center">
          <svg className="w-6 h-6 stroke-current text-slate-700 dark:text-slate-300 group-hover:text-slate-900 dark:group-hover:text-white" viewBox="0 0 24 24" fill="none" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
            <line x1="5" y1="19" x2="19" y2="5" />
            <polyline points="10 5 19 5 19 14" />
          </svg>
        </div>
        <span className="text-[10px] font-medium leading-tight text-center">Sequence<br />Flow</span>
      </button>

      {/* 7. Lane / Participant */}
      <button
        type="button"
        onClick={(e) => handleToolClick('bpmn:Participant', e)}
        title="Participant / Pool Lane"
        className="w-16 py-1.5 px-1 rounded-xl flex flex-col items-center gap-1 text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800/80 transition cursor-pointer group"
      >
        <div className="w-7 h-7 flex items-center justify-center">
          <svg className="w-6 h-6 stroke-current text-slate-700 dark:text-slate-300 group-hover:text-slate-900 dark:group-hover:text-white" viewBox="0 0 24 24" fill="none" strokeWidth="1.75">
            <rect x="3" y="4" width="18" height="16" rx="2" stroke="currentColor" fill="none" />
            <line x1="8" y1="4" x2="8" y2="20" stroke="currentColor" />
          </svg>
        </div>
        <span className="text-[10px] font-medium leading-tight text-center">Lane</span>
      </button>

      {/* 8. More Options Menu */}
      <div className="relative" ref={moreMenuRef}>
        <button
          type="button"
          onClick={() => setMoreMenuOpen(prev => !prev)}
          title="More Tools"
          className="w-16 py-1.5 px-1 rounded-xl flex flex-col items-center gap-1 text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800/80 transition cursor-pointer group"
        >
          <div className="w-7 h-7 flex items-center justify-center">
            <MoreHorizontal className="w-6 h-6 text-slate-700 dark:text-slate-300 group-hover:text-slate-900 dark:group-hover:text-white" />
          </div>
          <span className="text-[10px] font-medium leading-tight text-center">More</span>
        </button>

        {moreMenuOpen && (
          <div className="absolute left-full bottom-0 ml-2 w-52 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl shadow-2xl py-1.5 z-50 text-xs">
            <div className="px-3 py-1.5 text-[11px] font-semibold text-slate-400 dark:text-slate-500 uppercase tracking-wider border-b border-slate-100 dark:border-slate-800">
              Additional BPMN Elements
            </div>

            <button
              type="button"
              onClick={(e) => {
                setMoreMenuOpen(false);
                handleToolClick('bpmn:SubProcess', e);
              }}
              className="w-full px-3 py-2 text-left text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center gap-2.5 transition cursor-pointer"
            >
              <Box className="w-4 h-4 text-blue-500" />
              <span>Expanded SubProcess</span>
            </button>

            <button
              type="button"
              onClick={(e) => {
                setMoreMenuOpen(false);
                handleToolClick('bpmn:DataObjectReference', e);
              }}
              className="w-full px-3 py-2 text-left text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center gap-2.5 transition cursor-pointer"
            >
              <Database className="w-4 h-4 text-emerald-500" />
              <span>Data Object</span>
            </button>

            <button
              type="button"
              onClick={(e) => {
                setMoreMenuOpen(false);
                handleToolClick('bpmn:TextAnnotation', e);
              }}
              className="w-full px-3 py-2 text-left text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center gap-2.5 transition cursor-pointer"
            >
              <FileText className="w-4 h-4 text-amber-500" />
              <span>Text Annotation</span>
            </button>

            <div className="my-1 border-t border-slate-100 dark:border-slate-800" />

            <div className="px-3 py-1.5 text-[11px] font-semibold text-slate-400 dark:text-slate-500 uppercase tracking-wider">
              Canvas Tools
            </div>

            <button
              type="button"
              onClick={(e) => {
                setMoreMenuOpen(false);
                handleToolClick('handTool', e);
              }}
              className="w-full px-3 py-2 text-left text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center gap-2.5 transition cursor-pointer"
            >
              <Hand className="w-4 h-4 text-slate-500" />
              <span>Hand (Pan) Tool</span>
            </button>

            <button
              type="button"
              onClick={(e) => {
                setMoreMenuOpen(false);
                handleToolClick('lassoTool', e);
              }}
              className="w-full px-3 py-2 text-left text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center gap-2.5 transition cursor-pointer"
            >
              <Lasso className="w-4 h-4 text-slate-500" />
              <span>Lasso Select Tool</span>
            </button>

            <button
              type="button"
              onClick={(e) => {
                setMoreMenuOpen(false);
                handleToolClick('spaceTool', e);
              }}
              className="w-full px-3 py-2 text-left text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center gap-2.5 transition cursor-pointer"
            >
              <Move className="w-4 h-4 text-slate-500" />
              <span>Space Tool</span>
            </button>
          </div>
        )}
      </div>

    </aside>
  );
}
