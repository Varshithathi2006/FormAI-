import { Navigate, Route, Routes } from 'react-router-dom'
import ApplicationPage from './pages/ApplicationPage'
import CompletionPage from './pages/CompletionPage'
import ConsentPage from './pages/ConsentPage'
import ReviewPage from './pages/ReviewPage'
import WelcomePage from './pages/WelcomePage'
import AppShell from './components/layout/AppShell'
import { ExperienceProvider } from './context/ExperienceContext'
import { SessionProvider } from './context/SessionContext'

export default function App() {
  return (
    <ExperienceProvider>
      <SessionProvider>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<WelcomePage />} />
            <Route path="consent" element={<ConsentPage />} />
            <Route path="application" element={<ApplicationPage />} />
            <Route path="review" element={<ReviewPage />} />
            <Route path="completion" element={<CompletionPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </SessionProvider>
    </ExperienceProvider>
  )
}
