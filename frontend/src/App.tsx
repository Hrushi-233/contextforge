import { useState } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { AuthProvider, useAuth, useWorkspace, WorkspaceProvider } from '@/lib/auth'
import { Layout } from '@/components/Layout'
import { SplashIntro } from '@/components/SplashIntro'
import { LandingPage } from '@/pages/LandingPage'
import { LoadingBlock } from '@/components/ui/switch'
import { LoginPage } from '@/pages/LoginPage'
import { RegisterPage } from '@/pages/RegisterPage'
import { DashboardPage } from '@/pages/DashboardPage'
import { DocumentsPage } from '@/pages/DocumentsPage'
import { ResearchPage } from '@/pages/ResearchPage'
import { RetrievalPage } from '@/pages/RetrievalPage'
import { ComparePage } from '@/pages/ComparePage'
import { SurveysPage } from '@/pages/SurveysPage'
import { ReportsPage } from '@/pages/ReportsPage'
import { EvaluationPage } from '@/pages/EvaluationPage'
import { MonitoringPage } from '@/pages/MonitoringPage'
import { WorkspacesPage } from '@/pages/WorkspacesPage'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 15_000 },
  },
})

function RequireAuth({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth()
  const { workspaces, isLoading: wsLoading } = useWorkspace()
  const location = useLocation()
  if (loading) return <LoadingBlock label="Checking session…" />
  if (!user) return <Navigate to="/login" replace />
  // wait for the workspace list — pages need a current workspace id
  if (wsLoading) return <LoadingBlock label="Loading workspaces…" />
  if (workspaces.length === 0 && location.pathname !== '/workspaces') {
    return <Navigate to="/workspaces" replace />
  }
  return <>{children}</>
}

export default function App() {
  const [splashDone, setSplashDone] = useState(false)
  return (
    <QueryClientProvider client={queryClient}>
      {!splashDone && <SplashIntro onDone={() => setSplashDone(true)} />}
      <AuthProvider>
        <WorkspaceProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
              <Route path="/register" element={<RegisterPage />} />
              <Route path="/" element={<LandingPage />} />
              <Route
                element={
                  <RequireAuth>
                    <Layout />
                  </RequireAuth>
                }
              >
                <Route path="/dashboard" element={<DashboardPage />} />
                <Route path="/research" element={<ResearchPage />} />
                <Route path="/documents" element={<DocumentsPage />} />
                <Route path="/retrieval" element={<RetrievalPage />} />
                <Route path="/compare" element={<ComparePage />} />
                <Route path="/surveys" element={<SurveysPage />} />
                <Route path="/reports" element={<ReportsPage />} />
                <Route path="/evaluation" element={<EvaluationPage />} />
                <Route path="/monitoring" element={<MonitoringPage />} />
                <Route path="/workspaces" element={<WorkspacesPage />} />
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </BrowserRouter>
        </WorkspaceProvider>
      </AuthProvider>
    </QueryClientProvider>
  )
}
