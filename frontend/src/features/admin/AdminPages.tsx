import { lazy } from 'react'
export const CataloguePage = lazy(() =>
  import('./CataloguePage').then((m) => ({ default: m.CataloguePage })),
)
export const CurrentAffairsPage = lazy(() =>
  import('./CurrentAffairsPage').then((m) => ({ default: m.CurrentAffairsPage })),
)
export const GenerateDraftPage = lazy(() =>
  import('./GenerateDraftPage').then((m) => ({ default: m.GenerateDraftPage })),
)
export const EditMaterialPage = lazy(() =>
  import('./MaterialFormPage').then((m) => ({ default: m.EditMaterialPage })),
)
export const NewMaterialPage = lazy(() =>
  import('./MaterialFormPage').then((m) => ({ default: m.NewMaterialPage })),
)
export const MaterialsPage = lazy(() =>
  import('./MaterialsPage').then((m) => ({ default: m.MaterialsPage })),
)
export const NewQuestionPage = lazy(() =>
  import('./NewQuestionPage').then((m) => ({ default: m.NewQuestionPage })),
)
export const PaperInventoryPage = lazy(() =>
  import('./PaperInventoryPage').then((m) => ({ default: m.PaperInventoryPage })),
)
export const QuestionPage = lazy(() =>
  import('./QuestionPage').then((m) => ({ default: m.QuestionPage })),
)
export const QuestionsPage = lazy(() =>
  import('./QuestionsPage').then((m) => ({ default: m.QuestionsPage })),
)
export const NewRubricPage = lazy(() =>
  import('./NewRubricPage').then((m) => ({ default: m.NewRubricPage })),
)
export const RubricPage = lazy(() =>
  import('./RubricPage').then((m) => ({ default: m.RubricPage })),
)
export const RubricsPage = lazy(() =>
  import('./RubricsPage').then((m) => ({ default: m.RubricsPage })),
)
export const UsersPage = lazy(() => import('./UsersPage').then((m) => ({ default: m.UsersPage })))
