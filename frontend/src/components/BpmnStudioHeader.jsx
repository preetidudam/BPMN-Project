import React, { useState, useRef, useEffect } from 'react';
import { 
  HelpCircle, 
  ChevronDown, 
  Edit3, 
  Info, 
  Download, 
  FileCode2, 
  Image as ImageIcon, 
  FileText, 
  Sparkles,
  LogOut,
  FolderKanban,
  Sun,
  Moon,
  Check
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';

export default function BpmnStudioHeader({
  processTitle,
  setProcessTitle,
  onOpenDetails,
  onOpenXmlViewer,
  onDownloadBpmn,
  onDownloadPng,
  onDownloadPdf,
  onOpenProjectsModal,
  aiPanelOpen,
  setAiPanelOpen,
  hasDiagram = false
}) {
  const { user, logout } = useAuth();
  const { isDark, toggleTheme } = useTheme();

  const [isEditingTitle, setIsEditingTitle] = useState(false);
  const [tempTitle, setTempTitle] = useState(processTitle);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [downloadMenuOpen, setDownloadMenuOpen] = useState(false);
  const [helpModalOpen, setHelpModalOpen] = useState(false);

  const titleInputRef = useRef(null);
  const userMenuRef = useRef(null);
  const downloadMenuRef = useRef(null);

  useEffect(() => {
    setTempTitle(processTitle);
  }, [processTitle]);

  useEffect(() => {
    if (isEditingTitle && titleInputRef.current) {
      titleInputRef.current.focus();
      titleInputRef.current.select();
    }
  }, [isEditingTitle]);

  // Close menus on outside click
  useEffect(() => {
    const handleClickOutside = (e) => {
      if (userMenuRef.current && !userMenuRef.current.contains(e.target)) {
        setUserMenuOpen(false);
      }
      if (downloadMenuRef.current && !downloadMenuRef.current.contains(e.target)) {
        setDownloadMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleTitleSubmit = () => {
    const clean = tempTitle.trim();
    if (clean) {
      setProcessTitle(clean);
    } else {
      setTempTitle(processTitle);
    }
    setIsEditingTitle(false);
  };

  const handleTitleKeyDown = (e) => {
    if (e.key === 'Enter') {
      handleTitleSubmit();
    } else if (e.key === 'Escape') {
      setTempTitle(processTitle);
      setIsEditingTitle(false);
    }
  };

  // User display name & avatar initial
  const displayName = user?.name || user?.email?.split('@')[0] || 'Sara';
  const initial = displayName.charAt(0).toUpperCase();

  return (
    <div className="w-full bg-white dark:bg-[#0b0f19] text-slate-900 dark:text-slate-100 select-none z-30 transition-colors font-sans">
      
      {/* 1. TOP MAIN HEADER */}
      <div className="h-14 px-4 sm:px-6 border-b border-slate-200/80 dark:border-slate-800 flex items-center justify-between">
        
        {/* Left: Brand Logo & Title */}
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2.5 cursor-pointer">
            {/* Stylized BPMN Graph Node Logo Icon */}
            <svg 
              className="w-6 h-6 text-[#007074] dark:text-[#2dd4bf]" 
              viewBox="0 0 24 24" 
              fill="none" 
              stroke="currentColor" 
              strokeWidth="2.2" 
              strokeLinecap="round" 
              strokeLinejoin="round"
            >
              <circle cx="5" cy="6" r="3" />
              <circle cx="5" cy="18" r="3" />
              <circle cx="19" cy="12" r="3" />
              <line x1="8" y1="6" x2="16" y2="10.5" />
              <line x1="8" y1="18" x2="16" y2="13.5" />
            </svg>
            <span className="text-base font-bold tracking-tight text-slate-900 dark:text-white">
              BPMN <span className="text-[#007074] dark:text-[#2dd4bf]">Studio</span>
            </span>
          </div>
        </div>

        {/* Right: Help, Separator, User Avatar & Dropdown */}
        <div className="flex items-center gap-3.5">
          
          {/* Help Button */}
          <button
            type="button"
            onClick={() => setHelpModalOpen(true)}
            className="p-1.5 rounded-full text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 transition cursor-pointer"
            title="Help & Shortcuts"
            aria-label="Help"
          >
            <HelpCircle className="w-5 h-5 stroke-[1.75]" />
          </button>

          {/* Vertical Separator */}
          <div className="h-5 w-px bg-slate-200 dark:bg-slate-800" />

          {/* User Profile Pill & Dropdown */}
          <div className="relative" ref={userMenuRef}>
            <button
              type="button"
              onClick={() => setUserMenuOpen(prev => !prev)}
              className="flex items-center gap-2 pl-1 pr-2 py-1 rounded-full hover:bg-slate-100 dark:hover:bg-slate-800 transition cursor-pointer"
              aria-expanded={userMenuOpen}
            >
              <div className="w-7 h-7 rounded-full bg-[#007074] dark:bg-[#005a5d] text-white flex items-center justify-center text-xs font-bold shadow-xs">
                {initial}
              </div>
              <span className="text-xs font-medium text-slate-800 dark:text-slate-200 hidden sm:inline">
                {displayName}
              </span>
              <ChevronDown className="w-3.5 h-3.5 text-slate-400 dark:text-slate-500" />
            </button>

            {/* Dropdown Menu */}
            {userMenuOpen && (
              <div className="absolute right-0 mt-1.5 w-56 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl shadow-xl py-1.5 z-50 animate-in fade-in zoom-in-95 duration-100 text-xs">
                <div className="px-3.5 py-2 border-b border-slate-100 dark:border-slate-800">
                  <p className="font-semibold text-slate-900 dark:text-white truncate">{displayName}</p>
                  <p className="text-[11px] text-slate-400 truncate">{user?.email || 'user@bpmnstudio.com'}</p>
                </div>

                <button
                  type="button"
                  onClick={() => {
                    setUserMenuOpen(false);
                    onOpenProjectsModal && onOpenProjectsModal();
                  }}
                  className="w-full px-3.5 py-2 text-left text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center gap-2 transition cursor-pointer"
                >
                  <FolderKanban className="w-4 h-4 text-[#007074] dark:text-[#2dd4bf]" />
                  <span>My Saved Projects</span>
                </button>

                <button
                  type="button"
                  onClick={() => {
                    toggleTheme();
                    setUserMenuOpen(false);
                  }}
                  className="w-full px-3.5 py-2 text-left text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center gap-2 transition cursor-pointer"
                >
                  {isDark ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4 text-slate-600" />}
                  <span>{isDark ? 'Switch to Light Theme' : 'Switch to Dark Theme'}</span>
                </button>

                <div className="my-1 border-t border-slate-100 dark:border-slate-800" />

                <button
                  type="button"
                  onClick={() => {
                    setUserMenuOpen(false);
                    logout();
                  }}
                  className="w-full px-3.5 py-2 text-left text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/40 flex items-center gap-2 transition cursor-pointer"
                >
                  <LogOut className="w-4 h-4" />
                  <span>Sign Out</span>
                </button>
              </div>
            )}
          </div>

        </div>

      </div>

      {/* 2. SECOND / EDITOR HEADER (Action Bar) */}
      <div className="h-12 px-4 sm:px-6 border-b border-slate-200/80 dark:border-slate-800 bg-white dark:bg-[#0b0f19] flex items-center justify-between gap-4">
        
        {/* Left: Process Title, Edit Icon, Draft/Status Badge */}
        <div className="flex items-center gap-2.5 min-w-0">
          
          {isEditingTitle ? (
            <div className="flex items-center gap-1.5">
              <input
                ref={titleInputRef}
                type="text"
                value={tempTitle}
                onChange={(e) => setTempTitle(e.target.value)}
                onBlur={handleTitleSubmit}
                onKeyDown={handleTitleKeyDown}
                className="text-sm font-semibold text-slate-900 dark:text-white px-2 py-1 rounded-md border border-[#007074] bg-white dark:bg-slate-800 outline-hidden shadow-xs w-48 sm:w-64"
                maxLength={60}
              />
              <button
                type="button"
                onClick={handleTitleSubmit}
                className="p-1 rounded bg-[#007074] text-white hover:bg-[#005a5d] cursor-pointer"
              >
                <Check className="w-3.5 h-3.5" />
              </button>
            </div>
          ) : (
            <div className="flex items-center gap-2 group cursor-pointer" onClick={() => setIsEditingTitle(true)}>
              <span className="text-sm font-semibold text-slate-900 dark:text-white truncate max-w-[200px] sm:max-w-[320px]">
                {processTitle || 'Untitled Process'}
              </span>
              <button
                type="button"
                className="text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 transition p-0.5 rounded cursor-pointer"
                title="Rename Process"
                aria-label="Rename Process"
              >
                <Edit3 className="w-3.5 h-3.5" />
              </button>
            </div>
          )}

          {/* Status Badge */}
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400 border border-slate-200 dark:border-slate-700">
            {hasDiagram ? 'Draft' : 'Draft'}
          </span>

        </div>

        {/* Right: Actions (Details, Download ▼ Dropdown, BPMN XML Code Viewer, Toggle AI Panel) */}
        <div className="flex items-center gap-2.5 shrink-0">
          
          {/* Diagram Action Buttons (Details, Download, BPMN XML) - Only shown when active chat/turn has a BPMN model */}
          {hasDiagram && (
            <>
              {/* 1. Details Button */}
              <button
                type="button"
                onClick={onOpenDetails}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 text-xs font-medium transition shadow-2xs cursor-pointer"
                title="View Process Element Statistics"
              >
                <Info className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
                <span>Details</span>
              </button>

              {/* 2. Download ▼ Dropdown (Providing BPMN XML, PNG Image, and PDF Document) */}
              <div className="relative" ref={downloadMenuRef}>
                <button
                  type="button"
                  onClick={() => setDownloadMenuOpen(prev => !prev)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 text-xs font-medium transition shadow-2xs cursor-pointer"
                  title="Download Diagram Options"
                >
                  <Download className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
                  <span>Download</span>
                  <ChevronDown className="w-3 h-3 text-slate-400 ml-0.5" />
                </button>

                {downloadMenuOpen && (
                  <div className="absolute right-0 mt-1.5 w-52 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl shadow-xl py-1.5 z-50 animate-in fade-in duration-100 text-xs">
                    <button
                      type="button"
                      onClick={() => {
                        setDownloadMenuOpen(false);
                        onDownloadBpmn && onDownloadBpmn();
                      }}
                      className="w-full px-3.5 py-2 text-left text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center gap-2.5 transition cursor-pointer"
                    >
                      <FileCode2 className="w-4 h-4 text-[#007074] dark:text-[#2dd4bf]" />
                      <div>
                        <div className="font-medium">BPMN 2.0 XML</div>
                        <div className="text-[10px] text-slate-400">Standard OMG file (.bpmn)</div>
                      </div>
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setDownloadMenuOpen(false);
                        onDownloadPng && onDownloadPng();
                      }}
                      className="w-full px-3.5 py-2 text-left text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center gap-2.5 transition cursor-pointer"
                    >
                      <ImageIcon className="w-4 h-4 text-blue-500" />
                      <div>
                        <div className="font-medium">Download PNG</div>
                        <div className="text-[10px] text-slate-400">High-resolution image (.png)</div>
                      </div>
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setDownloadMenuOpen(false);
                        onDownloadPdf && onDownloadPdf();
                      }}
                      className="w-full px-3.5 py-2 text-left text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center gap-2.5 transition cursor-pointer"
                    >
                      <FileText className="w-4 h-4 text-rose-500" />
                      <div>
                        <div className="font-medium">Download PDF</div>
                        <div className="text-[10px] text-slate-400">Printable document (.pdf)</div>
                      </div>
                    </button>
                  </div>
                )}
              </div>

              {/* 3. BPMN XML Code Viewer Button (Opens XML Viewer Modal) */}
              <button
                type="button"
                onClick={onOpenXmlViewer}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 text-xs font-medium transition shadow-2xs cursor-pointer"
                title="View BPMN 2.0 XML Code"
              >
                <FileCode2 className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
                <span>BPMN XML</span>
              </button>
            </>
          )}

          {/* 4. Reopen AI Assistant Button (Visible only when panel is collapsed) */}
          {!aiPanelOpen && (
            <button
              type="button"
              onClick={() => setAiPanelOpen(true)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#007074] hover:bg-[#005a5d] text-white text-xs font-semibold transition shadow-xs cursor-pointer ml-1"
              title="Open AI Assistant"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>AI Assistant</span>
            </button>
          )}

        </div>

      </div>

      {/* Help Modal */}
      {helpModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-xs animate-in fade-in duration-150 font-sans">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl max-w-md w-full shadow-2xl p-6 space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-slate-800">
              <div className="flex items-center gap-2">
                <HelpCircle className="w-5 h-5 text-[#007074] dark:text-[#2dd4bf]" />
                <h3 className="text-sm font-bold text-slate-900 dark:text-white">BPMN Studio Quick Guide</h3>
              </div>
              <button
                type="button"
                onClick={() => setHelpModalOpen(false)}
                className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 p-1 rounded-lg"
              >
                ✕
              </button>
            </div>

            <div className="space-y-3 text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
              <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-700/60 space-y-1">
                <p className="font-semibold text-slate-900 dark:text-slate-200">1. Generate with AI</p>
                <p>Type your business process narrative in the AI Assistant chat on the right to automatically synthesize an OMG-compliant BPMN 2.0 diagram.</p>
              </div>

              <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-700/60 space-y-1">
                <p className="font-semibold text-slate-900 dark:text-slate-200">2. Manual Modeling Tools</p>
                <p>Use the tool rail on the far left to drag and drop Start Events, Tasks, Gateways, End Events, and connect Sequence Flows directly on the canvas.</p>
              </div>

              <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-700/60 space-y-1">
                <p className="font-semibold text-slate-900 dark:text-slate-200">3. View XML & Export</p>
                <p>Click "BPMN XML" to inspect and copy live XML code, or use "Download ▼" to export XML, PNG, or printable PDF.</p>
              </div>
            </div>

            <div className="pt-2 flex justify-end">
              <button
                type="button"
                onClick={() => setHelpModalOpen(false)}
                className="px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white dark:bg-slate-100 dark:hover:bg-white dark:text-slate-900 text-xs font-semibold cursor-pointer"
              >
                Got it
              </button>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}
