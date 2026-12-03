import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import recipeApi from '../../api/recipeApi';
import { useAuth } from '../../auth/AuthContext';
import ToolLayout from '../../components/common/ToolLayout';
import useToolEvent from '../../hooks/useToolEvent';
import { CYBERCHEF_SAMPLE_PRESETS, SAMPLE_RECIPE_CATEGORIES } from './cyberchefUtils';
import './CyberChef.css';

const TOOL_ID = 'cyberchef';
const CYBERCHEF_IFRAME_SRC = '/tool-integrations/cyberchef/index.html?embed=1&v=ko14&theme=light';

export default function CyberChef() {
  const { trackToolRun } = useToolEvent(TOOL_ID);
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const iframeRef = useRef(null);

  const [studioReady, setStudioReady] = useState(false);
  const [recipes, setRecipes] = useState([]);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [publishOpen, setPublishOpen] = useState(false);
  const [sampleModalOpen, setSampleModalOpen] = useState(false);
  const [sampleCategory, setSampleCategory] = useState('전체');
  const [selectedSampleId, setSelectedSampleId] = useState(CYBERCHEF_SAMPLE_PRESETS[0].id);
  const [activeSampleTitle, setActiveSampleTitle] = useState('');

  const [editingRecipe, setEditingRecipe] = useState(null);
  const [capturedSteps, setCapturedSteps] = useState([]);
  const [title, setTitle] = useState('');
  const [category, setCategory] = useState('Log & Payload');
  const [description, setDescription] = useState('');
  const [status, setStatus] = useState('published');
  const [visibility, setVisibility] = useState('authenticated');
  const [changeNote, setChangeNote] = useState('');
  const [formError, setFormError] = useState('');
  const [formSuccess, setFormSuccess] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const fetchRecipes = useCallback(async () => {
    try {
      const res = await recipeApi.getRecipes();
      setRecipes(res?.recipes || []);
    } catch {
      setRecipes([]);
    }
  }, []);

  useEffect(() => {
    fetchRecipes();
  }, [fetchRecipes]);

  useEffect(() => {
    const onMsg = (ev) => {
      if (ev.origin === window.location.origin && ev.data?.type === 'cyberchef:ready') {
        setStudioReady(true);
        iframeRef.current?.contentWindow?.postMessage(
          { type: 'toolbox:theme', theme: 'light' },
          window.location.origin
        );
      }
    };
    window.addEventListener('message', onMsg);
    return () => window.removeEventListener('message', onMsg);
  }, []);

  useEffect(() => {
    const openId = searchParams.get('openRecipe');
    if (!studioReady || !openId) return;
    let cancelled = false;
    (async () => {
      try {
        const detail = await recipeApi.getRecipeDetail(openId);
        if (cancelled) return;
        const bridge = iframeRef.current?.contentWindow?.__cyberchefToolBox;
        if (bridge) {
          bridge.setRecipeOnly(detail.recipe_json);
        } else {
          iframeRef.current?.contentWindow?.postMessage(
            { type: 'toolbox:set-recipe', recipe: detail.recipe_json },
            window.location.origin
          );
        }
        if (detail.author_id === user?.id || user?.role === 'admin') {
          setEditingRecipe(detail);
        }
        searchParams.delete('openRecipe');
        setSearchParams(searchParams, { replace: true });
      } catch (e) {
        alert(`레시피 불러오기 실패: ${e.message}`);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [studioReady, searchParams, setSearchParams, user]);

  const openPublishModal = async (asNew = false) => {
    setFormError('');
    setFormSuccess(null);
    const bridge = iframeRef.current?.contentWindow?.__cyberchefToolBox;
    const steps = bridge ? bridge.getRecipeOnly() : [];
    setCapturedSteps(steps);

    if (!asNew && editingRecipe) {
      setTitle(editingRecipe.title);
      setCategory(editingRecipe.category || 'Log & Payload');
      setDescription(editingRecipe.description || '');
      setStatus(editingRecipe.status === 'disabled' ? 'draft' : editingRecipe.status);
      setVisibility(editingRecipe.visibility || 'authenticated');
      setChangeNote(`v${editingRecipe.version + 1} 연산 업데이트`);
    } else {
      setEditingRecipe(null);
      setTitle('');
      setCategory('Log & Payload');
      setDescription('');
      setStatus('published');
      setVisibility('authenticated');
      setChangeNote('최초 게시');
    }
    setPublishOpen(true);
  };

  const handleSavePublish = async (e) => {
    e.preventDefault();
    setFormError('');
    setFormSuccess(null);
    setSubmitting(true);
    try {
      const payload = {
        title,
        category,
        description,
        status,
        visibility,
        change_note: changeNote,
        recipe_json: capturedSteps,
      };
      const saved = editingRecipe
        ? await recipeApi.updateRecipe(editingRecipe.id, payload)
        : await recipeApi.createRecipe(payload);
      setEditingRecipe(saved);
      setFormSuccess(saved);
      trackToolRun();
      await fetchRecipes();
    } catch (err) {
      setFormError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const loadIntoStudio = (rec) => {
    const bridge = iframeRef.current?.contentWindow?.__cyberchefToolBox;
    if (bridge) {
      bridge.setRecipeOnly(rec.recipe_json);
    }
    setActiveSampleTitle('');
    if (rec.author_id === user?.id || user?.role === 'admin') {
      setEditingRecipe(rec);
    } else {
      setEditingRecipe(null);
    }
    setDrawerOpen(false);
  };

  const applySamplePreset = (preset) => {
    if (!preset) return;
    const bridge = iframeRef.current?.contentWindow?.__cyberchefToolBox;
    if (bridge?.loadSample) {
      bridge.loadSample(preset.recipe_json, preset.sampleInput);
    } else {
      iframeRef.current?.contentWindow?.postMessage(
        { type: 'toolbox:load-sample', recipe: preset.recipe_json, input: preset.sampleInput },
        window.location.origin
      );
    }
    setEditingRecipe(null);
    setActiveSampleTitle(preset.title);
    setSampleModalOpen(false);
    trackToolRun();
  };

  const filteredSamples =
    sampleCategory === '전체'
      ? CYBERCHEF_SAMPLE_PRESETS
      : CYBERCHEF_SAMPLE_PRESETS.filter((p) => p.category === sampleCategory);

  const selectedSample =
    filteredSamples.find((p) => p.id === selectedSampleId) ||
    filteredSamples[0] ||
    CYBERCHEF_SAMPLE_PRESETS[0];

  const handleChangeStatus = async (rec, nextStatus) => {
    try {
      await recipeApi.updateRecipeStatus(rec.id, {
        status: nextStatus,
        visibility: rec.visibility,
      });
      await fetchRecipes();
    } catch (err) {
      alert(err.message);
    }
  };

  const handleDelete = async (rec) => {
    if (!window.confirm(`'${rec.title}' 레시피를 영구 삭제할까요?`)) return;
    try {
      await recipeApi.deleteRecipe(rec.id);
      if (editingRecipe?.id === rec.id) setEditingRecipe(null);
      await fetchRecipes();
    } catch (err) {
      alert(err.message);
    }
  };

  return (
    <ToolLayout
      title="CyberChef Studio + Recipe Publish"
      description="브라우저 로컬 데이터 변환 스튜디오 및 안전 레시피 공유 플랫폼"
      toolId={TOOL_ID}
      superWide
    >
      <div className="tool-cyberchef-root">
        <div className="tb-subbar" role="region" aria-label="CyberChef Studio 및 레시피 관리">
          <div className="tb-subbar-info">
            <span className="tb-badge ok">로컬 브라우저 연산 (입력 서버 미전송)</span>
            <span>
              <strong>👨‍🍳 CyberChef Studio (v11.6.0 원본)</strong>
              {editingRecipe && (
                <>
                  {' '}· 편집 중: <strong>{editingRecipe.title}</strong> (현재 v{editingRecipe.version})
                </>
              )}
              {!editingRecipe && activeSampleTitle && (
                <>
                  {' '}· 예시 적용됨: <strong>{activeSampleTitle}</strong>
                </>
              )}
            </span>
          </div>

          <div className="tool-cyberchef-actions">
            <button
              type="button"
              className="tb-btn tool-cyberchef-btn-sample"
              disabled={!studioReady}
              onClick={() => setSampleModalOpen(true)}
            >
              💡 샘플 조합 미리보기
            </button>
            {editingRecipe && (
              <button type="button" className="tb-btn" onClick={() => openPublishModal(true)}>
                ＋ 새 레시피로 저장
              </button>
            )}
            <button
              type="button"
              className="tb-btn tb-btn-primary"
              disabled={!studioReady}
              onClick={() => openPublishModal(false)}
            >
              📤 {editingRecipe ? `수정 버전(v${editingRecipe.version + 1}) 저장/게시` : '현재 레시피 게시'}
            </button>
            <button
              type="button"
              className="tb-btn"
              onClick={() => {
                fetchRecipes();
                setDrawerOpen(true);
              }}
            >
              📚 게시된 레시피 목록 ({recipes.length})
            </button>
          </div>
        </div>

        <iframe
          ref={iframeRef}
          title="CyberChef Studio Workbench"
          src={CYBERCHEF_IFRAME_SRC}
          className="tb-iframe-stage"
          onLoad={() => {
            const bridge = iframeRef.current?.contentWindow?.__cyberchefToolBox;
            if (bridge?.isReady()) setStudioReady(true);
            iframeRef.current?.contentWindow?.postMessage(
              { type: 'toolbox:theme', theme: 'light' },
              window.location.origin
            );
          }}
        />

        {sampleModalOpen && (
          <div
            className="tb-modal-backdrop"
            role="dialog"
            aria-modal="true"
            aria-labelledby="cc-sample-title"
            onClick={(e) => e.target === e.currentTarget && setSampleModalOpen(false)}
          >
            <div className="tool-cyberchef-sample-modal">
              <div className="tool-cyberchef-sample-header">
                <div>
                  <h2 id="cc-sample-title" className="tool-cyberchef-modal-title">
                    💡 실무 활용 샘플 조합 미리보기 ({CYBERCHEF_SAMPLE_PRESETS.length}종)
                  </h2>
                  <div className="tool-cyberchef-modal-sub">
                    여러 연산 도구를 파이프라인으로 연결해 원하는 목적 결과를 만드는 대표 예시입니다. 항목을 선택해 조합 구조를 확인하고 샘플 입력값과 함께 바로 실행해 보세요.
                  </div>
                </div>
                <button type="button" className="tb-btn" onClick={() => setSampleModalOpen(false)}>
                  닫기
                </button>
              </div>

              <div className="tool-cyberchef-sample-cats" role="tablist" aria-label="샘플 카테고리 필터">
                {SAMPLE_RECIPE_CATEGORIES.map((cat) => (
                  <button
                    key={cat}
                    type="button"
                    className={`tool-cyberchef-cat-chip ${sampleCategory === cat ? 'active' : ''}`}
                    onClick={() => {
                      setSampleCategory(cat);
                      const nextList =
                        cat === '전체'
                          ? CYBERCHEF_SAMPLE_PRESETS
                          : CYBERCHEF_SAMPLE_PRESETS.filter((p) => p.category === cat);
                      if (nextList.length > 0) setSelectedSampleId(nextList[0].id);
                    }}
                  >
                    {cat}
                  </button>
                ))}
              </div>

              <div className="tool-cyberchef-sample-split">
                <div className="tool-cyberchef-sample-list" aria-label="샘플 레시피 목록">
                  {filteredSamples.map((preset) => {
                    const isSelected = selectedSample?.id === preset.id;
                    return (
                      <div
                        key={preset.id}
                        className={`tool-cyberchef-sample-card ${isSelected ? 'selected' : ''}`}
                        onClick={() => setSelectedSampleId(preset.id)}
                        onDoubleClick={() => applySamplePreset(preset)}
                      >
                        <div className="tool-cyberchef-row-between">
                          <span className="tb-badge">{preset.category}</span>
                          <span className="tool-cyberchef-sample-badge">{preset.badge}</span>
                        </div>
                        <strong className="tool-cyberchef-sample-card-title">{preset.title}</strong>
                        <div className="tool-cyberchef-op-chain">
                          {preset.recipe_json.map((step, idx) => (
                            <React.Fragment key={`${preset.id}-step-${idx}`}>
                              {idx > 0 && <span className="tool-cyberchef-op-arrow">→</span>}
                              <span className="tool-cyberchef-op-pill">{step.op}</span>
                            </React.Fragment>
                          ))}
                        </div>
                        <div className="tool-cyberchef-row-end">
                          <button
                            type="button"
                            className="tb-btn tb-btn-primary tool-cyberchef-btn-xs"
                            onClick={(e) => {
                              e.stopPropagation();
                              applySamplePreset(preset);
                            }}
                          >
                            ⚡ 바로 적용
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>

                {selectedSample && (
                  <div className="tool-cyberchef-sample-detail">
                    <div>
                      <div className="tool-cyberchef-row-gap">
                        <span className="tb-badge ok">{selectedSample.category}</span>
                        <span className="tb-badge">{selectedSample.badge}</span>
                      </div>
                      <h3 className="tool-cyberchef-detail-title">{selectedSample.title}</h3>
                      <p className="tool-cyberchef-detail-goal">{selectedSample.goal}</p>
                    </div>

                    <div>
                      <div className="tool-cyberchef-section-label">
                        🔗 파이프라인 조합 구성 ({selectedSample.stepsDetail.length}단계 연속 처리)
                      </div>
                      <div className="tool-cyberchef-step-flow">
                        {selectedSample.stepsDetail.map((step, idx) => (
                          <div key={`${selectedSample.id}-detail-${idx}`} className="tool-cyberchef-step-box">
                            <span className="tool-cyberchef-step-num">{idx + 1}</span>
                            <div>
                              <div className="tool-cyberchef-step-op">{step.op}</div>
                              <div className="tool-cyberchef-step-role">{step.role}</div>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div>
                      <div className="tool-cyberchef-section-label">
                        📥 함께 입력될 샘플 데이터 (Sample Input)
                      </div>
                      <pre className="tool-cyberchef-sample-pre">{selectedSample.sampleInput}</pre>
                    </div>

                    <div className="tb-alert ok tool-cyberchef-alert-inline">
                      ✨ <strong>기대 출력 결과:</strong> {selectedSample.expectedResultHint}
                    </div>

                    <div className="tool-cyberchef-row-end">
                      <button type="button" className="tb-btn" onClick={() => setSampleModalOpen(false)}>
                        취소
                      </button>
                      <button
                        type="button"
                        className="tb-btn tb-btn-primary"
                        onClick={() => applySamplePreset(selectedSample)}
                      >
                        🚀 작업대에 파이프라인 + 샘플 인풋 불러오기
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {publishOpen && (
          <div className="tb-modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="cc-pub-title">
            <div className="tb-modal">
              <div className="tool-cyberchef-modal-head">
                <h2 id="cc-pub-title" className="tool-cyberchef-modal-title">
                  {editingRecipe ? `레시피 새 버전(v${editingRecipe.version + 1}) 저장` : 'CyberChef 레시피 게시'}
                </h2>
                <button type="button" className="tb-btn" onClick={() => setPublishOpen(false)}>닫기</button>
              </div>

              <div className="tb-alert warn tool-cyberchef-alert-compact">
                🔒 <strong>입력 원문·암호 제외 검증:</strong> 작업대의 Input/Output 데이터는 추출하지 않으며 오직 아래 연산 정의(<code>recipe_json</code>)만 검사 후 저장합니다. AES/HMAC/JWT 등의 고정 비밀키나 외부 HTTP 요청 연산은 게시가 차단됩니다.
              </div>

              {formError && <div className="tb-alert error">{formError}</div>}

              {formSuccess ? (
                <div>
                  <div className="tb-alert ok">
                    ✓ <strong>{formSuccess.title}</strong> (v{formSuccess.version}, {formSuccess.status}) 저장이 완료되었습니다!
                  </div>
                  <div className="tb-field">
                    <label>간편 실행 공유 URL (최신 게시 버전 연결)</label>
                    <input readOnly value={`${window.location.origin}/tools/recipe/${formSuccess.id}`} />
                  </div>
                  <div className="tool-cyberchef-row-end">
                    <Link to={`/tools/recipe/${formSuccess.id}`} className="tb-btn tb-btn-primary">
                      공유 실행 화면으로 이동 →
                    </Link>
                    <button type="button" className="tb-btn" onClick={() => setPublishOpen(false)}>
                      계속 편집
                    </button>
                  </div>
                </div>
              ) : (
                <form onSubmit={handleSavePublish}>
                  <div className="tb-field">
                    <label htmlFor="cc-title">레시피 이름 *</label>
                    <input
                      id="cc-title"
                      required
                      maxLength={150}
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      placeholder="예: Base64 + Gunzip 로그 복호화 및 JSON 정렬"
                    />
                  </div>

                  <div className="tool-cyberchef-form-grid">
                    <div className="tb-field">
                      <label htmlFor="cc-cat">분류</label>
                      <select id="cc-cat" value={category} onChange={(e) => setCategory(e.target.value)}>
                        <option value="Log & Payload">Log &amp; Payload</option>
                        <option value="Encoding">Encoding</option>
                        <option value="Parsing">Parsing</option>
                        <option value="Forensics">Forensics</option>
                        <option value="General">General</option>
                      </select>
                    </div>

                    <div className="tb-field">
                      <label htmlFor="cc-status">게시 상태</label>
                      <select id="cc-status" value={status} onChange={(e) => setStatus(e.target.value)}>
                        <option value="published">즉시 게시 (published)</option>
                        <option value="draft">임시 저장 (draft)</option>
                      </select>
                    </div>

                    <div className="tb-field">
                      <label htmlFor="cc-vis">접근 권한</label>
                      <select id="cc-vis" value={visibility} onChange={(e) => setVisibility(e.target.value)}>
                        <option value="authenticated">인증 사용자 전체</option>
                        <option value="owner">작성자 전용 (비공개)</option>
                      </select>
                    </div>
                  </div>

                  <div className="tb-field">
                    <label htmlFor="cc-desc">사용 안내 (일반 사용자용 설명)</label>
                    <textarea
                      id="cc-desc"
                      rows={2}
                      value={description}
                      onChange={(e) => setDescription(e.target.value)}
                      placeholder="어떤 입력값을 넣으면 어떤 결과가 나오는지 동료에게 안내해 주세요."
                    />
                  </div>

                  <div className="tb-field">
                    <label htmlFor="cc-note">버전 변경 메모</label>
                    <input
                      id="cc-note"
                      value={changeNote}
                      onChange={(e) => setChangeNote(e.target.value)}
                      placeholder="변경 사유 요약"
                    />
                  </div>

                  <div className="tb-field">
                    <label>추출된 순수 레시피 정의 ({capturedSteps.length}개 연산 · 입력 데이터 미포함)</label>
                    <pre className="tool-cyberchef-json-pre">
                      {JSON.stringify(capturedSteps, null, 2)}
                    </pre>
                  </div>

                  <div className="tool-cyberchef-row-end">
                    <button type="button" className="tb-btn" onClick={() => setPublishOpen(false)}>
                      취소
                    </button>
                    <button
                      type="submit"
                      className="tb-btn tb-btn-primary"
                      disabled={submitting || capturedSteps.length === 0}
                    >
                      {submitting ? '보안 검사 및 저장 중…' : '보안 검증 후 저장'}
                    </button>
                  </div>
                </form>
              )}
            </div>
          </div>
        )}

        {drawerOpen && (
          <div
            className="tool-cyberchef-drawer-backdrop"
            onClick={(e) => e.target === e.currentTarget && setDrawerOpen(false)}
          >
            <aside className="tool-cyberchef-drawer" aria-label="게시 레시피 목록">
              <div className="tool-cyberchef-drawer-header">
                <div>
                  <h2 className="tool-cyberchef-drawer-title">CyberChef 레시피 카탈로그</h2>
                  <small className="tool-cyberchef-drawer-sub">
                    공유 링크로 간편 실행하거나 원본 Studio 편집기로 불러올 수 있습니다.
                  </small>
                </div>
                <button type="button" className="tb-btn" onClick={() => setDrawerOpen(false)}>닫기</button>
              </div>

              <div className="tool-cyberchef-drawer-body">
                {recipes.length === 0 && (
                  <div className="tool-cyberchef-empty">등록된 레시피가 없습니다.</div>
                )}

                {recipes.map((rec) => {
                  const canManage = rec.author_id === user?.id || user?.role === 'admin';
                  return (
                    <div key={rec.id} className="tool-cyberchef-recipe-item">
                      <div className="tool-cyberchef-row-between">
                        <strong>{rec.title}</strong>
                        <div className="tool-cyberchef-badges">
                          <span className="tb-badge">v{rec.version}</span>
                          <span
                            className={`tb-badge ${
                              rec.status === 'published' ? 'ok' : rec.status === 'draft' ? 'warn' : 'danger'
                            }`}
                          >
                            {rec.status}
                          </span>
                          <span className="tb-badge">
                            {rec.visibility === 'owner' ? '비공개' : '공유'}
                          </span>
                        </div>
                      </div>

                      {rec.description && (
                        <div className="tool-cyberchef-desc">{rec.description}</div>
                      )}

                      <div className="tool-cyberchef-op-chain">
                        {(rec.operations_summary || []).map((op, idx) => (
                          <React.Fragment key={`${rec.id}-${idx}`}>
                            {idx > 0 && <span className="tool-cyberchef-op-arrow">→</span>}
                            <span className="tool-cyberchef-op-pill">{op}</span>
                          </React.Fragment>
                        ))}
                      </div>

                      <div className="tool-cyberchef-meta">
                        작성자: {rec.author_name} ({rec.author_dept})
                      </div>

                      <div className="tool-cyberchef-row-gap">
                        <Link to={`/tools/recipe/${rec.id}`} className="tb-btn tb-btn-primary">
                          ⚡ 간편 실행 화면
                        </Link>
                        <button type="button" className="tb-btn" onClick={() => loadIntoStudio(rec)}>
                          🔧 Studio로 불러오기
                        </button>
                        {canManage && (
                          <>
                            {rec.status === 'published' ? (
                              <button
                                type="button"
                                className="tb-btn"
                                onClick={() => handleChangeStatus(rec, 'disabled')}
                              >
                                비활성화
                              </button>
                            ) : (
                              <button
                                type="button"
                                className="tb-btn"
                                onClick={() => handleChangeStatus(rec, 'published')}
                              >
                                게시 활성화
                              </button>
                            )}
                            <button
                              type="button"
                              className="tb-btn tb-btn-danger"
                              onClick={() => handleDelete(rec)}
                            >
                              삭제
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </aside>
          </div>
        )}
      </div>
    </ToolLayout>
  );
}
