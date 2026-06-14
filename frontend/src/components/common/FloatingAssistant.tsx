import { useState } from 'react';
import { Bot, Maximize2, Minimize2, X } from 'lucide-react';
import ProjectAssistant from '@/components/sprint/ProjectAssistant';

/**
 * App-wide floating chatbot. Anchored to the top-right of the viewport
 * (just below the global header). Hovering the icon plays a glow + wave
 * animation and reveals a tooltip; clicking expands the full Project
 * Assistant chat panel downward. A maximize button opens a full-screen
 * view that includes the per-user conversation history sidebar.
 *
 * Mounted once in App.tsx so the manager can summon the assistant from
 * any page (Developer, Sprint, Executive) without it stealing layout
 * space when not in use.
 */
export default function FloatingAssistant() {
  const [open, setOpen] = useState(false);
  const [expanded, setExpanded] = useState(false);

  return (
    <>
      <div className="fab-assistant">
        <button
          className={`fab-button ${open || expanded ? 'is-open' : ''}`}
          onClick={() => {
            if (expanded) return; // keep button stable while modal is open
            setOpen((v) => !v);
          }}
          title={open ? 'Hide assistant' : 'Ask the Project Assistant'}
          aria-label="Toggle Project Assistant"
        >
          {open || expanded ? <X size={20} /> : <Bot size={20} />}
          {!open && !expanded && <span className="fab-pulse" aria-hidden="true" />}
          {!open && !expanded && (
            <span className="fab-tooltip">Ask the Project Assistant</span>
          )}
        </button>

        {open && !expanded && (
          <div className="fab-panel" role="dialog" aria-label="Project Assistant">
            <div className="fab-panel-actions">
              <button
                className="fab-close"
                onClick={() => {
                  setExpanded(true);
                  setOpen(false);
                }}
                title="Expand to full screen"
                aria-label="Expand assistant"
              >
                <Maximize2 size={14} />
              </button>
              <button
                className="fab-close"
                onClick={() => setOpen(false)}
                title="Close"
                aria-label="Close assistant"
              >
                <X size={14} />
              </button>
            </div>
            <ProjectAssistant />
          </div>
        )}
      </div>

      {expanded && (
        <div
          className="fab-fullscreen"
          role="dialog"
          aria-modal="true"
          aria-label="Project Assistant — full screen"
        >
          <div
            className="fab-fullscreen-backdrop"
            onClick={() => setExpanded(false)}
          />
          <div className="fab-fullscreen-card">
            <div className="fab-fullscreen-actions">
              <button
                className="fab-close"
                onClick={() => {
                  setExpanded(false);
                  setOpen(true);
                }}
                title="Collapse to popover"
                aria-label="Collapse assistant"
              >
                <Minimize2 size={14} />
              </button>
              <button
                className="fab-close"
                onClick={() => setExpanded(false)}
                title="Close"
                aria-label="Close assistant"
              >
                <X size={14} />
              </button>
            </div>
            <ProjectAssistant fullscreen />
          </div>
        </div>
      )}
    </>
  );
}
