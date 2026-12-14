import { demoMode, getToken } from "./auth";
import type {
  ActivityItem,
  PipelineExecution,
  PreviewResponse,
  QueryResponse,
  TableSummary,
  UploadResponse,
} from "./types";

const API_BASE = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "");
const USE_DEMO = demoMode || !API_BASE;

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getToken();
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => ({ detail: response.statusText }));
    throw new Error(detail.detail ?? "Request failed.");
  }
  return (await response.json()) as T;
}

const delay = (ms = 450) => new Promise((resolve) => setTimeout(resolve, ms));

const demoTables: TableSummary[] = [
  { schema_name: "analytics", table_name: "fact_sales", table_type: "TABLE" },
  { schema_name: "analytics", table_name: "fact_returns", table_type: "TABLE" },
  { schema_name: "analytics", table_name: "dim_customer", table_type: "TABLE" },
  { schema_name: "analytics", table_name: "dim_product", table_type: "TABLE" },
  { schema_name: "analytics", table_name: "dim_store", table_type: "TABLE" },
  { schema_name: "analytics", table_name: "dim_date", table_type: "TABLE" },
  { schema_name: "analytics", table_name: "agg_monthly_revenue", table_type: "TABLE" },
];

const demoPreview: PreviewResponse = {
  schema_name: "analytics",
  table_name: "fact_sales",
  columns: ["order_id", "order_date", "product_id", "quantity", "line_total", "order_status"],
  rows: [
    ["ORD-10482", "2026-11-02", "PRD-0182", 2, 148.5, "completed"],
    ["ORD-10483", "2026-11-02", "PRD-0451", 1, 89.0, "completed"],
    ["ORD-10491", "2026-11-03", "PRD-0027", 4, 312.4, "shipped"],
    ["ORD-10502", "2026-11-04", "PRD-0330", 1, 54.25, "completed"],
    ["ORD-10514", "2026-11-05", "PRD-0119", 3, 227.1, "returned"],
  ],
  row_count: 5,
};

const demoExecutions: PipelineExecution[] = [
  { execution_arn: "arn:aws:states:us-east-1:123456789012:execution:nexus-dev-medallion:batch-20261105", name: "batch-20261105", status: "SUCCEEDED", started_at: "2026-11-05T02:00:11Z" },
  { execution_arn: "arn:aws:states:us-east-1:123456789012:execution:nexus-dev-medallion:batch-20261104", name: "batch-20261104", status: "SUCCEEDED", started_at: "2026-11-04T02:00:08Z" },
  { execution_arn: "arn:aws:states:us-east-1:123456789012:execution:nexus-dev-medallion:batch-20261103", name: "batch-20261103", status: "FAILED", started_at: "2026-11-03T02:00:14Z" },
  { execution_arn: "arn:aws:states:us-east-1:123456789012:execution:nexus-dev-medallion:batch-20261102", name: "batch-20261102", status: "SUCCEEDED", started_at: "2026-11-02T02:00:05Z" },
];

const demoAnswer: QueryResponse = {
  request_id: "demo-7f2c",
  question: "Which product categories drove the most revenue last quarter?",
  sql:
    "SELECT * FROM (\n  SELECT p.category,\n         SUM(f.line_total) AS revenue,\n         COUNT(DISTINCT f.order_id) AS orders\n  FROM fact_sales f\n  JOIN dim_product p ON f.product_sk = p.product_sk\n  WHERE f.order_status <> 'cancelled'\n    AND f.order_date >= DATEADD(quarter, -1, CURRENT_DATE)\n  GROUP BY p.category\n  ORDER BY revenue DESC\n) AS nexus_guarded_query\nLIMIT 500",
  explanation: "Revenue and order counts are aggregated by product category for the previous quarter, excluding cancelled orders.",
  assumptions: ["The previous quarter is relative to the current warehouse date."],
  columns: ["category", "revenue", "orders"],
  rows: [
    ["Electronics", 184230.5, 1284],
    ["Home & Kitchen", 142118.25, 1642],
    ["Apparel", 98740.0, 2210],
    ["Outdoor", 76220.75, 894],
    ["Beauty", 54190.4, 1103],
  ],
  row_count: 5,
  summary:
    "Electronics generated the highest revenue at $184.2K across 1,284 orders, followed by Home & Kitchen at $142.1K. Apparel had the most orders but a lower average order value. These figures exclude cancelled orders and cover the previous quarter.",
  chart: { type: "bar", title: "Revenue by category", x_field: "category", y_field: "revenue" },
  tables: ["fact_sales", "dim_product"],
  repaired: false,
  input_tokens: 2841,
  output_tokens: 312,
  latency_ms: 4820,
  warnings: [],
};

const demoActivity: ActivityItem[] = [
  { request_id: "req-8a1", user_id: "analyst@nexus.example", status: "succeeded", row_count: 5, latency_ms: 4820, created_at: "2026-11-05T14:22:10Z" },
  { request_id: "req-8a0", user_id: "engineer@nexus.example", status: "succeeded", row_count: 24, latency_ms: 3110, created_at: "2026-11-05T14:18:44Z" },
  { request_id: "req-89f", user_id: "analyst@nexus.example", status: "failed", row_count: 0, latency_ms: 920, created_at: "2026-11-05T14:12:02Z" },
];

export const api = {
  isDemo: USE_DEMO,

  async listTables(): Promise<TableSummary[]> {
    if (USE_DEMO) return delay().then(() => demoTables);
    return request<TableSummary[]>("/api/v1/datasets/tables");
  },

  async previewTable(schema: string, table: string): Promise<PreviewResponse> {
    if (USE_DEMO) return delay().then(() => ({ ...demoPreview, schema_name: schema, table_name: table }));
    return request<PreviewResponse>(`/api/v1/datasets/tables/${encodeURIComponent(schema)}/${encodeURIComponent(table)}/preview?limit=25`);
  },

  async listExecutions(): Promise<PipelineExecution[]> {
    if (USE_DEMO) return delay().then(() => demoExecutions);
    return request<PipelineExecution[]>("/api/v1/pipelines/executions");
  },

  async startPipeline(batchId: string, entities: string[]): Promise<{ execution_arn: string }> {
    if (USE_DEMO) return delay().then(() => ({ execution_arn: `arn:aws:states:us-east-1:123456789012:execution:nexus-dev-medallion:${batchId}` }));
    return request<{ execution_arn: string }>("/api/v1/pipelines/executions", {
      method: "POST",
      body: JSON.stringify({ batch_id: batchId, entities, mode: "incremental" }),
    });
  },

  async ask(question: string): Promise<QueryResponse> {
    if (USE_DEMO) {
      await delay(900);
      return { ...demoAnswer, question, request_id: `demo-${Math.random().toString(16).slice(2, 6)}` };
    }
    return request<QueryResponse>("/api/v1/assistant/query", {
      method: "POST",
      body: JSON.stringify({ question }),
    });
  },

  async askDocuments(question: string): Promise<{ answer: string; citations: { index: number; source: string }[] }> {
    if (USE_DEMO) {
      await delay(700);
      return {
        answer: "The refund policy allows returns within 30 days of delivery when the item is unused and in original packaging. Refunds are issued to the original payment method within five business days of inspection [1].",
        citations: [{ index: 1, source: "s3://nexus-dev-lake-.../docs/refund-policy.pdf" }],
      };
    }
    return request("/api/v1/assistant/documents", { method: "POST", body: JSON.stringify({ question }) });
  },

  async activity(): Promise<ActivityItem[]> {
    if (USE_DEMO) return delay().then(() => demoActivity);
    return request<ActivityItem[]>("/api/v1/activity");
  },

  async presignUpload(entity: string, filename: string, contentType: string): Promise<UploadResponse> {
    if (USE_DEMO) {
      await delay(300);
      return {
        upload_url: "https://demo-bucket.s3.amazonaws.com/",
        fields: { key: `bronze/uploads/${entity}/ingest_date=2026-11-05/${filename}` },
        key: `bronze/uploads/${entity}/ingest_date=2026-11-05/${filename}`,
        expires_in: 900,
        max_bytes: 52428800,
      };
    }
    return request<UploadResponse>("/api/v1/datasets/uploads/presign", {
      method: "POST",
      body: JSON.stringify({ entity, filename, content_type: contentType }),
    });
  },
};
