import React, { useState, useRef } from 'react';
import { 
  Wand2, 
  BookOpen, 
  FileText, 
  UploadCloud, 
  Type, 
  X, 
  FileCheck2, 
  AlertCircle,
  Trash2
} from 'lucide-react';

export default function ProcessInput({ 
  processText, 
  setProcessText, 
  onGenerate, 
  onFileUpload,
  loading
}) {
  const [inputMode, setInputMode] = useState('text'); // 'text' or 'file'
  const [selectedFile, setSelectedFile] = useState(null);
  const [dragActive, setDragActive] = useState(false);
  const [fileError, setFileError] = useState(null);
  const fileInputRef = useRef(null);

  const charCount = processText.length;
  const wordCount = processText.trim() ? processText.trim().split(/\s+/).length : 0;

  const handleClear = () => {
    setProcessText('');
  };

  // Handle Drag & Drop Events
  const handleDrag = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dragenter" || e.type === "dragover") {
      setDragActive(true);
    } else if (e.type === "dragleave") {
      setDragActive(false);
    }
  };

  const validateAndSetFile = (file) => {
    setFileError(null);
    if (!file) return;

    const ext = file.name.split('.').pop().toLowerCase();
    if (!['pdf', 'docx', 'doc'].includes(ext)) {
      setFileError("Unsupported format. Please select a .pdf or .docx document.");
      return;
    }

    if (file.size > 5 * 1024 * 1024) {
      setFileError(`File exceeds maximum size limit of 5 MB (${(file.size / (1024 * 1024)).toFixed(2)} MB).`);
      return;
    }

    setSelectedFile(file);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      validateAndSetFile(e.dataTransfer.files[0]);
    }
  };

  const handleFileChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      validateAndSetFile(e.target.files[0]);
    }
  };

  const handleFileSubmit = () => {
    if (selectedFile && onFileUpload) {
      onFileUpload(selectedFile);
    }
  };

  const formatFileSize = (bytes) => {
    if (!bytes) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
  };

  return (
    <div className="enterprise-card p-5 space-y-4 bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800">
      
      {/* Top Bar: Input Mode Segmented Control & Sample Presets */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 pb-3 border-b border-slate-200 dark:border-slate-800">
        
        {/* Mode Toggle Tabs */}
        <div className="inline-flex items-center rounded-lg bg-white dark:bg-slate-800 p-1 text-xs border border-slate-200 dark:border-slate-700">
          <button
            type="button"
            onClick={() => setInputMode('text')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md transition font-medium ${
              inputMode === 'text'
                ? 'bg-blue-50 dark:bg-slate-700 text-blue-700 dark:text-white shadow-xs border border-blue-200 dark:border-slate-600'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
            }`}
          >
            <Type className="w-3.5 h-3.5 text-blue-600 dark:text-slate-400" />
            <span>Process Description</span>
          </button>
          
          <button
            type="button"
            onClick={() => setInputMode('file')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md transition font-medium ${
              inputMode === 'file'
                ? 'bg-blue-50 dark:bg-slate-700 text-blue-700 dark:text-white shadow-xs border border-blue-200 dark:border-slate-600'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
            }`}
          >
            <UploadCloud className="w-3.5 h-3.5 text-blue-600 dark:text-slate-400" />
            <span>Upload Document (.pdf, .docx)</span>
          </button>
        </div>
      </div>

      {/* MODE 1: Raw Text Input */}
      {inputMode === 'text' && (
        <div className="space-y-3">
          <div className="relative">
            <div className="flex items-center justify-between mb-1.5">
              <label htmlFor="process-description" className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Business Workflow Narrative
              </label>
              {processText && !loading && (
                <button
                  type="button"
                  onClick={handleClear}
                  className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 transition"
                  title="Clear text"
                >
                  <Trash2 className="w-3 h-3" />
                  <span>Clear</span>
                </button>
              )}
            </div>
            
            <textarea
              id="process-description"
              rows={5}
              value={processText}
              onChange={(e) => setProcessText(e.target.value)}
              placeholder="Describe your business process narrative in plain English (e.g. 'A customer submits a loan request. The risk officer assesses credit eligibility. If approved, loan agreement is generated and funds disbursed; if rejected, customer receives rejection notice.')"
              disabled={loading}
              className="w-full rounded-lg bg-white dark:bg-slate-800/90 border border-slate-300 dark:border-slate-700 p-3.5 text-sm text-slate-900 dark:text-white placeholder-slate-400 dark:placeholder-slate-500 focus:outline-hidden focus:border-blue-600 focus:ring-1 focus:ring-blue-600 transition leading-relaxed resize-y min-h-[120px]"
            />
          </div>

          {/* Action Bar */}
          <div className="flex flex-col sm:flex-row items-center justify-between gap-3 pt-1">
            <div className="flex items-center gap-3 text-xs text-slate-500 dark:text-slate-400">
              <span>
                <strong className="text-slate-700 dark:text-slate-200 font-semibold">{wordCount}</strong> words
              </span>
              <span className="text-slate-300 dark:text-slate-600">&bull;</span>
              <span>
                <strong className="text-slate-700 dark:text-slate-200 font-semibold">{charCount}</strong> characters
              </span>
            </div>

            <button
              id="generate-button"
              type="button"
              onClick={onGenerate}
              disabled={loading || !processText.trim()}
              className={`w-full sm:w-auto inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-lg font-medium text-sm transition shadow-xs ${
                loading || !processText.trim()
                  ? 'bg-white dark:bg-slate-800 text-slate-400 dark:text-slate-600 border border-slate-200 dark:border-slate-700 cursor-not-allowed'
                  : 'bg-blue-600 hover:bg-blue-700 text-white active:bg-blue-800 shadow-blue-500/20'
              }`}
            >
              {loading ? (
                <>
                  <div className="w-4 h-4 border-2 border-white/40 border-t-white rounded-full animate-spin" />
                  <span>Synthesizing BPMN Model...</span>
                </>
              ) : (
                <>
                  <Wand2 className="w-4 h-4" />
                  <span>Generate BPMN Model</span>
                </>
              )}
            </button>
          </div>
        </div>
      )}

      {/* MODE 2: Document File Upload */}
      {inputMode === 'file' && (
        <div className="space-y-3">
          
          {/* Drag and Drop Zone */}
          <div
            onDragEnter={handleDrag}
            onDragLeave={handleDrag}
            onDragOver={handleDrag}
            onDrop={handleDrop}
            onClick={() => !selectedFile && fileInputRef.current?.click()}
            className={`border border-dashed rounded-xl p-8 text-center transition cursor-pointer relative ${
              dragActive 
                ? 'border-blue-500 bg-blue-50/40 dark:bg-blue-950/20' 
                : selectedFile
                  ? 'border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800/60'
                  : 'border-slate-300 dark:border-slate-700 hover:border-slate-400 dark:hover:border-slate-600 bg-white dark:bg-slate-800/40'
            }`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.docx,.doc,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
              onChange={handleFileChange}
              className="hidden"
              disabled={loading}
            />

            {!selectedFile ? (
              <div className="space-y-2.5">
                <div className="w-10 h-10 mx-auto rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 flex items-center justify-center text-slate-600 dark:text-slate-300 shadow-xs">
                  <UploadCloud className="w-5 h-5 text-blue-600 dark:text-blue-400" />
                </div>
                <div>
                  <p className="text-sm font-medium text-slate-800 dark:text-slate-200">
                    Click to browse or drag & drop process document
                  </p>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                    Supports <strong>PDF (.pdf)</strong> and <strong>Word (.docx)</strong> up to 5 MB
                  </p>
                </div>
              </div>
            ) : (
              <div className="flex items-center justify-between p-3.5 rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 max-w-lg mx-auto shadow-xs">
                <div className="flex items-center gap-3">
                  <div className="p-2 rounded-md bg-white dark:bg-slate-700 text-slate-700 dark:text-slate-200 border border-slate-200 dark:border-slate-600">
                    {selectedFile.name.endsWith('.pdf') ? (
                      <FileText className="w-5 h-5 text-red-600 dark:text-red-400" />
                    ) : (
                      <FileCheck2 className="w-5 h-5 text-blue-600 dark:text-blue-400" />
                    )}
                  </div>
                  <div className="text-left">
                    <div className="text-sm font-medium text-slate-900 dark:text-white truncate max-w-xs">{selectedFile.name}</div>
                    <div className="text-xs text-slate-500 dark:text-slate-400 font-mono">
                      {formatFileSize(selectedFile.size)} &bull; {selectedFile.name.split('.').pop().toUpperCase()}
                    </div>
                  </div>
                </div>

                {!loading && (
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      setSelectedFile(null);
                    }}
                    className="p-1 rounded-md text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-700 transition"
                    title="Remove file"
                  >
                    <X className="w-4 h-4" />
                  </button>
                )}
              </div>
            )}
          </div>

          {/* Error Message */}
          {fileError && (
            <div className="p-3 rounded-md bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-900/50 text-red-700 dark:text-red-300 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0 text-red-500" />
              <span>{fileError}</span>
            </div>
          )}

          {/* Submit Action */}
          <div className="flex justify-end pt-1">
            <button
              type="button"
              onClick={handleFileSubmit}
              disabled={loading || !selectedFile}
              className={`w-full sm:w-auto inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-lg font-medium text-sm transition shadow-xs ${
                loading || !selectedFile
                  ? 'bg-white dark:bg-slate-800 text-slate-400 dark:text-slate-600 border border-slate-200 dark:border-slate-700 cursor-not-allowed'
                  : 'bg-blue-600 hover:bg-blue-700 text-white active:bg-blue-800'
              }`}
            >
              {loading ? (
                <>
                  <div className="w-4 h-4 border-2 border-white/40 border-t-white rounded-full animate-spin" />
                  <span>Processing Document...</span>
                </>
              ) : (
                <>
                  <FileText className="w-4 h-4" />
                  <span>Extract BPMN from Document</span>
                </>
              )}
            </button>
          </div>

        </div>
      )}

    </div>
  );
}
