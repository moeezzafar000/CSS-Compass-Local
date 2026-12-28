import { lazy, Suspense } from 'react'
const ProgressPage = lazy(() =>
  import('@/features/progress/ProgressPage').then((m) => ({ default: m.ProgressPage })),
)
import { Navigate, Route, Routes } from 'react-router'

import { adminRoutes } from '@/features/admin/adminRoutes'
const AssistantPage = lazy(() =>
  import('@/features/assistant/AssistantPage').then((m) => ({ default: m.AssistantPage })),
)
import { accountRoutes } from '@/features/auth/accountRoutes'
import { LoginPage } from '@/features/auth/LoginPage'
import { RegisterPage } from '@/features/auth/RegisterPage'
import { RequireAuth } from '@/features/auth/RequireAuth'
import { TrendsPage } from '@/features/trends/TrendsPage'
import { BookmarksPage } from '@/features/materials/BookmarksPage'
const SyllabusPage = lazy(() =>
  import('@/features/materials/SyllabusPage').then((m) => ({ default: m.SyllabusPage })),
)
import { BooksPage } from '@/features/materials/BooksPage'
import { LibraryPage } from '@/features/materials/LibraryPage'
import { MaterialPage } from '@/features/materials/MaterialPage'
import { PastPapersPage } from '@/features/materials/PastPapersPage'
import { SearchPage } from '@/features/materials/SearchPage'
import { SubjectPage } from '@/features/materials/SubjectPage'
import { HealthPage } from '@/features/health/HealthPage'
import { NewsPage } from '@/features/news/NewsPage'
import { LecturePlayerPage } from '@/features/lectures/LecturePlayerPage'
import { LecturesPage } from '@/features/lectures/LecturesPage'

import { RecommendationRecordPage } from '@/features/recommendations/RecommendationRecordPage'
import { RecommendationRecordsPage } from '@/features/recommendations/RecommendationRecordsPage'
import { RecommendationsPage } from '@/features/recommendations/RecommendationsPage'
import { PilotPage } from '@/features/practice/PilotPage'
import { AttemptPage } from '@/features/practice/AttemptPage'
import { HistoryPage } from '@/features/practice/HistoryPage'
import { WritingPracticePage } from '@/features/practice/WritingPracticePage'
import { PracticeSetupPage } from '@/features/practice/PracticeSetupPage'
import { RequireStudent } from '@/features/progress/RequireStudent'
import { HomeRoute } from '@/features/public/HomeRoute'
import { NotFoundPage } from '@/features/public/NotFoundPage'

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/health" element={<HealthPage />} />
      <Route path="/" element={<HomeRoute />} />
      <Route
        path="/study"
        element={
          <RequireAuth>
            <LibraryPage />
          </RequireAuth>
        }
      />
      <Route
        path="/study/search"
        element={
          <RequireAuth>
            <SearchPage />
          </RequireAuth>
        }
      />
      <Route
        path="/study/subjects/:subjectId"
        element={
          <RequireAuth>
            <SubjectPage />
          </RequireAuth>
        }
      />
      <Route
        path="/study/past-papers"
        element={
          <RequireAuth>
            <PastPapersPage />
          </RequireAuth>
        }
      />
      <Route
        path="/study/syllabus"
        element={
          <RequireAuth>
            <Suspense fallback={<p role="status">Loading syllabus…</p>}>
              <SyllabusPage />
            </Suspense>
          </RequireAuth>
        }
      />
      <Route
        path="/study/books"
        element={
          <RequireAuth>
            <BooksPage />
          </RequireAuth>
        }
      />
      <Route
        path="/study/bookmarks"
        element={
          <RequireAuth>
            <BookmarksPage />
          </RequireAuth>
        }
      />
      <Route
        path="/study/materials/:materialId"
        element={
          <RequireAuth>
            <MaterialPage />
          </RequireAuth>
        }
      />
      <Route
        path="/current-affairs"
        element={
          <RequireAuth>
            <NewsPage />
          </RequireAuth>
        }
      />
      <Route
        path="/lectures"
        element={
          <RequireAuth>
            <LecturesPage />
          </RequireAuth>
        }
      />
      <Route
        path="/lectures/:lectureId"
        element={
          <RequireAuth>
            <LecturePlayerPage />
          </RequireAuth>
        }
      />
      <Route
        path="/progress"
        element={
          <RequireStudent>
            <Suspense fallback={<p role="status">Loading progress…</p>}>
              <ProgressPage />
            </Suspense>
          </RequireStudent>
        }
      />
      <Route
        path="/trends"
        element={
          <RequireStudent>
            <TrendsPage />
          </RequireStudent>
        }
      />
      <Route
        path="/recommendations"
        element={
          <RequireStudent>
            <RecommendationsPage />
          </RequireStudent>
        }
      />
      <Route
        path="/recommendations/records"
        element={
          <RequireStudent>
            <RecommendationRecordsPage />
          </RequireStudent>
        }
      />
      <Route
        path="/recommendations/records/:recordId"
        element={
          <RequireStudent>
            <RecommendationRecordPage />
          </RequireStudent>
        }
      />
      <Route
        path="/assistant"
        element={
          <RequireStudent>
            <Suspense fallback={<p role="status">Loading assistant.</p>}>
              <AssistantPage />
            </Suspense>
          </RequireStudent>
        }
      />
      <Route
        path="/practice"
        element={
          <RequireStudent>
            <PracticeSetupPage />
          </RequireStudent>
        }
      />
      <Route path="/practice/pilot" element={<Navigate to="/practice/guided" replace />} />
      <Route
        path="/practice/guided"
        element={
          <RequireStudent>
            <PilotPage />
          </RequireStudent>
        }
      />
      <Route
        path="/practice/writing"
        element={
          <RequireStudent>
            <WritingPracticePage />
          </RequireStudent>
        }
      />
      <Route
        path="/practice/history"
        element={
          <RequireStudent>
            <HistoryPage />
          </RequireStudent>
        }
      />
      <Route
        path="/practice/attempts/:attemptId"
        element={
          <RequireStudent>
            <AttemptPage />
          </RequireStudent>
        }
      />
      {accountRoutes}
      {adminRoutes}
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  )
}
