import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, ProtectedRoute } from './auth/AuthContext';
import ToolBoxHeader from './components/ToolBoxHeader';
import ToolBoxHome, { LoginPage } from './pages/ToolBoxHome';
import PdfWriteFeature from './features/pdf-write/PdfWriteFeature';
import CyberChefStudioFeature from './features/cyberchef/CyberChefStudioFeature';
import RecipeRunnerPage from './features/cyberchef/RecipeRunnerPage';
import FloatingDropFeature from './features/floating-drop/FloatingDropFeature';

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <div className="tb-app-shell">
          <ToolBoxHeader />
          <Routes>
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
                  <PdfWriteFeature />
                </ProtectedRoute>
              }
            />
            <Route
              path="/tools/cyberchef"
              element={
                <ProtectedRoute>
                  <CyberChefStudioFeature />
                </ProtectedRoute>
              }
            />
            <Route
              path="/tools/recipe/:recipeId"
              element={
                <ProtectedRoute>
                  <RecipeRunnerPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/tools/floating-drop"
              element={
                <ProtectedRoute>
                  <FloatingDropFeature />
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
