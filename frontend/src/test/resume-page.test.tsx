import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import ResumePage from '../pages/ResumePage';

const base = {
  id: 'r1', filename: 'audit-test-resume.pdf', status: 'needs_ocr', is_active: true,
  error: 'Very little text could be extracted; this may be a scanned document.',
  quality_score: null, skills_mentioned: [], created_at: null,
};

const resumes = vi.fn(async () => [base]);
const resume = vi.fn(async () => ({ ...base, extraction: {}, analysis: {}, extracted_text_preview: 'short' }));
const jobDescriptions = vi.fn(async () => []);

vi.mock('../api/platform', () => ({
  platform: {
    resumes: (...a: unknown[]) => resumes(...(a as [])),
    resume: (...a: unknown[]) => resume(...(a as [])),
    jobDescriptions: (...a: unknown[]) => jobDescriptions(...(a as [])),
    activateResume: vi.fn(), reprocessResume: vi.fn(), deleteResume: vi.fn(),
    createJobDescription: vi.fn(), deleteJobDescription: vi.fn(), compare: vi.fn(),
  },
  uploadResume: vi.fn(async () => { throw new Error('Request failed (502)'); }),
  downloadFile: vi.fn(),
}));

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><ResumePage /></QueryClientProvider>);
}

describe('ResumePage', () => {
  it('renders needs_ocr resume with empty analysis object without crashing', async () => {
    renderPage();
    expect(await screen.findByText(/Resume status: needs_ocr/)).toBeTruthy();
    expect(screen.getAllByText(/Very little text could be extracted/).length).toBeGreaterThan(0);
    expect(screen.getByText('Add a job description')).toBeTruthy();
  });

  it('renders processed analysis and tolerates missing optional fields', async () => {
    resume.mockResolvedValueOnce({
      ...base, status: 'processed', error: null, quality_score: 80,
      skills_mentioned: ['JavaScript', 'HTML'], extraction: { sections_present: ['skills'] },
      analysis: {
        quality_score: 80, score_meaning: 'Checks passed', note: 'Mentioned only.',
        checks: [{ check: 'Contact', passed: true, detail: 'Email found', suggestion: '' }],
        // vague_statements intentionally missing (older payloads)
      },
    } as never);
    renderPage();
    expect(await screen.findByText(/Quality analysis — 80%/)).toBeTruthy();
    expect(screen.getByText('JavaScript')).toBeTruthy();
  });

  it('shows an error state when the resume list API fails', async () => {
    resumes.mockRejectedValueOnce(new Error('Request failed (502)'));
    renderPage();
    expect(await screen.findByText(/Could not load your resumes/)).toBeTruthy();
  });
});
