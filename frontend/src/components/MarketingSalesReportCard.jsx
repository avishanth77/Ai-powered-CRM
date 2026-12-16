import React, { useEffect, useState } from 'react';
import { Download, Globe } from 'lucide-react';
import { reportApi } from '../api/reportApi';
import { useToast } from '../context/ToastContext';
import { formatCurrency } from '../utils/formatters';
import { extractErrorMessage } from '../utils/validation';

export const MarketingSalesReportCard = () => {
  const { showToast } = useToast();
  const [groupBy, setGroupBy] = useState('channel');
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [report, setReport] = useState({ stage_columns: [], rows: [] });

  const fetchReport = async () => {
    setLoading(true);
    try {
      const params = { group: groupBy };
      if (fromDate) params.from = fromDate;
      if (toDate) params.to = toDate;
      const res = await reportApi.getMarketingSales(params);
      setReport({
        stage_columns: res.stage_columns || [],
        rows: res.rows || [],
      });
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to load Marketing-to-Sales report'), 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchReport();
  }, [groupBy, fromDate, toDate]);

  const handleExportCsv = async () => {
    setExporting(true);
    try {
      const params = { group: groupBy };
      if (fromDate) params.from = fromDate;
      if (toDate) params.to = toDate;
      await reportApi.downloadMarketingSalesCsv(params);
      showToast('Marketing-to-Sales CSV exported.', 'success');
    } catch (err) {
      showToast(extractErrorMessage(err, 'CSV export failed'), 'error');
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="card" style={{ padding: '1.25rem', marginTop: '1.5rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <Globe size={18} color="var(--primary)" />
          <h3 style={{ margin: 0 }}>Marketing to Sales (entaura.ai Website Leads)</h3>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
          <select
            className="form-control"
            style={{ width: 'auto' }}
            value={groupBy}
            onChange={(e) => setGroupBy(e.target.value)}
            aria-label="Group website report by"
          >
            <option value="channel">Group by: First Channel</option>
            <option value="campaign">Group by: Campaign</option>
            <option value="capture_method">Group by: Capture Method</option>
          </select>
          <input
            type="date"
            className="form-control"
            style={{ width: 'auto' }}
            value={fromDate}
            onChange={(e) => setFromDate(e.target.value)}
            aria-label="From date"
          />
          <input
            type="date"
            className="form-control"
            style={{ width: 'auto' }}
            value={toDate}
            onChange={(e) => setToDate(e.target.value)}
            aria-label="To date"
          />
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={handleExportCsv}
            disabled={exporting}
          >
            <Download size={14} />
            <span>{exporting ? 'Exporting...' : 'Export CSV'}</span>
          </button>
        </div>
      </div>

      {loading ? (
        <div style={{ padding: '1.25rem', color: 'var(--text-dim)' }}>Loading marketing-to-sales report...</div>
      ) : report.rows.length === 0 ? (
        <div style={{ padding: '1.25rem', color: 'var(--text-dim)' }}>No website leads found for the selected filters.</div>
      ) : (
        <div className="table-responsive">
          <table className="crm-table">
            <thead>
              <tr>
                <th>Month</th>
                <th style={{ textTransform: 'capitalize' }}>{groupBy.replace('_', ' ')}</th>
                <th>Total Leads</th>
                {report.stage_columns.map((col) => (
                  <th key={col}>{col}</th>
                ))}
                <th>Won</th>
                <th>Won Value</th>
              </tr>
            </thead>
            <tbody>
              {report.rows.map((r, idx) => (
                <tr key={`${r.month}-${r.group_value}-${idx}`}>
                  <td>{r.month}</td>
                  <td><strong>{r.group_value}</strong></td>
                  <td>{r.total_leads}</td>
                  {report.stage_columns.map((col) => (
                    <td key={col}>{r.stages?.[col] || 0}</td>
                  ))}
                  <td>{r.won_count}</td>
                  <td>{formatCurrency(r.won_value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

export default MarketingSalesReportCard;
