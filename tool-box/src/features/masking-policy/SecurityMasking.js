import React from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../../auth/AuthContext';
import ImageMasking from '../image-masking/ImageMasking';
import TextMasking from '../text-masking/TextMasking';
import './SecurityMasking.css';

const toolName = '마스킹 테이프';
const tabs = [
  ['workspace', '텍스트 마스킹'], ['image', '이미지 마스킹'],
  ['policies', '정책 관리'], ['learning', '학습 및 개선'], ['recipes', '정책 갤러리'],
];

export const maskingIds = ['text-masking', 'image-masking'];
export function maskingMenu(tools) {
  const masking = tools.filter(tool => maskingIds.includes(tool.tool_id));
  const first = tools.findIndex(tool => maskingIds.includes(tool.tool_id));
  return first < 0 ? tools : tools.flatMap((tool, index) => index === first ? [{
    ...tool, tool_id: 'security-masking', route_path: '/tools/security-masking',
    name: toolName, description: '텍스트와 이미지 마스킹, 공통 정책과 작업 템플릿',
    status: masking.some(item => item.status === 'active' || item.enabled) ? 'active' : 'inactive',
    enabled: false, masking,
  }] : maskingIds.includes(tool.tool_id) ? [] : [tool]);
}

export default function SecurityMasking() {
  const { user, tools } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const requested = new URLSearchParams(location.search).get('tab');
  const enabled = id => tools.some(tool => tool.tool_id === id && (tool.status === 'active' || tool.enabled));
  const textEnabled = enabled('text-masking');
  const imageEnabled = enabled('image-masking');
  const baseTab = location.pathname.endsWith('/image-masking') || (!textEnabled && imageEnabled) ? 'image' : 'workspace';
  const adminPage = requested === 'learning-admin';
  const isAdmin = user.role === 'admin';
  const tab = tabs.some(([id]) => id === requested) || adminPage ? requested : baseTab;
  const select = id => navigate('/tools/security-masking?tab=' + id);

  // Portals also bubble through the React tree. Only dismiss the focused dialog.
  const dismissDialog = event => {
    if (event.key !== 'Escape' || event.isComposing || event.nativeEvent.isComposing || event.defaultPrevented) return;
    const dialog = event.target.closest('dialog.sm-dialog-surface[open]');
    if (!dialog) return;
    event.preventDefault();
    event.stopPropagation();
    if (!event.repeat) dialog.close('cancel');
  };

  return <div key={user.id} className="sm-shell" onKeyDownCapture={dismissDialog}>
    <header className="sm-header">
      <h1>{toolName}</h1>
      <nav aria-label={toolName}>
        {tabs.map(([id, name]) => <Link key={id} data-testid={'tab-' + id}
          aria-current={id === tab || (id === 'learning' && adminPage) ? 'page' : undefined} to={'/tools/security-masking?tab=' + id}>{name}</Link>)}
      </nav>
    </header>
    <div className="sm-tab-content" hidden={tab === 'image' || (tab === 'workspace' && !textEnabled)}>
      {adminPage && !isAdmin ? <p role="alert" className="sm-unavailable">관리자만 접근할 수 있습니다.</p>
        : <TextMasking activeTab={tab} setActiveTab={select} />}
    </div>
    {imageEnabled && <div className="sm-tab-content" hidden={tab !== 'image'}><ImageMasking active={tab === 'image'} /></div>}
    {((tab === 'image' && !imageEnabled) || (tab === 'workspace' && !textEnabled)) &&
      <p className="sm-unavailable" role="status">이 마스킹 작업은 현재 비활성화되어 있습니다.</p>}
  </div>;
}
