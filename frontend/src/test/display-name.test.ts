import { describe, expect, it } from 'vitest';
import { displayName, firstName } from '../utils/displayName';

describe('displayName fallback', () => {
  it('uses full_name when present', () => {
    expect(displayName({ full_name: 'Priya Sharma', email: 'p@example.com', role: 'student' }))
      .toBe('Priya Sharma');
    expect(firstName({ full_name: 'Priya Sharma', role: 'student' })).toBe('Priya');
  });
  it('falls back to role label for empty legacy admin name', () => {
    expect(displayName({ full_name: '', email: 'a@example.com', role: 'platform_admin' }))
      .toBe('Platform Administrator');
    expect(displayName({ full_name: '  ', role: 'college_admin' })).toBe('College Administrator');
    expect(firstName({ full_name: '', role: 'platform_admin' })).toBe('Platform');
  });
});
