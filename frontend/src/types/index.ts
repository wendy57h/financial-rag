export interface Folder {
  id: string;
  name: string;
  parent_id: string | null;
  path: string;
  doc_count: number;
  children: Folder[];
}

export interface Tag {
  id: string;
  name: string;
  color: string;
  doc_count: number;
  created_at: string;
}

export interface Document {
  id: string;
  filename: string;
  original_name: string;
  folder_id: string | null;
  folder_name: string | null;
  tags: Tag[];
  status: 'pending' | 'parsing' | 'completed' | 'failed';
  parse_progress: number;
  page_count: number;
  file_size: number;
  metadata: Record<string, any>;
  created_at: string;
  updated_at: string;
}

export interface DocumentList {
  items: Document[];
  total: number;
  page: number;
  page_size: number;
}

export interface QueryRequest {
  query: string;
  doc_ids?: string[];
  folder_id?: string;
  top_k?: number;
  stream?: boolean;
}

export interface SourceInfo {
  doc_id: string;
  doc_name: string;
  page: number;
  section?: string;
  highlight: string;
  score: number;
  bbox?: number[];
}

export interface QueryResponse {
  answer: string;
  sources: SourceInfo[];
  query_info: {
    intent: string;
    entities: Record<string, any>;
    retrieval_time_ms: number;
    llm_time_ms: number;
  };
}

export interface StatsOverview {
  total_documents: number;
  total_companies: number;
  total_storage_bytes: number;
  total_chunks: number;
  pending_count: number;
  completed_count: number;
}
