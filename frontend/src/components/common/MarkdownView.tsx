import MermaidBlock from './MermaidBlock';

interface Props {
  markdown: string;
}

/**
 * Lightweight Markdown renderer focussed on the subset Wikify produces:
 * headings, paragraphs, bullet lists, fenced code blocks, and Mermaid blocks.
 * We render Mermaid via the dedicated component and pass everything else as
 * pre-formatted text. For a richer renderer swap in `react-markdown`.
 */
export default function MarkdownView({ markdown }: Props) {
  const blocks = parse(markdown);
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      {blocks.map((b, i) => {
        if (b.kind === 'mermaid') return <MermaidBlock key={i} chart={b.value} />;
        if (b.kind === 'code') return <pre key={i} className="code-block">{b.value}</pre>;
        return (
          <div
            key={i}
            style={{ whiteSpace: 'pre-wrap', lineHeight: 1.65, fontSize: 14 }}
            dangerouslySetInnerHTML={{ __html: renderInline(b.value) }}
          />
        );
      })}
    </div>
  );
}

type Block =
  | { kind: 'text'; value: string }
  | { kind: 'mermaid'; value: string }
  | { kind: 'code'; value: string };

function parse(md: string): Block[] {
  const blocks: Block[] = [];
  const lines = md.split('\n');
  let buf: string[] = [];
  let mode: 'text' | 'mermaid' | 'code' = 'text';

  const flush = () => {
    if (!buf.length) return;
    blocks.push({ kind: mode, value: buf.join('\n') });
    buf = [];
  };

  for (const line of lines) {
    if (line.trim().startsWith('```mermaid')) {
      flush();
      mode = 'mermaid';
      continue;
    }
    if (line.trim().startsWith('```')) {
      if (mode === 'mermaid' || mode === 'code') {
        flush();
        mode = 'text';
      } else {
        flush();
        mode = 'code';
      }
      continue;
    }
    buf.push(line);
  }
  flush();
  return blocks;
}

function renderInline(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/^### (.*)$/gm, '<h3 style="margin:8px 0;font-size:15px;">$1</h3>')
    .replace(/^## (.*)$/gm, '<h2 style="margin:10px 0;font-size:18px;">$1</h2>')
    .replace(/^# (.*)$/gm, '<h1 style="margin:14px 0;font-size:22px;">$1</h1>')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.+?)\*/g, '<em>$1</em>')
    .replace(/`([^`]+)`/g, '<code style="background:#eef2ff;color:#3730a3;padding:1px 6px;border-radius:4px;font-weight:600;font-style:italic;">$1</code>')
    .replace(/^- (.*)$/gm, '• $1');
}
