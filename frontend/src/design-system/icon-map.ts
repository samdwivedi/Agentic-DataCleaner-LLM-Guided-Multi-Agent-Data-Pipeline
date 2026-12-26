import type { LucideIcon } from 'lucide-react'
import {
  Activity,
  AlertTriangle,
  BookOpen,
  Calculator,
  CheckCircle2,
  Clock,
  Columns3,
  Cpu,
  Database,
  FileSearch,
  FileSpreadsheet,
  FolderTree,
  GitCompareArrows,
  Globe,
  History,
  Info,
  Layers,
  LayoutDashboard,
  Lock,
  Play,
  Radar,
  ScanSearch,
  Settings,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
  Terminal,
  UploadCloud,
  Wand2,
  Workflow,
  XCircle,
} from 'lucide-react'

/**
 * Canonical Semantic Icon Map for AgenticData.
 * Maps domain concepts (never arbitrary or generic sparkles) to visually consistent icons
 * paired with uniform 1.75 stroke weight and optical scale.
 */
export type DomainIconName =
  | 'overview'
  | 'ingestion'
  | 'datasets'
  | 'profiling'
  | 'missing_values'
  | 'duplicates'
  | 'anomalies'
  | 'ai_cleaning'
  | 'recommendations'
  | 'validation'
  | 'execution'
  | 'audit_trail'
  | 'research'
  | 'settings'
  | 'observability'
  | 'model_config'
  | 'administration'
  | 'pipeline'
  | 'quality_rules'
  | 'security'
  | 'docs'
  | 'success'
  | 'warning'
  | 'error'
  | 'info'
  | 'pending'
  // Research & Pipeline runtime tool keys
  | 'web_search'
  | 'web_scraper'
  | 'calculator'
  | 'database_query'
  | 'database_schema'
  | 'code_executor'
  | 'statistical_profiler'
  | 'missingness_analyzer'
  | 'anomaly_detector'
  | 'local_llm'

export type CustomVectorKind =
  | 'ai_cleaning'
  | 'missing_values'
  | 'anomalies'
  | 'model_config'

export interface IconRegistryEntry {
  label: string
  category: string
  lucideIcon: LucideIcon
  customVector?: CustomVectorKind
}

export const DOMAIN_ICON_MAP: Record<DomainIconName, IconRegistryEntry> = {
  overview: {
    label: 'Overview',
    category: 'Navigation',
    lucideIcon: LayoutDashboard,
  },
  ingestion: {
    label: 'Data Ingestion',
    category: 'Pipeline',
    lucideIcon: UploadCloud,
  },
  datasets: {
    label: 'Datasets',
    category: 'Workspace',
    lucideIcon: FileSpreadsheet,
  },
  profiling: {
    label: 'Statistical Profiling',
    category: 'Diagnostics',
    lucideIcon: ScanSearch,
  },
  missing_values: {
    label: 'Missing Values',
    category: 'Diagnostics',
    lucideIcon: Columns3,
    customVector: 'missing_values',
  },
  duplicates: {
    label: 'Duplicate Detection',
    category: 'Diagnostics',
    lucideIcon: GitCompareArrows,
  },
  anomalies: {
    label: 'Anomaly Detection',
    category: 'Diagnostics',
    lucideIcon: Radar,
    customVector: 'anomalies',
  },
  ai_cleaning: {
    label: 'AI Cleaning',
    category: 'Reasoning',
    lucideIcon: Wand2,
    customVector: 'ai_cleaning',
  },
  recommendations: {
    label: 'Recommendations',
    category: 'Reasoning',
    lucideIcon: SlidersHorizontal,
  },
  validation: {
    label: 'Policy Validation',
    category: 'Safety',
    lucideIcon: ShieldCheck,
  },
  execution: {
    label: 'Deterministic Execution',
    category: 'Runtime',
    lucideIcon: Play,
  },
  audit_trail: {
    label: 'Audit Trail',
    category: 'Governance',
    lucideIcon: History,
  },
  research: {
    label: 'Research Assistant',
    category: 'Intelligence',
    lucideIcon: FileSearch,
  },
  settings: {
    label: 'Settings',
    category: 'Configuration',
    lucideIcon: Settings,
  },
  observability: {
    label: 'Observability',
    category: 'SRE & Telemetry',
    lucideIcon: Activity,
  },
  model_config: {
    label: 'Model Configuration',
    category: 'AI Infrastructure',
    lucideIcon: Cpu,
    customVector: 'model_config',
  },
  administration: {
    label: 'Administration',
    category: 'Governance',
    lucideIcon: ShieldAlert,
  },
  pipeline: {
    label: 'Pipeline',
    category: 'Navigation',
    lucideIcon: Workflow,
  },
  quality_rules: {
    label: 'Quality Rules',
    category: 'Governance',
    lucideIcon: Layers,
  },
  security: {
    label: 'Security & Privacy',
    category: 'Governance',
    lucideIcon: Lock,
  },
  docs: {
    label: 'Documentation',
    category: 'Resources',
    lucideIcon: BookOpen,
  },
  success: {
    label: 'Verified',
    category: 'Status',
    lucideIcon: CheckCircle2,
  },
  warning: {
    label: 'Warning',
    category: 'Status',
    lucideIcon: AlertTriangle,
  },
  error: {
    label: 'Error',
    category: 'Status',
    lucideIcon: XCircle,
  },
  info: {
    label: 'Information',
    category: 'Status',
    lucideIcon: Info,
  },
  pending: {
    label: 'Pending',
    category: 'Status',
    lucideIcon: Clock,
  },
  web_search: {
    label: 'Web Search',
    category: 'Research Tool',
    lucideIcon: Globe,
  },
  web_scraper: {
    label: 'Web Scraper',
    category: 'Research Tool',
    lucideIcon: FileSearch,
  },
  calculator: {
    label: 'Statistical Calculator',
    category: 'Research Tool',
    lucideIcon: Calculator,
  },
  database_query: {
    label: 'Dataset Context',
    category: 'Research Tool',
    lucideIcon: Database,
  },
  database_schema: {
    label: 'Schema Check',
    category: 'Research Tool',
    lucideIcon: FolderTree,
  },
  code_executor: {
    label: 'Deterministic Sandbox',
    category: 'Research Tool',
    lucideIcon: Terminal,
  },
  statistical_profiler: {
    label: 'Statistical Profiler',
    category: 'Pipeline Tool',
    lucideIcon: ScanSearch,
  },
  missingness_analyzer: {
    label: 'Missingness Analyzer',
    category: 'Pipeline Tool',
    lucideIcon: Columns3,
    customVector: 'missing_values',
  },
  anomaly_detector: {
    label: 'Anomaly Detector',
    category: 'Pipeline Tool',
    lucideIcon: Radar,
    customVector: 'anomalies',
  },
  local_llm: {
    label: 'Local LLM Strategist',
    category: 'AI Infrastructure',
    lucideIcon: Cpu,
    customVector: 'model_config',
  },
}

