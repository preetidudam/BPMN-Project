import React, { useEffect, useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { 
  FolderKanban, 
  X, 
  Trash2, 
  FolderOpen, 
  Calendar, 
  FileCode2, 
  AlertCircle, 
  Loader2, 
  Plus, 
  Sparkles,
  ArrowRight,
  Check
} from 'lucide-react';

export default function ProjectsModal({ 
  isOpen, 
  onClose, 
  onLoadProject,
  activeProjectId 
}) {
  const { authFetch } = useAuth();

  const [projects, setProjects] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [deletingId, setDeletingId] = useState(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState(null);
  const [loadingProjectId, setLoadingProjectId] = useState(null);

  const fetchProjects = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await authFetch('/api/projects');
      if (!res.ok) {
        throw new Error(`Failed to load projects (${res.status})`);
      }
      const data = await res.json();
      setProjects(data);
    } catch (err) {
      console.error('Fetch projects error:', err);
      setError(err.message || 'Could not fetch saved projects.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isOpen) {
      fetchProjects();
      setConfirmDeleteId(null);
    }
  }, [isOpen]);

  const handleSelectProject = async (projectId) => {
    setLoadingProjectId(projectId);
    try {
      const res = await authFetch(`/api/projects/${projectId}`);
      if (!res.ok) {
        throw new Error(`Failed to load project details (${res.status})`);
      }
      const projectDetail = await res.json();
      if (onLoadProject) {
        onLoadProject(projectDetail);
      }
      onClose();
    } catch (err) {
      console.error('Load project error:', err);
      alert(`Could not load project: ${err.message}`);
    } finally {
      setLoadingProjectId(null);
    }
  };

  const handleDeleteProject = async (projectId) => {
    setDeletingId(projectId);
    try {
      const res = await authFetch(`/api/projects/${projectId}`, {
        method: 'DELETE',
      });
      if (!res.ok) {
        throw new Error(`Failed to delete project (${res.status})`);
      }
      setProjects(prev => prev.filter(p => p.id !== projectId));
      setConfirmDeleteId(null);
    } catch (err) {
      console.error('Delete project error:', err);
      alert(`Failed to delete project: ${err.message}`);
    } finally {
      setDeletingId(null);
    }
  };

  const formatDate = (dateString) => {
    if (!dateString) return 'Recent';
    try {
      const date = new Date(dateString);
      return new Intl.DateTimeFormat('en-US', {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
        hour: 'numeric',
        minute: '2-digit',
        hour12: true
      }).format(date);
    } catch {
      return dateString;
    }
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6 overflow-y-auto">
      
      {/* Backdrop */}
      <div 
        className="fixed inset-0 bg-slate-900/60 backdrop-blur-xs transition-opacity animate-in fade-in duration-200"
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Modal Dialog */}
      <div className="relative w-full max-w-2xl bg-white dark:bg-slate-900 rounded-2xl shadow-2xl border border-slate-200 dark:border-slate-800 overflow-hidden flex flex-col max-h-[85vh] animate-in zoom-in-95 duration-200">
        
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between bg-white dark:bg-slate-900 sticky top-0 z-10">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-blue-50 dark:bg-blue-950/60 border border-blue-200 dark:border-blue-900/50 flex items-center justify-center text-blue-600 dark:text-blue-400 shrink-0 shadow-xs">
              <FolderKanban className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-slate-900 dark:text-white">
                My Saved Projects
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                {projects.length} saved BPMN workflow model{projects.length === 1 ? '' : 's'}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition"
            title="Close modal"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body Content */}
        <div className="p-6 overflow-y-auto flex-1 space-y-4">
          
          {/* Error Notice */}
          {error && (
            <div className="p-3.5 rounded-lg bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-900/50 text-red-700 dark:text-red-300 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* Loading Spinner */}
          {loading && (
            <div className="py-12 text-center space-y-3">
              <Loader2 className="w-7 h-7 mx-auto text-blue-600 dark:text-blue-400 animate-spin" />
              <p className="text-xs text-slate-500 dark:text-slate-400 font-medium">
                Loading saved projects from database...
              </p>
            </div>
          )}

          {/* Empty State */}
          {!loading && !error && projects.length === 0 && (
            <div className="py-12 text-center space-y-3">
              <div className="w-12 h-12 mx-auto rounded-xl bg-slate-100 dark:bg-slate-800 flex items-center justify-center text-slate-400 dark:text-slate-500">
                <FolderOpen className="w-6 h-6" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-slate-800 dark:text-slate-200">
                  No Saved Projects Yet
                </h3>
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 max-w-sm mx-auto">
                  When you generate a BPMN diagram, it will be automatically saved here so you can reload and edit it anytime.
                </p>
              </div>
            </div>
          )}

          {/* Project List Cards */}
          {!loading && projects.length > 0 && (
            <div className="space-y-3">
              {projects.map((project) => {
                const isActive = activeProjectId === project.id;
                const isConfirming = confirmDeleteId === project.id;
                const isLoadingThis = loadingProjectId === project.id;
                const isDeletingThis = deletingId === project.id;

                return (
                  <div
                    key={project.id}
                    className={`p-4 rounded-xl border transition-all duration-150 ${
                      isActive
                        ? 'bg-blue-50/70 dark:bg-blue-950/40 border-blue-300 dark:border-blue-700 shadow-sm'
                        : 'bg-white dark:bg-slate-800/80 hover:bg-slate-50/80 dark:hover:bg-slate-800 border-slate-200 dark:border-slate-700/80 shadow-xs'
                    }`}
                  >
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                      
                      {/* Project Info */}
                      <div className="space-y-1.5 min-w-0 flex-1">
                        <div className="flex items-center gap-2 flex-wrap">
                          <h3 className="text-sm font-bold text-slate-900 dark:text-white truncate">
                            {project.title}
                          </h3>
                          {isActive && (
                            <span className="text-[10px] font-semibold text-blue-700 dark:text-blue-300 bg-blue-100 dark:bg-blue-900/60 px-2 py-0.5 rounded-full border border-blue-300 dark:border-blue-700 flex items-center gap-1">
                              <Check className="w-3 h-3" /> Active
                            </span>
                          )}
                        </div>

                        {project.input_text_snippet && (
                          <p className="text-xs text-slate-600 dark:text-slate-300 line-clamp-2 leading-relaxed">
                            {project.input_text_snippet}
                          </p>
                        )}

                        <div className="flex items-center gap-3 text-[11px] text-slate-400 dark:text-slate-500 pt-0.5">
                          <span className="flex items-center gap-1">
                            <Calendar className="w-3 h-3" />
                            {formatDate(project.created_at)}
                          </span>
                          <span>&bull;</span>
                          <span className="font-mono text-[10px]">ID: #{project.id}</span>
                        </div>
                      </div>

                      {/* Action Buttons */}
                      <div className="flex items-center gap-2 shrink-0 pt-2 sm:pt-0 border-t sm:border-t-0 border-slate-100 dark:border-slate-700">
                        
                        {/* Inline Delete Confirmation */}
                        {isConfirming ? (
                          <div className="flex items-center gap-1.5 bg-rose-50 dark:bg-rose-950/60 p-1 rounded-lg border border-rose-200 dark:border-rose-900">
                            <span className="text-[11px] font-medium text-rose-700 dark:text-rose-300 px-1.5">
                              Delete?
                            </span>
                            <button
                              type="button"
                              onClick={() => handleDeleteProject(project.id)}
                              disabled={isDeletingThis}
                              className="px-2 py-1 bg-rose-600 hover:bg-rose-700 text-white rounded text-xs font-semibold shadow-xs disabled:opacity-50"
                            >
                              {isDeletingThis ? '...' : 'Yes'}
                            </button>
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteId(null)}
                              className="px-2 py-1 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 rounded text-xs font-medium border border-slate-200 dark:border-slate-700"
                            >
                              Cancel
                            </button>
                          </div>
                        ) : (
                          <>
                            {/* Delete Trigger */}
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteId(project.id)}
                              className="p-2 rounded-lg text-slate-400 hover:text-rose-600 dark:hover:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/40 border border-transparent hover:border-rose-200 dark:hover:border-rose-800 transition"
                              title="Delete project"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>

                            {/* Load Project Button */}
                            <button
                              type="button"
                              onClick={() => handleSelectProject(project.id)}
                              disabled={isLoadingThis}
                              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 active:bg-blue-800 text-white text-xs font-semibold transition shadow-xs disabled:opacity-50"
                            >
                              {isLoadingThis ? (
                                <>
                                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                  <span>Loading...</span>
                                </>
                              ) : (
                                <>
                                  <FolderOpen className="w-3.5 h-3.5" />
                                  <span>Open</span>
                                </>
                              )}
                            </button>
                          </>
                        )}

                      </div>

                    </div>
                  </div>
                );
              })}
            </div>
          )}

        </div>

        {/* Footer */}
        <div className="px-6 py-3.5 bg-slate-50 dark:bg-slate-850 border-t border-slate-200 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
          <span>PostgreSQL / SQLite Persistent Storage</span>
          <button
            type="button"
            onClick={onClose}
            className="px-3 py-1.5 rounded-lg bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 font-medium hover:bg-slate-50 dark:hover:bg-slate-700 transition shadow-xs"
          >
            Close
          </button>
        </div>

      </div>
    </div>
  );
}
