import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { EvidenceExplainer } from '../pages/AuthPages';

describe('landing/auth evidence explainer', () => {
  it('explains verified evidence and the gap formula before signup', () => {
    render(<EvidenceExplainer />);
    expect(screen.getByText(/Verified means assessment-verified/)).toBeTruthy();
    expect(screen.getByText(/never counted as verified proficiency/)).toBeTruthy();
    expect(screen.getByText(/Gap = max\(0, Required − Verified\)/)).toBeTruthy();
    expect(screen.getByText(/starting point, not a failure/)).toBeTruthy();
  });
});
