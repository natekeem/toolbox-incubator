import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { apiClient } from '../../api/client';
import './CyberChef.css';

export default function RecipeRunnerPage() {
  const { recipeId } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const pinnedParam = searchParams.get('v');

  const runnerFrameRef = useRef(null);
  const fileInputRef = useRef(null);

  const [engineReady, setEngineReady] = useState(false);
  const [recipe, setRecipe] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [loading, setLoading] = useState(true);

  const [inputText, setInputText] = useState('');
  const [localFile, setLocalFile] = useState(null); // { name, size, buffer }
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState('');
  const [result, setResult] = useState(null); // { output, byteLength, bytesBase64, durationMs }
  const [copiedMsg, setCopiedMsg] = useState('');

  const fetchDetail = useCallback(async () => {
    setLoading(true);
    setLoadError('');
    try {
      const qs = pinnedParam ? `?v=${encodeURIComponent(pinnedParam)}` : '';
      const data = await apiClient.get(`/api/recipes/${encodeURIComponent(recipeId)}${qs}`);
      setRecipe(data);
    } catch (e) {
      setLoadError(e.message);
      setRecipe(null);
    } finally {
      setLoading(false);
    }
  }, [recipeId, pinnedParam]);

  useEffect(() => {
    fetchDetail();
  }, [fetchDetail]);

  useEffect(() => {
    const onMsg = (ev) => {
      if (ev.origin === window.location.origin && ev.data?.type === 'cyberchef:ready') {
        setEngineReady(true);
      }
    };
    window.addEventListener('message', onMsg);
    return () => window.removeEventListener('message', onMsg);
  }, []);

  const handlePickFile = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    const buffer = await file.arrayBuffer();
    setLocalFile({ name: file.name, size: file.size, buffer });
    setResult(null);
    setRunError('');
  };

  const handleRun = async () => {
    if (!recipe) return;
    const bridge = runnerFrameRef.current?.contentWindow?.__cyberchefToolBox;
    if (!bridge) {
      setRunError('CyberChef 브라우저 워커 엔진을 초기화하는 중입니다. 잠시 후 다시 시도해 주세요.');
      return;
    }
    setRunning(true);
    setRunError('');
    try {
      const payload = localFile ? localFile.buffer.slice(0) : inputText;
      const out = await bridge.bakeInBrowser(recipe.recipe_json, payload);
      setResult(out);
    } catch (err) {
      setRunError(err.message || String(err));
      setResult(null);
    } finally {
      setRunning(false);
    }
  };

  const copyShareUrl = async (pinned = false) => {
    const url = pinned
      ? `${window.location.origin}/tools/recipe/${recipe.id}?v=${recipe.version}`
      : `${window.location.origin}/tools/recipe/${recipe.id}`;
    await navigator.clipboard?.writeText(url);
    setCopiedMsg(pinned ? `v${recipe.version} 고정 URL 복사됨` : '최신 공유 URL 복사됨');
    setTimeout(() => setCopiedMsg(''), 2200);
  };

  const downloadResult = () => {
    if (!result) return;
    let blob;
    if (result.bytesBase64) {
      const bin = atob(result.bytesBase64);
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      blob = new Blob([bytes], { type: 'application/octet-stream' });
    } else {
      blob = new Blob([result.output], { type: 'text/plain;charset=utf-8' });
    }
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `${recipe?.id || 'recipe'}-output.txt`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };

  return (
    <div className="tb-container">
      {/* Hidden same-origin official CyberChef engine frame for genuine browser-local Worker execution */}
      <iframe
        ref={runnerFrameRef}
        title="CyberChef Local Worker Engine"
        src="/tool-integrations/cyberchef/index.html?runner=1"
        style={{ width: 0, height: 0, border: 0, position: 'absolute', visibility: 'hidden' }}
        onLoad={() => {
          if (runnerFrameRef.current?.contentWindow?.__cyberchefToolBox?.isReady()) {
            setEngineReady(true);
          }
        }}
      />

      {loading && <div className="tb-card">레시피 정보를 불러오고 있습니다…</div>}

      {!loading && loadError && (
        <div className="tb-card">
          <div className="tb-alert error">{loadError}</div>
          <Link to="/tools/cyberchef" className="tb-btn">← CyberChef Studio로 돌아가기</Link>
        </div>
      )}

      {!loading && recipe && (
        <>
          <div className="tb-card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 14, flexWrap: 'wrap' }}>
              <div>
                <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap', marginBottom: 8 }}>
                  <span className="tb-badge ok">브라우저 로컬 실행 · 서버 입력 전송 없음</span>
                  <span className="tb-badge">{recipe.category}</span>
                  <span className="tb-badge">
                    {recipe.pinned_version
                      ? `고정 버전 v${recipe.version} (최신 v${recipe.latest_version})`
                      : `최신 게시 버전 v${recipe.version}`}
                  </span>
                </div>
                <h1 style={{ margin: '0 0 6px', fontSize: 22 }}>{recipe.title}</h1>
                <p style={{ margin: 0, color: 'var(--text-secondary)' }}>
                  {recipe.description || '입력 데이터를 넣고 변환 실행을 누르면 브라우저 내에서 즉시 결과를 반환합니다.'}
                </p>
                <div style={{ marginTop: 10, fontSize: 12, color: 'var(--text-secondary)' }}>
                  게시자: <strong>{recipe.author_name}</strong> ({recipe.author_dept})
                </div>
              </div>

              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                {recipe.versions?.length > 1 && (
                  <select
                    aria-label="레시피 실행 버전 선택"
                    className="tb-btn"
                    value={pinnedParam || ''}
                    onChange={(e) => {
                      const val = e.target.value;
                      if (val) setSearchParams({ v: val });
                      else setSearchParams({});
                    }}
                  >
                    <option value="">최신 버전 (v{recipe.latest_version})</option>
                    {recipe.versions.map((ver) => (
                      <option key={ver.version} value={String(ver.version)}>
                        v{ver.version} 고정 ({ver.change_note || ver.created_at.slice(0, 10)})
                      </option>
                    ))}
                  </select>
                )}
                <button type="button" className="tb-btn" onClick={() => copyShareUrl(false)}>
                  🔗 공유 URL 복사
                </button>
                <button type="button" className="tb-btn" onClick={() => copyShareUrl(true)}>
                  📌 v{recipe.version} 고정 URL
                </button>
                <Link to={`/tools/cyberchef?openRecipe=${encodeURIComponent(recipe.id)}`} className="tb-btn">
                  🔧 원본 Studio에서 열기
                </Link>
              </div>
            </div>

            {copiedMsg && (
              <div className="tb-alert ok" style={{ marginTop: 12, marginBottom: 0 }}>
                {copiedMsg} (URL에는 입력 데이터가 절대 포함되지 않습니다)
              </div>
            )}

            <div style={{ marginTop: 14, paddingTop: 14, borderTop: '1px solid var(--border-color)' }}>
              <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginBottom: 6 }}>
                실행 파이프라인 ({recipe.step_count}단계):
              </div>
              <div className="cc-op-chain">
                {recipe.recipe_json.map((step, idx) => (
                  <React.Fragment key={idx}>
                    {idx > 0 && <span style={{ color: 'var(--text-secondary)' }}>→</span>}
                    <span className="cc-op-pill">{step.op}</span>
                  </React.Fragment>
                ))}
              </div>
            </div>
          </div>

          <div className="cc-runner-grid">
            <section className="tb-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10, gap: 8, flexWrap: 'wrap' }}>
                <h2 style={{ margin: 0, fontSize: 16 }}>1. 간편 입력</h2>
                <div style={{ display: 'flex', gap: 6 }}>
                  <input ref={fileInputRef} type="file" hidden onChange={handlePickFile} />
                  <button type="button" className="tb-btn" onClick={() => fileInputRef.current?.click()}>
                    📂 로컬 파일 선택
                  </button>
                  {(inputText || localFile) && (
                    <button
                      type="button"
                      className="tb-btn"
                      onClick={() => {
                        setInputText('');
                        setLocalFile(null);
                        setResult(null);
                        setRunError('');
                      }}
                    >
                      비우기
                    </button>
                  )}
                </div>
              </div>

              {localFile ? (
                <div
                  style={{
                    padding: 16,
                    borderRadius: 10,
                    border: '1px solid var(--border-color)',
                    background: 'var(--card-elevated)',
                    marginBottom: 12,
                  }}
                >
                  <strong>선택된 로컬 파일:</strong> {localFile.name} ({localFile.size.toLocaleString()} bytes)
                  <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 4 }}>
                    파일 바이트는 브라우저 메모리에서만 읽히며 서버로 업로드되지 않습니다.
                  </div>
                </div>
              ) : (
                <textarea
                  aria-label="변환할 입력 데이터"
                  className="cc-io-box"
                  value={inputText}
                  onChange={(e) => setInputText(e.target.value)}
                  placeholder="변환할 문자열을 붙여넣거나 상단의 [로컬 파일 선택]을 클릭하세요."
                />
              )}

              <div style={{ marginTop: 12, display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10 }}>
                <span style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
                  {engineReady ? '🟢 CyberChef 로컬 워커 준비 완료' : '⏳ CyberChef 로컬 워커 로딩 중…'}
                </span>
                <button
                  type="button"
                  className="tb-btn tb-btn-primary"
                  disabled={!engineReady || running}
                  onClick={handleRun}
                >
                  {running ? '변환 중…' : '⚡ 변환 실행'}
                </button>
              </div>
            </section>

            <section className="tb-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10, gap: 8, flexWrap: 'wrap' }}>
                <h2 style={{ margin: 0, fontSize: 16 }}>
                  2. 변환 결과
                  {result && (
                    <span style={{ fontWeight: 400, fontSize: 12, color: 'var(--text-secondary)', marginLeft: 8 }}>
                      ({result.byteLength.toLocaleString()} bytes · {result.durationMs} ms)
                    </span>
                  )}
                </h2>
                <div style={{ display: 'flex', gap: 6 }}>
                  <button
                    type="button"
                    className="tb-btn"
                    disabled={!result}
                    onClick={() => navigator.clipboard?.writeText(result.output)}
                  >
                    📋 결과 복사
                  </button>
                  <button type="button" className="tb-btn" disabled={!result} onClick={downloadResult}>
                    💾 결과 다운로드
                  </button>
                </div>
              </div>

              {runError && <div className="tb-alert error">{runError}</div>}

              <textarea
                aria-label="변환 결과 출력"
                className="cc-io-box"
                readOnly
                value={result ? result.output : ''}
                placeholder="변환 실행을 클릭하면 결과가 여기에 표시됩니다."
              />
            </section>
          </div>
        </>
      )}
    </div>
  );
}
