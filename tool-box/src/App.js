// DEV HARNESS — 중앙 라우트 테이블 (정적 import, lazy 없음 — 이식 대상 App.js에 4개 라우트만 등록)
import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, ProtectedRoute } from './auth/AuthContext';
import ToolBoxHeader from './components/ToolBoxHeader';
import ToolBoxHome, { LoginPage } from './pages/ToolBoxHome';
import PdfWrite from './features/pdf-write/PdfWrite';
import CyberChef from './features/cyberchef/CyberChef';
import RecipeRunner from './features/cyberchef/RecipeRunner';
import FloatingDrop from './features/floating-drop/FloatingDrop';
import ImageMasking from './features/image-masking/ImageMasking';
import TextMasking from './features/text-masking/TextMasking';

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <div className="tb-app-shell">
          <ToolBoxHeader />
          <Routes>
            <Route path="/tools/image-masking" element={<ProtectedRoute><ImageMasking /></ProtectedRoute>} />
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <ToolBoxHome />
                </ProtectedRoute>
              }
            />
            <Route
              path="/tools/pdf-write"
              element={
                <ProtectedRoute>
                  <PdfWrite />
                </ProtectedRoute>
              }
            />
            <Route
              path="/tools/cyberchef"
              element={
                <ProtectedRoute>
                  <CyberChef />
                </ProtectedRoute>
              }
            />
            <Route
              path="/tools/recipe/:recipeId"
              element={
                <ProtectedRoute>
                  <RecipeRunner />
                </ProtectedRoute>
              }
            />
            <Route
              path="/tools/floating-drop"
              element={
                <ProtectedRoute>
                  <FloatingDrop />
                </ProtectedRoute>
              }
            />
            <Route
              path="/tools/text-masking"
              element={
                <ProtectedRoute>
                  <TextMasking />
                </ProtectedRoute>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </div>
      </AuthProvider>
    </BrowserRouter>
  );
}
