import React, { useCallback, useEffect, useRef, useState } from 'react';

const levels = { info: '정보', success: '완료', warning: '경고', error: '오류' };
const dateFormat = new Intl.DateTimeFormat('ko-KR', {
  month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
});

export function useWorkspaceLog() {
  const [entries, setEntries] = useState([]);
  const nextId = useRef(0);
  const append = useCallback((level, message, testId) => {
    const entry = { id: ++nextId.current, time: new Date(), level, message, testId };
    setEntries(previous => [...previous.slice(-49), entry]);
  }, []);
  return [entries, append];
}

export default function WorkspaceLog({ entries }) {
  const list = useRef(null);
  useEffect(() => {
    list.current.scrollTop = list.current.scrollHeight;
  }, [entries]);
  return <section className="sm-work-log" aria-label="작업 로그">
    <h3>작업 로그</h3>
    <ol ref={list} role="log" aria-label="작업 상태 이력" tabIndex={0}>
      {entries.length === 0 && <li className="sm-log-empty">기록된 작업이 없습니다.</li>}
      {entries.map(({ id, time, level, message, testId }) => <li key={id} className={'sm-log-' + level}
        data-testid={testId && entries.findLast(entry => entry.testId === testId)?.id === id ? testId : undefined}>
        <time dateTime={time.toISOString()}>{dateFormat.format(time)}</time>
        <strong>{levels[level]}</strong>
        <span>{message}</span>
      </li>)}
    </ol>
  </section>;
}
