export interface JourneyInput {
  profileCompleteness: number;
  hasTargetRole: boolean;
  hasResume: boolean;
  completedAssessments: number;
  hasRoadmap: boolean;
  completedInterviews: number;
}
export interface JourneyStep {
  id: string; title: string; description: string; to: string; cta: string; done: boolean;
}
/** Core student journey in order; each step links to the next stage. */
export function journeySteps(i: JourneyInput): JourneyStep[] {
  return [
    { id: 'profile', title: 'Complete your profile', to: '/profile', cta: 'Complete profile',
      description: 'Degree, graduation year, study hours and interests personalise everything else.',
      done: i.profileCompleteness >= 80 },
    { id: 'resume', title: 'Upload your resume', to: '/resume', cta: 'Upload resume',
      description: 'We extract mentioned skills as evidence — resume skills are never auto-verified.',
      done: i.hasResume },
    { id: 'career', title: 'Choose a target career', to: '/careers', cta: 'Explore careers',
      description: 'Your gaps are calculated against this role: Gap = max(0, Required − Verified).',
      done: i.hasTargetRole },
    { id: 'assessment', title: 'Take an assessment', to: '/assessments', cta: 'Start assessment',
      description: 'Only assessment results create verified proficiency. Self-reported and resume skills do not.',
      done: i.completedAssessments > 0 },
    { id: 'gap-roadmap', title: 'Review gaps & follow your roadmap', to: '/skill-gap', cta: 'See my skill gaps',
      description: 'Priority gaps explain why each skill matters; your roadmap turns them into weekly tasks.',
      done: i.hasRoadmap },
    { id: 'interview', title: 'Practise interviews', to: '/interviews', cta: 'Practise now',
      description: 'Interview practice evidences readiness but never changes verified proficiency.',
      done: i.completedInterviews > 0 },
  ];
}
export function nextJourneyStep(steps: JourneyStep[]): JourneyStep | null {
  return steps.find((s) => !s.done) ?? null;
}
export function journeyPercent(steps: JourneyStep[]): number {
  return steps.length ? Math.round((100 * steps.filter((s) => s.done).length) / steps.length) : 0;
}
