import type { ApplicationStage } from '../types/navigation'

export const applicationStages: ApplicationStage[] = [
  { label: 'Welcome', path: '/' },
  { label: 'Consent', path: '/consent' },
  { label: 'Application', path: '/application' },
  { label: 'Review', path: '/review' },
  { label: 'Completion', path: '/completion' },
]
