import { useState, useEffect, useRef, useCallback } from 'react';
import {
  Folder, FolderOpen, ChevronRight, ChevronDown, Upload, Search,
  Trash2, Move, Tag, FileText, CheckSquare, Square, Loader2,
  CheckCircle2, AlertCircle, Clock, X, Plus, MoreHorizontal
} from 'lucide-react';
import { api, formatFileSize, formatDate } from '../api/client';
import type { Folder as FolderType, Document, Tag as TagType } from '../types';

function FolderTreeItem({
  folder, level, selectedId, onSelect, onToggle, expanded, onDelete
}: {
  folder: FolderType;
  level: number;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  onToggle: (id: string) => void;
  expanded: Set<string>;
  onDelete: (id: string) => void;
}) {
  const hasChildren = folder.children && folder.children.length > 0;
  const isExpanded = expanded.has(folder.id);

  return (
    <div>
      <div
        className={`
          w-full flex items-center gap-2 px-3 py-2 rounded-nav text-sm transition-all group
          ${selectedId === folder.id
            ? 'bg-forest-green text-cream-canvas'
            : 'text-dark-charcoal hover:bg-mint-kiss/40'
          }
        `}
        style={{ paddingLeft: `${12 + level * 16}px` }}
      >
        {hasChildren ? (
          <button
            onClick={(e) => { e.stopPropagation(); onToggle(folder.id); }}
            className={`p-0.5 rounded ${selectedId === folder.id ? 'hover:bg-white/20' : 'hover:bg-mint-kiss/60'}`}
          >
            {isExpanded
              ? <ChevronDown className="w-3.5 h-3.5" />
              : <ChevronRight className="w-3.5 h-3.5" />
            }
          </button>
        ) : (
          <span className="w-4" />
        )}
        <button
          onClick={() => onSelect(folder.id)}
          className="flex items-center gap-2 flex-1 min-w-0"
        >
          {selectedId === folder.id
            ? <FolderOpen className="w-4 h-4 shrink-0" />
            : <Folder className="w-4 h-4 shrink-0" />
          }
          <span className="truncate text-left">{folder.name}</span>
          <span className="text-xs opacity-60 shrink-0">{folder.doc_count}</span>
        </button>
        <button
          onClick={(e) => { e.stopPropagation(); onDelete(folder.id); }}
          className={`p-1 rounded opacity-0 group-hover:opacity-100 transition-opacity ${selectedId === folder.id ? 'hover:bg-white/20 text-cream-canvas' : 'hover:bg-red-100 text-red-500'}`}
          title="删除文件夹"
        >
          <Trash2 className="w-3 h-3" />
        </button>
      </div>
      {hasChildren && isExpanded && (
        <div>
          {folder.children.map(child => (
            <FolderTreeItem
              key={child.id}
              folder={child}
              level={level + 1}
              selectedId={selectedId}
              onSelect={onSelect}
              onToggle={onToggle}
              expanded={expanded}
              onDelete={onDelete}
            />
          ))}
        </div>
      )}
    </div>
  );
}

export default function FileManager() {
  const [folders, setFolders] = useState<FolderType[]>([]);
  const [documents, setDocuments] = useState<Document[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize] = useState(20);
  const [selectedFolder, setSelectedFolder] = useState<string | null>(null);
  const [searchKeyword, setSearchKeyword] = useState('');
  const [selectedFiles, setSelectedFiles] = useState<Set<string>>(new Set());
  const [expandedFolders, setExpandedFolders] = useState<Set<string>>(new Set());
  const [isUploading, setIsUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [showNewFolder, setShowNewFolder] = useState(false);
  const [newFolderName, setNewFolderName] = useState('');
  const [newFolderParent, setNewFolderParent] = useState<string | undefined>();
  const [showMoveDialog, setShowMoveDialog] = useState(false);
  const [moveTarget, setMoveTarget] = useState<string>('');
  const [tags, setTags] = useState<TagType[]>([]);
  const [showTagDialog, setShowTagDialog] = useState(false);
  const [selectedTags, setSelectedTags] = useState<string[]>([]);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [statusFilter, setStatusFilter] = useState<string>('');

  const findFolderById = (list: FolderType[], id: string): FolderType | null => {
    for (const f of list) {
      if (f.id === id) return f;
      if (f.children) {
        const found = findFolderById(f.children, id);
        if (found) return found;
      }
    }
    return null;
  };

  const handleDeleteFolder = async (folderId: string) => {
    const folder = findFolderById(folders, folderId);
    if (!folder) return;
    const msg = folder.children?.length
      ? `确定删除文件夹 "${folder.name}" 吗？其中的子文件夹会被一并删除，文件将移入未分类。`
      : `确定删除文件夹 "${folder.name}" 吗？其中的文件将移入未分类。`;
    if (!confirm(msg)) return;
    try {
      await api.folders.delete(folderId);
      if (selectedFolder === folderId) setSelectedFolder(null);
      loadFolders();
      loadDocuments();
    } catch (e: any) {
      alert('删除失败: ' + e.message);
    }
  };

  // Preview states
  const [previewDoc, setPreviewDoc] = useState<Document | null>(null);
  const [previewData, setPreviewData] = useState<any>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewPage, setPreviewPage] = useState<number>(0);
  const [previewPages, setPreviewPages] = useState<number[]>([]);

  const loadFolders = useCallback(async () => {
    try {
      const data = await api.folders.list();
      setFolders(data);
    } catch (e) {
      console.error('Failed to load folders:', e);
    }
  }, []);

  const loadDocuments = useCallback(async () => {
    try {
      const data = await api.files.list({
        folder_id: selectedFolder || undefined,
        status: statusFilter || undefined,
        keyword: searchKeyword || undefined,
        page,
        page_size: pageSize,
      });
      setDocuments(data.items);
      setTotal(data.total);
    } catch (e) {
      console.error('Failed to load documents:', e);
    }
  }, [selectedFolder, searchKeyword, page, pageSize, statusFilter]);

  const loadTags = useCallback(async () => {
    try {
      const data = await api.tags.list();
      setTags(data);
    } catch (e) {
      console.error('Failed to load tags:', e);
    }
  }, []);

  useEffect(() => { loadFolders(); loadTags(); }, [loadFolders, loadTags]);
  useEffect(() => { loadDocuments(); }, [loadDocuments]);

  // Polling for parsing status
  useEffect(() => {
    const interval = setInterval(() => {
      const hasPending = documents.some(d => d.status === 'pending' || d.status === 'parsing');
      if (hasPending) loadDocuments();
    }, 3000);
    return () => clearInterval(interval);
  }, [documents, loadDocuments]);

  const handleUpload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setIsUploading(true);
    try {
      const fileArray = Array.from(files);
      if (fileArray.length === 1) {
        await api.files.upload(fileArray[0], selectedFolder || undefined);
      } else {
        await api.files.batchUpload(fileArray, selectedFolder || undefined);
      }
      loadDocuments();
      loadFolders();
    } catch (e: any) {
      alert('上传失败: ' + e.message);
    } finally {
      setIsUploading(false);
    }
  };

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    handleUpload(e.dataTransfer.files);
  }, [selectedFolder]);

  const toggleFileSelection = (id: string) => {
    setSelectedFiles(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const selectAll = () => {
    if (selectedFiles.size === documents.length) {
      setSelectedFiles(new Set());
    } else {
      setSelectedFiles(new Set(documents.map(d => d.id)));
    }
  };

  const handleDelete = async () => {
    if (!selectedFiles.size || !confirm(`确定删除 ${selectedFiles.size} 个文件吗？`)) return;
    try {
      await api.files.batchDelete(Array.from(selectedFiles));
      setSelectedFiles(new Set());
      loadDocuments();
      loadFolders();
    } catch (e: any) {
      alert('删除失败: ' + e.message);
    }
  };

  const handleMove = async () => {
    if (!selectedFiles.size || !moveTarget) return;
    try {
      await api.files.batchMove(Array.from(selectedFiles), moveTarget);
      setShowMoveDialog(false);
      setSelectedFiles(new Set());
      loadDocuments();
      loadFolders();
    } catch (e: any) {
      alert('移动失败: ' + e.message);
    }
  };

  const handleCreateFolder = async () => {
    if (!newFolderName.trim()) return;
    try {
      await api.folders.create({ name: newFolderName.trim(), parent_id: newFolderParent });
      setShowNewFolder(false);
      setNewFolderName('');
      loadFolders();
    } catch (e: any) {
      alert('创建失败: ' + e.message);
    }
  };

  const toggleFolder = (id: string) => {
    setExpandedFolders(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const totalPages = Math.ceil(total / pageSize);

  const openPreview = async (doc: Document) => {
    if (doc.status !== 'completed') return;
    setPreviewDoc(doc);
    setPreviewLoading(true);
    setPreviewPage(0);
    try {
      const data: any = await api.files.preview(doc.id);
      setPreviewData(data);
      // Extract unique page numbers
      if (data.content_list) {
        const pages = ([...new Set(data.content_list?.map((b: any) => b.page).filter((p: number) => p > 0) || [])] as number[]).sort((a: number, b: number) => a - b);
        setPreviewPages(pages);
        if (pages.length > 0) setPreviewPage(pages[0]);
      }
    } catch (e) {
      alert('预览加载失败');
    } finally {
      setPreviewLoading(false);
    }
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'completed': return <CheckCircle2 className="w-4 h-4 text-forest-green" />;
      case 'parsing': return <Loader2 className="w-4 h-4 text-amber-500 animate-spin" />;
      case 'failed': return <AlertCircle className="w-4 h-4 text-red-500" />;
      default: return <Clock className="w-4 h-4 text-dark-charcoal/50" />;
    }
  };

  const getStatusText = (status: string) => {
    switch (status) {
      case 'completed': return '已完成';
      case 'parsing': return '解析中';
      case 'failed': return '失败';
      default: return '等待中';
    }
  };

  return (
    <div className="max-w-7xl mx-auto px-6 py-8">
      {/* Drag & Drop Zone */}
      <div
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        className={`
          mb-8 border-2 border-dashed rounded-card p-10 text-center transition-all cursor-pointer
          ${dragOver
            ? 'border-forest-green bg-mint-kiss/30'
            : 'border-border-grey bg-white hover:border-mint-glaze'
          }
        `}
        onClick={() => fileInputRef.current?.click()}
      >
        <input
          ref={fileInputRef}
          type="file"
          multiple
          accept=".pdf,.docx,.pptx,.xlsx,.txt,.md"
          className="hidden"
          onChange={(e) => handleUpload(e.target.files)}
        />
        <Upload className="w-10 h-10 text-forest-green/60 mx-auto mb-3" />
        <p className="text-ink-text font-medium mb-1">
          {isUploading ? '上传中...' : '拖拽文件到此处上传'}
        </p>
        <p className="text-dark-charcoal/60 text-sm">
          或点击选择文件 · 支持 PDF / DOCX / PPTX / XLSX / TXT
        </p>
      </div>

      <div className="flex gap-8">
        {/* Sidebar - Folder Tree */}
        <aside className="w-64 shrink-0">
          <div className="bg-white rounded-card border border-border-grey p-4">
            <div className="flex items-center justify-between mb-4">
              <h3 className="font-semibold text-ink-text text-sm">文件夹</h3>
              <button
                onClick={() => setShowNewFolder(true)}
                className="p-1.5 rounded-nav hover:bg-mint-kiss/50 transition-colors"
              >
                <Plus className="w-4 h-4 text-forest-green" />
              </button>
            </div>

            <button
              onClick={() => setSelectedFolder(null)}
              className={`
                w-full flex items-center gap-2 px-3 py-2 rounded-nav text-sm transition-all mb-1
                ${selectedFolder === null
                  ? 'bg-forest-green text-cream-canvas'
                  : 'text-dark-charcoal hover:bg-mint-kiss/40'
                }
              `}
            >
              <FolderOpen className="w-4 h-4" />
              <span className="flex-1 text-left">全部文档</span>
            </button>

            {folders.map(folder => (
              <FolderTreeItem
                key={folder.id}
                folder={folder}
                level={0}
                selectedId={selectedFolder}
                onSelect={setSelectedFolder}
                onToggle={toggleFolder}
                expanded={expandedFolders}
                onDelete={handleDeleteFolder}
              />
            ))}

            {/* Tags section */}
            <div className="mt-6 pt-4 border-t border-border-grey">
              <h3 className="font-semibold text-ink-text text-sm mb-3">标签</h3>
              <div className="flex flex-wrap gap-1.5">
                {tags.map(tag => (
                  <span key={tag.id} className="pill-badge text-xs">
                    {tag.name}
                  </span>
                ))}
                {tags.length === 0 && (
                  <span className="text-dark-charcoal/40 text-xs">暂无标签</span>
                )}
              </div>
            </div>
          </div>
        </aside>

        {/* Main - File List */}
        <main className="flex-1 min-w-0">
          <div className="bg-white rounded-card border border-border-grey overflow-hidden">
            {/* Toolbar */}
            <div className="px-6 py-4 border-b border-border-grey flex items-center gap-3 flex-wrap">
              <div className="relative flex-1 min-w-[200px] max-w-sm">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-dark-charcoal/40" />
                <input
                  type="text"
                  placeholder="搜索文件名..."
                  value={searchKeyword}
                  onChange={(e) => { setSearchKeyword(e.target.value); setPage(1); }}
                  className="input-field pl-9 py-2 text-sm"
                />
              </div>
              <select
                value={statusFilter}
                onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
                className="input-field py-2 text-sm w-32"
              >
                <option value="">全部状态</option>
                <option value="pending">等待中</option>
                <option value="parsing">解析中</option>
                <option value="completed">已完成</option>
                <option value="failed">失败</option>
              </select>

              {selectedFiles.size > 0 && (
                <div className="flex items-center gap-2 ml-auto">
                  <span className="text-sm text-dark-charcoal">已选 {selectedFiles.size} 个</span>
                  <button onClick={handleDelete} className="btn-secondary py-1.5 px-3 text-sm flex items-center gap-1.5">
                    <Trash2 className="w-3.5 h-3.5" /> 删除
                  </button>
                  <button onClick={() => setShowMoveDialog(true)} className="btn-secondary py-1.5 px-3 text-sm flex items-center gap-1.5">
                    <Move className="w-3.5 h-3.5" /> 移动
                  </button>
                </div>
              )}
            </div>

            {/* Table */}
            <table className="w-full">
              <thead>
                <tr className="border-b border-border-grey bg-keylime-wash/30">
                  <th className="px-6 py-3 text-left w-10">
                    <button onClick={selectAll}>
                      {selectedFiles.size === documents.length && documents.length > 0
                        ? <CheckSquare className="w-4 h-4 text-forest-green" />
                        : <Square className="w-4 h-4 text-dark-charcoal/40" />
                      }
                    </button>
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-dark-charcoal uppercase tracking-wide">文件名</th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-dark-charcoal uppercase tracking-wide w-24">类型</th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-dark-charcoal uppercase tracking-wide w-20">页数</th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-dark-charcoal uppercase tracking-wide w-24">大小</th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-dark-charcoal uppercase tracking-wide w-28">状态</th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-dark-charcoal uppercase tracking-wide w-32">上传时间</th>
                </tr>
              </thead>
              <tbody>
                {documents.map(doc => (
                  <tr
                    key={doc.id}
                    className="border-b border-border-grey/50 hover:bg-keylime-wash/20 transition-colors"
                  >
                    <td className="px-6 py-3">
                      <button onClick={() => toggleFileSelection(doc.id)}>
                        {selectedFiles.has(doc.id)
                          ? <CheckSquare className="w-4 h-4 text-forest-green" />
                          : <Square className="w-4 h-4 text-dark-charcoal/30" />
                        }
                      </button>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-3">
                        <FileText className="w-5 h-5 text-forest-green/60 shrink-0" />
                        <div>
                          <button
                            onClick={() => openPreview(doc)}
                            className="text-sm font-medium text-ink-text truncate max-w-xs text-left hover:text-forest-green transition-colors"
                            disabled={doc.status !== 'completed'}
                          >
                            {doc.original_name}
                          </button>
                          <div className="flex gap-1 mt-1">
                            {doc.tags.map(tag => (
                              <span key={tag.id} className="text-[10px] px-1.5 py-0.5 bg-mint-kiss/40 text-forest-green rounded-full">
                                {tag.name}
                              </span>
                            ))}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-sm text-dark-charcoal">
                      {doc.metadata?.doc_type === 'annual_report' ? '年报'
                        : doc.metadata?.doc_type === 'semi_annual' ? '半年报'
                          : doc.metadata?.doc_type === 'quarterly' ? '季报'
                            : doc.metadata?.doc_type === 'research_report' ? '研报'
                              : '文档'}
                    </td>
                    <td className="px-4 py-3 text-sm text-dark-charcoal">{doc.page_count || '-'}</td>
                    <td className="px-4 py-3 text-sm text-dark-charcoal">{formatFileSize(doc.file_size)}</td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-1.5">
                        {getStatusIcon(doc.status)}
                        <span className="text-sm text-dark-charcoal">{getStatusText(doc.status)}</span>
                        {doc.status === 'parsing' && (
                          <span className="text-xs text-dark-charcoal/50">{doc.parse_progress}%</span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-sm text-dark-charcoal/60">{formatDate(doc.created_at)}</td>
                  </tr>
                ))}
                {documents.length === 0 && (
                  <tr>
                    <td colSpan={7} className="px-6 py-16 text-center text-dark-charcoal/40">
                      <FileText className="w-10 h-10 mx-auto mb-3 opacity-40" />
                      <p>暂无文档，请上传文件</p>
                    </td>
                  </tr>
                )}
              </tbody>
            </table>

            {/* Pagination */}
            {totalPages > 1 && (
              <div className="px-6 py-4 border-t border-border-grey flex items-center justify-between">
                <span className="text-sm text-dark-charcoal/60">
                  共 {total} 条，第 {page} / {totalPages} 页
                </span>
                <div className="flex gap-1">
                  <button
                    onClick={() => setPage(p => Math.max(1, p - 1))}
                    disabled={page === 1}
                    className="px-3 py-1.5 rounded-nav text-sm border border-border-grey hover:bg-mint-kiss/30 disabled:opacity-30"
                  >
                    上一页
                  </button>
                  {Array.from({ length: Math.min(5, totalPages) }, (_, i) => {
                    const p = i + 1;
                    return (
                      <button
                        key={p}
                        onClick={() => setPage(p)}
                        className={`
                          px-3 py-1.5 rounded-nav text-sm transition-colors
                          ${page === p
                            ? 'bg-forest-green text-cream-canvas'
                            : 'border border-border-grey hover:bg-mint-kiss/30'
                          }
                        `}
                      >
                        {p}
                      </button>
                    );
                  })}
                  <button
                    onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                    disabled={page === totalPages}
                    className="px-3 py-1.5 rounded-nav text-sm border border-border-grey hover:bg-mint-kiss/30 disabled:opacity-30"
                  >
                    下一页
                  </button>
                </div>
              </div>
            )}
          </div>
        </main>
      </div>

      {/* New Folder Dialog */}
      {showNewFolder && (
        <div className="fixed inset-0 bg-black/30 flex items-center justify-center z-50">
          <div className="bg-white rounded-card p-6 w-96 shadow-xl">
            <div className="flex items-center justify-between mb-4">
              <h3 className="font-semibold text-ink-text">新建文件夹</h3>
              <button onClick={() => setShowNewFolder(false)}><X className="w-5 h-5" /></button>
            </div>
            <input
              type="text"
              placeholder="文件夹名称"
              value={newFolderName}
              onChange={(e) => setNewFolderName(e.target.value)}
              className="input-field mb-4"
              autoFocus
            />
            <div className="flex gap-2 justify-end">
              <button onClick={() => setShowNewFolder(false)} className="btn-secondary">取消</button>
              <button onClick={handleCreateFolder} className="btn-primary">创建</button>
            </div>
          </div>
        </div>
      )}

      {/* Move Dialog */}
      {showMoveDialog && (
        <div className="fixed inset-0 bg-black/30 flex items-center justify-center z-50">
          <div className="bg-white rounded-card p-6 w-96 shadow-xl">
            <div className="flex items-center justify-between mb-4">
              <h3 className="font-semibold text-ink-text">移动到文件夹</h3>
              <button onClick={() => setShowMoveDialog(false)}><X className="w-5 h-5" /></button>
            </div>
            <select
              value={moveTarget}
              onChange={(e) => setMoveTarget(e.target.value)}
              className="input-field mb-4"
            >
              <option value="">选择目标文件夹</option>
              {folders.map(f => (
                <option key={f.id} value={f.id}>{f.path}</option>
              ))}
            </select>
            <div className="flex gap-2 justify-end">
              <button onClick={() => setShowMoveDialog(false)} className="btn-secondary">取消</button>
              <button onClick={handleMove} className="btn-primary" disabled={!moveTarget}>移动</button>
            </div>
          </div>
        </div>
      )}

      {/* Preview Drawer */}
      {previewDoc && (
        <div className="fixed inset-0 bg-black/40 z-50 flex justify-end">
          <div className="bg-white w-full max-w-[95vw] h-full flex flex-col shadow-2xl animate-slide-in-right">
            {/* Header */}
            <div className="flex items-center justify-between px-6 py-3 border-b border-border-grey bg-cream-canvas">
              <div className="flex items-center gap-3">
                <FileText className="w-5 h-5 text-forest-green" />
                <div>
                  <h3 className="font-semibold text-ink-text">{previewDoc.original_name}</h3>
                  <p className="text-xs text-dark-charcoal/50">{previewDoc.page_count} 页</p>
                </div>
              </div>
              <button
                onClick={() => { setPreviewDoc(null); setPreviewData(null); }}
                className="p-2 rounded-nav hover:bg-mint-kiss/50 transition-colors"
              >
                <X className="w-5 h-5 text-dark-charcoal" />
              </button>
            </div>

            {/* Body — Two columns: PDF (left) + Parsed (right) */}
            <div className="flex-1 flex overflow-hidden">
              {/* Left: Original PDF */}
              <div className="w-1/2 border-r border-border-grey bg-dark-charcoal/5">
                <embed
                  src={api.files.rawUrl(previewDoc.id)}
                  type="application/pdf"
                  className="w-full h-full"
                />
              </div>

              {/* Right: Parsed content with page nav */}
              <div className="w-1/2 flex flex-col overflow-hidden bg-cream-canvas/30">
                {/* Page nav bar */}
                <div className="flex items-center gap-1 px-4 py-2 border-b border-border-grey bg-cream-canvas overflow-x-auto">
                  <span className="text-xs font-semibold text-dark-charcoal/50 mr-2 shrink-0">页面:</span>
                  {previewPages.map(pageNum => (
                    <button
                      key={pageNum}
                      onClick={() => setPreviewPage(pageNum)}
                      className={`px-3 py-1 rounded-nav text-xs font-medium transition-colors shrink-0 ${
                        previewPage === pageNum
                          ? 'bg-forest-green text-cream-canvas'
                          : 'text-dark-charcoal hover:bg-mint-kiss/30 border border-border-grey'
                      }`}
                    >
                      {pageNum}
                    </button>
                  ))}
                </div>

                {/* Content area */}
                <div className="flex-1 overflow-y-auto p-4">
                  {previewLoading ? (
                    <div className="flex items-center justify-center h-full">
                      <Loader2 className="w-6 h-6 text-forest-green animate-spin" />
                      <span className="ml-2 text-dark-charcoal">加载中...</span>
                    </div>
                  ) : previewData ? (
                    <div className="space-y-3">
                      {previewData.content_list
                        ?.filter((block: any) => block.page === previewPage && block.type !== 'page_header')
                        .map((block: any, i: number) => {
                          // Image block
                          if (block.type === 'image' || block.image_url) {
                            return (
                              <div key={i} className="bg-white rounded-card border border-border-grey/50 p-3">
                                <span className="text-[10px] px-2 py-0.5 bg-sky-100 text-sky-700 rounded-full font-medium mb-2 inline-block">图片</span>
                                <img
                                  src={block.image_url || block.text}
                                  alt="文档图片"
                                  className="max-w-full rounded-nav mt-2"
                                  onError={(e) => {
                                    (e.target as HTMLImageElement).style.display = 'none';
                                  }}
                                />
                              </div>
                            );
                          }

                          // Table block - render HTML table from MinerU
                          if (block.type === 'table' || block.is_financial_table) {
                            const tableHtml = block.html || block.text || '';
                            if (tableHtml.startsWith('<table') || tableHtml.startsWith('<TABLE')) {
                              return (
                                <div key={i} className="bg-white rounded-card border border-border-grey/50 p-3 overflow-x-auto">
                                  <span className="text-[10px] px-2 py-0.5 bg-amber-100 text-amber-700 rounded-full font-medium mb-2 inline-block">表格</span>
                                  <div
                                    className="mt-2 text-xs"
                                    dangerouslySetInnerHTML={{
                                      __html: tableHtml.replace(/<table/g, '<table class="w-full text-xs border-collapse border border-border-grey"')
                                        .replace(/<td/g, '<td class="border border-border-grey px-2 py-1 text-dark-charcoal"')
                                        .replace(/<th/g, '<th class="border border-border-grey px-2 py-1 text-left font-semibold text-ink-text bg-mint-glaze/40"')
                                        .replace(/<tr/g, '<tr class="even:bg-cream-canvas/50"')
                                    }}
                                  />
                                </div>
                              );
                            }
                            const rows = block.text.split('\n').filter((r: string) => r.trim());
                            if (rows.length < 2) {
                              return (
                                <div key={i} className="bg-white rounded-card border border-border-grey/50 p-3">
                                  <span className="text-[10px] px-2 py-0.5 bg-amber-100 text-amber-700 rounded-full font-medium">表格</span>
                                  <pre className="mt-2 text-xs font-mono text-dark-charcoal whitespace-pre-wrap">{block.text}</pre>
                                </div>
                              );
                            }
                            const headerCells = rows[0].split('|').map((c: string) => c.trim()).filter(Boolean);
                            const dataRows = rows.slice(2);
                            return (
                              <div key={i} className="bg-white rounded-card border border-border-grey/50 p-3 overflow-x-auto">
                                <span className="text-[10px] px-2 py-0.5 bg-amber-100 text-amber-700 rounded-full font-medium mb-2 inline-block">表格</span>
                                <table className="w-full text-xs border-collapse border border-border-grey mt-2">
                                  <thead>
                                    <tr className="bg-mint-glaze/40">
                                      {headerCells.map((cell: string, ci: number) => (
                                        <th key={ci} className="border border-border-grey px-2 py-1 text-left font-semibold text-ink-text">{cell}</th>
                                      ))}
                                    </tr>
                                  </thead>
                                  <tbody>
                                    {dataRows.map((row: string, ri: number) => {
                                      const cells = row.split('|').map((c: string) => c.trim()).filter(Boolean);
                                      return (
                                        <tr key={ri} className="even:bg-cream-canvas/50">
                                          {cells.map((cell: string, ci: number) => (
                                            <td key={ci} className="border border-border-grey px-2 py-1 text-dark-charcoal">{cell}</td>
                                          ))}
                                        </tr>
                                      );
                                    })}
                                  </tbody>
                                </table>
                              </div>
                            );
                          }

                          // Title block
                          if (block.type === 'title') {
                            return (
                              <div key={i} className="bg-mint-glaze/30 rounded-card border border-border-grey/50 p-3">
                                <h4 className="text-sm font-semibold text-ink-text">{block.text.replace(/^#+\s*/, '')}</h4>
                              </div>
                            );
                          }

                          // Regular text
                          return (
                            <div key={i} className="bg-white rounded-card border border-border-grey/50 p-3">
                              <p className="text-sm text-ink-text leading-relaxed whitespace-pre-wrap">{block.text}</p>
                            </div>
                          );
                        })}
                      {previewData.content_list?.filter((block: any) => block.page === previewPage && block.type !== 'page_header').length === 0 && (
                        <div className="text-center text-dark-charcoal/40 py-16">
                          <FileText className="w-10 h-10 mx-auto mb-3 opacity-40" />
                          <p>该页无文本内容</p>
                        </div>
                      )}
                    </div>
                  ) : null}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
