import { describe, expect, it } from 'vitest';
import { journeyPercent, journeySteps, nextJourneyStep } from '../utils/onboarding';

const empty = { profileCompleteness: 10, hasTargetRole: false, hasResume: false,
  completedAssessments: 0, hasRoadmap: false, completedInterviews: 0 };

describe('onboarding journey', () => {
  it('orders core journey and picks first incomplete step', () => {
    const steps = journeySteps(empty);
    expect(steps.map((s) => s.id)).toEqual(
      ['profile', 'resume', 'career', 'assessment', 'gap-roadmap', 'interview']);
    expect(nextJourneyStep(steps)?.id).toBe('profile');
    expect(journeyPercent(steps)).toBe(0);
  });
  it('resume alone never marks assessment/verified step done', () => {
    const steps = journeySteps({ ...empty, profileCompleteness: 100, hasResume: true, hasTargetRole: true });
    expect(nextJourneyStep(steps)?.id).toBe('assessment');
    expect(steps.find((s) => s.id === 'assessment')?.description).toMatch(/never|Only assessment/);
  });
  it('complete journey has no next step', () => {
    const steps = journeySteps({ profileCompleteness: 100, hasTargetRole: true, hasResume: true,
      completedAssessments: 2, hasRoadmap: true, completedInterviews: 1 });
    expect(nextJourneyStep(steps)).toBeNull();
    expect(journeyPercent(steps)).toBe(100);
  });
});
