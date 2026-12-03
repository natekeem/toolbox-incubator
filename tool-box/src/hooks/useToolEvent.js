// DEV HARNESS STUB — 이식 시 실제 useToolEvent로 교체 (import 경로 동일 유지)
// 주의: 입력값·사용자 데이터는 절대 이벤트에 실어 보내지 않는다.
import { useCallback, useEffect } from 'react';

function emitDevEvent(eventName, toolId) {
  if (typeof window !== 'undefined' && window.__TOOLBOX_DEV_EVENTS__) {
    window.__TOOLBOX_DEV_EVENTS__.push({ eventName, toolId, ts: Date.now() });
  }
}

export default function useToolEvent(toolId) {
  const trackToolView = useCallback(() => {
    if (!toolId) return;
    emitDevEvent('tool_view', toolId);
  }, [toolId]);

  const trackToolRun = useCallback(() => {
    if (!toolId) return;
    emitDevEvent('tool_run', toolId);
  }, [toolId]);

  const trackToolSearch = useCallback(() => {
    if (!toolId) return;
    emitDevEvent('tool_search', toolId);
  }, [toolId]);

  useEffect(() => {
    trackToolView();
  }, [trackToolView]);

  return {
    trackToolView,
    trackToolRun,
    trackToolSearch,
  };
}
