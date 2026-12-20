export function parseGrid(text, delimiter) {
  if (!text) return [];
  const rows = [];
  let row = [], cell = '', quoted = false, closed = false;
  for (let i = 0; i < text.length; i++) {
    const char = text[i];
    if (quoted) {
      if (char === '"' && text[i + 1] === '"') { cell += '"'; i++; }
      else if (char === '"') { quoted = false; closed = true; }
      else cell += char;
    } else if (char === delimiter || char === '\n' || char === '\r') {
      row.push(cell);
      cell = '';
      closed = false;
      if (char !== delimiter) {
        rows.push(row);
        row = [];
        if (char === '\r' && text[i + 1] === '\n') i++;
      }
    } else if (closed) {
      throw new Error('닫는 따옴표 뒤의 표 구분자를 확인해 주세요.');
    } else if (char === '"' && !cell) {
      quoted = true;
    } else cell += char;
  }
  if (quoted) throw new Error('닫히지 않은 따옴표가 있습니다.');
  if (row.length || cell || closed || text.endsWith(delimiter)) rows.push([...row, cell]);
  return rows;
}

export function guessDelimiter(text) {
  let quoted = false, commas = 0, tabs = 0;
  for (const char of text) {
    if (char === '"') quoted = !quoted;
    else if (!quoted && (char === '\r' || char === '\n')) break;
    else if (!quoted && char === ',') commas++;
    else if (!quoted && char === '\t') tabs++;
  }
  return tabs > commas ? '\t' : ',';
}

export function serializeGrid(rows, delimiter) {
  return rows.map(row => row.map(value => {
    const cell = String(value ?? '');
    return (row.length === 1 && !cell) || cell.includes(delimiter) || /["\r\n]/.test(cell)
      ? '"' + cell.replaceAll('"', '""') + '"' : cell;
  }).join(delimiter)).join('\r\n') + '\r\n';
}

export function emptyGrid() {
  return [
    Array.from({ length: 4 }, (_, index) => '열 ' + (index + 1)),
    ...Array.from({ length: 4 }, () => Array(4).fill('')),
  ];
}

export function prepareGridText(text) {
  if (!text) return '';
  const delimiter = guessDelimiter(text);
  try {
    const rows = parseGrid(text, delimiter);
    if (rows[0]?.length > 1 && rows.every(row => row.length === rows[0].length)) return text;
  } catch {
    // Plain text may contain quote characters and cannot be parsed as structured CSV.
  }
  const lines = text.replace(/(?:\r\n|\r|\n)$/, '').split(/\r\n|\r|\n/);
  return serializeGrid([['텍스트'], ...lines.map(line => [line])], ',');
}
