import React, { useEffect, useRef, useState } from 'react';
import BpmnModeler from 'bpmn-js/lib/Modeler';
import 'bpmn-js/dist/assets/diagram-js.css';
import 'bpmn-js/dist/assets/bpmn-js.css';
import 'bpmn-js/dist/assets/bpmn-font/css/bpmn-embedded.css';
import { useAuth } from '../context/AuthContext';
import { jsPDF } from 'jspdf';
import { 
  Download, 
  ZoomIn, 
  ZoomOut, 
  Maximize2, 
  RotateCcw, 
  FileCode2, 
  Edit3, 
  Check, 
  Copy, 
  RefreshCw, 
  Info, 
  Image as ImageIcon, 
  FileText,
  Loader2,
  ShieldCheck, 
  ShieldAlert, 
  AlertTriangle, 
  CheckCircle2, 
  X 
} from 'lucide-react';

export default function DiagramView({ data, initialXml = null, processTitle = "BPMN_Process" }) {
  const { authFetch } = useAuth();
  const containerRef = useRef(null);
  const modelerRef = useRef(null);
  
  const [xml, setXml] = useState(initialXml);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [copied, setCopied] = useState(false);
  const [showXmlModal, setShowXmlModal] = useState(false);
  const [currentZoom, setCurrentZoom] = useState(1.0);
  const [isDirty, setIsDirty] = useState(false);
  const [exportingPng, setExportingPng] = useState(false);
  const [exportingPdf, setExportingPdf] = useState(false);

  // Loop 3: Diagram Re-Validation State
  const [validating, setValidating] = useState(false);
  const [validationReport, setValidationReport] = useState(null);

  // Fetch or generate XML from backend if not directly passed
  const fetchBpmnXml = async (modelData) => {
    if (!modelData) return;
    setLoading(true);
    setError(null);

    try {
      const response = await authFetch('/api/generate-xml', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(modelData),
      });

      const resData = await response.json();

      if (!response.ok) {
        throw new Error(resData.detail || `Server error: ${response.status}`);
      }

      if (resData.bpmn_xml) {
        setXml(resData.bpmn_xml);
      } else {
        throw new Error('No BPMN XML was returned by the backend layout engine.');
      }
    } catch (err) {
      console.error('BPMN XML generation failed:', err);
      setError(err.message || 'Failed to generate BPMN 2.0 XML from backend.');
    } finally {
      setLoading(false);
    }
  };

  // When data changes or if no initial XML is present, request XML
  useEffect(() => {
    if (initialXml) {
      setXml(initialXml);
    } else if (data) {
      fetchBpmnXml(data);
    }
  }, [data, initialXml]);

  // Initialize and update BPMN Modeler
  useEffect(() => {
    if (!containerRef.current) return;

    // Instantiate Modeler
    const modeler = new BpmnModeler({
      container: containerRef.current,
      keyboard: {
        bindTo: document,
      },
    });

    modelerRef.current = modeler;

    // Listen to changes to indicate user modifications
    const eventBus = modeler.get('eventBus');
    const handleCommandStackChanged = () => {
      setIsDirty(true);
      setValidationReport(null);
    };
    eventBus.on('commandStack.changed', handleCommandStackChanged);

    return () => {
      eventBus.off('commandStack.changed', handleCommandStackChanged);
      modeler.destroy();
      modelerRef.current = null;
    };
  }, []);

  // Import XML whenever xml state updates
  useEffect(() => {
    const loadDiagram = async () => {
      if (!modelerRef.current || !xml) return;

      try {
        setLoading(true);
        const { warnings } = await modelerRef.current.importXML(xml);
        if (warnings && warnings.length > 0) {
          console.warn('BPMN Import Warnings:', warnings);
        }

        // Fit diagram into viewport
        const canvas = modelerRef.current.get('canvas');
        canvas.zoom('fit-viewport', 'auto');
        setCurrentZoom(canvas.zoom());
        setError(null);
        setIsDirty(false);
        setValidationReport(null);
      } catch (err) {
        console.error('Failed to render BPMN diagram:', err);
        setError(`Failed to render BPMN visual model: ${err.message}`);
      } finally {
        setLoading(false);
      }
    };

    loadDiagram();
  }, [xml]);

  // Modeler Zoom Controls
  const handleZoomIn = () => {
    if (!modelerRef.current) return;
    const canvas = modelerRef.current.get('canvas');
    const newZoom = Math.min(canvas.zoom() + 0.2, 4.0);
    canvas.zoom(newZoom);
    setCurrentZoom(newZoom);
  };

  const handleZoomOut = () => {
    if (!modelerRef.current) return;
    const canvas = modelerRef.current.get('canvas');
    const newZoom = Math.max(canvas.zoom() - 0.2, 0.2);
    canvas.zoom(newZoom);
    setCurrentZoom(newZoom);
  };

  const handleResetZoom = () => {
    if (!modelerRef.current) return;
    const canvas = modelerRef.current.get('canvas');
    canvas.zoom(1.0);
    setCurrentZoom(1.0);
  };

  const handleFitViewport = () => {
    if (!modelerRef.current) return;
    const canvas = modelerRef.current.get('canvas');
    canvas.zoom('fit-viewport', 'auto');
    setCurrentZoom(canvas.zoom());
  };

  // Loop 3: Re-validate live diagram edits
  const handleRevalidate = async () => {
    if (!modelerRef.current) return;
    setValidating(true);
    setValidationReport(null);

    try {
      const { xml: currentXml } = await modelerRef.current.saveXML({ format: true });
      const response = await authFetch('/api/validate-xml', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ bpmn_xml: currentXml }),
      });

      const resData = await response.json();

      if (!response.ok) {
        throw new Error(resData.detail || `Validation server error: ${response.status}`);
      }

      setValidationReport(resData);
    } catch (err) {
      console.error('Re-validation error:', err);
      setValidationReport({
        valid: false,
        errors: [err.message || 'Failed to re-validate BPMN diagram.'],
        warnings: [],
        element_counts: {}
      });
    } finally {
      setValidating(false);
    }
  };

  // Export & Download BPMN 2.0 XML
  const handleDownloadBpmn = async () => {
    if (!modelerRef.current) return;
    try {
      const { xml: currentXml } = await modelerRef.current.saveXML({ format: true });
      const filename = `${(processTitle || 'bpmn_model').toLowerCase().replace(/[^a-z0-9]+/g, '_')}.bpmn`;
      const blob = new Blob([currentXml], { type: 'application/xml;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error('Failed to export BPMN XML:', err);
      alert(`Could not export BPMN XML: ${err.message}`);
    }
  };

  // Export & Download SVG Image
  const handleDownloadSvg = async () => {
    if (!modelerRef.current) return;
    try {
      const { svg } = await modelerRef.current.saveSVG();
      const filename = `${(processTitle || 'bpmn_diagram').toLowerCase().replace(/[^a-z0-9]+/g, '_')}.svg`;
      const blob = new Blob([svg], { type: 'image/svg+xml;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error('Failed to export SVG image:', err);
      alert(`Could not export SVG: ${err.message}`);
    }
  };

  // Convert SVG string to high-res PNG image data via HTML5 Canvas
  const svgToPng = (svgString) => {
    return new Promise((resolve, reject) => {
      try {
        const parser = new DOMParser();
        const svgDoc = parser.parseFromString(svgString, 'image/svg+xml');
        const svgEl = svgDoc.documentElement;

        let width = parseFloat(svgEl.getAttribute('width'));
        let height = parseFloat(svgEl.getAttribute('height'));

        const viewBox = svgEl.getAttribute('viewBox');
        if (viewBox) {
          const parts = viewBox.split(/\s+|,/).map(parseFloat);
          if (parts.length === 4) {
            if (!width || isNaN(width)) width = parts[2];
            if (!height || isNaN(height)) height = parts[3];
          }
        }

        width = width || 1200;
        height = height || 800;

        // Render at 2x resolution for crisp high-quality output
        const scale = 2;
        const canvas = document.createElement('canvas');
        canvas.width = Math.round(width * scale);
        canvas.height = Math.round(height * scale);

        const ctx = canvas.getContext('2d');
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, canvas.width, canvas.height);

        const blob = new Blob([svgString], { type: 'image/svg+xml;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const img = new Image();

        img.onload = () => {
          ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
          URL.revokeObjectURL(url);
          canvas.toBlob((pngBlob) => {
            resolve({
              blob: pngBlob,
              dataUrl: canvas.toDataURL('image/png'),
              width,
              height
            });
          }, 'image/png');
        };

        img.onerror = (err) => {
          URL.revokeObjectURL(url);
          reject(new Error('Failed to render SVG onto canvas.'));
        };

        img.src = url;
      } catch (err) {
        reject(err);
      }
    });
  };

  // Export & Download High-Resolution PNG Image
  const handleDownloadPng = async () => {
    if (!modelerRef.current) return;
    setExportingPng(true);
    try {
      const { svg } = await modelerRef.current.saveSVG();
      const { blob } = await svgToPng(svg);
      const filename = `${(processTitle || 'bpmn_diagram').toLowerCase().replace(/[^a-z0-9]+/g, '_')}.png`;
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error('Failed to export PNG:', err);
      alert(`Could not export PNG: ${err.message}`);
    } finally {
      setExportingPng(false);
    }
  };

  // Export & Download Centered PDF Document via jsPDF
  const handleDownloadPdf = async () => {
    if (!modelerRef.current) return;
    setExportingPdf(true);
    try {
      const { svg } = await modelerRef.current.saveSVG();
      const { dataUrl, width, height } = await svgToPng(svg);

      const isLandscape = width >= height;
      const pdf = new jsPDF({
        orientation: isLandscape ? 'landscape' : 'portrait',
        unit: 'pt',
        format: 'a4',
      });

      const pageWidth = pdf.internal.pageSize.getWidth();
      const pageHeight = pdf.internal.pageSize.getHeight();

      // Title & metadata banner on PDF
      pdf.setFont('helvetica', 'bold');
      pdf.setFontSize(13);
      pdf.setTextColor(30, 41, 59);
      pdf.text(processTitle || 'BPMN 2.0 Business Workflow', 36, 32);

      pdf.setFont('helvetica', 'normal');
      pdf.setFontSize(8);
      pdf.setTextColor(100, 116, 139);
      pdf.text(`OMG BPMN 2.0 Standard Diagram • Exported on ${new Date().toLocaleDateString()}`, 36, 46);

      // Fit and center diagram on the page
      const marginX = 36;
      const topOffset = 58;
      const bottomMargin = 36;
      const availableWidth = pageWidth - marginX * 2;
      const availableHeight = pageHeight - topOffset - bottomMargin;

      const imgAspect = width / height;
      let renderWidth = availableWidth;
      let renderHeight = renderWidth / imgAspect;

      if (renderHeight > availableHeight) {
        renderHeight = availableHeight;
        renderWidth = renderHeight * imgAspect;
      }

      const posX = marginX + (availableWidth - renderWidth) / 2;
      const posY = topOffset + (availableHeight - renderHeight) / 2;

      pdf.addImage(dataUrl, 'PNG', posX, posY, renderWidth, renderHeight);

      const filename = `${(processTitle || 'bpmn_diagram').toLowerCase().replace(/[^a-z0-9]+/g, '_')}.pdf`;
      pdf.save(filename);
    } catch (err) {
      console.error('Failed to export PDF:', err);
      alert(`Could not export PDF: ${err.message}`);
    } finally {
      setExportingPdf(false);
    }
  };

  // Copy current XML to clipboard
  const handleCopyXml = async () => {
    if (!modelerRef.current) return;
    try {
      const { xml: currentXml } = await modelerRef.current.saveXML({ format: true });
      await navigator.clipboard.writeText(currentXml);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.error('Failed to copy XML:', err);
    }
  };

  return (
    <div className="space-y-3">
      
      {/* Modeler Top Action Bar */}
      <div className="enterprise-card p-2.5 flex flex-wrap items-center justify-between gap-3 bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800">
        
        {/* Left Side: Status & Mode Badges */}
        <div className="flex items-center gap-2">
          <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 text-xs font-medium shadow-xs">
            <Edit3 className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
            <span>Interactive Modeler (Editable)</span>
          </div>

          {isDirty && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-900/50 text-amber-700 dark:text-amber-300">
              Edited (Unsaved)
            </span>
          )}
        </div>

        {/* Right Side: Toolbar Buttons */}
        <div className="flex items-center flex-wrap gap-2">
          
          {/* Zoom In/Out Controls */}
          <div className="flex items-center rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 p-0.5 text-slate-600 dark:text-slate-300 shadow-xs">
            <button
              onClick={handleZoomOut}
              title="Zoom Out"
              className="p-1 hover:bg-slate-100 dark:hover:bg-slate-700 rounded hover:text-slate-900 dark:hover:text-white transition"
            >
              <ZoomOut className="w-3.5 h-3.5" />
            </button>
            <button
              onClick={handleFitViewport}
              title="Fit to Viewport"
              className="px-1.5 py-0.5 hover:bg-slate-100 dark:hover:bg-slate-700 rounded text-xs hover:text-slate-900 dark:hover:text-white transition"
            >
              <Maximize2 className="w-3 h-3" />
            </button>
            <button
              onClick={handleZoomIn}
              title="Zoom In"
              className="p-1 hover:bg-slate-100 dark:hover:bg-slate-700 rounded hover:text-slate-900 dark:hover:text-white transition"
            >
              <ZoomIn className="w-3.5 h-3.5" />
            </button>
            <button
              onClick={handleResetZoom}
              title="Reset 100%"
              className="p-1 hover:bg-slate-100 dark:hover:bg-slate-700 rounded hover:text-slate-900 dark:hover:text-white transition"
            >
              <RotateCcw className="w-3.5 h-3.5" />
            </button>
          </div>

          {/* Loop 3: Re-validate Button */}
          <button
            onClick={handleRevalidate}
            disabled={validating}
            title="Re-validate current diagram structure against BPMN 2.0 rules"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-medium transition shadow-xs disabled:opacity-50"
          >
            {validating ? (
              <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
            ) : (
              <ShieldCheck className="w-3.5 h-3.5" />
            )}
            <span>{validating ? 'Validating...' : 'Re-validate Diagram'}</span>
          </button>

          {/* View Raw XML Button */}
          <button
            onClick={() => setShowXmlModal(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700/70 border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 text-xs font-medium transition shadow-xs"
          >
            <FileCode2 className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
            <span>View XML</span>
          </button>

          {/* Download PNG Button */}
          <button
            onClick={handleDownloadPng}
            disabled={exportingPng}
            title="Download high-resolution image (.png)"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700/70 border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 text-xs font-medium transition shadow-xs cursor-pointer disabled:opacity-50"
          >
            {exportingPng ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin text-blue-600 dark:text-blue-400" />
            ) : (
              <ImageIcon className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
            )}
            <span>Download PNG</span>
          </button>

          {/* Download PDF Button */}
          <button
            onClick={handleDownloadPdf}
            disabled={exportingPdf}
            title="Download printable PDF document (.pdf)"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700/70 border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 text-xs font-medium transition shadow-xs cursor-pointer disabled:opacity-50"
          >
            {exportingPdf ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin text-rose-600 dark:text-rose-400" />
            ) : (
              <FileText className="w-3.5 h-3.5 text-rose-600 dark:text-rose-400" />
            )}
            <span>Download PDF</span>
          </button>

          {/* Download BPMN 2.0 XML Button */}
          <button
            onClick={handleDownloadBpmn}
            title="Download standard OMG BPMN 2.0 XML file (.bpmn)"
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-md bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium transition shadow-xs cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Download BPMN</span>
          </button>
        </div>

      </div>

      {/* Loop 3 Re-validation Feedback Banner */}
      {validationReport && (
        <div className={`p-3.5 rounded-lg border text-xs animate-in fade-in duration-200 ${
          validationReport.valid
            ? 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-200 dark:border-emerald-900/50 text-emerald-900 dark:text-emerald-200'
            : 'bg-amber-50 dark:bg-amber-950/40 border-amber-200 dark:border-amber-900/50 text-amber-900 dark:text-amber-200'
        }`}>
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-start gap-2.5">
              {validationReport.valid ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400 mt-0.5 shrink-0" />
              ) : (
                <ShieldAlert className="w-4 h-4 text-amber-600 dark:text-amber-400 mt-0.5 shrink-0" />
              )}
              <div>
                <p className="font-semibold text-xs">
                  {validationReport.valid 
                    ? 'BPMN 2.0 Validation Passed: The diagram is structurally sound and ready for execution engines.'
                    : `Diagram Validation Issues Found (${validationReport.errors.length} error${validationReport.errors.length === 1 ? '' : 's'})`
                  }
                </p>

                {/* Element Count Stats */}
                {validationReport.element_counts && Object.keys(validationReport.element_counts).length > 0 && (
                  <div className="flex items-center gap-3 mt-1.5 text-[11px] opacity-90 font-mono">
                    <span>Tasks: <b>{validationReport.element_counts.tasks || 0}</b></span>
                    <span>Events: <b>{validationReport.element_counts.events || 0}</b></span>
                    <span>Gateways: <b>{validationReport.element_counts.gateways || 0}</b></span>
                    <span>Flows: <b>{validationReport.element_counts.sequence_flows || 0}</b></span>
                  </div>
                )}

                {/* Error List */}
                {!validationReport.valid && validationReport.errors.length > 0 && (
                  <ul className="mt-2 space-y-1 list-disc list-inside text-rose-800 dark:text-rose-300">
                    {validationReport.errors.map((err, i) => (
                      <li key={i} className="text-xs">{err}</li>
                    ))}
                  </ul>
                )}
              </div>
            </div>

            <button 
              onClick={() => setValidationReport(null)}
              className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 p-1"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      )}

      {/* Main Visualizer Surface */}
      <div className="enterprise-card relative overflow-hidden bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800">
        
        {/* Loading Overlay */}
        {loading && (
          <div className="absolute inset-0 z-20 bg-white/80 dark:bg-slate-900/80 backdrop-blur-xs flex flex-col items-center justify-center gap-2">
            <RefreshCw className="w-6 h-6 text-blue-600 animate-spin" />
            <span className="text-xs font-medium text-slate-700 dark:text-slate-300">
              Rendering BPMN 2.0 visual canvas...
            </span>
          </div>
        )}

        {/* Error Overlay */}
        {error && (
          <div className="absolute inset-0 z-20 bg-white/95 dark:bg-slate-900/95 flex flex-col items-center justify-center p-6 text-center">
            <AlertTriangle className="w-8 h-8 text-rose-500 mb-2" />
            <h4 className="text-sm font-semibold text-slate-900 dark:text-white">Diagram Rendering Issue</h4>
            <p className="text-xs text-rose-600 dark:text-rose-400 mt-1 max-w-md">{error}</p>
          </div>
        )}

        {/* BPMN-JS Diagram Container */}
        <div 
          ref={containerRef} 
          className="bpmn-canvas-wrapper w-full h-[600px] min-h-[500px]"
        />

        {/* Helper Hint Badge */}
        <div className="absolute bottom-3 left-3 pointer-events-none z-10 hidden sm:flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-white/90 dark:bg-slate-800/90 border border-slate-200 dark:border-slate-700 text-[11px] text-slate-500 dark:text-slate-400 shadow-xs backdrop-blur-xs">
          <Info className="w-3.5 h-3.5 text-slate-400" />
          <span>Click & drag shapes &bull; Double-click to edit labels &bull; Drag arrow points to reconnect</span>
        </div>
      </div>

      {/* Raw XML Modal */}
      {showXmlModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="enterprise-card max-w-3xl w-full max-h-[85vh] flex flex-col overflow-hidden shadow-2xl bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800">
            
            {/* Modal Header */}
            <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
              <div className="flex items-center gap-2">
                <FileCode2 className="w-4 h-4 text-blue-600 dark:text-blue-400" />
                <h3 className="text-sm font-bold text-slate-900 dark:text-white">BPMN 2.0 XML Representation</h3>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={handleCopyXml}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700/70 border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 text-xs font-medium transition"
                >
                  {copied ? <Check className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                  <span>{copied ? 'Copied' : 'Copy XML'}</span>
                </button>
                <button
                  onClick={() => setShowXmlModal(false)}
                  className="px-2.5 py-1 rounded-md text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white text-xs font-medium transition"
                >
                  Close
                </button>
              </div>
            </div>

            {/* Modal XML Code Body */}
            <div className="p-4 overflow-auto bg-slate-950 font-mono text-xs text-slate-300 leading-relaxed max-h-[60vh]">
              <pre className="whitespace-pre overflow-x-auto selection:bg-blue-600 selection:text-white">
                {xml || 'No XML generated.'}
              </pre>
            </div>

            {/* Modal Footer */}
            <div className="px-5 py-2.5 bg-slate-50 dark:bg-slate-800/80 border-t border-slate-200 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
              <span>Standard OMG BPMN 2.0 XML with BPMNDI Visual Interchange Layout</span>
              <button
                onClick={handleDownloadBpmn}
                className="inline-flex items-center gap-1 text-blue-600 dark:text-blue-400 hover:text-blue-700 dark:hover:text-blue-300 font-medium"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Save to File</span>
              </button>
            </div>

          </div>
        </div>
      )}

    </div>
  );
}
