import { useState, useRef, useEffect, useCallback } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  Send, Loader2, Bot, User, FileText, ArrowUpRight,
  BookOpen, Clock, Sparkles, ChevronDown, Trash2
} from 'lucide-react';
import { api } from '../api/client';
import { useChat, type Message } from '../contexts/ChatContext';
import type { SourceInfo, Document } from '../types';

function SourceCard({ source }: { source: SourceInfo }) {
  const [expanded, setExpanded] = useState(false);
  return (
    <div className="bg-keylime-wash/60 rounded-nav p-3 border border-border-grey/50">
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center gap-2 text-left"
      >
        <FileText className="w-4 h-4 text-forest-green shrink-0" />
        <span className="text-sm font-medium text-ink-text truncate flex-1">
          {source.doc_name}
        </span>
        <span className="text-xs text-dark-charcoal/50">第{source.page}页</span>
        <span className="text-xs font-medium text-forest-green ml-1">
          {(source.score * 100).toFixed(0)}%
        </span>
        <ChevronDown className={`w-3.5 h-3.5 text-dark-charcoal/40 transition-transform ${expanded ? 'rotate-180' : ''}`} />
      </button>
      {expanded && (
        <div className="mt-2 pt-2 border-t border-border-grey/50">
          <p className="text-xs text-dark-charcoal/80 leading-relaxed whitespace-pre-wrap">
            {source.highlight || '（无原文片段）'}
          </p>
        </div>
      )}
    </div>
  );
}

export default function Chat() {
  const { messages, setMessages, clearMessages } = useChat();
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [docFilter, setDocFilter] = useState<string>('');
  const [documents, setDocuments] = useState<Document[]>([]);
  const [stats, setStats] = useState({ total_documents: 0, total_companies: 0 });
  const messagesContainerRef = useRef<HTMLDivElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const isNearBottomRef = useRef(true);
  const prevMessagesLenRef = useRef(messages.length);

  const loadStats = useCallback(async () => {
    try {
      const data = await api.stats.overview();
      setStats(data);
    } catch (e) { /* ignore */ }
  }, []);

  const loadDocuments = useCallback(async () => {
    try {
      const data = await api.files.list({ status: 'completed', page_size: 100 });
      setDocuments(data.items);
    } catch (e) { /* ignore */ }
  }, []);

  useEffect(() => { loadStats(); loadDocuments(); }, [loadStats, loadDocuments]);

  // Smart scroll: only auto-scroll if user is near bottom, or a brand-new message was added
  useEffect(() => {
    const el = messagesContainerRef.current;
    if (!el) return;

    const newMessageAdded = messages.length > prevMessagesLenRef.current;
    prevMessagesLenRef.current = messages.length;

    if (isNearBottomRef.current || newMessageAdded) {
      // Use requestAnimationFrame to scroll after render
      requestAnimationFrame(() => {
        el.scrollTop = el.scrollHeight;
      });
    }
  }, [messages]);

  const handleScroll = () => {
    const el = messagesContainerRef.current;
    if (!el) return;
    const threshold = 150;
    isNearBottomRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < threshold;
  };

  const handleSubmit = async () => {
    if (!input.trim() || isLoading) return;

    const userMessage: Message = {
      id: Date.now().toString(),
      role: 'user',
      content: input.trim(),
    };

    setMessages(prev => [...prev, userMessage]);
    setInput('');
    setIsLoading(true);

    const assistantId = (Date.now() + 1).toString();
    let streamedContent = '';
    let streamedSources: SourceInfo[] = [];

    // Create placeholder message for streaming
    setMessages(prev => [...prev, {
      id: assistantId,
      role: 'assistant',
      content: '',
      isStreaming: true,
    }]);

    try {
      const es = api.query.stream({
        query: userMessage.content,
        doc_ids: docFilter ? [docFilter] : undefined,
        top_k: 5,
      });

      await new Promise<void>((resolve, reject) => {
        es.addEventListener('token', (event: MessageEvent) => {
          streamedContent += event.data;
          setMessages(prev => prev.map(m =>
            m.id === assistantId
              ? { ...m, content: streamedContent, isStreaming: true }
              : m
          ));
        });

        es.addEventListener('sources', (event: MessageEvent) => {
          try {
            streamedSources = JSON.parse(event.data);
            setMessages(prev => prev.map(m =>
              m.id === assistantId
                ? { ...m, sources: streamedSources }
                : m
            ));
          } catch {
            // ignore parse error
          }
        });

        es.addEventListener('done', () => {
          es.close();
          resolve();
        });

        es.onerror = () => {
          es.close();
          reject(new Error('SSE连接失败'));
        };
      });

      // Finalize message
      setMessages(prev => prev.map(m =>
        m.id === assistantId
          ? { ...m, isStreaming: false, sources: streamedSources }
          : m
      ));
    } catch (e: any) {
      setMessages(prev => prev.filter(m => m.id !== assistantId));
      const errorMessage: Message = {
        id: (Date.now() + 2).toString(),
        role: 'assistant',
        content: `抱歉，查询失败：${e.message}`,
      };
      setMessages(prev => [...prev, errorMessage]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const suggestedQuestions = [
    '贵州茅台2024年净利润是多少？',
    '对比茅台和五粮液的毛利率',
    '白酒行业有哪些主要风险？',
    '半导体行业目前处于周期什么位置？',
  ];

  return (
    <div className="max-w-5xl mx-auto px-6 py-8 h-[calc(100vh-64px)] flex flex-col">
      {/* Header */}
      <div className="mb-6 flex items-start justify-between">
        <div>
          <div className="flex items-center gap-3 mb-2">
            <Sparkles className="w-6 h-6 text-forest-green" />
            <h1 className="text-2xl font-semibold text-ink-text font-display">智能问答</h1>
          </div>
          <p className="text-dark-charcoal/70 text-sm">
            已加载 {stats.total_documents} 篇文档，覆盖 {stats.total_companies} 家公司
            {stats.total_documents === 0 && ' · 请先上传文档'}
          </p>
        </div>
        {messages.length > 0 && (
          <button
            onClick={clearMessages}
            className="flex items-center gap-1.5 px-3 py-1.5 text-sm text-dark-charcoal/60 hover:text-crimson-red hover:bg-crimson-red/10 rounded-nav transition-all"
            title="清空对话"
          >
            <Trash2 className="w-4 h-4" />
            清空
          </button>
        )}
      </div>

      {/* Messages */}
      <div
        ref={messagesContainerRef}
        onScroll={handleScroll}
        className="flex-1 overflow-y-auto mb-6 space-y-6 pr-2"
      >
        {messages.length === 0 && (
          <div className="text-center py-16">
            <div className="bg-mint-glaze/40 w-20 h-20 rounded-full flex items-center justify-center mx-auto mb-6">
              <Bot className="w-10 h-10 text-forest-green" />
            </div>
            <h2 className="text-xl font-semibold text-ink-text mb-2">你可以这样提问</h2>
            <div className="flex flex-wrap justify-center gap-3 max-w-lg mx-auto mt-6">
              {suggestedQuestions.map((q, i) => (
                <button
                  key={i}
                  onClick={() => setInput(q)}
                  className="px-4 py-2.5 bg-white border border-border-grey rounded-card text-sm text-dark-charcoal hover:border-forest-green hover:bg-mint-kiss/20 transition-all text-left"
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`animate-fade-in flex gap-4 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
          >
            {msg.role === 'assistant' && (
              <div className="w-9 h-9 rounded-full bg-mint-glaze flex items-center justify-center shrink-0">
                <Bot className="w-5 h-5 text-forest-green" />
              </div>
            )}
            <div className={`max-w-[80%] ${msg.role === 'user' ? 'order-1' : ''}`}>
              {/* Sources — shown BEFORE answer text */}
              {msg.sources && msg.sources.length > 0 && (
                <div className="mb-3 space-y-2">
                  <p className="text-xs font-semibold text-dark-charcoal/60 flex items-center gap-1.5">
                    <BookOpen className="w-3.5 h-3.5" />
                    信息来源 ({msg.sources.length})
                  </p>
                  <div className="space-y-2">
                    {msg.sources.map((source, i) => (
                      <SourceCard key={i} source={source} />
                    ))}
                  </div>
                </div>
              )}

              {/* Retrieval loading indicator — shown while sources not yet arrived */}
              {msg.role === 'assistant' && msg.isStreaming && (!msg.sources || msg.sources.length === 0) && msg.content === '' && (
                <div className="mb-3 flex items-center gap-2 text-xs text-dark-charcoal/50">
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  正在检索相关文档...
                </div>
              )}

              <div
                className={`
                  rounded-card px-5 py-4 text-sm leading-relaxed
                  ${msg.role === 'user'
                    ? 'bg-forest-green text-cream-canvas whitespace-pre-wrap'
                    : 'bg-white border border-border-grey text-ink-text'
                  }
                `}
              >
                {msg.role === 'user' ? (
                  msg.content
                ) : (
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm]}
                    components={{
                      p: ({ children }) => <p className="mb-3 last:mb-0">{children}</p>,
                      h1: ({ children }) => <h1 className="text-lg font-bold mt-4 mb-2 text-ink-text">{children}</h1>,
                      h2: ({ children }) => <h2 className="text-base font-semibold mt-3 mb-2 text-ink-text">{children}</h2>,
                      h3: ({ children }) => <h3 className="text-sm font-semibold mt-2 mb-1 text-ink-text">{children}</h3>,
                      ul: ({ children }) => <ul className="list-disc pl-5 mb-3 space-y-1">{children}</ul>,
                      ol: ({ children }) => <ol className="list-decimal pl-5 mb-3 space-y-1">{children}</ol>,
                      li: ({ children }) => <li className="text-sm">{children}</li>,
                      strong: ({ children }) => <strong className="font-semibold text-ink-text">{children}</strong>,
                      em: ({ children }) => <em className="italic">{children}</em>,
                      code: ({ children, className }) => {
                        const isInline = !className;
                        return isInline ? (
                          <code className="bg-mint-glaze/60 px-1.5 py-0.5 rounded text-xs font-mono text-forest-green">{children}</code>
                        ) : (
                          <pre className="bg-ink-text/5 rounded-nav p-3 my-3 overflow-x-auto">
                            <code className="text-xs font-mono text-dark-charcoal leading-relaxed">{children}</code>
                          </pre>
                        );
                      },
                      table: ({ children }) => (
                        <div className="overflow-x-auto my-3">
                          <table className="w-full text-xs border-collapse border border-border-grey rounded-nav">
                            {children}
                          </table>
                        </div>
                      ),
                      thead: ({ children }) => <thead className="bg-mint-glaze/40">{children}</thead>,
                      th: ({ children }) => <th className="border border-border-grey px-3 py-2 text-left font-semibold text-ink-text">{children}</th>,
                      td: ({ children }) => <td className="border border-border-grey px-3 py-2 text-dark-charcoal">{children}</td>,
                      tr: ({ children }) => <tr className="even:bg-cream-canvas/50">{children}</tr>,
                      blockquote: ({ children }) => (
                        <blockquote className="border-l-3 border-forest-green pl-3 py-1 my-3 bg-mint-glaze/20 rounded-r-nav text-dark-charcoal/80">
                          {children}
                        </blockquote>
                      ),
                      hr: () => <hr className="my-4 border-border-grey/50" />,
                      a: ({ children, href }) => (
                        <a href={href} target="_blank" rel="noopener noreferrer" className="text-forest-green hover:underline">
                          {children}
                        </a>
                      ),
                    }}
                  >
                    {msg.content}
                  </ReactMarkdown>
                )}
              </div>

              {/* Query info */}
              {msg.queryInfo && (
                <div className="mt-2 flex items-center gap-3 text-xs text-dark-charcoal/40">
                  <span className="flex items-center gap-1">
                    <Clock className="w-3 h-3" />
                    检索 {msg.queryInfo.retrieval_time_ms}ms · 生成 {msg.queryInfo.llm_time_ms}ms
                  </span>
                </div>
              )}
            </div>
            {msg.role === 'user' && (
              <div className="w-9 h-9 rounded-full bg-forest-green/10 flex items-center justify-center shrink-0 order-2">
                <User className="w-5 h-5 text-forest-green" />
              </div>
            )}
          </div>
        ))}

        {isLoading && (
          <div className="flex gap-4 animate-fade-in">
            <div className="w-9 h-9 rounded-full bg-mint-glaze flex items-center justify-center shrink-0">
              <Bot className="w-5 h-5 text-forest-green" />
            </div>
            <div className="bg-white border border-border-grey rounded-card px-5 py-4">
              <div className="flex items-center gap-2">
                <Loader2 className="w-4 h-4 text-forest-green animate-spin" />
                <span className="text-sm text-dark-charcoal">正在思考和检索...</span>
              </div>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Input Area */}
      <div className="bg-white rounded-card border border-border-grey p-4 shadow-sm">
        <div className="flex items-center gap-3 mb-3">
          <select
            value={docFilter}
            onChange={(e) => setDocFilter(e.target.value)}
            className="text-sm px-3 py-1.5 rounded-nav border border-border-grey bg-cream-canvas text-dark-charcoal hover:border-forest-green transition-colors"
          >
            <option value="">全部文档</option>
            {documents.map(doc => (
              <option key={doc.id} value={doc.id}>{doc.original_name}</option>
            ))}
          </select>
        </div>
        <div className="flex gap-3">
          <textarea
            ref={inputRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="输入问题，如：贵州茅台2024年净利润是多少？"
            className="flex-1 input-field resize-none min-h-[52px] max-h-[120px] py-3"
            rows={1}
            disabled={isLoading}
          />
          <button
            onClick={handleSubmit}
            disabled={!input.trim() || isLoading}
            className={`
              btn-primary px-5 flex items-center gap-2 shrink-0 self-end
              ${(!input.trim() || isLoading) ? 'opacity-50 cursor-not-allowed' : ''}
            `}
          >
            {isLoading ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Send className="w-4 h-4" />
            )}
            发送
          </button>
        </div>
      </div>
    </div>
  );
}
