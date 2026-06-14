/**
 * DevBot — a developer-focused AI assistant that lives in the DevLab page.
 * 
 * Unlike the global SprintForge assistant (which focuses on sprint planning,
 * capacity, and work items), DevBot helps with code review, best practices,
 * security analysis, PR feedback, and documentation generation.
 * 
 * Anchored to the bottom-right of the page, it slides out a chat panel when
 * clicked and can expand to fullscreen with conversation history.
 */
import { useState } from 'react';
import { Bot, Code2, Maximize2, Minimize2, X } from 'lucide-react';
import ProjectAssistant from '@/components/sprint/ProjectAssistant';
import { DEVBOT_WELCOME } from '@/lib/AssistantChat';

export default function DevBot() {
  const [open, setOpen] = useState(false);
  const [expanded, setExpanded] = useState(false);

  return (
    <>
      <div className="devbot-container">
        <button
          className={`devbot-button ${open || expanded ? 'is-open' : ''}`}
          onClick={() => {
            if (expanded) return;
            setOpen((v) => !v);
          }}
          title={open ? 'Hide DevBot' : 'Ask DevBot'}
          aria-label="Toggle DevBot"
        >
          {open || expanded ? <X size={20} /> : <Code2 size={20} />}
          {!open && !expanded && <span className="devbot-pulse" aria-hidden="true" />}
          {!open && !expanded && (
            <span className="devbot-tooltip">Ask DevBot</span>
          )}
        </button>

        {open && !expanded && (
          <div className="devbot-panel" role="dialog" aria-label="DevBot">
            <div className="devbot-panel-header">
              <div className="devbot-panel-title">
                <Bot size={14} className="devbot-icon" />
                <span>DevBot</span>
              </div>
              <div className="devbot-panel-actions">
                <button
                  className="devbot-action-btn"
                  onClick={() => {
                    setExpanded(true);
                    setOpen(false);
                  }}
                  title="Expand to full screen"
                  aria-label="Expand DevBot"
                >
                  <Maximize2 size={14} />
                </button>
                <button
                  className="devbot-action-btn"
                  onClick={() => setOpen(false)}
                  title="Close"
                  aria-label="Close DevBot"
                >
                  <X size={14} />
                </button>
              </div>
            </div>
            <div className="devbot-panel-body">
              <ProjectAssistant title="DevBot" welcomeMessage={DEVBOT_WELCOME} knowledgeTone="devbot" />
            </div>
          </div>
        )}
      </div>

      {expanded && (
        <div
          className="devbot-fullscreen"
          role="dialog"
          aria-modal="true"
          aria-label="DevBot — full screen"
        >
          <div
            className="devbot-fullscreen-backdrop"
            onClick={() => setExpanded(false)}
          />
          <div className="devbot-fullscreen-card">
            <div className="devbot-fullscreen-actions">
              <button
                className="devbot-action-btn"
                onClick={() => {
                  setExpanded(false);
                  setOpen(true);
                }}
                title="Collapse to popover"
                aria-label="Collapse DevBot"
              >
                <Minimize2 size={14} />
              </button>
              <button
                className="devbot-action-btn"
                onClick={() => setExpanded(false)}
                title="Close"
                aria-label="Close DevBot"
              >
                <X size={14} />
              </button>
            </div>
            <ProjectAssistant title="DevBot" welcomeMessage={DEVBOT_WELCOME} knowledgeTone="devbot" fullscreen />
          </div>
        </div>
      )}
    </>
  );
}
