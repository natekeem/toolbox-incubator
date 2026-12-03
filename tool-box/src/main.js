// DEV HARNESS — 이식 시 복사 대상이 아님 (이식 대상 ToolBox의 index.js 사용)
import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import './styles/theme.css';
import './styles/components.css';

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
