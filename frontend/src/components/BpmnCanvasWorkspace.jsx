import React, { useEffect, useRef, useState, useImperativeHandle, forwardRef } from 'react';
import BpmnModeler from 'bpmn-js/lib/Modeler';
import 'bpmn-js/dist/assets/diagram-js.css';
import 'bpmn-js/dist/assets/bpmn-js.css';
import 'bpmn-js/dist/assets/bpmn-font/css/bpmn-embedded.css';
import { jsPDF } from 'jspdf';
import { 
  ZoomIn, 
  ZoomOut, 
  Maximize2, 
  Undo2, 
  Redo2, 
  MousePointer2,
  RefreshCw,
  AlertTriangle
} from 'lucide-react';

const EMPTY_BPMN_TEMPLATE = `<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" xmlns:dc="http://www.omg.org/spec/DD/20100524/DC" id="Definitions_1" targetNamespace="http://bpmn.io/schema/bpmn">
  <bpmn:process id="Process_1" isExecutable="false">
  </bpmn:process>
  <bpmndi:BPMNDiagram id="BPMNDiagram_1">
    <bpmndi:BPMNPlane id="BPMNPlane_1" bpmnElement="Process_1">
    </bpmndi:BPMNPlane>
  </bpmndi:BPMNDiagram>
</bpmn:definitions>`;

const BpmnCanvasWorkspace = forwardRef(function BpmnCanvasWorkspace(
  {
    xml,
    processTitle = 'Untitled Process',
    onModelChange,
    onStatsUpdate
  },
  ref
) {
  const containerRef = useRef(null);
  const modelerRef = useRef(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [zoomLevel, setZoomLevel] = useState(100);
  const [hasDiagram, setHasDiagram] = useState(!!xml);

  // Helper: Convert SVG to high-res PNG image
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

        const scale = 2; // 2x crisp rendering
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

        img.onerror = () => {
          URL.revokeObjectURL(url);
          reject(new Error('Failed to render SVG onto canvas.'));
        };

        img.src = url;
      } catch (err) {
        reject(err);
      }
    });
  };

  // Calculate live element statistics directly from bpmn-js element registry
  const calculateLiveStats = () => {
    if (!modelerRef.current) return { tasks: 0, startEvents: 0, endEvents: 0, gateways: 0, sequenceFlows: 0, lanes: 0 };
    try {
      const elementRegistry = modelerRef.current.get('elementRegistry');
      if (!elementRegistry) return { tasks: 0, startEvents: 0, endEvents: 0, gateways: 0, sequenceFlows: 0, lanes: 0 };

      const all = elementRegistry.getAll();
      let tasks = 0;
      let startEvents = 0;
      let endEvents = 0;
      let gateways = 0;
      let sequenceFlows = 0;
      let lanes = 0;

      all.forEach((el) => {
        const type = el.type || '';
        if (type.includes('Task') || type === 'bpmn:Activity' || type === 'bpmn:CallActivity') {
          tasks++;
        } else if (type === 'bpmn:StartEvent') {
          startEvents++;
        } else if (type === 'bpmn:EndEvent') {
          endEvents++;
        } else if (type.includes('Gateway')) {
          gateways++;
        } else if (type === 'bpmn:SequenceFlow') {
          sequenceFlows++;
        } else if (type === 'bpmn:Participant' || type === 'bpmn:Lane') {
          lanes++;
        }
      });

      const stats = { tasks, startEvents, endEvents, gateways, sequenceFlows, lanes };
      if (onStatsUpdate) onStatsUpdate(stats);
      return stats;
    } catch (e) {
      return { tasks: 0, startEvents: 0, endEvents: 0, gateways: 0, sequenceFlows: 0, lanes: 0 };
    }
  };

  const onModelChangeRef = useRef(onModelChange);
  useEffect(() => {
    onModelChangeRef.current = onModelChange;
  }, [onModelChange]);

  const isImportingRef = useRef(false);
  const lastExportedXmlRef = useRef(null);

  // Initialize Modeler instance
  useEffect(() => {
    if (!containerRef.current) return;

    const modeler = new BpmnModeler({
      container: containerRef.current,
      keyboard: {
        bindTo: document
      }
    });

    modelerRef.current = modeler;

    const eventBus = modeler.get('eventBus');

    const handleCanvasChange = () => {
      if (isImportingRef.current) return;
      calculateLiveStats();
      if (onModelChangeRef.current && modelerRef.current) {
        modelerRef.current.saveXML({ format: true }).then(({ xml: currentXml }) => {
          if (currentXml && currentXml !== lastExportedXmlRef.current) {
            lastExportedXmlRef.current = currentXml;
            onModelChangeRef.current(currentXml);
          }
        }).catch((err) => {
          console.warn('Canvas export XML error:', err);
        });
      }
    };

    eventBus.on('commandStack.changed', handleCanvasChange);
    eventBus.on('elements.changed', handleCanvasChange);
    eventBus.on('shape.added', handleCanvasChange);
    eventBus.on('shape.removed', handleCanvasChange);
    eventBus.on('connection.added', handleCanvasChange);
    eventBus.on('connection.removed', handleCanvasChange);

    return () => {
      eventBus.off('commandStack.changed', handleCanvasChange);
      eventBus.off('elements.changed', handleCanvasChange);
      eventBus.off('shape.added', handleCanvasChange);
      eventBus.off('shape.removed', handleCanvasChange);
      eventBus.off('connection.added', handleCanvasChange);
      eventBus.off('connection.removed', handleCanvasChange);
      modeler.destroy();
      modelerRef.current = null;
    };
  }, []);

  // Import XML into modeler when xml prop changes
  useEffect(() => {
    const importDiagram = async () => {
      if (!modelerRef.current) return;

      if (!xml) {
        isImportingRef.current = true;
        setHasDiagram(false);
        lastExportedXmlRef.current = null;
        try {
          modelerRef.current.clear();
        } catch (e) {
          console.warn('Canvas clear error:', e);
        } finally {
          setTimeout(() => {
            isImportingRef.current = false;
          }, 50);
        }
        if (onStatsUpdate) {
          onStatsUpdate({ tasks: 0, startEvents: 0, endEvents: 0, gateways: 0, sequenceFlows: 0, lanes: 0 });
        }
        return;
      }

      // If the incoming XML is identical to what canvas just exported, skip redundant re-import
      if (xml === lastExportedXmlRef.current) {
        return;
      }

      setLoading(true);
      setError(null);
      isImportingRef.current = true;
      try {
        await modelerRef.current.importXML(xml);
        lastExportedXmlRef.current = xml;
        setHasDiagram(true);
        const canvas = modelerRef.current.get('canvas');
        canvas.zoom('fit-viewport', 'auto');
        setZoomLevel(Math.round(canvas.zoom() * 100));
        calculateLiveStats();
      } catch (err) {
        console.error('Failed to import BPMN XML:', err);
        setError(err.message || 'Failed to render BPMN visual model.');
      } finally {
        setTimeout(() => {
          isImportingRef.current = false;
        }, 100);
        setLoading(false);
      }
    };

    importDiagram();
  }, [xml]);

  // Ensure diagram exists before manual creation
  const ensureDiagramExists = async () => {
    if (!modelerRef.current) return;
    if (!hasDiagram) {
      try {
        await modelerRef.current.importXML(EMPTY_BPMN_TEMPLATE);
        setHasDiagram(true);
        const canvas = modelerRef.current.get('canvas');
        canvas.zoom('fit-viewport', 'auto');
        setZoomLevel(100);
      } catch (err) {
        console.error('Error creating blank diagram:', err);
      }
    }
  };

  // Zoom / Viewport controls
  const handleZoomIn = () => {
    if (!modelerRef.current) return;
    const canvas = modelerRef.current.get('canvas');
    const newZoom = Math.min(canvas.zoom() + 0.15, 3.0);
    canvas.zoom(newZoom);
    setZoomLevel(Math.round(newZoom * 100));
  };

  const handleZoomOut = () => {
    if (!modelerRef.current) return;
    const canvas = modelerRef.current.get('canvas');
    const newZoom = Math.max(canvas.zoom() - 0.15, 0.2);
    canvas.zoom(newZoom);
    setZoomLevel(Math.round(newZoom * 100));
  };

  const handleResetZoom = () => {
    if (!modelerRef.current) return;
    const canvas = modelerRef.current.get('canvas');
    canvas.zoom(1.0);
    setZoomLevel(100);
  };

  const handleFitScreen = () => {
    if (!modelerRef.current) return;
    const canvas = modelerRef.current.get('canvas');
    canvas.zoom('fit-viewport', 'auto');
    setZoomLevel(Math.round(canvas.zoom() * 100));
  };

  const handleUndo = () => {
    if (!modelerRef.current) return;
    try {
      const commandStack = modelerRef.current.get('commandStack');
      if (commandStack.canUndo()) commandStack.undo();
    } catch (e) {}
  };

  const handleRedo = () => {
    if (!modelerRef.current) return;
    try {
      const commandStack = modelerRef.current.get('commandStack');
      if (commandStack.canRedo()) commandStack.redo();
    } catch (e) {}
  };

  // Expose modeling tools & export actions to parent via forwardRef
  useImperativeHandle(ref, () => ({
    // Tool activation from left rail
    triggerTool: async (toolType, event) => {
      await ensureDiagramExists();
      if (!modelerRef.current) return;

      const elementFactory = modelerRef.current.get('elementFactory');
      const create = modelerRef.current.get('create');
      const globalConnect = modelerRef.current.get('globalConnect');
      const handTool = modelerRef.current.get('handTool');
      const lassoTool = modelerRef.current.get('lassoTool');
      const spaceTool = modelerRef.current.get('spaceTool');

      if (toolType === 'sequenceFlow') {
        globalConnect.toggle();
      } else if (toolType === 'handTool') {
        handTool.toggle();
      } else if (toolType === 'lassoTool') {
        lassoTool.toggle();
      } else if (toolType === 'spaceTool') {
        spaceTool.toggle();
      } else if (toolType === 'createMenu') {
        const shape = elementFactory.createShape({ type: 'bpmn:Task' });
        create.start(event, shape);
      } else if (toolType) {
        const shape = elementFactory.createShape({ type: toolType });
        create.start(event, shape);
      }
    },

    // Get current XML
    getXml: async () => {
      if (!modelerRef.current) return xml || '';
      try {
        const { xml: currentXml } = await modelerRef.current.saveXML({ format: true });
        return currentXml;
      } catch (e) {
        return xml || '';
      }
    },

    // Download BPMN 2.0 XML file
    downloadBpmn: async () => {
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
    },

    // Download PNG Image
    downloadPng: async () => {
      if (!modelerRef.current) return;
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
      }
    },

    // Download PDF Document
    downloadPdf: async () => {
      if (!modelerRef.current) return;
      try {
        const { svg } = await modelerRef.current.saveSVG();
        const { dataUrl, width, height } = await svgToPng(svg);

        const isLandscape = width >= height;
        const pdf = new jsPDF({
          orientation: isLandscape ? 'landscape' : 'portrait',
          unit: 'pt',
          format: 'a4'
        });

        const pageWidth = pdf.internal.pageSize.getWidth();
        const pageHeight = pdf.internal.pageSize.getHeight();

        // Title banner
        pdf.setFont('helvetica', 'bold');
        pdf.setFontSize(13);
        pdf.setTextColor(30, 41, 59);
        pdf.text(processTitle || 'BPMN 2.0 Business Workflow', 36, 32);

        pdf.setFont('helvetica', 'normal');
        pdf.setFontSize(8);
        pdf.setTextColor(100, 116, 139);
        pdf.text(`OMG BPMN 2.0 Standard Diagram • Exported on ${new Date().toLocaleDateString()}`, 36, 46);

        // Center diagram on page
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
      }
    },

    // Clear canvas
    clear: () => {
      isImportingRef.current = true;
      setHasDiagram(false);
      lastExportedXmlRef.current = null;
      if (modelerRef.current) {
        try {
          modelerRef.current.clear();
        } catch (e) {
          console.warn('Canvas clear error:', e);
        }
      }
      setTimeout(() => {
        isImportingRef.current = false;
      }, 50);
      if (onStatsUpdate) {
        onStatsUpdate({ tasks: 0, startEvents: 0, endEvents: 0, gateways: 0, sequenceFlows: 0, lanes: 0 });
      }
    },

    // Get live element stats
    getStats: calculateLiveStats
  }));

  return (
    <div className="relative flex-1 h-full w-full bg-white dark:bg-[#0b0f19] overflow-hidden select-none">
      
      {/* 1. DOTTED GRID BPMN CANVAS */}
      <div 
        ref={containerRef}
        className="w-full h-full bpmn-canvas-wrapper"
      />

      {/* 2. MINIMAL EMPTY STATE (When no diagram is present) */}
      {!hasDiagram && !loading && (
        <div className="absolute inset-0 pointer-events-none flex flex-col items-center justify-center p-6 text-center z-10">
          
          {/* Dashed Rounded Rectangle with Cursor Pointer Illustration */}
          <div className="w-16 h-16 rounded-xl border-2 border-dashed border-slate-300 dark:border-slate-700 bg-slate-50/50 dark:bg-slate-900/50 flex items-center justify-center relative mb-4 shadow-2xs">
            <svg 
              className="w-6 h-6 text-slate-400 dark:text-slate-500" 
              viewBox="0 0 24 24" 
              fill="none" 
              stroke="currentColor" 
              strokeWidth="1.75" 
              strokeLinecap="round" 
              strokeLinejoin="round"
            >
              <path d="M3 3l7.07 16.97 2.51-7.39 7.39-2.51L3 3z" />
              <path d="M13 13l6 6" />
            </svg>
          </div>

          <h3 className="text-base sm:text-lg font-bold text-slate-900 dark:text-white tracking-tight">
            Your BPMN diagram will appear here
          </h3>

          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1.5 max-w-md leading-relaxed">
            Describe a process in the AI chat to generate a BPMN diagram,<br />
            or use the tools on the left to create or edit manually.
          </p>

        </div>
      )}

      {/* 3. LOADING OVERLAY */}
      {loading && (
        <div className="absolute inset-0 z-30 bg-white/75 dark:bg-[#0b0f19]/75 backdrop-blur-2xs flex flex-col items-center justify-center gap-2.5">
          <RefreshCw className="w-7 h-7 text-[#007074] dark:text-[#2dd4bf] animate-spin" />
          <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">
            Rendering interactive BPMN model...
          </span>
        </div>
      )}

      {/* 4. ERROR OVERLAY */}
      {error && (
        <div className="absolute top-4 left-1/2 -translate-x-1/2 z-30 max-w-md w-full p-3 rounded-xl bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-900 text-rose-700 dark:text-rose-300 text-xs flex items-center gap-2 shadow-lg">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span className="flex-1">{error}</span>
          <button onClick={() => setError(null)} className="p-1 text-rose-500 hover:text-rose-800">✕</button>
        </div>
      )}

      {/* 5. BOTTOM-LEFT FLOATING CANVAS CONTROLS */}
      <div className="absolute bottom-4 left-4 z-20 flex items-center rounded-xl border border-slate-200/90 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-lg shadow-slate-900/5 p-1 text-slate-600 dark:text-slate-300 text-xs">
        
        {/* Zoom Out */}
        <button
          type="button"
          onClick={handleZoomOut}
          title="Zoom Out"
          className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white transition cursor-pointer"
        >
          <ZoomOut className="w-4 h-4" />
        </button>

        {/* Zoom Level Indicator / Reset */}
        <button
          type="button"
          onClick={handleResetZoom}
          title="Reset Zoom to 100%"
          className="px-2 py-1 font-mono text-[11px] font-medium hover:bg-slate-100 dark:hover:bg-slate-800 rounded-md transition cursor-pointer"
        >
          {zoomLevel}%
        </button>

        {/* Zoom In */}
        <button
          type="button"
          onClick={handleZoomIn}
          title="Zoom In"
          className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white transition cursor-pointer"
        >
          <ZoomIn className="w-4 h-4" />
        </button>

        {/* Separator */}
        <div className="h-4 w-px bg-slate-200 dark:bg-slate-800 mx-1" />

        {/* Fit to Screen */}
        <button
          type="button"
          onClick={handleFitScreen}
          title="Fit Diagram to Viewport"
          className="inline-flex items-center gap-1 px-2 py-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200 text-xs font-medium transition cursor-pointer"
        >
          <Maximize2 className="w-3.5 h-3.5" />
          <span className="hidden sm:inline">Fit to screen</span>
        </button>

        {/* Separator */}
        <div className="h-4 w-px bg-slate-200 dark:bg-slate-800 mx-1" />

        {/* Undo */}
        <button
          type="button"
          onClick={handleUndo}
          title="Undo (Ctrl+Z)"
          className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white transition cursor-pointer"
        >
          <Undo2 className="w-3.5 h-3.5" />
        </button>

        {/* Redo */}
        <button
          type="button"
          onClick={handleRedo}
          title="Redo (Ctrl+Y)"
          className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white transition cursor-pointer"
        >
          <Redo2 className="w-3.5 h-3.5" />
        </button>

      </div>

    </div>
  );
});

export default BpmnCanvasWorkspace;
