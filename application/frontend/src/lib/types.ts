export interface Principal {
  subject: string;
  username: string;
  groups: string[];
  is_admin: boolean;
}

export interface TableSummary {
  schema_name: string;
  table_name: string;
  table_type: string;
}

export interface PreviewResponse {
  schema_name: string;
  table_name: string;
  columns: string[];
  rows: (string | number | boolean | null)[][];
  row_count: number;
}

export interface PipelineExecution {
  execution_arn: string;
  name: string;
  status: string;
  started_at?: string | null;
  stopped_at?: string | null;
}

export interface QueryResponse {
  request_id: string;
  question: string;
  sql: string;
  explanation: string;
  assumptions: string[];
  columns: string[];
  rows: (string | number | boolean | null)[][];
  row_count: number;
  summary: string;
  chart: {
    type: "bar" | "line" | "metric" | "table";
    title?: string;
    x_field?: string;
    y_field?: string;
    value_field?: string;
  };
  tables: string[];
  repaired: boolean;
  input_tokens: number;
  output_tokens: number;
  latency_ms: number;
  warnings: string[];
}

export interface ActivityItem {
  request_id: string;
  user_id: string;
  status: string;
  row_count: number;
  latency_ms: number;
  created_at: string;
}

export interface UploadResponse {
  upload_url: string;
  fields: Record<string, string>;
  key: string;
  expires_in: number;
  max_bytes: number;
}
