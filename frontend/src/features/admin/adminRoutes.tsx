import {
  CataloguePage,
  CurrentAffairsPage,
  GenerateDraftPage,
  EditMaterialPage,
  NewMaterialPage,
  MaterialsPage,
  NewQuestionPage,
  PaperInventoryPage,
  QuestionPage,
  QuestionsPage,
  NewRubricPage,
  RubricPage,
  RubricsPage,
  UsersPage,
} from './AdminPages'
import { AdminHome } from './AdminHome'
import { Route } from 'react-router'

import { ReviewQueue } from '@/features/feedback/Reviews'
import { AdminLayout } from './AdminLayout'
import { AnalyticsRoute } from './AnalyticsRoute'
import { RequireAdmin } from './RequireAdmin'

export const adminRoutes = (
  <Route
    path="/admin"
    element={
      <RequireAdmin>
        <AdminLayout />
      </RequireAdmin>
    }
  >
    <Route index element={<AdminHome />} />
    <Route path="materials" element={<MaterialsPage />} />
    <Route path="materials/new" element={<NewMaterialPage />} />
    <Route path="materials/:id/edit" element={<EditMaterialPage />} />
    <Route path="questions" element={<QuestionsPage />} />
    <Route path="questions/generate" element={<GenerateDraftPage />} />
    <Route path="questions/new" element={<NewQuestionPage />} />
    <Route path="questions/:id" element={<QuestionPage />} />
    <Route path="paper-inventory" element={<PaperInventoryPage />} />
    <Route path="catalogue" element={<CataloguePage />} />
    <Route path="rubrics" element={<RubricsPage />} />
    <Route path="rubrics/new" element={<NewRubricPage />} />
    <Route path="rubrics/:id" element={<RubricPage />} />
    <Route path="current-affairs" element={<CurrentAffairsPage />} />
    <Route path="answer-reviews" element={<ReviewQueue />} />
    <Route path="analytics" element={<AnalyticsRoute />} />
    <Route path="users" element={<UsersPage />} />
  </Route>
)
