import { createAppearance, httpBackend } from '../theme-kit/appearance'

/** This app's appearance, from theme-kit (docs/DESIGN.md). Its settings are in /api/theme. */
export const appearance = createAppearance(httpBackend({ headers: { 'X-Memoir': '1' } }))
