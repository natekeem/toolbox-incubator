import React, { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { ComparisonDivider } from '../masking-policy/WorkspaceControls';
import textMaskingApi from '../../api/textMaskingApi';
import { ALL_OPERATORS } from './textMaskingUtils';
import { emptyGrid, guessDelimiter, parseGrid, serializeGrid } from './delimitedGrid';
import './StructuredTable.css';

const PAGE_SIZE = 20;
const EMPTY_COLUMN_WIDTH = 68;
const MAX_COLUMN_WIDTH = 248;
const ROW_NUMBER_WIDTH = 34;

export default function TabularMaskingPane({
  rawText, includeUserDefaults, presetIds, policyIds, defaultOperator, sensitivity, onApplyMaskedCsv,
  onEditText, onPlanEdited, onOutputChanged, onDefaultOperator, planDraftRef, tableResult, outputPending, syncScroll, wrapLines,
  restoredPlan, optionsContainer, inputDelimiter, runContainer, onReset, onLog, onToggleSync, onToggleWrap,
}) {
  const delimiter = inputDelimiter || guessDelimiter(rawText);
  const parsed = useMemo(() => {
    try {
      const loaded = parseGrid(rawText.replace(/^\uFEFF/, ''), delimiter);
      return { rows: loaded.length ? loaded : emptyGrid() };
    } catch (error) { return { rows: emptyGrid(), error: error.message }; }
  }, [rawText, delimiter]);
  const [headers, ...rows] = parsed.rows;
  const columns = headers.length;
  const [plans, setPlans] = useState({});
  const [selectedCells, setSelectedCells] = useState({});
  const [active, setActive] = useState(null);
  const [anchor, setAnchor] = useState(null);
  const columnEditor = active?.col ?? null;
  const columnWidths = useMemo(() => {
    const measured = parsed.rows[0].map(() => EMPTY_COLUMN_WIDTH);
    const canvas = document.createElement('canvas').getContext('2d');
    canvas.font = '12px ' + getComputedStyle(document.body).fontFamily;
    const add = (value, col) => {
      if (!value || measured[col] === MAX_COLUMN_WIDTH) return;
      const width = Math.ceil(canvas.measureText(value.slice(0, 120)).width) + 20;
      measured[col] = Math.min(MAX_COLUMN_WIDTH, Math.max(measured[col], width));
    };
    parsed.rows.forEach(row => row.slice(0, measured.length).forEach(add));
    tableResult?.headers?.forEach((header, index) => add(header, tableResult.source_columns[index]));
    tableResult?.preview_rows?.forEach(row => row.forEach((value, index) => add(value, tableResult.source_columns[index])));
    return measured;
  }, [parsed.rows, tableResult]);
  const [page, setPage] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const history = useRef({ past: [], future: [], expected: rawText });
  const generation = useRef(0);
  const sourcePane = useRef(null), resultPane = useRef(null);
  const syncing = useRef(false);
  const rowPage = Math.min(page, Math.max(0, Math.ceil(rows.length / PAGE_SIZE) - 1));
  const pendingFocus = useRef(null);
  const outputs = new Map((tableResult?.source_columns || []).map((source, output) => [source, output]));
  const last = rowPage * PAGE_SIZE;

  const tableError = error || parsed.error || (rows.some(row => row.length !== columns)
    ? '행마다 열 수가 다릅니다. 원본 파일의 구분자와 열 수를 확인해 주세요.' : '');
  useEffect(() => { if (tableError) onLog('error', tableError); }, [tableError, onLog]);
  useEffect(() => { if (busy) onLog('info', '표 마스킹을 시작했습니다.'); }, [busy, onLog]);

  useEffect(() => {
    generation.current++;
    setBusy(false);
    if (rawText !== history.current.expected) {
      history.current = { past: [], future: [], expected: rawText };
      setPlans({}); setSelectedCells({}); setPage(0); setActive(null); setAnchor(null);
    }
  }, [rawText, includeUserDefaults, presetIds, policyIds, sensitivity]);
  useEffect(() => () => {
    generation.current++;
    planDraftRef.current = null;
  }, [planDraftRef]);
  useEffect(() => {
    planDraftRef.current = {
      table_columns: Object.entries(plans).map(([index, plan]) => ({ index: Number(index), ...plan })),
      input_format: delimiter === '\t' ? 'tsv' : 'csv',
      drop_columns: Object.entries(plans).filter(([, plan]) => plan.action === 'drop').map(([index]) => headers[index]),
      column_operators: Object.fromEntries(Object.entries(plans).filter(([, plan]) => plan.action === 'mask')
        .map(([index, plan]) => [headers[index], plan.operator || defaultOperator])),
    };
  }, [planDraftRef, plans, delimiter, parsed.rows, defaultOperator]);
  useEffect(() => {
    if (!pendingFocus.current) return;
    const { row, col } = pendingFocus.current;
    sourcePane.current?.querySelector('[data-grid-row="' + row + '"][data-grid-col="' + col + '"]')?.focus();
    pendingFocus.current = null;
  }, [rowPage, rawText]);

  useEffect(() => {
    if (!restoredPlan) return;
    const legacy = {};
    headers.forEach((header, index) => {
      if (restoredPlan.drop_columns?.includes(header)) legacy[index] = { action: 'drop' };
      else if (restoredPlan.column_operators?.[header]) legacy[index] = {
        action: 'mask', operator: restoredPlan.column_operators[header],
      };
    });
    const byIndex = Object.fromEntries((restoredPlan.table_columns || []).filter(column =>
      Number.isInteger(column.index) && column.index >= 0 && column.index < headers.length)
      .map(({ index, ...plan }) => [index, plan]));
    setPlans({ ...legacy, ...byIndex });
    generation.current++;
  // Apply a template once per selection, using the current headers.
  }, [restoredPlan]);

  function invalidate() {
    generation.current++;
    setBusy(false);
    setError('');
    onPlanEdited();
  }
  function gridState() {
    return { value: rawText, delimiter, plans, selectedCells, page: rowPage };
  }
  function commit(next, { nextDelimiter = delimiter, afterEdit } = {}) {
    if (parsed.error || rows.some(row => row.length !== columns)) {
      setError('가져온 표의 열 수 또는 따옴표가 올바르지 않습니다. 원본을 수정해 다시 열어 주세요.');
      return false;
    }
    if (next[0].length > 512) { setError('표는 최대 512열까지 편집할 수 있습니다.'); return false; }
    const value = serializeGrid(next, nextDelimiter);
    if (Array.from(value).length > 1_000_000) { setError('표 편집 한도는 100만 자입니다.'); return false; }
    if (value === rawText) return false;
    history.current.past = [...history.current.past.slice(-19), gridState()];
    history.current.future = [];
    history.current.expected = value;
    invalidate();
    onEditText(value, nextDelimiter);
    afterEdit?.();
    return true;
  }
  function undo(redo = false) {
    const from = redo ? history.current.future : history.current.past;
    if (!from.length) return;
    const snapshot = from.pop();
    (redo ? history.current.past : history.current.future).push(gridState());
    history.current.expected = snapshot.value;
    setPlans(snapshot.plans);
    setSelectedCells(snapshot.selectedCells);
    setPage(snapshot.page);
    setActive(null);
    setAnchor(null);
    invalidate();
    onEditText(snapshot.value, snapshot.delimiter || delimiter);
  }
  function selectAfterEdit(row, col) {
    setActive({ row, col });
    setAnchor({ row, col });
    pendingFocus.current = { row, col };
    setPage(Math.floor(Math.max(0, row) / PAGE_SIZE));
  }
  function remapAxis(axis, mapIndex) {
    const adjusted = Object.values(selectedCells).flatMap(cell => {
      const index = mapIndex(cell[axis]);
      return index == null ? [] : [{ ...cell, [axis]: index }];
    });
    setSelectedCells(Object.fromEntries(adjusted.map(cell => [cell.row + ':' + cell.col, cell])));
    if (axis === 'col') {
      const remapColumns = entries => Object.fromEntries(Object.entries(entries).flatMap(([col, value]) => {
        const index = mapIndex(Number(col));
        return index == null ? [] : [[index, value]];
      }));
      setPlans(remapColumns(plans));
    }
  }
  function addRow(index) {
    const next = [...parsed.rows];
    next.splice(index + 1, 0, Array(columns).fill(''));
    commit(next, { afterEdit: () => {
      remapAxis('row', row => row < index ? row : row + 1);
      selectAfterEdit(index, active?.col ?? 0);
    } });
  }
  function addColumn(index) {
    const next = parsed.rows.map(line => [...line.slice(0, index), '', ...line.slice(index)]);
    commit(next, { afterEdit: () => {
      remapAxis('col', col => col < index ? col : col + 1);
      selectAfterEdit(-1, index);
    } });
  }
  function removeAxis(axis, removed) {
    if (removed == null || removed < 0 || (axis === 'col' ? columns < 2 : rows.length < 2)) return;
    const next = axis === 'col'
      ? parsed.rows.map(line => line.filter((_, col) => col !== removed))
      : parsed.rows.filter((_, index) => index !== removed + 1);
    commit(next, { afterEdit: () => {
      remapAxis(axis, index => index === removed ? null : index > removed ? index - 1 : index);
      selectAfterEdit(axis === 'row' ? Math.min(removed, rows.length - 2) : active?.row ?? -1,
        axis === 'col' ? Math.min(removed, columns - 2) : active?.col ?? 0);
    } });
  }
  function gridCopy(event) {
    if (!active || !anchor || active.row === -1 || anchor.row === -1 ||
        (active.row === anchor.row && active.col === anchor.col)) return;
    const [top, bottom] = [Math.min(active.row, anchor.row), Math.max(active.row, anchor.row)];
    const [left, right] = [Math.min(active.col, anchor.col), Math.max(active.col, anchor.col)];
    event.preventDefault();
    event.clipboardData.setData('text/plain', serializeGrid(rows.slice(top, bottom + 1).map(row => row.slice(left, right + 1)), '\t'));
  }
  function paste(event, row, col) {
    const value = event.clipboardData.getData('text/plain');
    if (!/[\t\r\n,]/.test(value)) return;
    event.preventDefault();
    try {
      const pasteDelimiter = guessDelimiter(value);
      const incoming = parseGrid(value, pasteDelimiter);
      if (!incoming.length) return;
      const start = row === -1 ? 0 : row + 1;
      const count = Math.max(columns, col + Math.max(...incoming.map(line => line.length)));
      if (count > 512) { setError('표는 최대 512열까지 편집할 수 있습니다.'); return; }
      if (start + incoming.length > 20_000) { setError('한 번에 붙여넣을 수 있는 범위를 초과했습니다.'); return; }
      const next = parsed.rows.map(line => Array.from({ length: count }, (_, index) => line[index] ?? ''));
      while (next.length < start + incoming.length) next.push(Array(count).fill(''));
      incoming.forEach((line, r) => line.forEach((cell, c) => { next[start + r][col + c] = cell; }));
      commit(next, { nextDelimiter: !rawText && row === -1 ? pasteDelimiter : delimiter });
    } catch (issue) { setError(issue.message); }
  }
  function focusCell(row, col, selectRange) {
    if (row < -1 || row >= rows.length || col < 0 || col >= columns) return;
    if (!selectRange) setAnchor({ row, col });
    setActive({ row, col });
    const targetPage = Math.floor(Math.max(0, row) / PAGE_SIZE);
    if (targetPage !== rowPage) {
      pendingFocus.current = { row, col };
      setPage(targetPage);
    } else sourcePane.current?.querySelector('[data-grid-row="' + row + '"][data-grid-col="' + col + '"]')?.focus();
  }
  function keyCell(event, row, col) {
    if ((event.ctrlKey || event.metaKey) && ['z', 'y'].includes(event.key.toLowerCase())) {
      event.preventDefault();
      undo(event.shiftKey || event.key.toLowerCase() === 'y');
      return;
    }
    const step = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1],
      Tab: [0, event.shiftKey ? -1 : 1], Enter: [1, 0] }[event.key];
    if (!step || event.altKey || event.ctrlKey || event.metaKey) return;
    if (event.key === 'ArrowLeft' && !event.shiftKey && event.target.selectionStart > 0) return;
    if (event.key === 'ArrowRight' && !event.shiftKey && event.target.selectionEnd < event.target.value.length) return;
    let nextRow = row + step[0], nextCol = col + step[1];
    if (event.key === 'Tab' && (nextCol < 0 || nextCol >= columns)) {
      nextRow += step[1];
      nextCol = nextCol < 0 ? columns - 1 : 0;
    }
    if (nextRow < -1 || nextRow >= rows.length) return;
    event.preventDefault();
    focusCell(nextRow, nextCol, event.shiftKey && event.key !== 'Tab');
  }
  function setPlan(col, value, refresh = false) {
    const next = { ...plans, [col]: { ...plans[col], ...value } };
    setPlans(next);
    if (refresh && tableResult) {
      onOutputChanged();
      apply({ nextPlans: next, refresh: true });
    } else {
      invalidate();
    }
  }
  function sync(event, other) {
    if (!syncScroll || syncing.current || !other.current) return;
    const from = event.currentTarget;
    const to = other.current;
    if (to.scrollLeft === from.scrollLeft && to.scrollTop === from.scrollTop) return;
    syncing.current = true;
    to.scrollTo(from.scrollLeft, from.scrollTop);
    requestAnimationFrame(() => { syncing.current = false; });
  }
  async function apply({ nextPlans = plans, nextOperator = defaultOperator, refresh = false } = {}) {
    if (!rawText || parsed.error || rows.some(row => row.length !== columns)) return;
    const request = ++generation.current;
    setBusy(true); setError('');
    try {
      const analysis = { text: rawText, include_user_defaults: includeUserDefaults, preset_ids: presetIds,
        policy_ids: policyIds, sensitivity, operator: nextOperator };
      const result = await textMaskingApi.applyTable({ ...analysis, operator: undefined, delimiter,
        default_operator: nextOperator, columns: Object.entries(nextPlans).map(([index, plan]) => ({ index: Number(index), ...plan })),
        selected_cells: Object.values(selectedCells) });
      if (request === generation.current) {
        onApplyMaskedCsv(result, analysis);
        if (refresh) onLog('info', '표의 변환 방식을 적용했습니다. 결과를 다시 검토해 주세요.');
      }
    } catch (issue) {
      if (request === generation.current) setError(issue.message);
    } finally { if (request === generation.current) setBusy(false); }
  }
  function cellInput(row, col, value) {
    return <input aria-label={row === -1 ? '열 ' + (col + 1) + ' 이름' : (row + 1) + '행 ' + (col + 1) + '열'}
      data-grid-row={row} data-grid-col={col} value={value ?? ''} placeholder={row === -1 ? '열 이름' : undefined}
      onFocus={() => { setActive({ row, col }); setAnchor(item => item || { row, col }); }}
      onMouseDown={event => { if (!event.shiftKey) setAnchor({ row, col }); }}
      onKeyDown={event => keyCell(event, row, col)} onPaste={event => paste(event, row, col)}
      onChange={event => {
        const next = parsed.rows.map(line => [...line]);
        next[row + 1][col] = event.target.value;
        commit(next);
      }} />;
  }
  function pane(result) {
    return <section className="sg-pane" aria-label={result ? '결과 표' : '원본 표'}>
      <header className="sg-pane-header tm-text-card-head">
        <div className="tm-card-head-line">
          <h3>{result ? '마스킹 결과' : '원본'}</h3>
          <small>{result ? (tableResult ? tableResult.masked_cell_count + '개 셀 적용' : '결과 없음')
            : rows.length + '행 · ' + columns + '열'}</small>
        </div>
        <div className="tm-card-head-tools">
          {!result && <>
            <label className="tm-view-check"><input type="checkbox" aria-label="스크롤 동기화" checked={syncScroll}
              onChange={onToggleSync} />동기화</label>
            <label className="tm-view-check"><input type="checkbox" checked={wrapLines} onChange={onToggleWrap} />줄바꿈</label>
            <div className="sg-header-actions" role="group" aria-label="원본 표 편집">
              <button type="button" className="tb-btn" aria-label="실행 취소" title="실행 취소"
                onClick={() => undo()} disabled={!history.current.past.length}>↶</button>
              <button type="button" className="tb-btn" aria-label="다시 실행" title="다시 실행"
                onClick={() => undo(true)} disabled={!history.current.future.length}>↷</button>
              <button type="button" className="tb-btn" data-testid="clear-input-btn" aria-label="전체 삭제" title="전체 삭제"
                onClick={onReset}>⌫</button>
            </div>
          </>}
          {result && outputPending && <small role="status">{busy ? '변환 방식 적용 중…' : '변환 결과를 다시 적용해 주세요.'}</small>}
          {result && tableResult && last >= tableResult.preview_rows.length && <small>처음 100행까지 미리보기</small>}
        </div>
      </header>
      <div className="sg-scroll" ref={result ? resultPane : sourcePane}
        onScroll={event => sync(event, result ? sourcePane : resultPane)} onCopy={result ? undefined : gridCopy}>
        <table className="sg-grid" style={{ width: ROW_NUMBER_WIDTH + columnWidths.reduce((sum, width) => sum + width, 0) }}>
          <colgroup><col style={{ width: ROW_NUMBER_WIDTH }}/>{columnWidths.map((width, col) => <col key={col} style={{ width }}/>)}</colgroup>
          <thead><tr><th className="sg-grid-corner">#
            {!result && <>
              <button type="button" className="sg-insert sg-insert-first-col" aria-label="첫 열 앞에 열 추가"
                title="첫 열 앞에 열 추가" onClick={() => addColumn(0)}>+</button>
              <button type="button" className="sg-insert sg-insert-first-row" aria-label="첫 행 앞에 행 추가"
                title="첫 행 앞에 행 추가" onClick={() => addRow(last)}>+</button>
            </>}
          </th>{headers.map((header, col) => {
            const output = outputs.get(col);
            const dropped = tableResult && output === undefined;
            return <th key={col} className={dropped ? 'sg-deleted' : (columnEditor === col ? 'sg-selected' : '')}>
              {result ? <span title={tableResult?.headers?.[output]}>{dropped ? '삭제됨' : tableResult?.headers?.[output] || '—'}</span>
                : <>{cellInput(-1, col, header)}
                  <button type="button" className="sg-insert sg-insert-col" aria-label={(col + 1) + '열 뒤에 열 추가'}
                    title={(col + 1) + '열 뒤에 열 추가'} onClick={() => addColumn(col + 1)}>+</button></>}
              {!result && plans[col]?.action && <small>{({ auto: '자동', mask: '전체', keep: '유지', drop: '삭제' })[plans[col].action]}</small>}
              {result && output !== undefined && tableResult?.headers?.[output] !== header && <small>이름 변경</small>}
            </th>;
          })}</tr></thead>
          <tbody>{rows.slice(last, last + PAGE_SIZE).map((row, index) => {
            const rowId = last + index;
            return <tr key={rowId}><th scope="row">{result ? rowId + 1 : <>
              <button type="button" className="sg-axis" aria-label={rowId + 1 + '행 선택'}
                onClick={() => focusCell(rowId, active?.col ?? 0, false)}>{rowId + 1}</button>
              <button type="button" className="sg-insert sg-insert-row" aria-label={rowId + 1 + '행 뒤에 행 추가'}
                title={rowId + 1 + '행 뒤에 행 추가'} onClick={() => addRow(rowId + 1)}>+</button>
            </>}</th>{headers.map((_, col) => {
              const output = outputs.get(col);
              const matching = active?.row === rowId && active?.col === col;
              const range = active && anchor && rowId >= Math.min(active.row, anchor.row) && rowId <= Math.max(active.row, anchor.row)
                && col >= Math.min(active.col, anchor.col) && col <= Math.max(active.col, anchor.col);
              const changed = result && tableResult?.preview_changes?.[rowId]?.[output];
              return <td key={col} data-testid={(result ? 'table-result-cell-' : 'table-cell-') + rowId + '-' + col}
                className={[matching || range ? 'sg-selected' : '', changed ? 'sg-changed' : '',
                  result && tableResult && output === undefined ? 'sg-deleted' : '',
                  selectedCells[rowId + ':' + col] ? 'sg-marked' : ''].filter(Boolean).join(' ')}
                onClick={() => { if (result) { setActive({ row: rowId, col }); setAnchor({ row: rowId, col }); } }}>
                {result ? <span title={tableResult?.preview_rows?.[rowId]?.[output]}>{tableResult?.preview_rows?.[rowId]?.[output] ?? '—'}</span>
                  : cellInput(rowId, col, row[col])}
              </td>;
            })}</tr>;
          })}</tbody>
        </table>
      </div>
    </section>;
  }
  return <div className={'sg-workbench' + (wrapLines ? ' sg-wrap' : '')} data-testid="tabular-masking-pane">

    <div className="sg-split sm-comparison">
      {pane(false)}
      <ComparisonDivider />
      {pane(true)}
    </div>
    {rows.length > PAGE_SIZE && <nav className="sg-toolbar tm-table-navigation" aria-label="표 페이지">
      <button className="tb-btn" disabled={!rowPage} onClick={() => setPage(rowPage - 1)}>이전</button>
      <span>{last + 1}–{Math.min(last + PAGE_SIZE, rows.length)}행 / 전체 {rows.length}행</span>
      <button className="tb-btn" disabled={(rowPage + 1) * PAGE_SIZE >= rows.length} onClick={() => setPage(rowPage + 1)}>다음</button>
    </nav>}
    {runContainer && createPortal(
      <button className="tb-btn tb-btn-primary tm-run-cta" data-testid="table-apply-masking-btn"
        disabled={busy || !rawText || !!parsed.error || rows.some(row => row.length !== columns)} onClick={() => apply()}>
        {busy ? '적용 중…' : '표 마스킹 실행'}
      </button>
      , runContainer)}
    {optionsContainer && createPortal(<>
      <section className="tm-option-group">
        <h4>변환 방식</h4>
        <label className="tm-option-field">기본 변환
          <select className="tm-full-select" aria-label="표 기본 변환" value={defaultOperator} onChange={event => {
            const nextOperator = event.target.value;
            onDefaultOperator(nextOperator);
            if (tableResult) {
              onOutputChanged();
              apply({ nextOperator, refresh: true });
            }
          }}>
            {ALL_OPERATORS.filter(item => item.id !== 'column_drop').map(item =>
              <option key={item.id} value={item.id}>{item.label}</option>)}
          </select>
        </label>
      </section>
      <section className="sg-result-controls tm-option-group">
      <h4>셀 편집</h4>
      <button className="tb-btn" disabled={active?.row == null || active.row < 0 || rows.length < 2}
        onClick={() => removeAxis('row', active.row)}>선택 행 삭제</button>
      <button className="tb-btn" disabled={active?.row == null || active.row < 0} onClick={() => {
        const key = active.row + ':' + active.col;
        invalidate();
        setSelectedCells(previous => {
          const next = { ...previous };
          if (next[key]) delete next[key];
          else next[key] = active;
          return next;
        });
      }}>선택 셀 마스킹 전환</button>
    </section>
    <section className="sg-column-options tm-option-group" role="region" aria-label="열 속성">
      <h4>열 설정</h4>
      {columnEditor === null ? <small className="tm-muted-sm">셀 또는 열 이름을 선택하세요.</small> : <>
      <strong>{columnEditor + 1}열{headers[columnEditor] && ' · ' + headers[columnEditor]}</strong>
      <label>처리 <select className="tm-full-select" aria-label="열 처리" value={plans[columnEditor]?.action || 'auto'} onChange={event => setPlan(columnEditor, { action: event.target.value })}>
        <option value="auto">자동 탐지</option><option value="keep">유지 · 정책 검사</option>
        <option value="mask">전체 마스킹</option><option value="drop">출력에서 삭제</option>
      </select></label>
      <label>변환 <select className="tm-full-select" aria-label="열 변환" value={plans[columnEditor]?.operator || ''} onChange={event => setPlan(columnEditor, { operator: event.target.value || null }, true)}>
        <option value="">기본 따름</option>{ALL_OPERATORS.filter(item => item.id !== 'column_drop').map(item =>
          <option key={item.id} value={item.id}>{item.label}</option>)}
      </select></label>
      <label>출력 열 이름 <input className="tm-search-input" value={plans[columnEditor]?.header ?? ''} onChange={event => setPlan(columnEditor, { header: event.target.value || null })} /></label>
      <button className="tb-btn" disabled={columns < 2} onClick={() => removeAxis('col', columnEditor)}>원본 열 삭제</button>
      </>}
    </section></>, optionsContainer)}
  </div>;
}
