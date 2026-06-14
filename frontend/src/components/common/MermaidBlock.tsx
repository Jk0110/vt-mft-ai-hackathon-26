import { useEffect, useRef } from 'react';
import mermaid from 'mermaid';

let initialised = false;

/**
 * Repair the most common invalid Mermaid emitted by LLMs:
 * - `<br>` → `<br/>` (Mermaid only accepts the self-closing form)
 * - node labels containing parentheses / special chars are wrapped in quotes
 *   so `A[Foo (bar.py)]` becomes `A["Foo (bar.py)"]`.
 */
function sanitizeChart(chart: string): string {
  let s = chart.replace(/<br\s*>/gi, '<br/>');
  // Quote square-bracket labels that contain () and aren't already quoted.
  s = s.replace(/\[([^\]"]*[()][^\]]*)\]/g, (_m, inner) => `["${String(inner).replace(/"/g, "'")}"]`);
  return s;
}

export default function MermaidBlock({ chart }: { chart: string }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!initialised) {
      mermaid.initialize({
        startOnLoad: false,
        suppressErrorRendering: true, // do not inject the "Syntax error" watermark SVG
        theme: 'dark',
        themeVariables: {
          primaryColor: '#1b2347',
          primaryTextColor: '#f1f5ff',
          primaryBorderColor: '#6366f1',
          lineColor: '#8794c2',
          secondaryColor: '#202a55',
          tertiaryColor: '#11172e',
        },
      });
      initialised = true;
    }

    const source = sanitizeChart(chart);
    const id = `mmd-${Math.random().toString(36).slice(2, 9)}`;

    const renderFallback = () => {
      if (ref.current) {
        ref.current.innerHTML = '';
        const pre = document.createElement('pre');
        pre.className = 'code-block';
        pre.textContent = chart;
        ref.current.appendChild(pre);
      }
    };

    mermaid
      .render(id, source)
      .then(({ svg }) => {
        if (ref.current) ref.current.innerHTML = svg;
      })
      .catch(() => {
        // Remove any orphan node Mermaid may have appended, then show raw code.
        document.getElementById(id)?.remove();
        document.getElementById(`d${id}`)?.remove();
        renderFallback();
      });
  }, [chart]);

  return <div className="mermaid" ref={ref} />;
}
