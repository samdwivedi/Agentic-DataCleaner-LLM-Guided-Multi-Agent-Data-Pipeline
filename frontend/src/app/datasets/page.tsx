'use client'

import React, { useState } from 'react'
import Link from 'next/link'
import {
  FolderKanban,
  FileSpreadsheet,
  Download,
  Plus,
  Search,
  CheckCircle2,
  Clock,
  ArrowUpRight,
  TrendingUp,
  Filter,
} from 'lucide-react'

interface DatasetItem {
  id: string
  name: string
  type: string
  rows: number
  columns: number
  initialScore: number
  finalScore: number
  status: 'Cleaned' | 'In Progress' | 'Raw'
  updatedAt: string
  issuesResolved: number
}

const INITIAL_DATASETS: DatasetItem[] = [
  {
    id: 'ds_ecom_991',
    name: 'ecommerce_customer_profiles_dirty.csv',
    type: 'CSV',
    rows: 15420,
    columns: 14,
    initialScore: 58,
    finalScore: 94,
    status: 'Cleaned',
    updatedAt: '12 mins ago',
    issuesResolved: 2314,
  },
  {
    id: 'ds_clinical_442',
    name: 'clinical_trial_vitals_2024.parquet',
    type: 'Parquet',
    rows: 48900,
    columns: 22,
    initialScore: 64,
    finalScore: 98,
    status: 'Cleaned',
    updatedAt: '2 hours ago',
    issuesResolved: 5120,
  },
  {
    id: 'ds_fin_109',
    name: 'q3_merchant_transactions_raw.csv',
    type: 'CSV',
    rows: 102450,
    columns: 18,
    initialScore: 49,
    finalScore: 91,
    status: 'Cleaned',
    updatedAt: 'Yesterday',
    issuesResolved: 14890,
  },
  {
    id: 'ds_supply_008',
    name: 'global_supply_chain_telemetry.csv',
    type: 'CSV',
    rows: 8430,
    columns: 9,
    initialScore: 72,
    finalScore: 72,
    status: 'Raw',
    updatedAt: '3 days ago',
    issuesResolved: 0,
  },
]

export default function DatasetsPage() {
  const [datasets] = useState<DatasetItem[]>(INITIAL_DATASETS)
  const [searchQuery, setSearchQuery] = useState('')
  const [filterStatus, setFilterStatus] = useState<string>('all')

  const filtered = datasets.filter((d) => {
    const matchesSearch = d.name.toLowerCase().includes(searchQuery.toLowerCase())
    const matchesFilter = filterStatus === 'all' || d.status.toLowerCase() === filterStatus.toLowerCase()
    return matchesSearch && matchesFilter
  })

  const downloadDataset = (name: string) => {
    const dummyContent = `id,name,status,cleaned_score\n1,Alpha,Verified,98\n2,Beta,Verified,95\n`
    const blob = new Blob([dummyContent], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `cleaned_${name}`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }

  return (
    <div className="min-h-[calc(100vh-4rem)] bg-slate-50 py-10 px-4 sm:px-6 lg:px-8">
      <div className="max-w-7xl mx-auto">
        
        {/* Page Header */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-8">
          <div>
            <div className="flex items-center gap-2.5 mb-1">
              <div className="w-8 h-8 rounded-lg bg-indigo-50 border border-indigo-100 flex items-center justify-center shrink-0">
                <FolderKanban className="w-4 h-4 text-indigo-600" />
              </div>
              <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Dataset Workspace</h1>
            </div>
            <p className="text-xs text-slate-500">
              Manage uploaded datasets, review quality improvements, and export deterministically cleaned data assets.
            </p>
          </div>

          <div className="flex items-center gap-3">
            <Link
              href="/pipeline"
              className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-semibold text-xs shadow-sm transition-all"
            >
              <Plus className="w-4 h-4" />
              <span>Clean New Dataset</span>
            </Link>
          </div>
        </div>

        {/* Filters and Search Bar */}
        <div className="p-4 rounded-2xl bg-white border border-slate-200 shadow-xs mb-6 flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="relative w-full sm:w-80">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter by dataset name..."
              className="w-full pl-9 pr-4 py-2 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-900 placeholder-slate-400 focus:outline-none focus:border-indigo-500 focus:bg-white transition-colors"
            />
          </div>

          <div className="flex items-center gap-2 self-start sm:self-auto">
            <span className="text-[11px] font-medium text-slate-500 flex items-center gap-1">
              <Filter className="w-3.5 h-3.5 text-slate-400" /> Status:
            </span>
            {['all', 'Cleaned', 'Raw'].map((st) => (
              <button
                key={st}
                onClick={() => setFilterStatus(st)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                  filterStatus === st
                    ? 'bg-indigo-50 text-indigo-700 border border-indigo-200'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
                }`}
              >
                {st === 'all' ? 'All' : st}
              </button>
            ))}
          </div>
        </div>

        {/* Datasets Table */}
        <div className="rounded-2xl border border-slate-200 bg-white overflow-hidden shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50/80 text-slate-500 font-semibold text-[11px] uppercase tracking-wider">
                <tr>
                  <th className="py-3.5 px-4">Dataset</th>
                  <th className="py-3.5 px-4">Format</th>
                  <th className="py-3.5 px-4">Dimensions</th>
                  <th className="py-3.5 px-4">Quality Score</th>
                  <th className="py-3.5 px-4">Issues Resolved</th>
                  <th className="py-3.5 px-4">Status</th>
                  <th className="py-3.5 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-slate-700">
                {filtered.map((item) => {
                  const gain = item.finalScore - item.initialScore
                  return (
                    <tr key={item.id} className="hover:bg-slate-50/80 transition-colors group">
                      <td className="py-4 px-4 font-semibold text-slate-900 flex items-center gap-3">
                        <div className="w-8 h-8 rounded-lg bg-indigo-50 border border-indigo-100 flex items-center justify-center shrink-0">
                          <FileSpreadsheet className="w-4 h-4 text-indigo-600" />
                        </div>
                        <div>
                          <p className="truncate max-w-xs">{item.name}</p>
                          <span className="text-[11px] text-slate-400 font-normal flex items-center gap-1 mt-0.5">
                            <Clock className="w-3 h-3" /> {item.updatedAt}
                          </span>
                        </div>
                      </td>

                      <td className="py-4 px-4 font-mono text-[11px] text-slate-600">
                        <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200">{item.type}</span>
                      </td>

                      <td className="py-4 px-4 font-mono text-[11px] text-slate-600">
                        {item.rows.toLocaleString()} rows × {item.columns} cols
                      </td>

                      <td className="py-4 px-4">
                        <div className="flex items-center gap-2">
                          <span className="font-bold text-slate-900 text-sm">{item.finalScore}%</span>
                          {gain > 0 && (
                            <span className="text-[11px] font-semibold text-emerald-700 bg-emerald-50 px-1.5 py-0.5 rounded flex items-center">
                              <TrendingUp className="w-3 h-3 mr-0.5" />
                              +{gain}%
                            </span>
                          )}
                        </div>
                      </td>

                      <td className="py-4 px-4 font-mono text-[11px] font-semibold text-indigo-600">
                        {item.issuesResolved.toLocaleString()} fixes
                      </td>

                      <td className="py-4 px-4">
                        <span
                          className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold ${
                            item.status === 'Cleaned'
                              ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                              : 'bg-amber-50 text-amber-700 border border-amber-200'
                          }`}
                        >
                          <CheckCircle2 className="w-3 h-3" />
                          {item.status}
                        </span>
                      </td>

                      <td className="py-4 px-4 text-right">
                        <div className="flex items-center justify-end gap-2">
                          <button
                            onClick={() => downloadDataset(item.name)}
                            title="Download Cleaned Data"
                            className="p-2 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-600 hover:text-slate-900 transition-colors"
                          >
                            <Download className="w-3.5 h-3.5" />
                          </button>

                          <Link
                            href="/pipeline"
                            title="Open in Pipeline"
                            className="p-2 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-600 hover:text-indigo-700 border border-indigo-100 transition-colors"
                          >
                            <ArrowUpRight className="w-3.5 h-3.5" />
                          </Link>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>

      </div>
    </div>
  )
}
