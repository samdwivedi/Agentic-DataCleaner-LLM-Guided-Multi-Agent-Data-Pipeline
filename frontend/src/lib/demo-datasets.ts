export type DemoKey = 'ecommerce' | 'healthcare' | 'finance'

export interface DemoCatalogItem {
  key: DemoKey
  title: string
  filename: string
  category: string
  format: string
  rows: number
  columns: number
  description: string
  injectedIssues: string[]
  samplePreviewRows: Array<Record<string, any>>
  conservativeNote?: string
}

export const DEMO_CATALOG: DemoCatalogItem[] = [
  {
    key: 'ecommerce',
    title: 'E-Commerce Customers',
    filename: 'synthetic_ecommerce_customers.csv',
    category: 'Retail & CRM',
    format: 'CSV',
    rows: 15420,
    columns: 6,
    description:
      'Synthetic customer profile and spend ledger modeled with duplicate account rows, missing demographics, negative ages, and upper-tail order spikes.',
    injectedIssues: [
      '412 duplicate customer rows (2.67%)',
      'Negative age values (min: -3) and impossible age max (180)',
      '11.99% missing values in membership_tier; 8.04% in age',
      'Upper-tail spend outliers exceeding $2,400',
    ],
    samplePreviewRows: [
      { customer_id: 'C-1001', age: 29, total_spend: 320.5, order_count: 4, membership_tier: 'Bronze', country: 'USA' },
      { customer_id: 'C-1002', age: -3, total_spend: 18400.0, order_count: 19, membership_tier: null, country: 'Canada' },
      { customer_id: 'C-1003', age: null, total_spend: 215.0, order_count: 2, membership_tier: 'Silver', country: 'UK' },
      { customer_id: 'C-1003', age: null, total_spend: 215.0, order_count: 2, membership_tier: 'Silver', country: 'UK' },
      { customer_id: 'C-1005', age: 180, total_spend: 640.0, order_count: 7, membership_tier: 'Gold', country: null },
    ],
  },
  {
    key: 'healthcare',
    title: 'Clinical Trial Records',
    filename: 'synthetic_clinical_vitals.csv',
    category: 'Healthcare (Synthetic)',
    format: 'CSV',
    rows: 48900,
    columns: 5,
    description:
      'Synthetic biometric vitals table with missing lab readings, duplicated encounter entries, and extreme physiological measurements requiring conservative review.',
    injectedIssues: [
      '280 duplicated clinical encounter rows (0.57%)',
      '8.38% missing cholesterol and 6.54% missing glucose readings',
      'Extreme glucose (>210 mg/dL) and systolic BP (>190 mmHg) outliers',
    ],
    conservativeNote:
      'Clinical measurements require domain review—missing lab vitals and extreme readings are flagged for approval before any imputation or capping.',
    samplePreviewRows: [
      { patient_id: 'P-401', systolic_bp: 122, cholesterol: 198, glucose: 94, bmi: 24.8 },
      { patient_id: 'P-402', systolic_bp: null, cholesterol: null, glucose: 365, bmi: 31.2 },
      { patient_id: 'P-403', systolic_bp: 235, cholesterol: 420, glucose: null, bmi: 28.1 },
      { patient_id: 'P-404', systolic_bp: 118, cholesterol: 185, glucose: 89, bmi: null },
    ],
  },
  {
    key: 'finance',
    title: 'Financial Transactions',
    filename: 'synthetic_merchant_transactions.csv',
    category: 'Payments & Risk (Synthetic)',
    format: 'CSV',
    rows: 102450,
    columns: 5,
    description:
      'Synthetic payment ledger containing duplicate transaction IDs, missing risk scores, and high-magnitude amount anomalies.',
    injectedIssues: [
      '280 duplicate transaction records',
      '8.38% missing merchant_risk scores',
      'High-magnitude amount_usd and latency_ms tail anomalies',
    ],
    conservativeNote:
      'Financial amounts are never inferred with currency labels automatically, and extreme transaction spikes default to review/flagging rather than silent deletion.',
    samplePreviewRows: [
      { transaction_id: 'TX-9001', amount_usd: 142.5, merchant_risk: 0.12, latency_ms: 88, fee_pct: 2.1 },
      { transaction_id: 'TX-9002', amount_usd: 28500.0, merchant_risk: null, latency_ms: 390, fee_pct: 2.9 },
      { transaction_id: 'TX-9002', amount_usd: 28500.0, merchant_risk: null, latency_ms: 390, fee_pct: 2.9 },
      { transaction_id: 'TX-9004', amount_usd: null, merchant_risk: 0.44, latency_ms: 104, fee_pct: 1.8 },
    ],
  },
]

export function getSamplePipelineData(type: string) {
  const isEcom = type === 'ecommerce'
  const isClinical = type === 'healthcare'

  const rowCount = isEcom ? 15420 : isClinical ? 48900 : 102450
  const colCount = isEcom ? 6 : 5
  const totalCells = rowCount * colCount

  const columns = isEcom
    ? [
        {
          name: 'customer_id',
          dtype: 'string',
          inferred_type: 'id_candidate',
          missing_count: 0,
          missing_pct: 0,
          unique_count: 15008,
          row_count: rowCount,
          numerical_stats: null,
          categorical_stats: null,
        },
        {
          name: 'age',
          dtype: 'float64',
          inferred_type: 'numeric_float',
          missing_count: 1240,
          missing_pct: 8.04,
          unique_count: 72,
          row_count: rowCount,
          numerical_stats: {
            mean: 37.4,
            median: 36.0,
            std: 14.2,
            min: -3,
            max: 180,
            q1: 26,
            q3: 48,
            iqr: 22,
            skewness: 1.8,
            kurtosis: 3.1,
          },
          categorical_stats: null,
        },
        {
          name: 'total_spend',
          dtype: 'float64',
          inferred_type: 'numeric_float',
          missing_count: 620,
          missing_pct: 4.02,
          unique_count: 8900,
          row_count: rowCount,
          numerical_stats: {
            mean: 450.2,
            median: 320.0,
            std: 620.5,
            min: 0,
            max: 28500,
            q1: 110,
            q3: 580,
            iqr: 470,
            skewness: 4.2,
            kurtosis: 12.4,
          },
          categorical_stats: null,
        },
        {
          name: 'order_count',
          dtype: 'int64',
          inferred_type: 'numeric_int',
          missing_count: 0,
          missing_pct: 0,
          unique_count: 45,
          row_count: rowCount,
          numerical_stats: {
            mean: 5.6,
            median: 4.0,
            std: 4.1,
            min: 1,
            max: 85,
            q1: 2,
            q3: 8,
            iqr: 6,
            skewness: 2.1,
            kurtosis: 4.5,
          },
          categorical_stats: null,
        },
        {
          name: 'membership_tier',
          dtype: 'string',
          inferred_type: 'categorical',
          missing_count: 1850,
          missing_pct: 11.99,
          unique_count: 4,
          row_count: rowCount,
          numerical_stats: null,
          categorical_stats: {
            top_values: [
              { value: 'Bronze', count: 6800, frequency: 6800 / rowCount },
              { value: 'Silver', count: 4200, frequency: 4200 / rowCount },
              { value: 'Gold', count: 2570, frequency: 2570 / rowCount },
            ],
            mode: 'Bronze',
            mode_count: 6800,
          },
        },
        {
          name: 'country',
          dtype: 'string',
          inferred_type: 'categorical',
          missing_count: 310,
          missing_pct: 2.01,
          unique_count: 18,
          row_count: rowCount,
          numerical_stats: null,
          categorical_stats: {
            top_values: [
              { value: 'USA', count: 7200, frequency: 7200 / rowCount },
              { value: 'Canada', count: 3100, frequency: 3100 / rowCount },
              { value: 'UK', count: 2400, frequency: 2400 / rowCount },
              { value: 'Germany', count: 1800, frequency: 1800 / rowCount },
            ],
            mode: 'USA',
            mode_count: 7200,
          },
        },
      ]
    : [
        {
          name: isClinical ? 'patient_id' : 'transaction_id',
          dtype: 'string',
          inferred_type: 'id_candidate',
          missing_count: 0,
          missing_pct: 0,
          unique_count: rowCount - 280,
          row_count: rowCount,
          numerical_stats: null,
          categorical_stats: null,
        },
        {
          name: isClinical ? 'systolic_bp' : 'amount_usd',
          dtype: 'float64',
          inferred_type: 'numeric_float',
          missing_count: 2400,
          missing_pct: 4.9,
          unique_count: 110,
          row_count: rowCount,
          numerical_stats: {
            mean: 128.5,
            median: 124.0,
            std: 18.2,
            min: 70,
            max: 240,
            q1: 115,
            q3: 138,
            iqr: 23,
            skewness: 0.8,
            kurtosis: 1.2,
          },
          categorical_stats: null,
        },
        {
          name: isClinical ? 'cholesterol' : 'merchant_risk',
          dtype: 'float64',
          inferred_type: 'numeric_float',
          missing_count: 4100,
          missing_pct: 8.38,
          unique_count: 220,
          row_count: rowCount,
          numerical_stats: {
            mean: 215.0,
            median: 210.0,
            std: 42.1,
            min: 110,
            max: 480,
            q1: 185,
            q3: 240,
            iqr: 55,
            skewness: 1.1,
            kurtosis: 2.0,
          },
          categorical_stats: null,
        },
        {
          name: isClinical ? 'glucose' : 'latency_ms',
          dtype: 'float64',
          inferred_type: 'numeric_float',
          missing_count: 3200,
          missing_pct: 6.54,
          unique_count: 190,
          row_count: rowCount,
          numerical_stats: {
            mean: 104.2,
            median: 98.0,
            std: 28.5,
            min: 55,
            max: 390,
            q1: 86,
            q3: 118,
            iqr: 32,
            skewness: 2.3,
            kurtosis: 5.4,
          },
          categorical_stats: null,
        },
        {
          name: isClinical ? 'bmi' : 'fee_pct',
          dtype: 'float64',
          inferred_type: 'numeric_float',
          missing_count: 1890,
          missing_pct: 3.86,
          unique_count: 140,
          row_count: rowCount,
          numerical_stats: {
            mean: 27.8,
            median: 26.5,
            std: 5.6,
            min: 14,
            max: 62,
            q1: 23,
            q3: 31,
            iqr: 8,
            skewness: 0.9,
            kurtosis: 1.5,
          },
          categorical_stats: null,
        },
      ]

  const totalMissing = columns.reduce((acc, c) => acc + c.missing_count, 0)
  const totalMissingPct = Number(((totalMissing / totalCells) * 100).toFixed(2))
  const colsWithNulls = columns.filter((c) => c.missing_count > 0).length
  const dupCount = isEcom ? 412 : 280
  const dupPct = Number(((dupCount / rowCount) * 100).toFixed(2))

  const meta = {
    row_count: rowCount,
    column_count: colCount,
    total_cells: totalCells,
    total_missing: totalMissing,
    total_missing_pct: totalMissingPct,
    memory_usage_bytes: 4200000,
    numeric_column_count: columns.filter((c) => c.numerical_stats !== null).length,
    categorical_column_count: columns.filter((c) => c.numerical_stats === null).length,
    datetime_column_count: 0,
    boolean_column_count: 0,
    other_column_count: 0,
    dtypes_summary: isEcom
      ? { float64: 2, int64: 1, string: 3 }
      : { float64: 4, string: 1 },
  }

  const duplicates = {
    duplicate_row_count: dupCount,
    duplicate_row_pct: dupPct,
    has_duplicates: true,
  }

  const columnReports = [
    {
      column_name: isEcom ? 'age' : isClinical ? 'systolic_bp' : 'amount_usd',
      outlier_count: isEcom ? 142 : 310,
      outlier_pct: isEcom ? 0.92 : 0.63,
      iqr_lower_bound: isEcom ? 12 : 80,
      iqr_upper_bound: isEcom ? 95 : 190,
      method: 'IQR + Z-score',
    },
    {
      column_name: isEcom ? 'total_spend' : isClinical ? 'glucose' : 'latency_ms',
      outlier_count: isEcom ? 485 : 540,
      outlier_pct: isEcom ? 3.14 : 1.1,
      iqr_lower_bound: isEcom ? 0 : 60,
      iqr_upper_bound: isEcom ? 2400 : 210,
      method: 'IQR + Z-score',
    },
  ]

  const totalOutliers = columnReports.reduce((acc, c) => acc + c.outlier_count, 0)

  const analysis = {
    profiler: { meta, duplicates, columns },
    anomaly: { total_outliers_found: totalOutliers, column_reports: columnReports },
  }

  const actions = isEcom
    ? [
        {
          column: 'customer_id',
          action: 'remove_duplicates',
          reason: 'Remove 412 exact duplicate rows to preserve entity uniqueness.',
          confidence: 0.96,
          parameters: {},
          affected_count: 412,
          risk: 'Low — exact full-row duplicates only.',
        },
        {
          column: 'age',
          action: 'cap_outliers',
          reason: 'Clamp negative ages (-3) and extreme values (>95) to IQR bounds.',
          confidence: 0.91,
          parameters: {},
          affected_count: 142,
          risk: 'Medium — verify whether senior ages >95 are valid.',
        },
        {
          column: 'age',
          action: 'median_imputation',
          reason: 'Impute 1,240 missing ages (8.04%) with column median (36.0) due to skewness.',
          confidence: 0.88,
          parameters: {},
          affected_count: 1240,
          risk: 'Low — preserves distribution center without distorting mean.',
        },
        {
          column: 'total_spend',
          action: 'cap_outliers',
          reason: 'Cap 485 upper-tail spend outliers (> $2,400) to stabilize distribution.',
          confidence: 0.82,
          parameters: {},
          affected_count: 485,
          risk: 'Medium — high spenders may be legitimate VIP orders.',
        },
        {
          column: 'membership_tier',
          action: 'constant_imputation',
          reason: 'Fill 1,850 missing tier labels with explicit "Standard" category.',
          confidence: 0.9,
          parameters: { value: 'Standard' },
          affected_count: 1850,
          risk: 'Low — preserves missingness distinction as an explicit tier.',
        },
      ]
    : [
        {
          column: isClinical ? 'patient_id' : 'transaction_id',
          action: 'remove_duplicates',
          reason: 'Remove 280 exact duplicate encounter/transaction rows.',
          confidence: 0.95,
          parameters: {},
          affected_count: 280,
          risk: 'Low — exact row duplicates.',
        },
        {
          column: isClinical ? 'systolic_bp' : 'amount_usd',
          action: 'median_imputation',
          reason: 'Impute missing numeric readings using median (conservative review advised for clinical/financial data).',
          confidence: 0.78,
          parameters: {},
          affected_count: 2400,
          risk: 'High in regulated domains — review whether missing values carry signal.',
        },
        {
          column: isClinical ? 'glucose' : 'latency_ms',
          action: 'cap_outliers',
          reason: 'Cap extreme readings outside IQR upper threshold.',
          confidence: 0.8,
          parameters: {},
          affected_count: 540,
          risk: 'Medium — extreme clinical/financial values may indicate true incidents.',
        },
      ]

  const scoreBefore = isEcom ? 61.4 : 64.8
  const scoreAfter = isEcom ? 96.2 : 92.6

  const quality = {
    quality_score_before: scoreBefore,
    quality_score_after: scoreAfter,
    improvement: Number((scoreAfter - scoreBefore).toFixed(1)),
    metrics_before: {
      row_count: rowCount,
      column_count: colCount,
      total_missing: totalMissing,
      missing_pct: totalMissingPct,
      columns_with_nulls: colsWithNulls,
      duplicate_rows: dupCount,
      duplicate_pct: dupPct,
      outlier_count: totalOutliers,
      quality_score: scoreBefore,
    },
    metrics_after: {
      row_count: rowCount - dupCount,
      column_count: colCount,
      total_missing: 0,
      missing_pct: 0.0,
      columns_with_nulls: 0,
      duplicate_rows: 0,
      duplicate_pct: 0.0,
      outlier_count: 0,
      quality_score: scoreAfter,
    },
    diff_summary: {
      rows_before: rowCount,
      rows_after: rowCount - dupCount,
      row_delta: -dupCount,
      rows_added: 0,
      rows_removed: dupCount,
      rows_modified: totalMissing + totalOutliers,
      columns_removed: [],
      columns_added: [],
      dtype_changes: [],
    },
    dimensions_before: {
      completeness: Number((100 - totalMissingPct).toFixed(1)),
      uniqueness: Number((100 - dupPct).toFixed(1)),
      validity: 96.0,
      consistency: 92.0,
      integrity: 100.0,
    },
    dimensions_after: {
      completeness: 100.0,
      uniqueness: 100.0,
      validity: 100.0,
      consistency: 100.0,
      integrity: Number((((rowCount - dupCount) / rowCount) * 100).toFixed(1)),
    },
    score_formula:
      'Weighted composite (0–100): 25% Missingness + 15% Uniqueness + 20% Schema Validity + 15% Anomaly Control + 25% Retention Completeness.',
  }

  const execution = {
    status: 'COMPLETED',
    log_entries: actions.map((act, idx) => ({
      column: act.column,
      action: act.action,
      execution_status: 'success',
      rows_affected: idx === 0 ? dupCount : act.affected_count,
      values_changed: idx === 0 ? 0 : act.affected_count,
      before_state: { null_count: idx === 0 ? 0 : act.affected_count },
      after_state: { null_count: 0 },
    })),
  }

  const catalogItem = DEMO_CATALOG.find((d) => d.key === type) || DEMO_CATALOG[0]
  return { analysis, strategy: { actions }, quality, execution, catalogItem }
}

