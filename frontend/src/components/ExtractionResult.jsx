import React, { useState } from 'react';
import { 
  CheckSquare, 
  PlayCircle, 
  GitFork, 
  ArrowRightLeft, 
  Code2, 
  Grid3X3, 
  Workflow, 
  LayoutDashboard,
  Layers
} from 'lucide-react';
import { TaskCard, EventCard, GatewayCard, FlowCard } from './ElementCard';
import JsonViewer from './JsonViewer';
import FlowVisualizer from './FlowVisualizer';
import DiagramView from './DiagramView';

export default function ExtractionResult({ result }) {
  const [activeTab, setActiveTab] = useState('pipeline');
  const [diagramSubView, setDiagramSubView] = useState('modeler'); // 'modeler' or 'transitions'

  if (!result) return null;

  const { tasks = [], events = [], gateways = [], sequence_flows = [] } = result;

  // Build lookup dictionary for flow mapping
  const elementsMap = {};
  tasks.forEach(t => { elementsMap[t.id] = t; });
  events.forEach(e => { elementsMap[e.id] = e; });
  gateways.forEach(g => { elementsMap[g.id] = g; });

  const totalElements = tasks.length + events.length + gateways.length + sequence_flows.length;

  return (
    <div className="space-y-5">
      
      {/* Top Stat Summary Banner */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        
        {/* Events Stat */}
        <div className="enterprise-card p-3.5 flex items-center gap-3 bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800">
          <div className="p-2 rounded-lg bg-emerald-50 dark:bg-emerald-950/50 text-emerald-600 dark:text-emerald-400 border border-emerald-200 dark:border-emerald-800/60">
            <PlayCircle className="w-5 h-5" />
          </div>
          <div>
            <div className="text-xl font-bold text-slate-900 dark:text-white">{events.length}</div>
            <div className="text-xs text-slate-500 dark:text-slate-400 font-medium">Events</div>
          </div>
        </div>

        {/* Tasks Stat */}
        <div className="enterprise-card p-3.5 flex items-center gap-3 bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800">
          <div className="p-2 rounded-lg bg-blue-50 dark:bg-blue-950/50 text-blue-600 dark:text-blue-400 border border-blue-200 dark:border-blue-800/60">
            <CheckSquare className="w-5 h-5" />
          </div>
          <div>
            <div className="text-xl font-bold text-slate-900 dark:text-white">{tasks.length}</div>
            <div className="text-xs text-slate-500 dark:text-slate-400 font-medium">Tasks</div>
          </div>
        </div>

        {/* Gateways Stat */}
        <div className="enterprise-card p-3.5 flex items-center gap-3 bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800">
          <div className="p-2 rounded-lg bg-amber-50 dark:bg-amber-950/50 text-amber-600 dark:text-amber-400 border border-amber-200 dark:border-amber-800/60">
            <GitFork className="w-5 h-5" />
          </div>
          <div>
            <div className="text-xl font-bold text-slate-900 dark:text-white">{gateways.length}</div>
            <div className="text-xs text-slate-500 dark:text-slate-400 font-medium">Gateways</div>
          </div>
        </div>

        {/* Sequence Flows Stat */}
        <div className="enterprise-card p-3.5 flex items-center gap-3 bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800">
          <div className="p-2 rounded-lg bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700">
            <ArrowRightLeft className="w-5 h-5" />
          </div>
          <div>
            <div className="text-xl font-bold text-slate-900 dark:text-white">{sequence_flows.length}</div>
            <div className="text-xs text-slate-500 dark:text-slate-400 font-medium">Sequence Flows</div>
          </div>
        </div>

      </div>

      {/* Navigation / Filter Tabs */}
      <div className="flex items-center justify-between flex-wrap gap-2 border-b border-slate-200 dark:border-slate-800 pb-2">
        <div className="flex items-center gap-1 overflow-x-auto py-1">
          
          <button
            onClick={() => setActiveTab('pipeline')}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition border ${
              activeTab === 'pipeline'
                ? 'bg-blue-600 text-white border-blue-600 shadow-xs'
                : 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700'
            }`}
          >
            <Workflow className="w-3.5 h-3.5" />
            <span>Visual Diagram (BPMN Modeler)</span>
          </button>

          <button
            onClick={() => setActiveTab('all')}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition border ${
              activeTab === 'all'
                ? 'bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 border-slate-900 dark:border-slate-100 shadow-xs'
                : 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700'
            }`}
          >
            <Grid3X3 className="w-3.5 h-3.5" />
            <span>All Elements ({totalElements})</span>
          </button>

          <button
            onClick={() => setActiveTab('events')}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition border ${
              activeTab === 'events'
                ? 'bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 border-slate-900 dark:border-slate-100 shadow-xs'
                : 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700'
            }`}
          >
            <PlayCircle className="w-3.5 h-3.5" />
            <span>Events ({events.length})</span>
          </button>

          <button
            onClick={() => setActiveTab('tasks')}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition border ${
              activeTab === 'tasks'
                ? 'bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 border-slate-900 dark:border-slate-100 shadow-xs'
                : 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700'
            }`}
          >
            <CheckSquare className="w-3.5 h-3.5" />
            <span>Tasks ({tasks.length})</span>
          </button>

          <button
            onClick={() => setActiveTab('gateways')}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition border ${
              activeTab === 'gateways'
                ? 'bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 border-slate-900 dark:border-slate-100 shadow-xs'
                : 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700'
            }`}
          >
            <GitFork className="w-3.5 h-3.5" />
            <span>Gateways ({gateways.length})</span>
          </button>

          <button
            onClick={() => setActiveTab('flows')}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition border ${
              activeTab === 'flows'
                ? 'bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 border-slate-900 dark:border-slate-100 shadow-xs'
                : 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700'
            }`}
          >
            <ArrowRightLeft className="w-3.5 h-3.5" />
            <span>Flows ({sequence_flows.length})</span>
          </button>
        </div>

        <button
          onClick={() => setActiveTab('json')}
          className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-mono font-medium transition border ${
            activeTab === 'json'
              ? 'bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 border-slate-900 dark:border-slate-100'
              : 'bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-400 border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700 hover:text-slate-900 dark:hover:text-white'
          }`}
        >
          <Code2 className="w-3.5 h-3.5" />
          <span>JSON Schema</span>
        </button>
      </div>

      {/* Tab: Visual Diagram (BPMN 2.0 Modeler & Transitions) */}
      {activeTab === 'pipeline' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 pb-1">
            <div className="flex items-center gap-2">
              <Workflow className="w-4 h-4 text-blue-600 dark:text-blue-400" />
              <h3 className="text-sm font-semibold text-slate-900 dark:text-white">BPMN 2.0 Visual Model & Layout</h3>
            </div>

            {/* View Sub-Toggle */}
            <div className="inline-flex items-center rounded-lg bg-white dark:bg-slate-800 p-1 text-xs border border-slate-200 dark:border-slate-700">
              <button
                onClick={() => setDiagramSubView('modeler')}
                className={`flex items-center gap-1.5 px-3 py-1 rounded-md transition font-medium ${
                  diagramSubView === 'modeler'
                    ? 'bg-blue-50 dark:bg-slate-700 text-blue-700 dark:text-white shadow-xs border border-blue-200 dark:border-slate-600'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                <LayoutDashboard className="w-3.5 h-3.5 text-blue-600 dark:text-slate-400" />
                <span>BPMN 2.0 Modeler</span>
              </button>
              <button
                onClick={() => setDiagramSubView('transitions')}
                className={`flex items-center gap-1.5 px-3 py-1 rounded-md transition font-medium ${
                  diagramSubView === 'transitions'
                    ? 'bg-blue-50 dark:bg-slate-700 text-blue-700 dark:text-white shadow-xs border border-blue-200 dark:border-slate-600'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                <Layers className="w-3.5 h-3.5 text-blue-600 dark:text-slate-400" />
                <span>Transition Cards</span>
              </button>
            </div>
          </div>

          {diagramSubView === 'modeler' ? (
            <DiagramView data={result} initialXml={result.initialXml} />
          ) : (
            <FlowVisualizer data={result} />
          )}
        </div>
      )}

      {/* Tab: Raw JSON */}
      {activeTab === 'json' && (
        <div>
          <JsonViewer data={result} />
        </div>
      )}

      {/* Tab: All or Filtered Grid */}
      {(activeTab === 'all' || activeTab === 'events' || activeTab === 'tasks' || activeTab === 'gateways' || activeTab === 'flows') && (
        <div className="space-y-6">
          
          {/* Events Section */}
          {(activeTab === 'all' || activeTab === 'events') && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-emerald-500" />
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-white">Events</h3>
                  <span className="text-xs text-slate-500 dark:text-slate-400 font-mono">({events.length})</span>
                </div>
                <span className="text-xs text-slate-500 dark:text-slate-400">Start & End process triggers</span>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                {events.map((event) => (
                  <EventCard key={event.id} event={event} />
                ))}
              </div>
            </div>
          )}

          {/* Tasks Section */}
          {(activeTab === 'all' || activeTab === 'tasks') && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-blue-500" />
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-white">Tasks / Activities</h3>
                  <span className="text-xs text-slate-500 dark:text-slate-400 font-mono">({tasks.length})</span>
                </div>
                <span className="text-xs text-slate-500 dark:text-slate-400">Business actions performed by human or system actors</span>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                {tasks.map((task) => (
                  <TaskCard key={task.id} task={task} />
                ))}
              </div>
            </div>
          )}

          {/* Gateways Section */}
          {(activeTab === 'all' || activeTab === 'gateways') && gateways.length > 0 && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-amber-500" />
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-white">Gateways</h3>
                  <span className="text-xs text-slate-500 dark:text-slate-400 font-mono">({gateways.length})</span>
                </div>
                <span className="text-xs text-slate-500 dark:text-slate-400">Branching conditions & joins</span>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                {gateways.map((gateway) => (
                  <GatewayCard key={gateway.id} gateway={gateway} />
                ))}
              </div>
            </div>
          )}

          {/* Sequence Flows Section */}
          {(activeTab === 'all' || activeTab === 'flows') && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-slate-400" />
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-white">Sequence Flows</h3>
                  <span className="text-xs text-slate-500 dark:text-slate-400 font-mono">({sequence_flows.length})</span>
                </div>
                <span className="text-xs text-slate-500 dark:text-slate-400">Directed transitions connecting process elements</span>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                {sequence_flows.map((flow, index) => (
                  <FlowCard 
                    key={`${flow.from}-${flow.to}-${index}`} 
                    flow={flow} 
                    index={index} 
                    elementsMap={elementsMap} 
                  />
                ))}
              </div>
            </div>
          )}

        </div>
      )}

    </div>
  );
}
