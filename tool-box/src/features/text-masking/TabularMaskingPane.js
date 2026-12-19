import React, { useEffect, useState } from 'react';
import textMaskingApi from '../../api/textMaskingApi';
import { ALL_OPERATORS } from './textMaskingUtils';

const PAGE_SIZE = 20;

export default function TabularMaskingPane({
  rawText,
  includeUserDefaults,
  presetIds,
  policyIds,
  defaultOperator,
  sensitivity,
  onApplyMaskedCsv,
  onSaveTableRecipe,
}) {
  const [tableInfo, setTableInfo] = useState(null);
  const [dropCols, setDropCols] = useState({});
  const [fullMaskCols, setFullMaskCols] = useState({});
  const [colOperators, setColOperators] = useState({});
  const [selectedCells, setSelectedCells] = useState({});
  const [page, setPage] = useState(0);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    let active = true;
    const inspect = async () => {
      if (!rawText.trim()) return;
      setBusy(true);
      setErrorMsg('');
      try {
        const res = await textMaskingApi.inspectTable({
          text: rawText,
          max_preview_rows: 100,
          include_user_defaults: includeUserDefaults,
          preset_ids: presetIds,
          policy_ids: policyIds,
        });
        if (!active) return;
        setTableInfo(res);
        setPage(0);
        // Pre-populate recommended operators for sensitive columns
        const initOps = {};
        for (const col of res.columns || []) {
          if (col.recommended_sensitive) {
            initOps[col.column_name] = col.recommended_operator || defaultOperator;
          }
        }
        setColOperators(initOps);
        setDropCols({});
        setFullMaskCols({});
        setSelectedCells({});
      } catch (err) {
        if (active) setErrorMsg(err.message || '표 구조 분석에 실패했습니다.');
      } finally {
        if (active) setBusy(false);
      }
    };
    inspect();
    return () => {
      active = false;
    };
  }, [rawText, includeUserDefaults, presetIds, policyIds, defaultOperator]);

  const toggleCell = (rIdx, cIdx) => {
    const key = `${rIdx}:${cIdx}`;
    setSelectedCells((prev) => {
      const next = { ...prev };
      if (next[key]) delete next[key];
      else next[key] = { row: rIdx, col: cIdx };
      return next;
    });
  };

  const handleApplyTablePlan = async () => {
    if (!tableInfo) return;
    setBusy(true);
    setErrorMsg('');
    try {
      const dropList = Object.keys(dropCols).filter((k) => dropCols[k]);
      const fullMaskList = Object.keys(fullMaskCols).filter((k) => fullMaskCols[k]);
      const cellList = Object.values(selectedCells);
      const res = await textMaskingApi.applyTable({
        text: rawText,
        delimiter: tableInfo.delimiter,
        include_user_defaults: includeUserDefaults,
        preset_ids: presetIds,
        policy_ids: policyIds,
        drop_columns: dropList,
        mask_all_in_columns: fullMaskList,
        column_operators: colOperators,
        selected_cells: cellList,
        default_operator: defaultOperator,
        sensitivity,
        neutralize_formulas: true,
      });
      onApplyMaskedCsv(res, {
        text: rawText, include_user_defaults: includeUserDefaults, preset_ids: presetIds,
        policy_ids: policyIds, sensitivity, operator: defaultOperator,
      });
    } catch (err) {
      setErrorMsg(err.message || '표 마스킹 실행에 실패했습니다.');
    } finally {
      setBusy(false);
    }
  };

  if (!tableInfo || !Array.isArray(tableInfo.headers) || tableInfo.headers.length === 0) {
    return (
      <div className="tm-table-box">
        {busy ? '표 스키마 분석 중…' : errorMsg || '유효한 CSV/TSV 헤더를 확인할 수 없습니다.'}
      </div>
    );
  }

  const rows = tableInfo.preview_rows || [];
  const totalPages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const pageRows = rows.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  return (
    <div className="tm-table-box" data-testid="tabular-masking-pane">
      <div className="tm-row-between tm-wrap">
        <div className="tm-badge-row">
          <span className="tb-badge ok">{tableInfo.format.toUpperCase()} 표 모드</span>
          <span className="tb-badge">전체 {tableInfo.total_rows}행 · 미리보기 {rows.length}행</span>
          <span className="tb-badge warn">
            민감 추천 컬럼 {(tableInfo.columns || []).filter((c) => c.recommended_sensitive).length}개
          </span>
        </div>
        <div className="tm-badge-row">
          <button
            type="button"
            className="tb-btn"
            data-testid="table-save-plan-recipe-btn"
            onClick={() =>
              onSaveTableRecipe({
                input_format: tableInfo.format,
                drop_columns: Object.keys(dropCols).filter((k) => dropCols[k]),
                column_operators: colOperators,
              })
            }
          >
            처리 계획(Recipe)으로 저장
          </button>
          <button
            type="button"
            className="tb-btn tb-btn-primary"
            data-testid="table-apply-masking-btn"
            disabled={busy}
            onClick={handleApplyTablePlan}
          >
            {busy ? '적용 중…' : '🛡️ 표 마스킹 적용'}
          </button>
        </div>
      </div>

      {errorMsg && <div className="tb-alert error">{errorMsg}</div>}

      <div className="tm-table-scroll">
        <table className="tm-data-table">
          <thead>
            <tr>
              {tableInfo.columns.map((col) => {
                const cname = col.column_name;
                const isDropped = Boolean(dropCols[cname]);
                const isFullMasked = Boolean(fullMaskCols[cname]);
                return (
                  <th
                    key={col.column_index}
                    className={`${isDropped ? 'col-dropped' : ''} ${col.recommended_sensitive ? 'col-sensitive' : ''}`}
                    data-testid={`table-col-head-${cname}`}
                  >
                    <div className="tm-th-top">
                      <strong>{cname}</strong>
                      {col.recommended_sensitive && (
                        <span className="tb-badge warn">추천:{col.category}</span>
                      )}
                    </div>
                    <div className="tm-th-controls">
                      <label className="tm-mini-check">
                        <input
                          type="checkbox"
                          data-testid={`table-col-maskall-${cname}`}
                          checked={isFullMasked}
                          disabled={isDropped}
                          onChange={(e) =>
                            setFullMaskCols((p) => ({ ...p, [cname]: e.target.checked }))
                          }
                        />
                        <span>전체마스킹</span>
                      </label>
                      <label className="tm-mini-check">
                        <input
                          type="checkbox"
                          data-testid={`table-col-drop-${cname}`}
                          checked={isDropped}
                          onChange={(e) =>
                            setDropCols((p) => ({ ...p, [cname]: e.target.checked }))
                          }
                        />
                        <span>컬럼삭제</span>
                      </label>
                    </div>
                    <select
                      className="tm-col-op-select"
                      data-testid={`table-col-op-${cname}`}
                      disabled={isDropped}
                      value={colOperators[cname] || 'auto_detect'}
                      onChange={(e) =>
                        setColOperators((p) => ({ ...p, [cname]: e.target.value }))
                      }
                    >
                      <option value="auto_detect">자동 탐지</option>
                      {ALL_OPERATORS.filter((o) => o.id !== 'column_drop').map((op) => (
                        <option key={op.id} value={op.id}>
                          {op.label}
                        </option>
                      ))}
                    </select>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {pageRows.map((row, localIdx) => {
              const globalRowIdx = page * PAGE_SIZE + localIdx;
              return (
                <tr key={globalRowIdx}>
                  {row.map((cell, cIdx) => {
                    const cname = tableInfo.headers[cIdx];
                    const isDropped = Boolean(dropCols[cname]);
                    const isFull = Boolean(fullMaskCols[cname]);
                    const cellPicked = Boolean(selectedCells[`${globalRowIdx}:${cIdx}`]);
                    return (
                      <td
                        key={cIdx}
                        data-testid={`table-cell-${globalRowIdx}-${cIdx}`}
                        className={`${isDropped ? 'cell-dropped' : ''} ${
                          isFull || cellPicked ? 'cell-selected' : ''
                        }`}
                        onClick={() => !isDropped && toggleCell(globalRowIdx, cIdx)}
                        title="클릭하여 특정 셀 마스킹 지정/해제"
                      >
                        {cell}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {totalPages > 1 && (
        <div className="tm-row-between">
          <span className="tm-muted-sm">
            페이지 {page + 1} / {totalPages} (대용량 DOM 과부하 방지를 위한 샘플 페이지네이션)
          </span>
          <div className="tm-badge-row">
            <button
              type="button"
              className="tb-btn"
              disabled={page === 0}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
            >
              이전
            </button>
            <button
              type="button"
              className="tb-btn"
              disabled={page >= totalPages - 1}
              onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
            >
              다음
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
